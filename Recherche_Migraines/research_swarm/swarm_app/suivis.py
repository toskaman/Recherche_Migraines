"""Suivi des publications, avis, décisions et cohortes à date précise.

Les sujets sont décrits dans suivis.json. Une date précise (jour, mois, année)
est recherchée dans les publications collectées, les éléments de veille
française, les pages officielles configurées et, pour les publications, une
requête Europe PMC ciblée. Une année ou un mois seul ne suffit pas.
Aucun e-mail n'est envoyé : les dates alimentent les alertes locales.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from pathlib import Path

from . import config
from .deadlines import format_date_fr
from .french_watch import _get_json as _fetch_json, _get_text as _fetch_text
from .parsers import strip_markup

_MONTHS = {
    "janvier": 1, "janv": 1, "january": 1, "jan": 1,
    "fevrier": 2, "fevr": 2, "february": 2, "feb": 2,
    "mars": 3, "march": 3, "mar": 3,
    "avril": 4, "avr": 4, "april": 4, "apr": 4,
    "mai": 5, "may": 5,
    "juin": 6, "june": 6, "jun": 6,
    "juillet": 7, "juil": 7, "july": 7, "jul": 7,
    "aout": 8, "august": 8, "aug": 8,
    "septembre": 9, "sept": 9, "september": 9, "sep": 9,
    "octobre": 10, "oct": 10, "october": 10,
    "novembre": 11, "nov": 11, "november": 11,
    "decembre": 12, "dec": 12, "december": 12,
}
_MONTH_PATTERN = "|".join(sorted((re.escape(m) for m in _MONTHS), key=len, reverse=True))
_DATE_PATTERNS = (
    ("iso", re.compile(r"(?<!\d)(20\d{2})[-/](\d{1,2})[-/](\d{1,2})(?!\d)")),
    ("fr_numeric", re.compile(r"(?<!\d)(\d{1,2})[/.](\d{1,2})[/.](20\d{2})(?!\d)")),
    ("fr_text", re.compile(
        rf"(?<!\d)(\d{{1,2}})(?:er)?\s+({_MONTH_PATTERN})\.?\s+(20\d{{2}})(?!\d)", re.I
    )),
    ("en_text", re.compile(
        rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_PATTERN})\.?,?\s+(20\d{{2}})(?!\d)", re.I
    )),
    ("en_text2", re.compile(
        rf"\b({_MONTH_PATTERN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}})(?!\d)", re.I
    )),
)
_DATE_MIN_DEFAULT = "2026-12-18"
_SENTENCE_BOUNDARY_RE = re.compile(r"[.!?](?=\s|$)")


def _strip_accents(text) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_text(text) -> str:
    """Minuscules, sans accents, espaces réduits ; ponctuation conservée."""
    value = _strip_accents(text).lower()
    return re.sub(r"\s+", " ", value).strip()


def _valid_date(year: int, month: int, day: int) -> str:
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except (TypeError, ValueError):
        return ""


def extract_precise_dates(text) -> list[dict]:
    """Extrait les dates complètes (jour, mois, année) avec leur position."""
    source = normalize_text(text)
    found: list[dict] = []
    occupied: list[tuple[int, int]] = []
    for kind, pattern in _DATE_PATTERNS:
        for match in pattern.finditer(source):
            start, end = match.span()
            if any(start < other_end and end > other_start for other_start, other_end in occupied):
                continue
            groups = match.groups()
            if kind == "iso":
                year, month, day = groups[0], groups[1], groups[2]
            elif kind == "fr_numeric":
                day, month, year = groups[0], groups[1], groups[2]
            elif kind in ("fr_text", "en_text"):
                day, month, year = groups[0], _MONTHS.get(groups[1].lower()), groups[2]
            else:
                month, day, year = _MONTHS.get(groups[0].lower()), groups[1], groups[2]
            if not month:
                continue
            iso = _valid_date(int(year), int(month), int(day))
            if not iso:
                continue
            occupied.append((start, end))
            found.append({"date": iso, "start": start, "end": end, "raw": match.group(0)})
    found.sort(key=lambda item: item["start"])
    return found


def _sentence_window(source: str, start: int, end: int) -> str:
    """Fenêtre limitée à la phrase qui contient la date (évite les faux voisinages)."""
    left = 0
    for boundary in _SENTENCE_BOUNDARY_RE.finditer(source, 0, start):
        left = boundary.end()
    next_boundary = _SENTENCE_BOUNDARY_RE.search(source, end)
    right = next_boundary.end() if next_boundary else len(source)
    if right - left > 400:
        left = max(left, start - 200)
        right = min(right, end + 200)
    return source[left:right]


def _compile_motifs(motifs) -> list[list[re.Pattern]]:
    compiled: list[list[re.Pattern]] = []
    for group in motifs:
        compiled.append([re.compile(str(pattern), re.I) for pattern in group])
    return compiled


def _validate_iso_date(value, field: str, topic_id: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as exc:
        raise ValueError(f"Sujet « {topic_id} » : {field} ISO AAAA-MM-JJ attendue (reçu : {text})") from exc


def _validate_regex(value, field: str, topic_id: str) -> re.Pattern:
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"Sujet « {topic_id} » : champ « {field} » obligatoire")
    try:
        return re.compile(text, re.I)
    except re.error as exc:
        raise ValueError(f"Sujet « {topic_id} » : {field} invalide : {exc}") from exc


def load_followups(path=None) -> list[dict]:
    """Charge et valide suivis.json ; retourne la liste des sujets."""
    target = Path(path) if path else config.SUIVIS_PATH
    if not target.exists():
        raise FileNotFoundError(f"Fichier de suivi introuvable : {target}")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Fichier de suivi illisible ({target.name}) : {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("sujets"), list) or not data["sujets"]:
        raise ValueError("Format de suivi invalide : liste « sujets » non vide attendue")
    items: list[dict] = []
    seen: set[str] = set()
    for index, raw in enumerate(data["sujets"], 1):
        if not isinstance(raw, dict):
            raise ValueError(f"Sujet #{index} invalide : objet JSON attendu")
        topic_id = str(raw.get("id") or "").strip()
        if not topic_id:
            raise ValueError(f"Sujet #{index} : champ « id » manquant")
        if topic_id in seen:
            raise ValueError(f"Sujet « {topic_id} » en double")
        seen.add(topic_id)
        label = str(raw.get("label") or "").strip()
        constat = str(raw.get("constat") or "").strip()
        if not label or not constat:
            raise ValueError(f"Sujet « {topic_id} » : champs « label » et « constat » obligatoires")
        motifs = raw.get("motifs")
        if not isinstance(motifs, list) or not motifs:
            raise ValueError(f"Sujet « {topic_id} » : liste « motifs » non vide attendue")
        compiled_motifs: list[list[re.Pattern]] = []
        for group in motifs:
            if not isinstance(group, list) or not group:
                raise ValueError(f"Sujet « {topic_id} » : chaque groupe de motifs doit être une liste non vide")
            compiled_group: list[re.Pattern] = []
            for pattern in group:
                if not isinstance(pattern, str) or not pattern.strip():
                    raise ValueError(f"Sujet « {topic_id} » : motif vide ou invalide")
                compiled_group.append(_validate_regex(pattern, "motif", topic_id))
            compiled_motifs.append(compiled_group)
        context_pattern = _validate_regex(raw.get("contexte_date"), "contexte_date", topic_id)
        date_min = _validate_iso_date(raw.get("date_min"), "date_min", topic_id)
        known_raw = raw.get("dates_connues") or []
        if not isinstance(known_raw, list):
            raise ValueError(f"Sujet « {topic_id} » : « dates_connues » doit être une liste")
        known_dates: list[str] = []
        for value in known_raw:
            parsed = _validate_iso_date(value, "dates_connues", topic_id)
            if parsed and parsed not in known_dates:
                known_dates.append(parsed)
        sources_raw = raw.get("sources") or []
        if not isinstance(sources_raw, list):
            raise ValueError(f"Sujet « {topic_id} » : « sources » doit être une liste")
        sources = [str(value).strip() for value in sources_raw if str(value).strip()]
        source_markers = str(raw.get("source_markers") or "").strip()
        compiled_markers = (
            _validate_regex(source_markers, "source_markers", topic_id)
            if source_markers else None
        )
        if sources and compiled_markers is None:
            raise ValueError(f"Sujet « {topic_id} » : « source_markers » obligatoire avec « sources »")
        page_url = raw.get("page_url") or []
        if isinstance(page_url, str):
            page_url = [page_url] if page_url.strip() else []
        if not isinstance(page_url, list):
            raise ValueError(f"Sujet « {topic_id} » : « page_url » doit être une chaîne ou une liste")
        items.append({
            "id": topic_id,
            "label": label,
            "type": str(raw.get("type") or "autre").strip(),
            "severity": str(raw.get("severity") or "moyenne").strip(),
            "constat": constat,
            "motifs": [list(group) for group in motifs],
            "sources": sources,
            "source_markers": source_markers,
            "page_url": [str(url).strip() for url in page_url if str(url).strip()],
            "contexte_date": str(raw.get("contexte_date") or "").strip(),
            "source_url": str(raw.get("source_url") or "").strip(),
            "requete_epmc": str(raw.get("requete_epmc") or "").strip(),
            "date_min": date_min or _DATE_MIN_DEFAULT,
            "dates_connues": known_dates,
            "_compiled_motifs": compiled_motifs,
            "_compiled_context": context_pattern,
            "_compiled_source_markers": compiled_markers,
        })
    return items


def match_topic(topic: dict, text: str) -> bool:
    """Vrai si le texte satisfait tous les groupes de motifs du sujet."""
    patterns = topic.get("_compiled_motifs")
    if patterns is None:
        patterns = _compile_motifs(topic.get("motifs") or [])
    return bool(patterns) and all(
        any(pattern.search(text) for pattern in group) for group in patterns
    )


def _matches_french_item(topic: dict, source: str, text_norm: str) -> bool:
    topic_sources = set(topic.get("sources") or [])
    if topic_sources and source not in topic_sources:
        markers = topic.get("_compiled_source_markers")
        if markers is None or not markers.search(text_norm):
            return False
    return match_topic(topic, text_norm)


def _topic_dates_in_text(topic: dict, text: str) -> list[str]:
    source = normalize_text(text)
    context = topic.get("_compiled_context")
    if context is None:
        context = re.compile(str(topic.get("contexte_date") or ""), re.I)
    dates: list[str] = []
    for match in extract_precise_dates(source):
        window = _sentence_window(source, match["start"], match["end"])
        if not context.search(window):
            continue
        if match["date"] not in dates:
            dates.append(match["date"])
    return dates


def _short(text, limit: int = 220) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def _precise_field_dates(item: dict) -> list[str]:
    dates: list[str] = []
    for key in (
        "published_at", "publication_date", "first_publication_date",
        "firstPublicationDate", "electronicPublicationDate", "firstIndexDate",
    ):
        value = item.get(key)
        if not value:
            continue
        for match in extract_precise_dates(str(value)):
            if match["date"] not in dates:
                dates.append(match["date"])
    journal = item.get("journalInfo")
    if isinstance(journal, dict):
        for key in ("dateOfPublication", "printPublicationDate", "electronicPublicationDate"):
            value = journal.get(key)
            if value:
                for match in extract_precise_dates(str(value)):
                    if match["date"] not in dates:
                        dates.append(match["date"])
    return dates


def _allowed_date(topic: dict, value: str) -> bool:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return False
    if topic.get("date_min"):
        try:
            if parsed < date.fromisoformat(topic["date_min"]):
                return False
        except ValueError:
            pass
    if value in set(topic.get("dates_connues") or []):
        return False
    return True


def _add_signal(signals: list[dict], seen: set[tuple[str, str]], topic: dict, date_iso: str, *,
                evidence: str, source: str, url: str) -> None:
    key = (topic["id"], date_iso)
    if key in seen:
        return
    seen.add(key)
    detail = (
        f"Date précise publiée : {format_date_fr(date_iso)} ({date_iso}) — {_short(evidence, 220)}"
    )
    signals.append({
        "event_key": f"suivi:{topic['id']}:{date_iso}",
        "topic_id": topic["id"],
        "date": date_iso,
        "title": topic["label"],
        "detail": _short(detail, 320),
        "source": source,
        "url": url or topic.get("source_url") or "",
        "severity": topic.get("severity") or "moyenne",
    })


def _is_page_snapshot(item: dict) -> bool:
    """Les pages projet publient leur date de collecte dans published_at."""
    return (
        str(item.get("kind") or "") == "projet"
        or str(item.get("source_id") or "").startswith("page:")
    )


def check_followups(client, *, pubs=None, french_items=None, path=None) -> dict:
    """Détecte les dates précises publiées pour chaque sujet suivi."""
    sujets = load_followups(path)
    errors: list[dict] = []
    signals: list[dict] = []
    seen: set[tuple[str, str]] = set()
    topic_by_id = {topic["id"]: topic for topic in sujets}

    def base_url(item: dict, fallback: str = "") -> str:
        return str(item.get("url") or item.get("doi") or fallback or "")

    def emit(topic: dict, dates, *, evidence: str, source: str, url: str) -> None:
        for date_iso in dates:
            if _allowed_date(topic, date_iso):
                _add_signal(
                    signals, seen, topic, date_iso,
                    evidence=evidence, source=source, url=url,
                )

    # 1. Publications déjà collectées (date de publication ou date dans le texte).
    for pub in pubs or []:
        if not isinstance(pub, dict):
            continue
        text = " ".join(str(pub.get(key) or "") for key in ("title", "abstract", "journal", "doi"))
        if not text.strip():
            continue
        norm = normalize_text(text)
        source = str(pub.get("source") or "publication")
        evidence = f"{pub.get('title') or pub.get('source_id') or source} ({source})"
        url = base_url(pub)
        for topic in sujets:
            if topic.get("type") != "publication" or not match_topic(topic, norm):
                continue
            emit(
                topic,
                _precise_field_dates(pub) + _topic_dates_in_text(topic, text),
                evidence=evidence, source=source, url=url,
            )

    # 2. Éléments de la veille française (pages eDOL/MIG-ESND, flux HAS, etc.).
    for item in french_items or []:
        if not isinstance(item, dict) or item.get("duplicate_of"):
            continue
        text = " ".join(str(item.get(key) or "") for key in ("title", "summary"))
        if not text.strip():
            continue
        norm = normalize_text(text)
        source = str(item.get("source") or "veille_fr")
        evidence = f"{item.get('title') or source} ({source})"
        url = base_url(item)
        snapshot = _is_page_snapshot(item)
        for topic in sujets:
            if not _matches_french_item(topic, source, norm):
                continue
            # La date de champ d'un flux officiel (ex. RSS HAS) est une date
            # d'événement ; pour les autres sources, seules les dates du texte
            # avec contexte comptent (et jamais la date de collecte d'un snapshot).
            field_dates = []
            if not snapshot and source in set(topic.get("sources") or []):
                field_dates = _precise_field_dates(item)
            emit(
                topic,
                field_dates + _topic_dates_in_text(topic, text),
                evidence=evidence, source=source, url=url,
            )

    # 3. Pages officielles configurées (ex. page EPAR Aquipta de l'EMA).
    for topic in sujets:
        for url in topic.get("page_url") or []:
            try:
                raw = _fetch_text(
                    client, url, timeout=config.FOLLOWUP_TIMEOUT, retries=1
                )
            except Exception as exc:  # noqa: BLE001
                errors.append({"source": "page", "topic": topic["id"], "url": url, "error": str(exc)})
                continue
            text = strip_markup(str(raw or ""))
            if not text.strip():
                continue
            # L'URL officielle compte comme indice de source (ex. ema.europa.eu).
            norm = normalize_text(f"{text} {url}")
            if not match_topic(topic, norm):
                continue
            emit(
                topic, _topic_dates_in_text(topic, text),
                evidence=f"page officielle {url}", source=topic["id"], url=url,
            )

    # 4. Requêtes Europe PMC ciblées pour les publications.
    for topic in sujets:
        query = topic.get("requete_epmc") or ""
        if not query or not hasattr(client, "get_json"):
            continue
        try:
            data = _fetch_json(
                client,
                f"{config.EPMC_BASE}/search",
                {"query": query, "format": "json", "pageSize": "10", "resultType": "core"},
                timeout=config.FOLLOWUP_TIMEOUT,
            )
        except Exception as exc:  # noqa: BLE001
            errors.append({"source": "europepmc", "topic": topic["id"], "error": str(exc)})
            continue
        if not isinstance(data, dict):
            errors.append({
                "source": "europepmc", "topic": topic["id"],
                "error": "réponse Europe PMC inattendue",
            })
            continue
        results = ((data.get("resultList") or {}).get("result") or [])
        for result in results if isinstance(results, list) else []:
            if not isinstance(result, dict):
                continue
            title = str(result.get("title") or "")
            text = " ".join([
                title,
                strip_markup(result.get("abstractText") or ""),
                str(result.get("journalTitle") or ""),
                str(result.get("doi") or ""),
            ])
            if not match_topic(topic, normalize_text(text)):
                continue
            url = str(result.get("doi") or "")
            if url and not url.startswith(("http://", "https://")):
                url = f"https://doi.org/{url}"
            if not url:
                rid = str(result.get("id") or "")
                source_code = str(result.get("source") or "MED")
                url = f"https://europepmc.org/article/{source_code}/{rid}" if rid else ""
            emit(
                topic,
                _precise_field_dates(result) + _topic_dates_in_text(topic, text),
                evidence=f"{title or query} (Europe PMC)",
                source="europepmc", url=url or topic.get("source_url") or "",
            )

    signals.sort(key=lambda signal: (list(topic_by_id).index(signal["topic_id"]), signal["date"]))
    subjects_status: list[dict] = []
    for topic in sujets:
        topic_signals = [signal for signal in signals if signal["topic_id"] == topic["id"]]
        dates = sorted({signal["date"] for signal in topic_signals})
        latest = dates[-1] if dates else ""
        latest_signal = next((s for s in topic_signals if s["date"] == latest), {}) if latest else {}
        subjects_status.append({
            "id": topic["id"],
            "label": topic["label"],
            "type": topic.get("type") or "",
            "constat": topic["constat"],
            "source_url": topic.get("source_url") or "",
            "dates_connues": list(topic.get("dates_connues") or []),
            "date_publiee": latest,
            "source": latest_signal.get("source") or "",
            "url": latest_signal.get("url") or topic.get("source_url") or "",
            "signaux": len(topic_signals),
        })
    return {"sujets": subjects_status, "signaux": signals, "erreurs": errors}
