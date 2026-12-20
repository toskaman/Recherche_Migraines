"""Veille ciblée des sources françaises non couvertes par les API scientifiques.

Sources suivies : Open Medic (Assurance Maladie), eDOL-CephaMig, MIG-ESND,
SFEMC, SFETD, HAS, ANSM, La Voix des Migraineux, EndoFrance, AFC, HAL,
thèses/mémoires indexés dans HAL/TEL et theses.fr (ABES). Chaque élément est
dédoublonné par DOI,
URL canonique et similarité de titre, contre le corpus et entre sources.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from . import config
from .parsers import clean_text, strip_markup

SOURCE_LABELS = {
    "open_medic": "Open Medic (Assurance Maladie)",
    "edol_cephamig": "eDOL-CephaMig (Fondation Analgesia / SFEMC)",
    "mig_esnd": "MIG-ESND (Health Data Hub)",
    "sfemc": "SFEMC",
    "sfetd": "SFETD",
    "has": "HAS",
    "ansm": "ANSM",
    "lavoix": "La Voix des Migraineux",
    "endofrance": "EndoFrance",
    "afc": "AFC (Association Française des Céphalées)",
    "hal": "HAL",
    "theses": "Thèses et mémoires (HAL/TEL)",
    "theses_fr": "theses.fr (ABES)",
}

MIGRAINE_RE = re.compile(
    r"migraine|migraineux|cephalalg|cephale|headache|algie vasculaire|nevralgie", re.I
)
STRICT_MIGRAINE_TITLE_RE = re.compile(
    r"\bmigraine\b|\bmigraines\b|\bmigraineux\b|\bmigraineuse\b|\bmigraineuses\b|"
    r"\bcephalalgie\b|\bcephalalgies\b",
    re.I,
)
CYCLE_RE = re.compile(
    r"menstru|catamenial|cycle|hormon|contracept|estrogen|oestrogen|progest|menopause|"
    r"perimenopause|grossesse|enceinte|allait|endometri|femme|sante des femmes|"
    r"douleur des femmes|procre",
    re.I,
)
TREATMENT_RE = re.compile(
    r"triptan|sumatriptan|zolmitriptan|frovatriptan|rizatriptan|eletriptan|almotriptan|"
    r"naratriptan|gepant|rimegepant|ubrogepant|atogepant|zavegepant|cgrp|erenumab|"
    r"fremanezumab|galcanezumab|eptinezumab|lasmiditan",
    re.I,
)
# Une monographie de médicament sur Santé.fr n'est pas une information ANSM.
ANSM_MONOGRAPH_RE = re.compile(r"\bansm\s+sante\s+fr$")
# Pour ANSM, un traitement spécifique sans « migraine » dans le titre exige
# un signal réglementaire (sécurité, rappel, rupture, avis, etc.).
ANSM_SIGNAL_RE = re.compile(
    r"\b(?:information|securite|rappel|precaution|contre indication|rupture|"
    r"disponibilite|alerte|risque|mesure|restriction|suspension|retrait|"
    r"autorisation|avis|decision|vigilance|pharmacovigilance|mise a jour|erreur)"
)

# Déclencheurs documentés par source : un élément n'entre dans la veille que
# s'il satisfait la règle de sa source (ressource annuelle stable, changement
# utile de page, titre ciblé, repli daté et récent).
SOURCE_TRIGGERS = {
    "open_medic": "une ressource ATC5 par millésime récent, identifiant et date de création stables sans last_modified",
    "edol_cephamig": "changement du contenu utile de la page projet (empreinte stable, sans date de collecte)",
    "mig_esnd": "changement du contenu utile de la page projet (empreinte stable, sans date de collecte)",
    "sfemc": "nouvel élément du flux SFEMC dont le titre mentionne migraine, céphalée, algie vasculaire ou névralgie",
    "sfetd": "nouvel élément SFETD ciblé migraine/céphalée dans le titre, avec repli daté de 365 jours au plus",
    "has": "nouvel avis ou actualité HAS ciblé migraine/céphalée/traitement spécifique, avec repli daté de 365 jours au plus",
    "ansm": "nouvelle information ANSM ciblée migraine/céphalée, ou traitement spécifique avec signal réglementaire ; carte datée et repli daté de 365 jours au plus",
    "lavoix": "nouvel élément de La Voix des Migraineux dont le titre est ciblé migraine/céphalée",
    "endofrance": "nouvel élément EndoFrance dont le titre mentionne explicitement la migraine ou une céphalée",
    "afc": "nouvel élément AFC dont le titre est ciblé migraine/céphalée",
    "hal": "publication HAL avec migraine dans le titre et terme de cycle/hormones dans la requête",
    "theses": "thèse ou mémoire HAL/TEL avec migraine dans le titre",
    "theses_fr": "thèse theses.fr avec migraine ou céphalalgie dans le titre, le titre anglais ou les mots-clés",
}
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"<>]+", re.I)
TITLE_STOPWORDS = {
    "les", "des", "une", "aux", "pour", "par", "sur", "avec", "sans", "dans", "chez",
    "est", "sont", "que", "qui", "quoi", "dont", "cet", "cette", "ces", "son", "ses",
    "leur", "leurs", "nos", "vos", "mon", "mes", "ton", "tes", "elle", "ils", "elles",
    "nous", "vous", "mais", "donc", "car", "comme", "tout", "tous", "toute", "toutes",
    "autre", "autres", "meme", "aussi", "tres", "bien", "fait", "faire", "etre", "avoir",
    "the", "and", "for", "with", "from", "that", "this", "these", "those", "into", "over",
    "about", "after", "before", "between", "among", "their", "there", "where", "which",
    "while", "will", "would", "could", "should", "have", "has", "had", "not", "but", "are",
    "was", "were", "been", "being", "its", "our", "your", "his", "her", "they", "them",
}
GENERIC_LINK_TEXTS = {
    "accueil", "contact", "contacts", "connexion", "mentions", "mentions legales",
    "politique", "politique de confidentialite", "lire la suite", "en savoir plus",
    "tous les", "toutes les", "actualites", "agenda", "faq", "don", "faire un don",
    "adherer", "newsletter", "recherche", "menu", "plan du site", "nous contacter",
    "espace membre", "se connecter", "s'inscrire", "voir plus", "retour",
}


def _now_date() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_text(text: str) -> str:
    value = _strip_accents(html.unescape(str(text or ""))).lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def title_tokens(title: str) -> set[str]:
    tokens = set()
    for token in normalize_text(title).split():
        if len(token) < 3 or token.isdigit() or token in TITLE_STOPWORDS:
            continue
        tokens.add(token)
    return tokens


def title_similarity(a: str, b: str) -> float:
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    jaccard = inter / len(ta | tb)
    containment = inter / min(len(ta), len(tb))
    seq = SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio()
    return max(jaccard, 0.9 * containment, seq)


def is_title_match(a: str, b: str) -> bool:
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return False
    inter = len(ta & tb)
    if inter >= 4 and inter / min(len(ta), len(tb)) >= 0.8:
        return True
    if len(ta) >= 3 and len(tb) >= 3 and inter / len(ta | tb) >= 0.65:
        return True
    return SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio() >= 0.9


def normalize_doi(doi: str) -> str:
    value = str(doi or "").strip().lower()
    value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value)
    return value.rstrip(".,;)]}")


def extract_doi(text: str) -> str:
    match = DOI_RE.search(str(text or ""))
    if not match:
        return ""
    return normalize_doi(match.group(0).rstrip(".,;)]}"))


def canonical_url(url: str) -> str:
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
    except ValueError:
        return ""
    if not parts.scheme and not parts.netloc:
        return ""
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parts.path.rstrip("/") or "/"
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
        and key.lower() not in ("fbclid", "gclid", "mc_cid", "mc_eid")
    ]
    query.sort()
    query_text = urlencode(query)
    return host + path + (f"?{query_text}" if query_text else "")


def parse_date(value) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    iso = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if iso:
        return iso.group(1)
    try:
        parsed = parsedate_to_datetime(text)
        if parsed:
            return parsed.date().isoformat()
    except (TypeError, ValueError, OverflowError):
        pass
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    return match.group(0) if match else ""


def _clean_summary(text, limit: int = 420) -> str:
    value = strip_markup(text or "")
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def has_strict_migraine_title(title: str) -> bool:
    """Exige le mot migraine (ou céphalalgie) dans le titre pour HAL et les thèses."""
    return bool(STRICT_MIGRAINE_TITLE_RE.search(normalize_text(title)))


def is_relevant_text(text: str, source: str) -> bool:
    value = normalize_text(text)
    if not value:
        return False
    if source in ("open_medic", "edol_cephamig", "mig_esnd"):
        return True
    if source in ("sfemc", "lavoix", "afc"):
        return bool(MIGRAINE_RE.search(value))
    if source == "sfetd":
        # SFETD est une société douleur : seuls migraine/céphalée ou un
        # traitement spécifique de la migraine déclenchent, pas « endométriose ».
        return bool(MIGRAINE_RE.search(value) or TREATMENT_RE.search(value))
    if source == "has":
        # Ne pas déclencher sur contraception, endométriose ou médicaments
        # génériques sans lien migraine (ex. Mounjaro, curettes endométriales).
        return bool(MIGRAINE_RE.search(value) or TREATMENT_RE.search(value))
    if source == "ansm":
        if ANSM_MONOGRAPH_RE.search(value):
            # Exclut les fiches médicaments « ... - ANSM - Santé.fr ».
            return False
        if MIGRAINE_RE.search(value):
            return True
        return bool(TREATMENT_RE.search(value) and ANSM_SIGNAL_RE.search(value))
    if source == "endofrance":
        # EndoFrance n'est suivi que pour l'intersection endométriose/migraine.
        return bool(MIGRAINE_RE.search(value) or TREATMENT_RE.search(value))
    if source in ("hal", "theses", "theses_fr"):
        return bool(MIGRAINE_RE.search(value) and CYCLE_RE.search(value))
    return bool(MIGRAINE_RE.search(value) and CYCLE_RE.search(value))


# ---------------------------------------------------------------------------
# Parseurs
# ---------------------------------------------------------------------------
def _local_tag(tag: str) -> str:
    return str(tag or "").split("}")[-1].lower()


def _child_text(node, names) -> str:
    for child in list(node):
        if _local_tag(child.tag) in names:
            text = clean_text("".join(child.itertext()))
            if text:
                return text
    return ""


def _child_attr(node, names, attr: str) -> str:
    for child in list(node):
        if _local_tag(child.tag) in names:
            value = clean_text(child.attrib.get(attr) or "")
            if value:
                return value
    return ""


def parse_rss(xml_text: str, source: str, kind: str = "actualite", max_items: int = 20) -> list[dict]:
    """Transforme un flux RSS ou Atom en éléments de veille."""
    if not str(xml_text or "").strip():
        raise ValueError("réponse RSS vide")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"flux RSS/Atom invalide : {exc}") from exc
    nodes = [node for node in root.iter() if _local_tag(node.tag) in ("item", "entry")]
    items: list[dict] = []
    for node in nodes:
        title = _child_text(node, {"title"})
        link = _child_text(node, {"link"}) or _child_attr(node, {"link"}, "href")
        guid = _child_text(node, {"guid", "id"})
        date = parse_date(_child_text(node, {"pubdate", "published", "updated", "date"}))
        description = _child_text(node, {"description", "summary", "content", "encoded"})
        if not title and not link:
            continue
        summary = _clean_summary(description, 420)
        doi = extract_doi(f"{title} {summary} {link}")
        sid = guid or canonical_url(link) or hashlib.sha1(
            f"{source}|{title}|{date}".encode("utf-8")
        ).hexdigest()[:16]
        items.append({
            "source": source,
            "source_id": sid,
            "title": clean_text(title) or "Sans titre",
            "summary": summary,
            "url": link,
            "published_at": date,
            "kind": kind,
            "doi": doi,
            "tags": [],
        })
        if len(items) >= max_items:
            break
    return items


class _AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href = ""
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            attrs_map = {str(k).lower(): (v or "") for k, v in attrs}
            href = attrs_map.get("href", "").strip()
            if href:
                self._href = href
                self._text = []

    def handle_data(self, data):
        if self._href:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href:
            text = clean_text(" ".join(self._text))
            self.links.append((self._href, text))
            self._href = ""
            self._text = []


def _same_site(url: str, base_url: str) -> bool:
    try:
        host = urlsplit(url).netloc.lower().removeprefix("www.")
        base_host = urlsplit(base_url).netloc.lower().removeprefix("www.")
    except ValueError:
        return False
    return bool(host and base_host and (host == base_host or host.endswith("." + base_host)))


def parse_html_links(
    html_text: str,
    base_url: str,
    source: str,
    kind: str = "actualite",
    max_items: int = 15,
) -> list[dict]:
    """Extrait les liens d'actualité pertinents d'une page HTML."""
    if not str(html_text or "").strip():
        raise ValueError("réponse HTML vide")
    parser = _AnchorParser()
    try:
        parser.feed(html_text)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"page HTML illisible : {exc}") from exc
    items: list[dict] = []
    seen: set[str] = set()
    for href, text in parser.links:
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        url = urljoin(base_url, href)
        if not _same_site(url, base_url):
            continue
        parsed_url = urlsplit(url)
        if (
            "FACET_" in parsed_url.query
            or parsed_url.path.rstrip("/").endswith(("/recherche", "/resultat-de-recherche"))
        ):
            continue
        key = canonical_url(url)
        if not key or key in seen:
            continue
        clean_title = clean_text(text)
        normalized_title = normalize_text(clean_title)
        if len(clean_title) < 12 or normalized_title in GENERIC_LINK_TEXTS:
            continue
        # Le titre seul décide de la pertinence (évite les pages de recherche,
        # les menus et les résumés génériques qui contiennent « migraine »).
        if not is_relevant_text(clean_title, source):
            continue
        seen.add(key)
        items.append({
            "source": source,
            "source_id": key,
            "title": clean_title,
            "summary": "",
            "url": url,
            "published_at": "",
            "kind": kind,
            "doi": extract_doi(url),
            "tags": [],
        })
        if len(items) >= max_items:
            break
    return items


def _page_title(html_text: str, fallback: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html_text or "", flags=re.I | re.S)
    if not match:
        return fallback
    title = clean_text(strip_markup(match.group(1)))
    return title or fallback


def _main_html(html_text: str) -> str:
    for tag in ("main", "article"):
        match = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", html_text or "", flags=re.I | re.S)
        if match and strip_markup(match.group(1)):
            return match.group(1)
    return html_text or ""


def _looks_like_nav(text: str) -> bool:
    value = normalize_text(text)
    markers = (
        "accueil", "decouvrir les projets", "repertoire projets", "partager",
        "vous etes", "notre organisation", "plan du site", "mentions legales",
        "politique de confidentialite", "tous droits reserves",
    )
    return sum(1 for marker in markers if marker in value) >= 2


def _content_blocks(html_text: str) -> list[str]:
    main_html = _main_html(html_text)
    blocks: list[str] = []
    for match in re.finditer(r"<(p|li|h[1-3])[^>]*>(.*?)</\1>", main_html, flags=re.I | re.S):
        text = strip_markup(match.group(2))
        if len(text) >= 20 and not _looks_like_nav(text):
            blocks.append(text)
    if blocks:
        return blocks
    text = strip_markup(main_html)
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _extract_page_date(html_text: str) -> str:
    """Lit une date de publication/mise à jour réellement présente dans la page."""
    text = str(html_text or "")
    patterns = (
        r'<meta[^>]+(?:property|name)=["\']article:(?:modified|published)_time["\'][^>]+content=["\']([^"\']+)',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']article:(?:modified|published)_time["\']',
        r'"dateModified"\s*:\s*"([^"]+)"',
        r'"datePublished"\s*:\s*"([^"]+)"',
        r'<time[^>]+datetime=["\']([^"\']+)',
    )
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.I)
        if match:
            parsed = parse_date(match.group(1))
            if parsed:
                return parsed
    french = re.search(
        r"(?:mis\s+à\s+jour|mise\s+à\s+jour|modifi[ée]e?\s+le|publi[ée]e?\s+le)\s*:?\s*"
        r"(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})",
        text,
        flags=re.I,
    )
    if french:
        raw = french.group(1).replace(".", "/").replace("-", "/")
        day, month, year = raw.split("/")
        try:
            return date(int(year), int(month), int(day)).isoformat()
        except ValueError:
            pass
    return ""


def parse_page_snapshot(
    html_text: str,
    url: str,
    source: str,
    title_fallback: str,
    primary_keywords,
    keywords,
    kind: str = "projet",
) -> list[dict]:
    """Crée un élément stable qui change quand le contenu utile de la page change.

    Si aucun bloc ne porte de mot-clé utile, la page ne déclenche rien. La date
    vient de la page lorsqu'elle existe : on n'invente pas une date de collecte
    qui ferait passer la source pour fraîche à chaque cycle.
    """
    if not str(html_text or "").strip():
        raise ValueError("réponse HTML vide")
    title = _page_title(html_text, title_fallback)
    blocks = _content_blocks(html_text)
    all_keywords = list(primary_keywords) + list(keywords)
    relevant = [
        block for block in blocks
        if any(keyword in normalize_text(block) for keyword in all_keywords)
    ][:6]
    if not relevant:
        return []
    summary = _clean_summary(" ".join(relevant[:4]), 500)
    fingerprint = normalize_text(" ".join([title] + relevant))
    digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:16]
    return [{
        "source": source,
        "source_id": f"page:{digest}",
        "title": f"{title_fallback} — page mise à jour",
        "summary": summary,
        "url": url,
        "published_at": _extract_page_date(html_text),
        "kind": kind,
        "doi": "",
        "tags": [],
    }]


# ---------------------------------------------------------------------------
# Connecteurs
# ---------------------------------------------------------------------------
def _get_json(client, url: str, params: dict | None = None, timeout: float | None = None):
    if hasattr(client, "get_json"):
        try:
            return client.get_json(url, params=params, timeout=timeout)
        except TypeError:
            return client.get_json(url, params=params)
    text = client.get_text(url, params=params, timeout=timeout)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"réponse JSON invalide pour {url} : {exc}") from exc


def _get_text(client, url: str, timeout: float | None = None, retries: int | None = None) -> str:
    try:
        return client.get_text(url, timeout=timeout, retries=retries)
    except TypeError:
        return client.get_text(url)


def _open_medic_year(resource) -> int:
    title = clean_text(resource.get("title") or "")
    match = re.search(r"\b(20\d{2})\b", title)
    if match:
        return int(match.group(1))
    match = re.search(r"Open\s*Medic\s*(20\d{2})", title, re.I)
    return int(match.group(1)) if match else 0


def _open_medic_resource_rank(resource) -> tuple[int, int, str]:
    """Préfère la ressource ATC5, puis le fichier principal, puis l'identifiant stable."""
    title = str(resource.get("title") or "")
    is_atc5 = 1 if re.search(r"\bATC5\b", title, re.I) else 0
    is_main = 1 if re.search(r"Open\s*Medic\s*20\d{2}", title, re.I) else 0
    return (is_atc5, is_main, str(resource.get("id") or ""))


