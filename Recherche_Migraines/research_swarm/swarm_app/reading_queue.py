"""File de lecture priorisée construite sans appel réseau ni écriture en base.

La file part des fiches de lecture encore « à relire » (`reading_sheets`) et
des éléments de relecture humaine encore « à vérifier » (`review_items`). Elle
joint les publications et essais pour donner, pour chaque entrée, le lien du
texte intégral restant à lire (PMCID, DOI, page source ou notice d'essai).
Les décisions humaines déjà prises (fiche `validee`/`rejetee`, screening
`ecarte`, texte intégral `inclus`/`exclu`) ne sont jamais rouvertes.
"""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .french_watch import normalize_doi, parse_date
from .fulltext import (
    HUMAN_FULLTEXT_STATUSES,
    cluster_context,
    fulltext_status_label,
    publication_key,
    publication_pmcid,
)

PRIORITY_LABELS = {
    "P1": "P1 — lecture immédiate",
    "P2": "P2 — texte intégral ou preuve clé",
    "P3": "P3 — publications restantes",
    "P4": "P4 — essais restants",
}
QUEUE_CSV_HEADERS = (
    "rang",
    "priorite",
    "libelle_priorite",
    "score",
    "cle",
    "type",
    "titre",
    "annee",
    "source",
    "revue",
    "design",
    "statut_fiche",
    "citation_verifiee",
    "note",
    "classe_relecture",
    "statut_relecture",
    "pmcid",
    "doi",
    "url_source",
    "url_texte_integral",
    "acces_texte",
    "texte_integral_statut",
    "texte_integral_libelle",
    "texte_integral_reste",
    "raisons",
)

_DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"<>]+", re.I)
_URL_RE = re.compile(r"https?://[^\s<>()\]]+", re.I)
_PMCID_RE = re.compile(r"\b(PMC\d+)\b", re.I)


def _clean(value, limit: int | None = None) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if limit and len(text) > limit:
        return text[: limit - 1].rstrip() + "…"
    return text


def _as_list(value) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return parsed
        except (ValueError, TypeError):
            pass
        return [part.strip() for part in text.split(",") if part.strip()]
    return []


