"""Import des décisions humaines prises dans Rayyan ou ASReview.

L'import ne décide jamais à la place du relecteur : seules les décisions
explicites du fichier sont reprises (Rayyan Included/Excluded, ASReview 1/0).
Les décisions Maybe, les enregistrements non vus (case vide ASReview), les
décisions illisibles et les conflits ne modifient rien. Les décisions sont
rattachées aux publications du corpus par clé stable, DOI, PMID, PMCID, URL
ou titre normalisé exact, puis écrites dans `review_items` ; le comptage
PRISMA les compte automatiquement comme décisions humaines.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from pathlib import Path

from .identity import compute_identity, normalize_doi, normalize_title, publication_key
from .review import qualify_item
from .review_exports import build_prisma_counts, select_unique_publications

REVIEW_IMPORT_FORMATS = ("auto", "rayyan", "asreview")
_RAY_DECISION_ALIASES = {
    "included": "Included",
    "include": "Included",
    "inclus": "Included",
    "incluse": "Included",
    "retenu": "Included",
    "retenue": "Included",
    "excluded": "Excluded",
    "exclude": "Excluded",
    "exclu": "Excluded",
    "exclue": "Excluded",
    "ecarte": "Excluded",
    "ecartee": "Excluded",
    "maybe": "Maybe",
    "incertain": "Maybe",
    "incertaine": "Maybe",
    "peut_etre": "Maybe",
}
_RAY_PATTERN = re.compile(r"RAYYAN-INCLUSION\s*:\s*", re.IGNORECASE)
_RAY_HASH_PATTERN = re.compile(
    r"""(?P<q>["'])(?P<key>(?:\\.|(?!\1).)*)(?P=q)\s*(?:=>|:)\s*"""
    r"""(?P<q2>["'])(?P<value>(?:\\.|(?!\3).)*)(?P=q2)""",
    re.DOTALL,
)
_RAY_PLAIN_PATTERN = re.compile(
    r"([A-Za-z0-9_. -]+?)\s*(?:=>|:)\s*(Included|Excluded|Maybe)\b",
    re.IGNORECASE,
)
_ASREVIEW_UNSEEN = {"", "nan", "none", "null", "na", "n/a", "nat"}
_ASREVIEW_RETAINED = {"1", "1.0", "true", "relevant", "included", "include"}
_ASREVIEW_EXCLUDED = {"0", "0.0", "false", "irrelevant", "not relevant", "excluded", "exclude"}
_MISSING = object()
_UNSUPPORTED_SUFFIXES = {
    ".asreview": (
        "projet ASReview .asreview non pris en charge : exporter le jeu de données "
        "depuis ASReview LAB au format CSV (colonne asreview_label)"
    ),
    ".xlsx": "fichier Excel non pris en charge : exporter les références au format CSV",
    ".xls": "fichier Excel non pris en charge : exporter les références au format CSV",
    ".xlsm": "fichier Excel non pris en charge : exporter les références au format CSV",
    ".xlsb": "fichier Excel non pris en charge : exporter les références au format CSV",
    ".ods": "fichier tableur OpenDocument non pris en charge : exporter au format CSV",
    ".ris": "fichier RIS non pris en charge : exporter les décisions au format CSV",
    ".nbib": "fichier MEDLINE/NBIB non pris en charge : exporter les décisions au format CSV",
    ".bib": "fichier BibTeX non pris en charge : exporter les décisions au format CSV",
}


class ReviewImportError(ValueError):
    """Erreur lisible de l'import des décisions humaines."""


def _header_key(name) -> str:
    text = unicodedata.normalize("NFKD", str(name or "").strip().lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _text(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _fold(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[\s\-]+", "_", text)


def _short(text, limit: int = 160) -> str:
    value = _text(text)
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _first_logical_line(text: str) -> str:
    in_quotes = False
    chars: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == '"':
            if in_quotes and index + 1 < len(text) and text[index + 1] == '"':
                chars.append('""')
                index += 2
                continue
            in_quotes = not in_quotes
            chars.append(char)
        elif char in "\r\n" and not in_quotes:
            break
        else:
            chars.append(char)
        index += 1
    return "".join(chars)


def _detect_delimiter(text: str, suffix: str) -> str:
    if suffix in (".tsv", ".tab"):
        return "\t"
    header = _first_logical_line(text.lstrip("\ufeff"))
    counts = {delimiter: 0 for delimiter in (",", ";", "\t")}
    in_quotes = False
    index = 0
    while index < len(header):
        char = header[index]
        if char == '"':
            if in_quotes and index + 1 < len(header) and header[index + 1] == '"':
                index += 2
                continue
            in_quotes = not in_quotes
        elif not in_quotes and char in counts:
            counts[char] += 1
        index += 1
    best = max(counts, key=lambda delimiter: counts[delimiter])
    return best if counts[best] > 0 else ","


def _read_table(path: Path) -> tuple[dict[str, str], list[dict[str, str]], str]:
    if not path.exists() or not path.is_file():
        raise ReviewImportError(f"fichier d'import introuvable : {path}")
    suffix = path.suffix.lower()
    if path.name.lower() == "customizations_log.csv":
        raise ReviewImportError(
            "customizations_log.csv seul ne contient pas les références : réexporter depuis "
            "Rayyan au format CSV avec l'option « Include decisions » (archive ZIP ou "
            "fichier articles.csv)"
        )
    if suffix in _UNSUPPORTED_SUFFIXES:
        raise ReviewImportError(_UNSUPPORTED_SUFFIXES[suffix])
    member_name = path.name
    if suffix == ".zip":
        try:
            with zipfile.ZipFile(path) as archive:
                members = [
                    name for name in archive.namelist()
                    if not name.endswith("/") and not name.startswith("__MACOSX/")
                ]
                has_customizations = any(
                    "customizations" in Path(name).name.lower() for name in members
                )
                article_members = [
                    name for name in members if Path(name).name.lower().startswith("articles")
                ]
                csv_members = [
                    name for name in members
                    if Path(name).suffix.lower() in (".csv", ".tsv", ".tab", ".txt")
                    and "customizations" not in Path(name).name.lower()
                ]
                candidates = [
                    name for name in article_members
                    if Path(name).suffix.lower() in (".csv", ".tsv", ".tab", ".txt")
                ]
                if not candidates and article_members and not csv_members:
                    raise ReviewImportError(
                        "archive sans fichier CSV d'articles : réexporter depuis Rayyan au "
                        "format CSV avec l'option « Include decisions »"
                    )
                candidates = candidates or csv_members
                if not candidates and has_customizations:
                    raise ReviewImportError(
                        "archive ZIP sans articles.csv (customizations_log.csv seul) : "
                        "réexporter depuis Rayyan au format CSV avec l'option « Include decisions »"
                    )
                if not candidates:
                    raise ReviewImportError(
                        "archive ZIP sans fichier CSV d'articles (export Rayyan CSV attendu)"
                    )
                candidates.sort(
                    key=lambda name: (
                        0 if Path(name).name.lower().startswith("articles") else 1,
                        0 if Path(name).suffix.lower() == ".csv" else 1,
                        Path(name).name.lower(),
                    )
                )
                member_name = candidates[0]
                suffix = Path(member_name).suffix.lower()
                raw = archive.read(member_name)
        except zipfile.BadZipFile as exc:
            raise ReviewImportError(f"archive ZIP illisible : {path}") from exc
        except RuntimeError as exc:
            raise ReviewImportError(f"archive ZIP protégée ou illisible : {exc}") from exc
        except OSError as exc:
            raise ReviewImportError(f"lecture impossible de l'archive ZIP : {exc}") from exc
    else:
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise ReviewImportError(f"lecture impossible : {exc}") from exc
    text = _decode(raw)
    if not text.strip():
        raise ReviewImportError("fichier d'import vide")
    delimiter = _detect_delimiter(text, suffix)
    try:
        table = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    except csv.Error as exc:
        raise ReviewImportError(f"CSV illisible : {exc}") from exc
    if not table:
        raise ReviewImportError("fichier d'import vide")
    headers = [_header_key(value) for value in table[0]]
    if not any(headers):
        raise ReviewImportError("ligne d'en-tête CSV absente ou illisible")
    rows: list[dict[str, str]] = []
    for raw_row in table[1:]:
        if not any(str(cell).strip() for cell in raw_row):
            continue
        row: dict[str, str] = {}
        for index, key in enumerate(headers):
            if key and key not in row:
                row[key] = raw_row[index] if index < len(raw_row) else ""
        rows.append(row)
    if not rows:
        raise ReviewImportError("fichier d'import sans ligne de données")
    return {key: "" for key in headers if key}, rows, member_name


def _detect_source(headers: dict, rows: list[dict]) -> str:
    if "asreview_label" in headers or any(key.startswith("asreview_") for key in headers):
        return "asreview"
    if "notes" in headers or "rayyan_inclusion" in headers:
        return "rayyan"
    for row in rows[:50]:
        if any("RAYYAN-INCLUSION" in str(value) for value in row.values()):
            return "rayyan"
    return ""


def _extract_braced(text: str, start: int) -> str | None:
    depth = 0
    quote = ""
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            continue
        if char in "\"'":
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return None


def _unescape_ruby(value: str) -> str:
    return re.sub(r"\\(.)", r"\1", value)


def _parse_rayyan_deals(notes: str) -> tuple[list[str], bool]:
    values: list[str] = []
    malformed = False
    for match in _RAY_PATTERN.finditer(str(notes or "")):
        rest = str(notes)[match.end():].lstrip()
        if rest.startswith("{"):
            block = _extract_braced(rest, 0)
            if block is None:
                malformed = True
                continue
            content = block[1:-1]
            pairs = [
                (_unescape_ruby(item.group("key")), _unescape_ruby(item.group("value")))
                for item in _RAY_HASH_PATTERN.finditer(content)
            ]
            if not pairs:
                pairs = [
                    (item.group(1).strip(), item.group(2))
                    for item in _RAY_PLAIN_PATTERN.finditer(content)
                ]
            if not pairs:
                malformed = True
                continue
            values.extend(value for _key, value in pairs)
        else:
            raw = re.split(r"\s*\|\s*", rest, maxsplit=1)[0].strip().strip("\"'")
            if raw:
                values.append(raw)
            else:
                malformed = True
    return values, malformed


def _rayyan_status(notes: str) -> tuple[str | None, str]:
    values, malformed = _parse_rayyan_deals(notes)
    if malformed:
        return None, "inconnue"
    if not values:
        return None, "sans_decision"
    decisions: list[str] = []
    unknown = False
    for value in values:
        canonical = _RAY_DECISION_ALIASES.get(_fold(value))
        if canonical is None:
            unknown = True
        else:
            decisions.append(canonical)
    if unknown or not decisions:
        return None, "inconnue"
    unique = set(decisions)
    if unique == {"Included"}:
        return "retenu", "decision"
    if unique == {"Excluded"}:
        return "ecarte", "decision"
    if unique == {"Maybe"}:
        return None, "maybe"
    return None, "conflit"


def _asreview_status(value) -> tuple[str | None, str]:
    text = _text(value).lower()
    if text in _ASREVIEW_UNSEEN:
        return None, "sans_decision"
    if text in _ASREVIEW_RETAINED:
        return "retenu", "decision"
    if text in _ASREVIEW_EXCLUDED:
        return "ecarte", "decision"
    return None, "inconnue"


def _pick(row: dict, names: tuple[str, ...]) -> str:
    for name in names:
        value = row.get(name)
        if value is not None and str(value).strip():
            return _text(value)
    return ""


def _parse_records(
    rows: list[dict], source: str, headers: dict
) -> tuple[list[dict], dict[str, int]]:
    if source == "asreview" and "asreview_label" not in headers:
        raise ReviewImportError(
            "colonne asreview_label absente : exporter le jeu de données depuis "
            "ASReview LAB au format CSV (UTF-8)"
        )
    if source == "rayyan" and "notes" not in headers and "rayyan_inclusion" not in headers:
        raise ReviewImportError(
            "colonne notes absente : exporter depuis Rayyan au format CSV avec "
            "l'option « Include decisions » (l'archive ZIP ou le CSV articles)"
        )
    counts = {
        "retenu": 0, "ecarte": 0, "maybe": 0,
        "conflit": 0, "inconnue": 0, "sans_decision": 0,
    }
    records: list[dict] = []
    for row in rows:
        title = _pick(row, ("title", "primary_title"))
        doi = _pick(row, ("doi",))
        url = _pick(row, ("url",))
        pmid = _pick(row, ("pubmed_id", "pmid"))
        pmcid = _pick(row, ("pmc_id", "pmcid"))
        stable_id = _pick(row, ("id",))
        if source == "rayyan":
            notes = str(row.get("notes") or "")
            if not _RAY_PATTERN.search(notes):
                alternative = _pick(row, ("rayyan_inclusion",))
                if alternative:
                    notes = f"RAYYAN-INCLUSION: {alternative}"
            status, kind = _rayyan_status(notes)
        else:
            status, kind = _asreview_status(row.get("asreview_label"))
        if not stable_id.lower().startswith("publication:"):
            key_value = _pick(row, ("key",))
            stable_id = key_value if key_value.lower().startswith("publication:") else ""
        if kind == "decision" and status in ("retenu", "ecarte"):
            counts[status] += 1
        else:
            counts[kind] = counts.get(kind, 0) + 1
        if kind in ("sans_decision", "inconnue"):
            continue
        records.append({
            "title": title,
            "doi": doi,
            "url": url,
            "pmid": pmid,
            "pmcid": pmcid,
            "stable_id": stable_id,
            "status": status,
            "kind": kind,
        })
    return records, counts


def _extract_doi(value) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    match = re.search(r"doi\.org/(10\.\d{4,9}/[^\s?#]+)", raw, re.IGNORECASE)
    if match:
        candidate = match.group(1)
    else:
        candidate = normalize_doi(raw)
        if not re.match(r"^10\.\d{4,9}/\S+$", candidate):
            found = re.search(r"10\.\d{4,9}/[^\s?#]+", candidate)
            if not found:
                return ""
            candidate = found.group(0)
    candidate = candidate.split("#", 1)[0].split("?", 1)[0].rstrip(".,; ")
    return normalize_doi(candidate)


def _extract_pmid(value) -> str:
    text = _text(value)
    if not text:
        return ""
    cleaned = re.sub(r"^pmid\s*:?\s*", "", text, flags=re.IGNORECASE)
    if cleaned.isdigit():
        return cleaned
    match = re.search(r"pubmed(?:\.ncbi\.nlm\.nih\.gov)?/(\d+)", text, re.IGNORECASE)
    return match.group(1) if match else ""


def _extract_pmcid(value) -> str:
    match = re.search(r"\b(PMC\d+)\b", _text(value), re.IGNORECASE)
    return match.group(1).upper() if match else ""


def _normalize_url_key(value) -> str:
    text = _text(value)
    if not text:
        return ""
    text = re.sub(r"^https?://", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^www\.", "", text, flags=re.IGNORECASE)
    text = text.split("#", 1)[0].rstrip("/")
    return text.lower()


def _record_dois(record: dict) -> list[str]:
    values: list[str] = []
    for raw in (record.get("doi"), record.get("url")):
        doi = _extract_doi(raw)
        if doi and doi not in values:
            values.append(doi)
    return values


def _record_pmids(record: dict) -> list[str]:
    values: list[str] = []
    for raw in (record.get("pmid"), record.get("url")):
        pmid = _extract_pmid(raw)
        if pmid and pmid not in values:
            values.append(pmid)
    if not values and str(record.get("stable_id") or "").lower().startswith("publication:pubmed:"):
        tail = str(record["stable_id"]).split(":", 2)[2]
        if tail.isdigit():
            values.append(tail)
    return values


def _record_pmcids(record: dict) -> list[str]:
    values: list[str] = []
    for raw in (record.get("pmcid"), record.get("url")):
        pmcid = _extract_pmcid(raw)
        if pmcid and pmcid not in values:
            values.append(pmcid)
    return values


def _publication_identifiers(pub: dict) -> dict[str, list[str]]:
    dois = _record_dois({"doi": pub.get("doi"), "url": pub.get("url")})
    pmids = _record_pmids({
        "pmid": "",
        "url": pub.get("url"),
        "stable_id": (
            publication_key(pub)
            if str(pub.get("source") or "").lower() == "pubmed"
            and str(pub.get("source_id") or "").isdigit() else ""
        ),
    })
    pmcids = _record_pmcids({"pmcid": pub.get("pmcid"), "url": pub.get("url")})
    title = normalize_title(pub.get("title"))
    return {
        "doi": dois,
        "pmid": pmids,
        "pmcid": pmcids,
        "title": [title] if len(title) >= 25 else [],
        "url": [_normalize_url_key(pub.get("url"))] if _normalize_url_key(pub.get("url")) else [],
    }


def _build_index(publications: list[dict]) -> dict:
    identity = compute_identity(publications, [])
    key_to_cluster = {
        str(link.get("entity_key")): str(link.get("canonical_key"))
        for link in identity.get("links") or []
        if link.get("entity_type") == "publication"
        and link.get("entity_key") and link.get("canonical_key")
    }
    clusters: dict[str, list[dict]] = {}
    pub_by_key: dict[str, dict] = {}
    for pub in publications:
        key = publication_key(pub)
        pub_by_key[key] = pub
        cluster = key_to_cluster.get(key) or f"publication:{key}"
        key_to_cluster[key] = cluster
        clusters.setdefault(cluster, []).append(pub)
    indexes: dict[str, dict[str, set[str]]] = {
        "doi": {}, "pmid": {}, "pmcid": {}, "title": {}, "url": {},
    }

    def add(kind: str, value: str, cluster: str) -> None:
        if value:
            indexes[kind].setdefault(value, set()).add(cluster)

    for key, pub in pub_by_key.items():
        cluster = key_to_cluster[key]
        identifiers = _publication_identifiers(pub)
        for kind in ("doi", "pmid", "pmcid", "title", "url"):
            for value in identifiers[kind]:
                add(kind, value, cluster)
    return {
        "key_to_cluster": key_to_cluster,
        "clusters": clusters,
        "pub_by_key": pub_by_key,
        "indexes": indexes,
    }


def _match_publication(record: dict, index: dict) -> tuple[str | None, str]:
    clusters: set[str] = set()
    key_to_cluster = index["key_to_cluster"]
    stable_id = str(record.get("stable_id") or "")
    if stable_id and stable_id in key_to_cluster:
        clusters.add(key_to_cluster[stable_id])
    indexes = index["indexes"]
    for doi in _record_dois(record):
        clusters.update(indexes["doi"].get(doi, ()))
    for pmid in _record_pmids(record):
        clusters.update(indexes["pmid"].get(pmid, ()))
    for pmcid in _record_pmcids(record):
        clusters.update(indexes["pmcid"].get(pmcid, ()))
    title = normalize_title(record.get("title"))
    if title:
        clusters.update(indexes["title"].get(title, ()))
    url = _normalize_url_key(record.get("url"))
    if url:
        clusters.update(indexes["url"].get(url, ()))
    if not clusters:
        return None, "non_rapprochee"
    if len(clusters) > 1:
        return None, "ambigue"
    return next(iter(clusters)), "ok"


def _choose_anchor_key(record: dict, cluster: str, index: dict) -> str:
    stable_id = str(record.get("stable_id") or "")
    if stable_id and index["key_to_cluster"].get(stable_id) == cluster:
        return stable_id
    pubs = index["clusters"].get(cluster) or []
    rec_dois = set(_record_dois(record))
    rec_pmids = set(_record_pmids(record))
    rec_pmcids = set(_record_pmcids(record))
    rec_title = normalize_title(record.get("title"))
    rec_url = _normalize_url_key(record.get("url"))
    for pub in pubs:
        identifiers = _publication_identifiers(pub)
        if rec_dois & set(identifiers["doi"]):
            return publication_key(pub)
        if rec_pmids & set(identifiers["pmid"]):
            return publication_key(pub)
        if rec_pmcids & set(identifiers["pmcid"]):
            return publication_key(pub)
        if rec_title and rec_title in identifiers["title"]:
            return publication_key(pub)
        if rec_url and rec_url in identifiers["url"]:
            return publication_key(pub)
    representatives = select_unique_publications(pubs)
    if representatives:
        return publication_key(representatives[0])
    return publication_key(pubs[0]) if pubs else ""


def _publication_detail(pub: dict) -> str:
    return " ".join(
        part for part in (
            str(pub.get("journal") or ""),
            str(pub.get("year") or ""),
            _short(pub.get("abstract"), 160),
        ) if part
    )


def _create_review_item(store, key: str, pub: dict, status: str, now) -> None:
    qualified = qualify_item("publication", pub)
    item_id = store.save_review_item(
        key,
        "publication",
        str(pub.get("title") or key),
        _publication_detail(pub),
        str(pub.get("source") or "publication"),
        str(pub.get("url") or ""),
        None,
        None,
        classe=qualified["classe"],
        motif=qualified["motif"],
        now=now,
    )
    store.update_review_item(item_id, status=status, now=now)


def import_review_decisions(
    store,
    path,
    *,
    source: str = "auto",
    apply: bool = True,
    now=None,
) -> dict:
    """Importe les décisions humaines d'un export Rayyan ou ASReview.

    Retourne un rapport JSON : lignes lues, décisions du fichier, publications
    rapprochées, fiches créées/mises à jour, conflits laissés intacts et
    comptage PRISMA avant/après. Avec ``apply=False`` (simulation), aucune
    écriture n'est faite et le comptage PRISMA est une projection.
    """
    if store is None or not hasattr(store, "list_publications") or not hasattr(store, "list_review_items"):
        raise ReviewImportError("base de relecture indisponible")
    normalized_source = str(source or "auto").strip().lower()
    if normalized_source not in REVIEW_IMPORT_FORMATS:
        raise ReviewImportError(
            f"format d'import invalide : {source!r} (attendu : auto, rayyan, asreview)"
        )
    if not path:
        raise ReviewImportError("chemin du fichier d'import vide")
    file_path = Path(path)
    headers, rows, member_name = _read_table(file_path)
    detected = normalized_source
    if detected == "auto":
        detected = _detect_source(headers, rows)
        if not detected:
            raise ReviewImportError(
                "format non reconnu : préciser --format rayyan ou --format asreview "
                "(CSV Rayyan avec colonne notes, ou CSV ASReview avec colonne asreview_label)"
            )
    records, file_counts = _parse_records(rows, detected, headers)
    publications = [
        pub for pub in (store.list_publications() or []) if isinstance(pub, dict)
    ]
    review_items = [
        item for item in (store.list_review_items(limit=None) or []) if isinstance(item, dict)
    ]
    before = build_prisma_counts(store, publications=publications)
    index = _build_index(publications)
    review_by_cluster: dict[str, list[dict]] = {}
    for item in review_items:
        if str(item.get("kind") or "") != "publication":
            continue
        cluster = index["key_to_cluster"].get(str(item.get("item_key") or ""))
        if cluster:
            review_by_cluster.setdefault(cluster, []).append(item)

    grouping: dict[str, list[dict]] = {}
    unmatched = 0
    ambiguous = 0
    for record in records:
        cluster, match_kind = _match_publication(record, index)
        if match_kind != "ok" or cluster is None:
            if match_kind == "ambigue":
                ambiguous += 1
            else:
                unmatched += 1
            continue
        record["anchor_key"] = _choose_anchor_key(record, cluster, index)
        grouping.setdefault(cluster, []).append(record)

    preview_items: dict[str, dict] = {
        str(item.get("item_key") or ""): dict(item) for item in review_items
    }
    counters = {
        "decisions_traitees": 0,
        "creees": 0,
        "mises_a_jour": 0,
        "inchangees": 0,
        "en_attente": 0,
        "conflits_fichier": 0,
        "conflits_existants": 0,
        "non_rapprochees": unmatched,
        "ambigues": ambiguous,
    }
    for cluster, group in grouping.items():
        statuses = {record["status"] for record in group if record.get("status")}
        kinds = {record["kind"] for record in group}
        if "conflit" in kinds or len(statuses) > 1 or (statuses and "maybe" in kinds):
            counters["conflits_fichier"] += 1
            continue
        if not statuses or kinds == {"maybe"}:
            counters["en_attente"] += 1
            continue
        status = next(iter(statuses))
        items = review_by_cluster.get(cluster) or []
        if not items:
            anchor_key = group[0]["anchor_key"]
            pub = index["pub_by_key"].get(anchor_key)
            if pub is None:
                pubs = index["clusters"].get(cluster) or []
                representatives = select_unique_publications(pubs)
                pub = representatives[0] if representatives else (pubs[0] if pubs else None)
                anchor_key = publication_key(pub) if pub else anchor_key
            if pub is None or not anchor_key:
                counters["non_rapprochees"] += len(group)
                continue
            counters["decisions_traitees"] += 1
            counters["creees"] += 1
            if apply:
                _create_review_item(store, anchor_key, pub, status, now)
            else:
                preview_items.setdefault(anchor_key, {
                    "item_key": anchor_key,
                    "kind": "publication",
                    "status": status,
                    "title": str(pub.get("title") or anchor_key),
                })
            continue
        final_statuses = {
            str(item.get("status") or "a_verifier") for item in items
            if str(item.get("status") or "a_verifier") in ("retenu", "ecarte")
        }
        if len(final_statuses) > 1:
            counters["conflits_existants"] += 1
            continue
        counters["decisions_traitees"] += 1
        changed = 0
        for item in items:
            item_key = str(item.get("item_key") or "")
            current_status = str(item.get("status") or "a_verifier")
            if current_status == status:
                continue
            changed += 1
            if apply:
                store.update_review_item(item.get("id"), status=status, now=now)
            preview = preview_items.get(item_key)
            if preview is not None:
                preview["status"] = status
        if changed:
            counters["mises_a_jour"] += 1
        else:
            counters["inchangees"] += 1

    if apply:
        after = build_prisma_counts(store, publications=publications)
    else:
        after = build_prisma_counts(
            store, publications=publications, review_items=list(preview_items.values())
        )
    warnings = [
        "Aucune inclusion ou exclusion automatique : seules les décisions humaines "
        "explicites du fichier sont reprises.",
        "Les décisions Maybe, les enregistrements non vus (case vide ASReview), les "
        "décisions illisibles, les conflits et les lignes non rapprochées ne modifient "
        "pas review_items.",
        "Une décision importée remplace le statut humain précédent des fiches de la "
        "même publication ; l'historique est conservé dans review_decisions.",
    ]
    if detected == "rayyan":
        warnings.append(
            "Export Rayyan : en mode aveugle, seules les décisions visibles du relecteur "
            "figurent dans le fichier ; désactiver le mode aveugle pour toute l'équipe."
        )
    if counters["conflits_existants"]:
        warnings.append(
            "Des conflits humains existants (retenu + ecarte sur une même publication) "
            "ont été laissés intacts."
        )
    if counters["conflits_fichier"]:
        warnings.append(
            "Les désaccords entre relecteurs ou entre lignes n'ont pas été tranchés."
        )
    if not apply:
        warnings.append(
            "Simulation : aucune modification n'a été écrite ; le comptage PRISMA "
            "affiché est une projection."
        )
    return {
        "ok": True,
        "source": detected,
        "fichier": str(file_path),
        "fichier_lu": member_name,
        "simulation": not apply,
        "lignes_lues": len(rows),
        "decisions_fichier": file_counts,
        "publications": {
            "rapprochees": len(grouping),
            **counters,
        },
        "prisma_avant": before["flux"],
        "prisma": after,
        "avertissements": warnings,
    }