def fetch_open_medic(client) -> tuple[list[dict], list[dict]]:
    """Une seule ressource par millésime (ATC5 prioritaire) avec identifiant stable."""
    data = _get_json(client, config.OPEN_MEDIC_DATASET_URL, timeout=config.FRENCH_WATCH_TIMEOUT)
    if not isinstance(data, dict):
        raise ValueError("réponse Open Medic inattendue")
    resources = data.get("resources") or []
    if not isinstance(resources, list) or not resources:
        raise ValueError("aucune ressource Open Medic")
    dataset_title = clean_text(data.get("title") or "Open Medic")
    page = clean_text(data.get("page") or config.OPEN_MEDIC_DATASET_URL)
    by_year: dict[int, list[dict]] = {}
    for resource in resources:
        if not isinstance(resource, dict):
            continue
        title = clean_text(resource.get("title") or "")
        if "CIP13" in title.upper():
            continue
        year = _open_medic_year(resource)
        if not year:
            continue
        if not (
            re.search(r"\bATC5\b", title, re.I)
            or re.search(r"Open\s*Medic\s*20\d{2}", title, re.I)
        ):
            continue
        by_year.setdefault(year, []).append(resource)
    # Un millésime = une ressource ATC5 ; on borne aux derniers millésimes suivis.
    years = sorted(by_year, reverse=True)[: max(1, int(config.FRENCH_WATCH_OPEN_MEDIC_YEARS))]
    items: list[dict] = []
    for year in years:
        candidates = sorted(by_year[year], key=_open_medic_resource_rank, reverse=True)
        resource = candidates[0]
        rid = str(resource.get("id") or "").strip()
        resource_title = clean_text(resource.get("title") or f"{year} ATC5")
        # Identifiant et date stable : l'UUID et created_at de la ressource
        # data.gouv.fr ne bougent pas quand last_modified est rafraîchi.
        sid = rid or f"open-medic-atc5-{year}"
        url = f"{page}?resource_id={rid}" if rid else clean_text(resource.get("url") or page)
        created = parse_date(str(resource.get("created_at") or ""))
        is_atc5 = bool(re.search(r"\bATC5\b", resource_title, re.I))
        summary = (
            f"Jeu de données Open Medic (Assurance Maladie) ; ressource « {resource_title} » "
            f"({clean_text(resource.get('format') or 'format inconnu')}) créée le "
            f"{created or 'date inconnue'} ; {len(resources)} ressources au total. "
            f"Déclencheur : ressource {'ATC5' if is_atc5 else 'annuelle'} du millésime {year} "
            "(une seule ressource par millésime, identifiant et date de création stables, "
            "sans last_modified). "
            "Les fichiers ATC5 permettent de suivre les triptans (N02CC)."
        )
        items.append({
            "source": "open_medic",
            "source_id": sid,
            "title": f"{dataset_title} — {resource_title}",
            "summary": summary,
            "url": url,
            "published_at": created,
            "kind": "donnees",
            "doi": "",
            "tags": ["Open Medic", "triptans", "N02CC"],
        })
    return items, []