def _as_int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _table_exists(conn, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return bool(row)


def load_queue_snapshot(db_path) -> dict:
    """Lit les tables utiles dans une base SQLite en lecture seule."""
    path = Path(db_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"base SQLite introuvable : {path}")
    uri = f"file:{path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        def rows(table: str) -> list[dict]:
            if not _table_exists(conn, table):
                return []
            return [dict(row) for row in conn.execute(f"SELECT * FROM {table}")]

        return {
            "base": str(path),
            "reading_sheets": rows("reading_sheets"),
            "review_items": rows("review_items"),
            "publications": rows("publications"),
            "trials": rows("trials"),
            "fulltext_reviews": rows("fulltext_reviews"),
        }
    finally:
        conn.close()


def _canonical_key(key, context: dict, entity_type: str = "publication") -> str:
    """Résout une clé de publication vers sa grappe canonique (DOI, PMID, PMCID…)."""
    raw = str(key or "").strip()
    if not raw:
        return ""
    if entity_type == "publication":
        mapping = context.get("key_to_canonical") or {}
        if raw in mapping:
            return str(mapping[raw])
        if raw in (context.get("clusters") or {}):
            return raw
        if raw.startswith(("doi:", "pmid:", "pmcid:", "publication:titre:")):
            return raw
    return raw


def _review_rank(item: dict) -> tuple:
    """Priorise un élément encore en attente et pertinent pour la lecture."""
    return (
        1 if str(item.get("status") or "") == "a_verifier" else 0,
        1 if str(item.get("classe") or "") == "pertinent" else 0,
        str(item.get("updated_at") or ""),
        _as_int(item.get("id")),
    )


def _review_index(review_items, context: dict) -> tuple[dict, dict]:
    by_key: dict[str, dict] = {}
    by_canonical: dict[str, dict] = {}
    for raw in review_items or []:
        if not isinstance(raw, dict):
            continue
        key = str(raw.get("item_key") or "").strip()
        if not key:
            continue
        kind = str(raw.get("kind") or "")
        canonical = _canonical_key(key, context, "publication" if kind == "publication" else "essai")
        if key not in by_key or _review_rank(raw) > _review_rank(by_key[key]):
            by_key[key] = raw
        current = by_canonical.get(canonical)
        if current is None or _review_rank(raw) > _review_rank(current):
            by_canonical[canonical] = raw
    return by_key, by_canonical


def _fulltext_by_canonical(records, context: dict) -> dict[str, dict]:
    """Dernier statut de texte intégral par grappe canonique."""
    latest: dict[str, dict] = {}
    for raw in records or []:
        if not isinstance(raw, dict):
            continue
        key = str(raw.get("item_key") or "").strip()
        if not key:
            continue
        canonical = _canonical_key(key, context, "publication")
        current = latest.get(canonical)
        rank = (str(raw.get("updated_at") or ""), _as_int(raw.get("id")))
        if current is None or rank > (
            str(current.get("updated_at") or ""), _as_int(current.get("id"))
        ):
            latest[canonical] = raw
    return latest


def _publication_for_sheet(key: str, canonical: str, context: dict) -> dict:
    """Retrouve la publication d'une fiche, y compris via sa clé canonique."""
    pub_by_key = context.get("pub_by_key") or {}
    pub = pub_by_key.get(key) or pub_by_key.get(canonical)
    if pub:
        return pub
    cluster = (context.get("clusters") or {}).get(canonical) or []
    if not cluster:
        return {}
    for candidate in cluster:
        if publication_pmcid(candidate):
            return candidate
    return cluster[0]


def _publication_doi(pub: dict, note: str = "") -> str:
    doi = normalize_doi(pub.get("doi") or "")
    if doi:
        return doi
    match = _DOI_RE.search(note or "")
    return normalize_doi(match.group(0)) if match else ""


def _publication_pmcid(pub: dict, note: str = "") -> str:
    pmcid = publication_pmcid(pub) if pub else ""
    if pmcid:
        return pmcid
    match = _PMCID_RE.search(note or "")
    return match.group(1).upper() if match else ""


def _note_url(note: str) -> str:
    match = _URL_RE.search(note or "")
    return match.group(0).rstrip(".,;") if match else ""


def _fulltext_access(pmcid: str, doi: str, url: str, entity_type: str) -> tuple[str, str, str]:
    """Renvoie (url_texte_integral, acces_texte, libelle_lien)."""
    if entity_type == "essai":
        return url, "notice d'essai (protocole, pas de texte intégral)", "notice"
    if pmcid:
        return (
            f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
            "PMC (texte intégral ouvert présumé)",
            f"PMCID {pmcid}",
        )
    if doi:
        return f"https://doi.org/{doi}", "DOI (éditeur ou dépôt)", "DOI"
    if url:
        return url, "page source (texte intégral à retrouver)", "page source"
    return "", "à localiser", "à localiser"


def _normalize_date(value) -> str:
    parsed = parse_date(value)
    return parsed if parsed else ""


def _score_item(row: dict, review: dict) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []
    entity_type = row["type"]
    note = row["note"]
    if note:
        score += 40
        reasons.append("fiche enrichie d'une référence")
    if (
        review.get("kind") in ("publication", "essai")
        and str(review.get("status") or "") == "a_verifier"
        and str(review.get("classe") or "") == "pertinent"
    ):
        score += 35
        reasons.append("screening pertinent à confirmer")
    elif str(review.get("status") or "") == "a_verifier":
        score += 10
        reasons.append("relecture à vérifier")
    if entity_type == "publication" and not row["citation_verifiee"]:
        score += 20
        reasons.append("citation non vérifiée")
    if row["pmcid"]:
        score += 15
        reasons.append("PMCID disponible")
    if row["doi"] and not row["doi_dans_note"]:
        score += 8
        reasons.append("DOI disponible")
    elif row["doi_dans_note"]:
        score += 8
        reasons.append("DOI dans la note")
    design = row["design"].lower()
    study_type = row["study_type"].lower()
    design_text = f"{design} {study_type}"
    if any(term in design_text for term in ("méta-analyse", "meta-analyse", "revue systématique", "systematic review", "meta-analysis")):
        score += 12
        reasons.append("revue systématique / méta-analyse")
    elif any(term in design_text for term in ("essai randomisé", "randomis", "randomized", "rct")):
        score += 10
        reasons.append("essai randomisé")
    elif any(term in design_text for term in ("cohorte", "cohort")):
        score += 6
        reasons.append("cohorte")
    year = row["annee"]
    if year >= 2025:
        score += 8
        reasons.append(f"récent ({year})")
    elif year == 2024:
        score += 6
        reasons.append("récent (2024)")
    elif year == 2023:
        score += 4
        reasons.append("2023")
    cited = row["citations"]
    if cited >= 100:
        score += 8
        reasons.append(f"{cited} citations")
    elif cited >= 20:
        score += 4
        reasons.append(f"{cited} citations")
    elif cited >= 5:
        score += 2
        reasons.append(f"{cited} citations")
    if entity_type == "essai":
        status_key = row["statut_essai"].lower().replace("_", " ").strip()
        active = status_key in {
            "recruiting", "active not recruiting", "not yet recruiting",
            "enrolling by invitation", "authorised", "authorized",
            "active", "en cours",
        }
        if active:
            score += 10
            reasons.append("essai actif")
        if any("france" in str(country).lower() for country in row["pays"]):
            score += 10
            reasons.append("essai avec site en France")
        if "interventional" in row["study_type"].lower() or "interventionnel" in design:
            score += 4
            reasons.append("essai interventionnel")
    return score, reasons


def _priority_for(score: int, reasons: list[str], row: dict) -> str:
    if row["note"] or "screening pertinent à confirmer" in reasons or "citation non vérifiée" in reasons:
        return "P1"
    strong = {
        "PMCID disponible",
        "revue systématique / méta-analyse",
        "essai randomisé",
        "cohorte",
        "essai actif",
        "essai avec site en France",
    }
    if (
        row["pmcid"]
        or any(reason in strong for reason in reasons)
        or row["annee"] >= 2024
        or row["citations"] >= 100
    ):
        return "P2"
    if row["type"] == "publication":
        return "P3"
    return "P4"


def _make_row(sheet: dict, pub: dict, trial: dict, review: dict, fulltext: dict | None) -> dict:
    entity_key = str(sheet.get("entity_key") or "").strip()
    entity_type = str(sheet.get("entity_type") or "").strip()
    if not entity_type:
        if entity_key.startswith("essai:"):
            entity_type = "essai"
        else:
            entity_type = "publication"
    note = str(sheet.get("note") or "").strip()
    pub = pub or {}
    trial = trial or {}
    if entity_type == "essai":
        source = str(trial.get("source") or "").strip()
        year = _as_int(trial.get("year"))
        journal = ""
        design = str(sheet.get("design") or trial.get("study_type") or "").strip()
        study_type = str(trial.get("study_type") or "").strip()
        url = str(trial.get("url") or "").strip()
        pmcid = ""
        doi = ""
        cited = 0
        status_trial = str(trial.get("status") or "").strip()
        countries = _as_list(trial.get("countries"))
    else:
        source = str(pub.get("source") or "").strip()
        year = _as_int(pub.get("year") or sheet.get("year"))
        journal = str(pub.get("journal") or "").strip()
        design = str(sheet.get("design") or pub.get("study_type") or "").strip()
        study_type = str(pub.get("study_type") or "").strip()
        url = str(pub.get("url") or "").strip()
        pmcid = _publication_pmcid(pub, note)
        doi = _publication_doi(pub, note)
        cited = _as_int(pub.get("cited_by"))
        status_trial = ""
        countries = []
    doi_in_note = bool(doi and not normalize_doi(pub.get("doi") or ""))
    if not url:
        url = _note_url(note)
    fulltext_url, access, _link_label = _fulltext_access(pmcid, doi, url, entity_type)
    fulltext_status = "a_lire"
    fulltext_label = "à lire"
    if fulltext:
        fulltext_status = str(fulltext.get("status") or "a_lire")
        fulltext_label = fulltext_status_label(fulltext_status) if fulltext_status != "a_lire" else "à lire"
        if fulltext.get("retrieval_url"):
            fulltext_url = str(fulltext.get("retrieval_url"))
            access = "texte récupéré (Europe PMC PMC OA)"
    row = {
        "rang": 0,
        "cle": entity_key,
        "type": entity_type,
        "titre": _clean(sheet.get("title") or pub.get("title") or trial.get("title")) or "Sans titre",
        "annee": year,
        "source": source,
        "revue": journal,
        "design": design,
        "statut_fiche": str(sheet.get("status") or "a_relire"),
        "citation_verifiee": bool(sheet.get("verifie")),
        "note": note,
        "classe_relecture": str(review.get("classe") or ""),
        "statut_relecture": str(review.get("status") or ""),
        "pmcid": pmcid,
        "doi": doi,
        "doi_dans_note": doi_in_note,
        "url_source": url,
        "url_texte_integral": fulltext_url,
        "acces_texte": access,
        "texte_integral_statut": fulltext_status,
        "texte_integral_libelle": fulltext_label,
        "texte_integral_reste": True,
        "score": 0,
        "priorite": "",
        "libelle_priorite": "",
        "raisons": [],
        # Champs internes utiles au tri et au scoring.
        "study_type": study_type,
        "citations": cited,
        "statut_essai": status_trial,
        "pays": countries,
        "origine": str(sheet.get("origine") or "fiche_lecture"),
    }
    score, reasons = _score_item(row, review)
    row["score"] = score
    row["raisons"] = reasons
    row["priorite"] = _priority_for(score, reasons, row)
    row["libelle_priorite"] = PRIORITY_LABELS[row["priorite"]]
    # Retire les champs internes de calcul avant l'export JSON/CSV.
    for field in ("doi_dans_note", "study_type", "citations", "statut_essai", "pays"):
        row.pop(field, None)
    return row


def _build_reading_queue(
    reading_sheets,
    review_items=None,
    publications=None,
    trials=None,
    fulltext_records=None,
) -> tuple[list[dict], int]:
    """Construit la file triée et le nombre de fiches exclues par statut humain."""
    pubs_list = [pub for pub in (publications or []) if isinstance(pub, dict)]
    context = cluster_context(pubs_list, review_items or [])
    reviews_by_key, reviews_by_canonical = _review_index(review_items, context)
    fulltexts = _fulltext_by_canonical(fulltext_records, context)
    screening = context.get("screening") or {}
    trials_by_key: dict[str, dict] = {}
    for trial in trials or []:
        if not isinstance(trial, dict):
            continue
        source = str(trial.get("source") or "ctgov")
        sid = str(trial.get("source_id") or "")
        if sid:
            trials_by_key[f"essai:{source}:{sid}"] = trial
    rows: list[dict] = []
    seen_keys: set[str] = set()
    seen_canonical: set[str] = set()
    excluded: set[str] = set()
    for sheet in reading_sheets or []:
        if not isinstance(sheet, dict):
            continue
        key = str(sheet.get("entity_key") or "").strip()
        if not key or key in seen_keys:
            continue
        entity_type = str(sheet.get("entity_type") or "").strip()
        if not entity_type:
            entity_type = "essai" if key.startswith("essai:") else "publication"
        canonical = _canonical_key(key, context, entity_type)
        status = str(sheet.get("status") or "a_relire").strip() or "a_relire"
        review = reviews_by_canonical.get(canonical) or reviews_by_key.get(key) or {}
        fulltext = fulltexts.get(canonical) if entity_type == "publication" else None
        human_screening_excluded = (
            str(review.get("status") or "") == "ecarte"
            or (entity_type == "publication" and screening.get(canonical) == "ecarte")
        )
        human_fulltext_decided = bool(
            fulltext
            and str(fulltext.get("status") or "") in HUMAN_FULLTEXT_STATUSES
        )
        if status != "a_relire" or human_screening_excluded or human_fulltext_decided:
            excluded.add(canonical or key)
            continue
        seen_keys.add(key)
        seen_canonical.add(canonical)
        pub = _publication_for_sheet(key, canonical, context) if entity_type == "publication" else {}
        trial = trials_by_key.get(key) or trials_by_key.get(canonical) or {}
        rows.append(_make_row(sheet, pub, trial, review, fulltext))
    # Les éléments de relecture publication/essai encore à vérifier mais sans
    # fiche de lecture ne doivent pas disparaître de la file.
    for key, review in reviews_by_key.items():
        if key in seen_keys:
            continue
        kind = str(review.get("kind") or "")
        if kind not in ("publication", "essai"):
            continue
        if str(review.get("status") or "") != "a_verifier":
            continue
        canonical = _canonical_key(key, context, kind)
        if canonical in seen_canonical:
            continue
        fulltext = fulltexts.get(canonical) if kind == "publication" else None
        if fulltext and str(fulltext.get("status") or "") in HUMAN_FULLTEXT_STATUSES:
            excluded.add(canonical or key)
            continue
        pub = _publication_for_sheet(key, canonical, context) if kind == "publication" else {}
        trial = trials_by_key.get(key) or trials_by_key.get(canonical) or {}
        title = str(review.get("title") or pub.get("title") or trial.get("title") or "").strip()
        if not title:
            continue
        pseudo_sheet = {
            "entity_key": key,
            "entity_type": "essai" if kind == "essai" else "publication",
            "title": title,
            "design": "",
            "verifie": 0,
            "status": "a_relire",
            "note": "",
            "origine": "relecture_sans_fiche",
        }
        seen_keys.add(key)
        seen_canonical.add(canonical)
        rows.append(_make_row(pseudo_sheet, pub, trial, review, fulltext))
    rows.sort(
        key=lambda row: (
            int(row["priorite"][1:]) if row["priorite"][1:].isdigit() else 9,
            -int(row["score"]),
            -int(row["annee"]),
            row["titre"].lower(),
            row["cle"],
        )
    )
    for index, row in enumerate(rows, start=1):
        row["rang"] = index
    return rows, len(excluded)


def build_reading_queue(
    reading_sheets,
    review_items=None,
    publications=None,
    trials=None,
    fulltext_records=None,
) -> list[dict]:
    """Construit la file triée en excluant les statuts humains déjà traités."""
    rows, _excluded = _build_reading_queue(
        reading_sheets, review_items, publications, trials, fulltext_records
    )
    return rows


def summarize_reading_queue(rows, *, excluded: int = 0, sheets_total: int | None = None) -> dict:
    counts = {
        "total": len(rows),
        "publications": 0,
        "essais": 0,
        "par_priorite": {code: 0 for code in PRIORITY_LABELS},
        "avec_pmcid": 0,
        "avec_doi": 0,
        "sans_lien_texte_integral": 0,
        "textes_integraux_restant_a_lire": 0,
        "fiches_enrichies": 0,
        "screening_pertinent_a_confirmer": 0,
        "citations_non_verifiees": 0,
        "essais_actifs": 0,
        "essais_france": 0,
        "exclus_statut_humain": excluded,
        "sans_fiche_source": 0,
    }
    if sheets_total is not None:
        counts["fiches_lecture_total"] = sheets_total
    for row in rows:
        if row.get("type") == "essai":
            counts["essais"] += 1
        else:
            counts["publications"] += 1
        counts["par_priorite"][row.get("priorite") or "P3"] = (
            counts["par_priorite"].get(row.get("priorite") or "P3", 0) + 1
        )
        if row.get("pmcid"):
            counts["avec_pmcid"] += 1
        if row.get("doi"):
            counts["avec_doi"] += 1
        if not row.get("url_texte_integral"):
            counts["sans_lien_texte_integral"] += 1
        if row.get("texte_integral_reste"):
            counts["textes_integraux_restant_a_lire"] += 1
        if row.get("note"):
            counts["fiches_enrichies"] += 1
        reasons = row.get("raisons") or []
        if "screening pertinent à confirmer" in reasons:
            counts["screening_pertinent_a_confirmer"] += 1
        if "citation non vérifiée" in reasons:
            counts["citations_non_verifiees"] += 1
        if "essai actif" in reasons:
            counts["essais_actifs"] += 1
        if "essai avec site en France" in reasons:
            counts["essais_france"] += 1
        if row.get("origine") == "relecture_sans_fiche":
            counts["sans_fiche_source"] += 1
    return counts


def build_reading_queue_payload(snapshot: dict, *, limit: int | None = None, now=None) -> dict:
    rows, excluded = _build_reading_queue(
        snapshot.get("reading_sheets") or [],
        snapshot.get("review_items") or [],
        snapshot.get("publications") or [],
        snapshot.get("trials") or [],
        snapshot.get("fulltext_reviews") or [],
    )
    sheets = snapshot.get("reading_sheets") or []
    counts = summarize_reading_queue(rows, excluded=excluded, sheets_total=len(sheets))
    notes = [row for row in rows if row.get("note")]
    display = rows
    if limit is not None and int(limit) > 0:
        display = rows[: int(limit)]
    timestamp = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    return {
        "genere_le": str(timestamp),
        "base": str(snapshot.get("base") or ""),
        "lecture_seule": True,
        "compteurs": counts,
        "notes_enrichies": [
            {
                "rang": row["rang"],
                "priorite": row["priorite"],
                "titre": row["titre"],
                "cle": row["cle"],
                "note": row["note"],
                "doi": row["doi"],
                "pmcid": row["pmcid"],
                "url_texte_integral": row["url_texte_integral"],
            }
            for row in notes
        ],
        "methodologie": [
            "Part des fiches de lecture au statut a_relire ; les fiches validee, rejetee, les publications écartées au screening et les décisions humaines de texte intégral (y compris par clé canonique DOI/PMID/PMCID) sont exclues.",
            "P1 : fiche enrichie d'une référence, screening pertinent à confirmer ou citation non vérifiée.",
            "P2 : PMCID disponible, revue systématique/méta-analyse, essai randomisé, cohorte, publication récente (2024+), fortement citée ou essai actif/en France.",
            "P3 : autres publications. P4 : autres essais.",
            "Le lien de texte intégral privilégie PMC (PMCID), puis DOI, puis la page source ou la notice d'essai ; aucun appel réseau n'est fait.",
        ],
        "file": display,
    }


def reading_queue_from_db(db_path, *, limit: int | None = None, now=None) -> dict:
    snapshot = load_queue_snapshot(db_path)
    return build_reading_queue_payload(snapshot, limit=limit, now=now)


def _md_cell(value) -> str:
    return _clean(value).replace("|", "\\|")


def _fulltext_cell(row: dict) -> str:
    url = str(row.get("url_texte_integral") or "")
    if row.get("type") == "essai":
        return f"[notice]({url})" if url else "à localiser"
    if row.get("pmcid"):
        return f"[PMCID {row['pmcid']}]({url})" if url else f"PMCID {row['pmcid']}"
    if row.get("doi"):
        return f"[DOI {row['doi']}]({url})" if url else f"DOI {row['doi']}"
    if url:
        return f"[page source]({url})"
    return "à localiser"


def render_reading_queue_markdown(payload: dict) -> str:
    counts = payload.get("compteurs") or {}
    lines = [
        "# File de lecture priorisée — migraine et cycle hormonal",
        "",
        f"Générée le {payload.get('genere_le', '')} à partir de la base `{payload.get('base', '')}` "
        "en **lecture seule**, sans appel réseau ni modification de la base.",
        "",
        "## Synthèse",
        "",
        f"- **{counts.get('total', 0)} fiches restant à lire** : "
        f"{counts.get('publications', 0)} publications et {counts.get('essais', 0)} essais.",
        f"- Priorités : P1 {counts.get('par_priorite', {}).get('P1', 0)} · "
        f"P2 {counts.get('par_priorite', {}).get('P2', 0)} · "
        f"P3 {counts.get('par_priorite', {}).get('P3', 0)} · "
        f"P4 {counts.get('par_priorite', {}).get('P4', 0)}.",
        f"- Textes intégraux restant à lire : **{counts.get('textes_integraux_restant_a_lire', 0)}** ; "
        f"{counts.get('avec_pmcid', 0)} avec PMCID, {counts.get('avec_doi', 0)} avec DOI, "
        f"{counts.get('sans_lien_texte_integral', 0)} sans lien direct.",
        f"- Fiches enrichies : {counts.get('fiches_enrichies', 0)} ; screening pertinent à confirmer : "
        f"{counts.get('screening_pertinent_a_confirmer', 0)} ; citations non vérifiées : "
        f"{counts.get('citations_non_verifiees', 0)} ; essais actifs : {counts.get('essais_actifs', 0)} "
        f"(dont {counts.get('essais_france', 0)} avec site en France).",
        f"- Fiches déjà traitées ou décidées (exclues) : {counts.get('exclus_statut_humain', 0)} ; "
        f"entrées issues de la relecture sans fiche : {counts.get('sans_fiche_source', 0)}.",
        "",
        "## Critères de priorité",
        "",
    ]
    for item in payload.get("methodologie") or []:
        lines.append(f"- {item}")
    notes = payload.get("notes_enrichies") or []
    if notes:
        lines.extend(["", "## Notes enrichies à traiter en premier", ""])
        for note in notes:
            detail = f" — DOI {note['doi']}" if note.get("doi") else ""
            lines.append(f"- **P{note.get('priorite', '')[1:]} · #{note.get('rang')} — {note['titre']}**{detail}")
            lines.append(f"  - {_clean(note.get('note'), 700)}")
    lines.extend([
        "",
        "## File priorisée",
        "",
        "| Rang | Priorité | Titre | Type / design | Année | Fiche | Texte intégral restant | Pourquoi |",
        "| ---: | --- | --- | --- | ---: | --- | --- | --- |",
    ])
    for row in payload.get("file") or []:
        fiche = "à relire"
        if row.get("type") == "publication":
            fiche += " ; citation vérifiée" if row.get("citation_verifiee") else " ; citation à vérifier"
        if row.get("note"):
            fiche += " ; note enrichie"
        type_design = row.get("type") or ""
        if row.get("design"):
            type_design += f" / {row['design']}"
        raisons = [str(reason) for reason in (row.get("raisons") or [])][:4]
        why = "; ".join(raisons + [f"score {row.get('score', 0)}"])
        cells = [
            str(row.get("rang") or ""),
            str(row.get("priorite") or ""),
            _md_cell(row.get("titre")),
            _md_cell(type_design),
            str(row.get("annee") or ""),
            _md_cell(fiche),
            _md_cell(_fulltext_cell(row)),
            _md_cell(why),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines.extend([
        "",
        "## Régénération",
        "",
        "```bash",
        "python swarm.py file-lecture --base <base.sqlite> --limite 0 --markdown FILE_LECTURE_PRIORISEE.md --csv FILE_LECTURE_PRIORISEE.csv",
        "```",
        "",
        "La commande ouvre la base en lecture seule (`mode=ro`) et ne lance aucune requête réseau.",
        "",
    ])
    return "\n".join(lines)


def write_reading_queue_markdown(payload: dict, path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(render_reading_queue_markdown(payload))
    return target


def write_reading_queue_csv(rows, path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerow(QUEUE_CSV_HEADERS)
        for row in rows or []:
            values = []
            for header in QUEUE_CSV_HEADERS:
                if header == "raisons":
                    value = " ; ".join(str(item) for item in (row.get("raisons") or []))
                elif header == "citation_verifiee":
                    value = "oui" if row.get("citation_verifiee") else "non"
                elif header == "texte_integral_reste":
                    value = "oui" if row.get("texte_integral_reste") else "non"
                else:
                    value = row.get(header, "")
                if value is None:
                    value = ""
                values.append(value)
            writer.writerow(values)
    return target