def _hal_items(client, source: str, query: str, fq: str | None = None) -> list[dict]:
    params = {
        "q": query,
        "rows": config.FRENCH_WATCH_HAL_ROWS,
        "fl": "title_s,uri_s,producedDateY_i,docType_s,halId_s,doiId_s,abstract_s,authFullName_s,journalTitle_s",
        "wt": "json",
        "sort": "producedDateY_i desc",
    }
    if fq:
        params["fq"] = fq
    data = _get_json(client, config.HAL_SEARCH_URL, params=params, timeout=config.FRENCH_WATCH_TIMEOUT)
    docs = ((data or {}).get("response") or {}).get("docs") if isinstance(data, dict) else None
    if not isinstance(docs, list):
        raise ValueError("réponse HAL inattendue")
    items: list[dict] = []
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        raw_title = doc.get("title_s") or []
        if isinstance(raw_title, list):
            title = " / ".join(str(t) for t in raw_title if str(t).strip())
        else:
            title = str(raw_title)
        raw_abstract = doc.get("abstract_s") or []
        if isinstance(raw_abstract, list):
            abstract = " ".join(str(a) for a in raw_abstract if str(a).strip())
        else:
            abstract = str(raw_abstract)
        title = clean_text(title)
        abstract = clean_text(abstract)
        if not title:
            continue
        # HAL et thèses : éviter le bruit « headache + cycle/femme » sans migraine dans le titre.
        if not has_strict_migraine_title(title):
            continue
        hal_id = clean_text(doc.get("halId_s") or "")
        uri = clean_text(doc.get("uri_s") or (f"https://hal.science/{hal_id}" if hal_id else ""))
        raw_doi = doc.get("doiId_s") or ""
        if isinstance(raw_doi, list):
            raw_doi = raw_doi[0] if raw_doi else ""
        doi = normalize_doi(raw_doi or extract_doi(f"{title} {abstract}"))
        year = doc.get("producedDateY_i")
        published = f"{int(year)}-01-01" if str(year or "").isdigit() else ""
        doc_type = clean_text(doc.get("docType_s") or "")
        raw_journal = doc.get("journalTitle_s") or ""
        if isinstance(raw_journal, list):
            raw_journal = raw_journal[0] if raw_journal else ""
        journal = clean_text(raw_journal)
        authors = doc.get("authFullName_s") or []
        if isinstance(authors, list):
            authors_text = ", ".join(str(a) for a in authors[:4] if str(a).strip())
        else:
            authors_text = str(authors)
        summary_parts = []
        if journal:
            summary_parts.append(journal)
        if authors_text:
            summary_parts.append(authors_text)
        if abstract:
            summary_parts.append(abstract)
        summary = _clean_summary(" — ".join(summary_parts), 420)
        sid = hal_id or canonical_url(uri) or hashlib.sha1(f"{source}|{title}".encode("utf-8")).hexdigest()[:16]
        items.append({
            "source": source,
            "source_id": sid,
            "title": title,
            "summary": summary,
            "url": uri,
            "published_at": published,
            "kind": "these" if doc_type in ("THESE", "MEM") else "article",
            "doi": doi,
            "tags": [doc_type] if doc_type else [],
        })
        if len(items) >= config.FRENCH_WATCH_MAX_ITEMS:
            break
    return items


def fetch_hal(client) -> tuple[list[dict], list[dict]]:
    query = (
        "migraine AND (menstruel OR menstruelle OR menstruation OR catamenial OR hormonal "
        "OR hormone OR contraception OR contraceptif OR menopause OR grossesse OR cycle)"
    )
    return _hal_items(client, "hal", query), []


def fetch_theses(client) -> tuple[list[dict], list[dict]]:
    query = (
        "migraine AND (menstruel OR menstruelle OR menstruation OR catamenial OR hormonal "
        "OR contraception OR contraceptif OR menopause OR grossesse OR cycle OR procre)"
    )
    return _hal_items(client, "theses", query, fq="docType_s:(THESE OR MEM)"), []


def _parse_fr_date(value) -> str:
    """Convertit une date theses.fr JJ/MM/AAAA en AAAA-MM-JJ (date invalide -> vide)."""
    text = str(value or "").strip()
    match = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", text)
    if match:
        day, month, year = match.groups()
        try:
            return date(int(year), int(month), int(day)).isoformat()
        except ValueError:
            return ""
    return parse_date(text)


def parse_ansm_page(html_text: str, base_url: str) -> list[dict]:
    """Extrait les cartes ANSM (titre propre, date de publication, résumé)."""
    if not str(html_text or "").strip():
        return []
    blocks = re.findall(r"<article\b[^>]*>.*?</article>", html_text, flags=re.I | re.S)
    if not blocks:
        blocks = re.findall(
            r'<a\b[^>]*class=["\'][^"\']*news-item[^"\']*["\'][^>]*>.*?</a>',
            html_text, flags=re.I | re.S,
        )
    items: list[dict] = []
    seen: set[str] = set()
    for block in blocks:
        anchor = re.search(r"<a\b([^>]*)>(.*?)</a>", block, flags=re.I | re.S)
        if not anchor:
            continue
        attrs = anchor.group(1)
        href_match = re.search(r'href=["\']([^"\']+)["\']', attrs, flags=re.I)
        if not href_match:
            continue
        href = html.unescape(href_match.group(1)).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        url = urljoin(base_url, href)
        if not _same_site(url, base_url):
            continue
        key = canonical_url(url)
        if not key or key in seen:
            continue
        title_attr = re.search(r'title=["\']([^"\']+)["\']', attrs, flags=re.I)
        title_span = re.search(
            r'class=["\'][^"\']*(?:article-title|ni-text)[^"\']*["\'][^>]*>(.*?)</span>',
            anchor.group(2), flags=re.I | re.S,
        )
        title = clean_text(
            (title_span.group(1) if title_span else (title_attr.group(1) if title_attr else anchor.group(2)))
        )
        if not title or len(title) < 8:
            continue
        if not is_relevant_text(title, "ansm"):
            continue
        block_text = strip_markup(block)
        date_match = re.search(r"(?:PUBLI[ÉE]\s+LE|MIS\s+[ÀA]\s+JOUR\s+LE)\s*(\d{2}/\d{2}/\d{4})", block_text, flags=re.I)
        published = _parse_fr_date(date_match.group(1)) if date_match else ""
        if not published:
            # Une carte ANSM sans date fiable ne déclenche pas la veille.
            continue
        content_match = re.search(
            r'class=["\'][^"\']*(?:article-content|ni-footer)[^"\']*["\'][^>]*>(.*?)</span>',
            anchor.group(2), flags=re.I | re.S,
        )
        summary = _clean_summary(strip_markup(content_match.group(1)) if content_match else "", 420)
        seen.add(key)
        items.append({
            "source": "ansm",
            "source_id": key,
            "title": title,
            "summary": summary,
            "url": url,
            "published_at": published,
            "kind": "securite" if "informations-de-securite" in url else "actualite",
            "doi": extract_doi(url),
            "tags": [],
        })
        if len(items) >= config.FRENCH_WATCH_MAX_ITEMS:
            break
    return items


def _theses_fr_people(rows, limit: int = 4) -> str:
    names: list[str] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        name = clean_text(f"{row.get('nom') or ''} {row.get('prenom') or ''}")
        if name:
            names.append(name)
        if len(names) >= limit:
            break
    return ", ".join(names)


def parse_theses_fr(payload, max_items: int | None = None) -> list[dict]:
    """Transforme la réponse JSON de l'API theses.fr (ABES) en éléments de veille."""
    if not isinstance(payload, dict):
        raise ValueError("réponse theses.fr inattendue")
    if not isinstance(payload.get("theses"), list):
        message = clean_text(payload.get("message") or "")
        detail = f" : {message}" if message else ""
        raise ValueError(f"réponse theses.fr sans liste de résultats{detail}")
    limit = int(max_items or config.FRENCH_WATCH_MAX_ITEMS)
    items: list[dict] = []
    for row in payload.get("theses") or []:
        if not isinstance(row, dict):
            continue
        title = clean_text(row.get("titrePrincipal") or "")
        if not title:
            continue
        titre_en = clean_text(row.get("titreEN") or "")
        sujets = [
            clean_text(subject.get("libelle") or "")
            for subject in (row.get("sujets") or [])
            if isinstance(subject, dict)
        ]
        # Filtre plus large que HAL/TEL : le mot migraine (ou céphalalgie) peut
        # être dans le titre, le titre anglais ou un mot-clé libre de la thèse.
        if not (
            has_strict_migraine_title(f"{title} {titre_en}")
            or any(has_strict_migraine_title(subject) for subject in sujets)
        ):
            continue
        status = clean_text(row.get("status") or "")
        status_key = normalize_text(status)
        date_soutenance = _parse_fr_date(row.get("dateSoutenance"))
        date_inscription = _parse_fr_date(row.get("datePremiereInscriptionDoctorat"))
        published = date_soutenance or date_inscription
        theses_id = clean_text(row.get("id") or "")
        nnt = clean_text(row.get("nnt") or "")
        sid = theses_id or nnt
        if not sid:
            # Sans identifiant theses.fr ou NNT, pas d'URL fiable : on écarte la ligne.
            continue
        url = f"https://theses.fr/{sid}"
        doi = normalize_doi(row.get("doi") or extract_doi(title))
        etab = clean_text(row.get("etabSoutenanceN") or "")
        discipline = clean_text(row.get("discipline") or "")
        authors = _theses_fr_people(row.get("auteurs"))
        directors = _theses_fr_people(row.get("directeurs"))
        parts: list[str] = []
        if status_key == "soutenue":
            parts.append("Thèse soutenue")
        elif status_key == "encours":
            parts.append("Thèse en cours")
        elif status:
            parts.append(f"Thèse ({status})")
        if discipline:
            parts.append(discipline)
        if etab:
            parts.append(etab)
        if authors:
            parts.append(f"Auteur : {authors}")
        if directors:
            parts.append(f"Direction : {directors}")
        if date_soutenance:
            parts.append(f"Soutenue le {date_soutenance}")
        elif date_inscription:
            parts.append(f"Inscription : {date_inscription}")
        if doi:
            parts.append(f"DOI {doi}")
        items.append({
            "source": "theses_fr",
            "source_id": sid,
            "title": title,
            "summary": _clean_summary(" — ".join(parts), 420),
            "url": url,
            "published_at": published,
            "kind": "these",
            "doi": doi,
            "tags": [tag for tag in (status, "theses.fr") if tag],
        })
        if len(items) >= limit:
            break
    return items


def _theses_fr_params(nombre: int) -> dict:
    return {
        "q": config.THESES_FR_QUERY,
        "debut": 0,
        "nombre": int(nombre),
        "tri": "dateDesc",
    }


def _theses_fr_data(client, nombre: int):
    return _get_json(
        client, config.THESES_FR_SEARCH_URL, params=_theses_fr_params(nombre),
        timeout=config.FRENCH_WATCH_TIMEOUT,
    )


def fetch_theses_fr(client) -> tuple[list[dict], list[dict]]:
    return parse_theses_fr(_theses_fr_data(client, config.FRENCH_WATCH_THESES_ROWS)), []


def _dedup_local(items: list[dict]) -> list[dict]:
    out: list[dict] = []
    seen_ids: set[tuple[str, str]] = set()
    seen_urls: set[str] = set()
    for item in items:
        key = (str(item.get("source") or ""), str(item.get("source_id") or ""))
        url_key = canonical_url(item.get("url") or "")
        if key in seen_ids or (url_key and url_key in seen_urls):
            continue
        seen_ids.add(key)
        if url_key:
            seen_urls.add(url_key)
        out.append(item)
    return out


TITLE_RELEVANCE_SOURCES = frozenset({
    "sfemc", "sfetd", "has", "ansm", "lavoix", "afc", "endofrance",
})


def _is_item_relevant(item: dict, source: str) -> bool:
    """Filtre de pertinence par source ; les sources presse/officielles exigent le titre."""
    title = str(item.get("title") or "")
    if source in TITLE_RELEVANCE_SOURCES:
        return is_relevant_text(title, source)
    return is_relevant_text(f"{title} {item.get('summary') or ''}", source)


def _is_recent_item(item: dict, now=None, max_age_days: int | None = None) -> bool:
    """Exige une date valide et récente pour les replis de recherche (Google News)."""
    parsed = parse_date(str(item.get("published_at") or ""))
    if not parsed:
        return False
    try:
        value = date.fromisoformat(parsed[:10])
    except ValueError:
        return False
    reference = now or datetime.now(timezone.utc)
    if isinstance(reference, str):
        reference = datetime.fromisoformat(reference.replace("Z", "+00:00"))
    today = reference.date() if isinstance(reference, datetime) else reference
    if not isinstance(today, date):
        return False
    days = int(config.FRENCH_SOURCE_FRESHNESS_DAYS if max_age_days is None else max_age_days)
    return value >= today - timedelta(days=max(1, days))


def _fetch_rss_source(client, source: str, feeds, max_items: int | None = None) -> tuple[list[dict], list[dict]]:
    limit = int(max_items or config.FRENCH_WATCH_MAX_ITEMS)
    items: list[dict] = []
    errors: list[dict] = []
    for url, kind in feeds:
        try:
            text = _get_text(client, url, timeout=config.FRENCH_WATCH_TIMEOUT)
            parsed = parse_rss(text, source, kind=kind, max_items=limit * 2)
            items.extend(item for item in parsed if _is_item_relevant(item, source))
        except Exception as exc:  # noqa: BLE001
            errors.append({"source": source, "url": url, "error": str(exc)})
    items = _dedup_local(items)
    items.sort(key=lambda item: item.get("published_at") or "", reverse=True)
    return items[:limit], errors


def fetch_sfemc(client) -> tuple[list[dict], list[dict]]:
    return _fetch_rss_source(client, "sfemc", [(config.SFEMC_FEED_URL, "actualite")])


def _parse_google_news_feed(feed: str, source: str) -> list[dict]:
    """Filtre un flux Google News : titre ciblé, date valide et fraîcheur bornée."""
    items = parse_rss(
        feed, source, kind="actualite",
        max_items=config.GOOGLE_NEWS_FALLBACK_MAX_ITEMS,
    )
    items = [
        item for item in items
        if _is_item_relevant(item, source) and _is_recent_item(item)
    ]
    items.sort(key=lambda item: item.get("published_at") or "", reverse=True)
    for item in items:
        item["tags"] = ["secours:Google News RSS"]
    return items[: config.FRENCH_WATCH_MAX_ITEMS]


def _fetch_google_news_fallback(client, source: str, fallback_url: str) -> list[dict]:
    """Repli best-effort sur Google News RSS, limité aux titres ciblés datés et récents."""
    try:
        feed = _get_text(client, fallback_url, timeout=config.FRENCH_WATCH_TIMEOUT)
        return _parse_google_news_feed(feed, source)
    except Exception:  # noqa: BLE001
        return []


def _with_google_fallback(client, source: str, items, errors, fallback_url: str):
    if items:
        return items, errors
    fallback_items = _fetch_google_news_fallback(client, source, fallback_url)
    if fallback_items:
        return fallback_items, []
    # Un repli indisponible ne transforme pas une source principale joignable en panne.
    return [], list(errors or [])


def _fetch_official_pages(client, source: str, pages, tag: str) -> tuple[list[dict], list[dict]]:
    """Lit des pages officielles de la source, filtre la pertinence et étiquette le repli."""
    items: list[dict] = []
    errors: list[dict] = []
    for url in pages or []:
        try:
            page = _get_text(client, url, timeout=config.FRENCH_WATCH_TIMEOUT)
            if source == "ansm":
                parsed = parse_ansm_page(page, url)
            else:
                parsed = parse_html_links(
                    page, url, source, kind="actualite", max_items=config.FRENCH_WATCH_MAX_ITEMS
                )
            for item in parsed:
                if _is_item_relevant(item, source):
                    tags = list(item.get("tags") or [])
                    if tag not in tags:
                        tags.append(tag)
                    item["tags"] = tags
                    items.append(item)
        except Exception as exc:  # noqa: BLE001
            errors.append({"source": source, "url": url, "error": str(exc)})
    return _dedup_local(items)[: config.FRENCH_WATCH_MAX_ITEMS], errors


def _with_official_and_google_fallback(client, source, items, errors, pages, tag, fallback_url):
    if items:
        return items, errors
    page_items, page_errors = _fetch_official_pages(client, source, pages, tag)
    if page_items:
        return page_items, []
    fallback_items = _fetch_google_news_fallback(client, source, fallback_url)
    if fallback_items:
        return fallback_items, []
    # Un repli indisponible ne transforme pas une source principale joignable en panne.
    return [], list(errors or [])


def fetch_sfetd(client) -> tuple[list[dict], list[dict]]:
    items, errors = _fetch_rss_source(client, "sfetd", [(config.SFETD_FEED_URL, "actualite")])
    return _with_official_and_google_fallback(
        client, "sfetd", items, errors, config.SFETD_PAGES,
        "secours:page officielle SFETD", config.SFETD_FALLBACK_RSS,
    )


def fetch_has(client) -> tuple[list[dict], list[dict]]:
    items, errors = _fetch_rss_source(client, "has", config.HAS_FEEDS)
    return _with_official_and_google_fallback(
        client, "has", items, errors, config.HAS_PAGES,
        "secours:page officielle HAS", config.HAS_FALLBACK_RSS,
    )


def fetch_ansm(client) -> tuple[list[dict], list[dict]]:
    items, errors = _fetch_rss_source(client, "ansm", config.ANSM_FEEDS)
    return _with_official_and_google_fallback(
        client, "ansm", items, errors, config.ANSM_PAGES,
        "secours:page officielle ANSM", config.ANSM_FALLBACK_RSS,
    )


def fetch_lavox(client) -> tuple[list[dict], list[dict]]:
    return _fetch_rss_source(client, "lavoix", [(config.LAVOIX_FEED_URL, "actualite")])


def fetch_afc(client) -> tuple[list[dict], list[dict]]:
    return _fetch_rss_source(client, "afc", [(config.AFC_FEED_URL, "actualite")])


def fetch_endofrance(client) -> tuple[list[dict], list[dict]]:
    errors: list[dict] = []
    try:
        page = _get_text(
            client, config.ENDOFRANCE_ACTUS_URL,
            timeout=config.FRENCH_WATCH_PAGE_TIMEOUT, retries=1,
        )
        items = parse_html_links(
            page, config.ENDOFRANCE_ACTUS_URL, "endofrance",
            kind="actualite", max_items=config.FRENCH_WATCH_MAX_ITEMS,
        )
        items = [item for item in items if _is_item_relevant(item, "endofrance")]
        if items:
            return items, []
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "endofrance", "url": config.ENDOFRANCE_ACTUS_URL, "error": str(exc)})
    # Un seul appel de repli Google News, avec remontée d'erreur unique.
    try:
        feed = _get_text(
            client, config.ENDOFRANCE_FALLBACK_RSS,
            timeout=config.FRENCH_WATCH_TIMEOUT,
        )
        fallback_items = _parse_google_news_feed(feed, "endofrance")
        if fallback_items:
            return fallback_items, []
    except Exception as exc:  # noqa: BLE001
        errors.append({
            "source": "endofrance",
            "url": config.ENDOFRANCE_FALLBACK_RSS,
            "error": str(exc),
        })
    return [], errors


def fetch_edol_cephamig(client) -> tuple[list[dict], list[dict]]:
    page = _get_text(client, config.EDOL_CEPHAMIG_URL, timeout=config.FRENCH_WATCH_TIMEOUT)
    items = parse_page_snapshot(
        page, config.EDOL_CEPHAMIG_URL, "edol_cephamig",
        "eDOL-CephaMig",
        primary_keywords=["cephamig"],
        keywords=["migraine", "cephale", "2027", "cohorte", "cephal"],
        kind="projet",
    )
    return items, []


def fetch_mig_esnd(client) -> tuple[list[dict], list[dict]]:
    page = _get_text(client, config.MIG_ESND_URL, timeout=config.FRENCH_WATCH_TIMEOUT)
    items = parse_page_snapshot(
        page, config.MIG_ESND_URL, "mig_esnd",
        "MIG-ESND",
        primary_keywords=["mig-esnd"],
        keywords=["migraine", "esnd", "triptan", "calendrier", "parcours"],
        kind="projet",
    )
    return items, []


FETCHERS = [
    ("open_medic", fetch_open_medic),
    ("edol_cephamig", fetch_edol_cephamig),
    ("mig_esnd", fetch_mig_esnd),
    ("sfemc", fetch_sfemc),
    ("sfetd", fetch_sfetd),
    ("has", fetch_has),
    ("ansm", fetch_ansm),
    ("lavoix", fetch_lavox),
    ("endofrance", fetch_endofrance),
    ("afc", fetch_afc),
    ("hal", fetch_hal),
    ("theses", fetch_theses),
    ("theses_fr", fetch_theses_fr),
]


# ---------------------------------------------------------------------------
# Dédoublonnage et stockage
# ---------------------------------------------------------------------------
def _publication_index(publications: list[dict]) -> dict:
    by_doi: dict[str, dict] = {}
    by_url: dict[str, dict] = {}
    for pub in publications or []:
        doi = normalize_doi(pub.get("doi") or "")
        if doi:
            by_doi.setdefault(doi, pub)
        url = canonical_url(pub.get("url") or "")
        if url:
            by_url.setdefault(url, pub)
    return {"by_doi": by_doi, "by_url": by_url, "items": list(publications or [])}


def find_duplicate(item: dict, publications: list[dict], french_items: list[dict]) -> str:
    """Renvoie la référence du doublon (publication ou veille française), sinon vide."""
    doi = normalize_doi(item.get("doi") or "")
    url = canonical_url(item.get("url") or "")
    title = item.get("title") or ""
    source = str(item.get("source") or "")
    sid = str(item.get("source_id") or "")

    pub_index = _publication_index(publications)
    if doi and doi in pub_index["by_doi"]:
        return f"publication:{pub_index['by_doi'][doi].get('id')}"
    if url and url in pub_index["by_url"]:
        return f"publication:{pub_index['by_url'][url].get('id')}"
    for pub in pub_index["items"]:
        if is_title_match(title, pub.get("title") or ""):
            return f"publication:{pub.get('id')}"

    for existing in french_items or []:
        if str(existing.get("source") or "") == source and str(existing.get("source_id") or "") == sid:
            continue
        # Un élément déjà marqué doublon ne doit pas transformer un élément unique en doublon.
        if existing.get("duplicate_of"):
            continue
        existing_doi = normalize_doi(existing.get("doi") or "")
        if doi and existing_doi and doi == existing_doi:
            return f"french_watch:{existing.get('id')}"
        existing_url = canonical_url(existing.get("url") or "")
        if url and existing_url and url == existing_url:
            return f"french_watch:{existing.get('id')}"
        # Pour une même source, deux identifiants distincts sont deux éléments distincts
        # (ex. Open Medic 2024 et Open Medic 2025 ont un titre très proche).
        if str(existing.get("source") or "") != source and is_title_match(title, existing.get("title") or ""):
            return f"french_watch:{existing.get('id')}"
    return ""


def dedupe_and_store(items: list[dict], store, run_id=None) -> dict:
    """Dédoublonne les éléments contre le corpus et la veille, puis les enregistre."""
    existing = store.list_french_items() if hasattr(store, "list_french_items") else []
    publications = store.list_publications() if hasattr(store, "list_publications") else []
    stats = {
        "recus": 0,
        "nouveaux": 0,
        "nouveaux_total": 0,
        "doublons": 0,
        "doublons_total": 0,
        "total": 0,
        "par_source": {},
        "new_items": [],
    }
    seen_batch: set[tuple[str, str]] = set()
    for raw in items or []:
        item = dict(raw)
        source = str(item.get("source") or "unknown")
        sid = str(item.get("source_id") or "")
        if not sid:
            continue
        key = (source, sid)
        if key in seen_batch:
            continue
        seen_batch.add(key)
        stats["recus"] += 1
        duplicate_of = find_duplicate(item, publications, existing)
        is_new, item_id = store.upsert_french_item(item, run_id=run_id, duplicate_of=duplicate_of)
        stored = dict(item)
        stored["id"] = item_id
        stored["duplicate_of"] = duplicate_of
        stored["first_seen_run"] = run_id if is_new else None
        if is_new:
            stats["nouveaux_total"] += 1
            if duplicate_of:
                stats["doublons"] += 1
            else:
                stats["nouveaux"] += 1
                stats["new_items"].append(stored)
        # L'index local permet de repérer un doublon interne au lot.
        existing.append(stored)
    all_items = store.list_french_items() if hasattr(store, "list_french_items") else existing
    stats["total"] = len(all_items)
    stats["doublons_total"] = sum(1 for item in all_items if item.get("duplicate_of"))
    for item in all_items:
        source = str(item.get("source") or "unknown")
        stats["par_source"][source] = stats["par_source"].get(source, 0) + 1
    return stats


def evaluer_fraicheur(items, now=None, max_age_days=None) -> dict:
    """Classe les éléments lus en récents, anciens et sans date, par rapport à une date de référence."""
    reference = now or datetime.now(timezone.utc)
    if isinstance(reference, str):
        reference = datetime.fromisoformat(reference.replace("Z", "+00:00"))
    today = reference.date() if isinstance(reference, datetime) else reference
    if not isinstance(today, date):
        raise ValueError("Date de référence invalide")
    try:
        days = int(config.FRENCH_SOURCE_FRESHNESS_DAYS if max_age_days is None else max_age_days)
    except (TypeError, ValueError) as exc:
        raise ValueError("Seuil de fraîcheur invalide") from exc
    if days < 1:
        raise ValueError("Le seuil de fraîcheur doit être au moins 1 jour")
    cutoff = today - timedelta(days=days)
    recents = 0
    anciens = 0
    sans_date = 0
    dates: list[date] = []
    dates_recentes: list[date] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        parsed = parse_date(str(item.get("published_at") or ""))
        if not parsed:
            sans_date += 1
            continue
        try:
            value = date.fromisoformat(parsed[:10])
        except ValueError:
            sans_date += 1
            continue
        dates.append(value)
        if value >= cutoff:
            recents += 1
            dates_recentes.append(value)
        else:
            anciens += 1
    latest = max(dates) if dates else None
    latest_recent = max(dates_recentes) if dates_recentes else None
    if not (recents or anciens or sans_date):
        fraicheur = "aucune"
    elif recents > 0:
        fraicheur = "recente"
    elif anciens > 0:
        fraicheur = "ancienne"
    else:
        fraicheur = "sans_date"
    return {
        "reference": today.isoformat(),
        "seuil_jours": days,
        "elements_recents": recents,
        "elements_anciens": anciens,
        "elements_sans_date": sans_date,
        "dernier_element": latest.isoformat() if latest else "",
        "dernier_element_recent": latest_recent.isoformat() if latest_recent else "",
        "age_jours": max(0, (today - latest).days) if latest else None,
        "fraicheur": fraicheur,
    }


def _detail_fraicheur(fraicheur: dict) -> str:
    recents = fraicheur.get("elements_recents", 0)
    anciens = fraicheur.get("elements_anciens", 0)
    sans_date = fraicheur.get("elements_sans_date", 0)
    seuil = fraicheur.get("seuil_jours")
    detail = f"{recents} récent(s), {anciens} ancien(s), {sans_date} sans date"
    if fraicheur.get("dernier_element"):
        detail += f" ; dernier élément : {fraicheur['dernier_element']}"
    return f"{detail} (seuil {seuil} j)"


def collect_french_watch(client, store, run_id=None, now=None) -> dict:
    """Interroge toutes les sources françaises, dédoublonne et enregistre les éléments."""
    results: dict[str, tuple[list[dict], list[dict]]] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fetcher, client): source for source, fetcher in FETCHERS}
        for future in as_completed(futures):
            source = futures[future]
            try:
                items, errors = future.result()
            except Exception as exc:  # noqa: BLE001
                items, errors = [], [{"source": source, "error": str(exc)}]
            results[source] = (list(items or []), list(errors or []))

    all_items: list[dict] = []
    errors: list[dict] = []
    source_status: list[dict] = []
    for source, _fetcher in FETCHERS:
        items, source_errors = results.get(source, ([], [{"source": source, "error": "source non exécutée"}]))
        all_items.extend(items)
        errors.extend(source_errors)
        fraicheur = evaluer_fraicheur(items, now=now)
        if source_errors:
            state = "erreur"
        elif not items:
            state = "vide"
        elif fraicheur["elements_recents"] > 0:
            state = "ok"
        elif fraicheur["elements_anciens"] > 0:
            state = "ancien"
        else:
            state = "sans_date"
        source_status.append({
            "source": source,
            "label": SOURCE_LABELS.get(source, source),
            "ok": not source_errors,
            "state": state,
            "declencheur": SOURCE_TRIGGERS.get(source, ""),
            "items": len(items),
            "recents": fraicheur["elements_recents"],
            "anciens": fraicheur["elements_anciens"],
            "sans_date": fraicheur["elements_sans_date"],
            "dernier_element": fraicheur["dernier_element"],
            "dernier_element_recent": fraicheur["dernier_element_recent"],
            "fraicheur": fraicheur["fraicheur"] if not source_errors else "non_evaluee",
            "seuil_jours": fraicheur["seuil_jours"],
            "reference": fraicheur["reference"],
            "errors": source_errors,
        })

    stats = dedupe_and_store(all_items, store, run_id=run_id)
    stats["sources_ok"] = sum(1 for status in source_status if status["ok"])
    stats["sources_erreur"] = sum(1 for status in source_status if not status["ok"])
    stats["sources_vides"] = sum(1 for status in source_status if status.get("state") == "vide")
    stats["sources_contenu_ancien"] = sum(1 for status in source_status if status.get("state") == "ancien")
    stats["sources_sans_date"] = sum(1 for status in source_status if status.get("state") == "sans_date")
    health_map: dict[str, dict] = {}
    if hasattr(store, "update_french_source_health"):
        try:
            health_rows = store.update_french_source_health(source_status, run_id=run_id)
            health_map = {str(row.get("source")): row for row in (health_rows or [])}
        except Exception:  # noqa: BLE001
            health_map = {}
    for status in source_status:
        health = health_map.get(str(status.get("source"))) or {}
        status["silence_cycles"] = int(health.get("silence_cycles") or 0)
        status["error_cycles"] = int(health.get("error_cycles") or 0)
        status["last_success_at"] = str(health.get("last_success_at") or "")
        status["last_success_run"] = health.get("last_success_run")
        status["last_recent_item_date"] = str(health.get("last_recent_item_date") or status.get("dernier_element_recent") or "")
    stats["sources"] = source_status
    stats["erreurs"] = errors
    return {
        "items": all_items,
        "new_items": stats.get("new_items", []),
        "summary": stats,
        "errors": errors,
        "sources": source_status,
    }


# ---------------------------------------------------------------------------
# Diagnostic des sources : distinguer « rien de pertinent » d'une structure cassée
# ---------------------------------------------------------------------------
def _probe_source_structure(source: str, client) -> tuple[str, bool, str]:
    """Lit la source sans élément et vérifie que sa structure connue répond encore."""
    rss_feeds = {
        "sfemc": [config.SFEMC_FEED_URL],
        "sfetd": [config.SFETD_FEED_URL],
        "has": [url for url, _kind in config.HAS_FEEDS],
        "ansm": [url for url, _kind in config.ANSM_FEEDS],
        "lavoix": [config.LAVOIX_FEED_URL],
        "afc": [config.AFC_FEED_URL],
    }
    if source in rss_feeds:
        readable = 0
        problems: list[str] = []
        for url in rss_feeds[source]:
            try:
                text = _get_text(client, url, timeout=config.FRENCH_WATCH_TIMEOUT)
                parsed = parse_rss(text, source, kind="actualite", max_items=5)
                readable += 1
                if parsed:
                    break
            except Exception as exc:  # noqa: BLE001
                problems.append(f"{url} : {exc}")
        if readable:
            return (
                "aucun_element_pertinent",
                True,
                f"source joignable ({readable} flux lus) ; aucun élément pertinent pour la migraine",
            )
        return ("panne", False, "flux illisible : " + (problems[0] if problems else "erreur inconnue"))
    if source == "endofrance":
        try:
            page = _get_text(client, config.ENDOFRANCE_ACTUS_URL, timeout=config.FRENCH_WATCH_PAGE_TIMEOUT)
            parser = _AnchorParser()
            parser.feed(page or "")
            if parser.links:
                return (
                    "aucun_element_pertinent",
                    True,
                    f"page joignable ({len(parser.links)} liens lus) ; aucun élément pertinent",
                )
            return ("structure_suspecte", True, "page lue mais aucun lien détecté (structure modifiée ?)")
        except Exception as exc:  # noqa: BLE001
            return ("panne", False, f"page illisible : {exc}")
    if source in ("edol_cephamig", "mig_esnd"):
        url = config.EDOL_CEPHAMIG_URL if source == "edol_cephamig" else config.MIG_ESND_URL
        markers = ("cephamig",) if source == "edol_cephamig" else ("mig esnd", "mig-esnd", "migraine")
        try:
            page = _get_text(client, url, timeout=config.FRENCH_WATCH_TIMEOUT)
            normalized = normalize_text(page)
            if any(marker in normalized for marker in markers):
                return ("aucun_element_pertinent", True, "page joignable avec marqueur connu")
            return ("structure_suspecte", True, "page lue mais marqueur connu absent (structure modifiée ?)")
        except Exception as exc:  # noqa: BLE001
            return ("panne", False, f"page illisible : {exc}")
    if source == "open_medic":
        try:
            data = _get_json(client, config.OPEN_MEDIC_DATASET_URL, timeout=config.FRENCH_WATCH_TIMEOUT)
            if isinstance(data, dict) and isinstance(data.get("resources"), list):
                return ("aucun_element_pertinent", True, "API joignable ; aucune ressource retenue")
            return ("structure_suspecte", True, "réponse Open Medic sans liste de ressources")
        except Exception as exc:  # noqa: BLE001
            return ("panne", False, f"API illisible : {exc}")
    if source in ("hal", "theses"):
        try:
            params = {"q": "migraine", "rows": 1, "wt": "json"}
            if source == "theses":
                params["fq"] = "docType_s:(THESE OR MEM)"
            data = _get_json(client, config.HAL_SEARCH_URL, params=params, timeout=config.FRENCH_WATCH_TIMEOUT)
            docs = ((data or {}).get("response") or {}).get("docs") if isinstance(data, dict) else None
            if isinstance(docs, list):
                return ("aucun_element_pertinent", True, "API HAL joignable ; aucun résultat retenu")
            return ("structure_suspecte", True, "réponse HAL sans liste de résultats")
        except Exception as exc:  # noqa: BLE001
            return ("panne", False, f"API HAL illisible : {exc}")
    if source == "theses_fr":
        try:
            data = _theses_fr_data(client, 1)
            if isinstance(data, dict) and isinstance(data.get("theses"), list):
                return ("aucun_element_pertinent", True, "API theses.fr joignable ; aucun résultat retenu")
            return ("structure_suspecte", True, "réponse theses.fr sans liste de résultats")
        except Exception as exc:  # noqa: BLE001
            return ("panne", False, f"API theses.fr illisible : {exc}")
    return ("aucun_element_pertinent", True, "source joignable ; aucun élément pertinent")


def _diagnostic_vide(source: str, label: str, statut: str, joignable: bool, detail: str, fraicheur: dict | None = None) -> dict:
    base = {
        "source": source,
        "label": label,
        "statut": statut,
        "joignable": joignable,
        "elements": 0,
        "elements_recents": 0,
        "elements_anciens": 0,
        "elements_sans_date": 0,
        "dernier_element": "",
        "dernier_element_recent": "",
        "age_jours": None,
        "seuil_jours": int((fraicheur or {}).get("seuil_jours") or config.FRENCH_SOURCE_FRESHNESS_DAYS),
        "reference": str((fraicheur or {}).get("reference") or ""),
        "fraicheur": "aucune" if statut == "aucun_element_pertinent" else "non_evaluee",
        "alerte": "",
        "detail": detail,
        "declencheur": SOURCE_TRIGGERS.get(source, ""),
    }
    return base


def diagnose_source(source: str, client, now=None, max_age_days=None) -> dict:
    """Teste une source et distingue panne, structure suspecte et absence d'élément pertinent.

    Ajoute la fraîcheur des éléments lus (récents, anciens, sans date) et une alerte
    si la source est joignable mais que son contenu n'est pas récent.
    """
    fetchers = dict(FETCHERS)
    if source not in fetchers:
        raise ValueError(f"Source inconnue : {source}")
    # Valide le seuil même sur une source en panne ou vide.
    seuil_ref = evaluer_fraicheur([], now=now, max_age_days=max_age_days)
    label = SOURCE_LABELS.get(source, source)
    try:
        items, errors = fetchers[source](client)
    except Exception as exc:  # noqa: BLE001
        return _diagnostic_vide(source, label, "panne", False, f"Erreur : {exc}", seuil_ref)
    items = list(items or [])
    errors = list(errors or [])
    if items:
        fraicheur = evaluer_fraicheur(items, now=now, max_age_days=max_age_days)
        detail = f"{len(items)} élément(s) pertinent(s) lu(s) ; {_detail_fraicheur(fraicheur)}"
        if errors:
            detail += f" ; {len(errors)} erreur(s) partielle(s)"
        alerte = ""
        if fraicheur["elements_recents"] == 0:
            if fraicheur["elements_anciens"] > 0:
                alerte = (
                    "Source joignable mais contenu ancien : aucun élément depuis "
                    f"{fraicheur['seuil_jours']} jours (dernier : {fraicheur['dernier_element'] or 'date inconnue'})."
                )
            elif fraicheur["elements_sans_date"] > 0:
                alerte = "Source joignable mais contenu sans date : fraîcheur non vérifiable."
        return {
            "source": source,
            "label": label,
            "statut": "ok",
            "joignable": True,
            "elements": len(items),
            "elements_recents": fraicheur["elements_recents"],
            "elements_anciens": fraicheur["elements_anciens"],
            "elements_sans_date": fraicheur["elements_sans_date"],
            "dernier_element": fraicheur["dernier_element"],
            "dernier_element_recent": fraicheur["dernier_element_recent"],
            "age_jours": fraicheur["age_jours"],
            "seuil_jours": fraicheur["seuil_jours"],
            "reference": fraicheur["reference"],
            "fraicheur": fraicheur["fraicheur"],
            "alerte": alerte,
            "detail": detail,
            "declencheur": SOURCE_TRIGGERS.get(source, ""),
        }
    if errors:
        detail = "; ".join(
            str(err.get("error") if isinstance(err, dict) else err) for err in errors[:2]
        )
        return _diagnostic_vide(source, label, "panne", False, detail or "erreur de lecture", seuil_ref)
    statut, reachable, detail = _probe_source_structure(source, client)
    return _diagnostic_vide(source, label, statut, reachable, detail, seuil_ref)


def diagnose_sources(client, sources=None, now=None, max_age_days=None) -> list[dict]:
    """Diagnostique tout ou partie des sources françaises (lecture seule, sans écriture en base)."""
    names = list(sources) if sources else [source for source, _ in FETCHERS]
    return [
        diagnose_source(source, client, now=now, max_age_days=max_age_days)
        for source in names
    ]
