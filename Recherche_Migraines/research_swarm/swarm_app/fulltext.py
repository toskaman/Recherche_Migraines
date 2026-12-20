"""Statuts de l'étape texte intégral, motifs d'exclusion et récupération ouverte.

L'étape texte intégral suit le screening humain : seules les publications dont
la grappe est `retenu` au screening entrent dans le parcours. Les statuts sont
`a_recuperer`, `non_recupere`, `a_evaluer`, `inclus` et `exclu`. La récupération
automatique ne lit que des textes ouverts avec licence explicite (Europe PMC
PMC OA) et ne produit que `a_evaluer` ou `non_recupere` : elle ne décide jamais
l'inclusion et ne modifie jamais une décision humaine `inclus` ou `exclu`.
Un statut `exclu` exige un motif normalisé ; `autre` accepte un détail libre.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .identity import compute_identity, publication_key
from .sources import fetch_epmc_open_text

FULLTEXT_STATUSES = ("a_recuperer", "non_recupere", "a_evaluer", "inclus", "exclu")
RETRIEVAL_STATUSES = ("a_recuperer", "non_recupere", "a_evaluer")
HUMAN_FULLTEXT_STATUSES = ("inclus", "exclu")
FULLTEXT_STATUS_LABELS = {
    "a_recuperer": "à récupérer",
    "non_recupere": "non récupéré",
    "a_evaluer": "à évaluer",
    "inclus": "inclus (décision humaine)",
    "exclu": "exclu (décision humaine)",
}
EXCLUSION_REASON_LABELS = {
    "population_inadaptee": "Population inadaptée",
    "intervention_inadaptee": "Intervention ou exposition inadaptée",
    "comparateur_inadapte": "Comparateur inadapté",
    "critere_jugement_inadapte": "Critère de jugement inadapté",
    "devis_inadapte": "Devis d'étude inadapté",
    "hors_sujet": "Hors sujet (migraine ou cycle hormonal)",
    "autre": "Autre motif",
}
FULLTEXT_EXPORT_WARNING = (
    "Les statuts de texte intégral et les motifs d'exclusion sont des décisions "
    "humaines ou des constats de récupération locale. La récupération automatique "
    "ne lit que des textes ouverts avec licence explicite et n'automatise jamais "
    "l'inclusion."
)
FULLTEXT_CSV_HEADERS = (
    "id", "cle", "cle_publication", "titre", "doi", "pmcid", "url", "statut",
    "libelle_statut", "motif_exclusion", "libelle_motif", "detail_exclusion",
    "detail_recuperation", "source_recuperation", "url_recuperation", "licence",
    "fichier_texte", "empreinte_sha256", "caracteres", "recupere_le", "decide_le",
    "note", "statut_screening", "cree_le", "mis_a_jour_le",
)
_STATUS_ALIASES = {
    "a_recuperer": "a_recuperer",
    "a_recupere": "a_recuperer",
    "recuperer": "a_recuperer",
    "en_attente": "a_recuperer",
    "en_attente_recuperation": "a_recuperer",
    "sought": "a_recuperer",
    "non_recupere": "non_recupere",
    "non_recuperee": "non_recupere",
    "indisponible": "non_recupere",
    "introuvable": "non_recupere",
    "non_retrouve": "non_recupere",
    "not_retrieved": "non_recupere",
    "a_evaluer": "a_evaluer",
    "recupere": "a_evaluer",
    "recuperee": "a_evaluer",
    "texte_recupere": "a_evaluer",
    "eligibilite": "a_evaluer",
    "inclus": "inclus",
    "incluse": "inclus",
    "inclure": "inclus",
    "inclus_plein_texte": "inclus",
    "included": "inclus",
    "exclu": "exclu",
    "exclue": "exclu",
    "exclure": "exclu",
    "exclu_plein_texte": "exclu",
    "excluded": "exclu",
}
_REASON_ALIASES = {
    "population_inadaptee": "population_inadaptee",
    "population_inadequate": "population_inadaptee",
    "mauvaise_population": "population_inadaptee",
    "population_hors_sujet": "population_inadaptee",
    "population": "population_inadaptee",
    "intervention_inadaptee": "intervention_inadaptee",
    "intervention_inadequate": "intervention_inadaptee",
    "exposition_inadaptee": "intervention_inadaptee",
    "intervention_hors_sujet": "intervention_inadaptee",
    "intervention": "intervention_inadaptee",
    "comparateur_inadapte": "comparateur_inadapte",
    "comparateur_inadequate": "comparateur_inadapte",
    "comparateur": "comparateur_inadapte",
    "critere_jugement_inadapte": "critere_jugement_inadapte",
    "critere_de_jugement_inadapte": "critere_jugement_inadapte",
    "critere_inadapte": "critere_jugement_inadapte",
    "critere_de_jugement": "critere_jugement_inadapte",
    "critere_principal_inadapte": "critere_jugement_inadapte",
    "outcome_inadapte": "critere_jugement_inadapte",
    "devis_inadapte": "devis_inadapte",
    "type_etude_inadapte": "devis_inadapte",
    "type_d_etude_inadapte": "devis_inadapte",
    "plan_etude_inadapte": "devis_inadapte",
    "plan_d_etude_inadapte": "devis_inadapte",
    "design_inadapte": "devis_inadapte",
    "etude_inadapte": "devis_inadapte",
    "devis": "devis_inadapte",
    "hors_sujet": "hors_sujet",
    "horssujet": "hors_sujet",
    "theme_hors_sujet": "hors_sujet",
    "autre": "autre",
    "autre_motif": "autre",
    "other": "autre",
}


class FulltextError(ValueError):
    """Erreur lisible de l'étape texte intégral."""


def _normalize_token(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _clean(value, limit: int = 1000) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:limit]


def canonical_fulltext_status(value) -> str:
    token = _normalize_token(value)
    if token not in _STATUS_ALIASES:
        raise FulltextError(
            f"statut de texte intégral invalide : {value!r} "
            f"(attendu : {', '.join(FULLTEXT_STATUSES)})"
        )
    return _STATUS_ALIASES[token]


def canonical_exclusion_reason(value, *, required: bool = False) -> str:
    text = str(value or "").strip()
    if not text:
        if required:
            raise FulltextError(
                "motif d'exclusion obligatoire pour le statut exclu "
                f"(attendu : {', '.join(EXCLUSION_REASON_LABELS)})"
            )
        return ""
    token = _normalize_token(text)
    if token not in _REASON_ALIASES:
        raise FulltextError(
            f"motif d'exclusion invalide : {value!r} "
            f"(attendu : {', '.join(EXCLUSION_REASON_LABELS)})"
        )
    return _REASON_ALIASES[token]


def exclusion_reason_label(code) -> str:
    return EXCLUSION_REASON_LABELS.get(str(code or ""), "")


def fulltext_status_label(value) -> str:
    return FULLTEXT_STATUS_LABELS.get(str(value or ""), str(value or ""))


def publication_pmcid(pub: dict) -> str:
    """Extrait un PMCID exploitable (colonne, identifiant source ou URL)."""
    pub = pub if isinstance(pub, dict) else {}
    for raw in (pub.get("pmcid"), pub.get("source_id"), pub.get("url")):
        match = re.search(r"\b(PMC\d+)\b", str(raw or ""), re.IGNORECASE)
        if match:
            return match.group(1).upper()
    return ""


def _representative_publication(pubs) -> dict:
    items = [pub for pub in (pubs or []) if isinstance(pub, dict)]
    if not items:
        return {}
    for pub in items:
        if publication_pmcid(pub):
            return pub
    return items[0]


def cluster_context(publications, review_items) -> dict:
    """Construit les grappes canoniques et le statut de screening par grappe."""
    pubs = [pub for pub in (publications or []) if isinstance(pub, dict)]
    reviews = [item for item in (review_items or []) if isinstance(item, dict)]
    identity = compute_identity(pubs, [])
    key_to_canonical = {
        str(link.get("entity_key")): str(link.get("canonical_key"))
        for link in identity.get("links") or []
        if link.get("entity_type") == "publication"
        and link.get("entity_key") and link.get("canonical_key")
    }
    clusters: dict[str, list[dict]] = {}
    pub_by_key: dict[str, dict] = {}
    for pub in pubs:
        key = publication_key(pub)
        canonical = key_to_canonical.get(key) or key
        key_to_canonical.setdefault(key, canonical)
        pub_by_key.setdefault(key, pub)
        clusters.setdefault(canonical, []).append(pub)
    statuses_by_cluster: dict[str, set[str]] = {}
    for item in reviews:
        if str(item.get("kind") or "") != "publication":
            continue
        key = str(item.get("item_key") or "").strip()
        canonical = key_to_canonical.get(key)
        if not key or canonical is None:
            continue
        status = str(item.get("status") or "a_verifier")
        if status in ("retenu", "ecarte"):
            statuses_by_cluster.setdefault(canonical, set()).add(status)
    screening: dict[str, str] = {}
    for canonical in clusters:
        statuses = statuses_by_cluster.get(canonical) or set()
        if statuses == {"retenu"}:
            screening[canonical] = "retenu"
        elif statuses == {"ecarte"}:
            screening[canonical] = "ecarte"
        elif statuses:
            screening[canonical] = "conflit"
        else:
            screening[canonical] = "en_attente"
    return {
        "publications": pubs,
        "reviews": reviews,
        "key_to_canonical": key_to_canonical,
        "clusters": clusters,
        "pub_by_key": pub_by_key,
        "screening": screening,
        "retenues": sorted(key for key, status in screening.items() if status == "retenu"),
    }


def _records_by_cluster(fulltext_records, key_to_canonical) -> dict:
    grouped: dict[str, list[dict]] = {}
    for raw in fulltext_records or []:
        if not isinstance(raw, dict):
            continue
        record = dict(raw)
        key = str(record.get("item_key") or "").strip()
        if not key:
            continue
        canonical = key_to_canonical.get(key, key)
        record["cluster_key"] = canonical
        grouped.setdefault(canonical, []).append(record)
    return grouped


def _cluster_status(records) -> str:
    if not records:
        return "a_recuperer"
    statuses = {str(record.get("status") or "a_recuperer") for record in records}
    final = statuses & set(HUMAN_FULLTEXT_STATUSES)
    if len(final) > 1:
        return "conflit"
    if "inclus" in final:
        return "inclus"
    if "exclu" in final:
        return "exclu"
    if "a_evaluer" in statuses:
        return "a_evaluer"
    if "non_recupere" in statuses:
        return "non_recupere"
    return "a_recuperer"


def summarize_fulltext(
    key_to_canonical,
    canonical_keys,
    screening_by_cluster,
    fulltext_records,
) -> dict:
    """Compte l'étape texte intégral pour PRISMA (une unité par grappe)."""
    grouped = _records_by_cluster(fulltext_records, key_to_canonical)
    retained = [key for key in canonical_keys if screening_by_cluster.get(key) == "retenu"]
    statuts = {status: 0 for status in FULLTEXT_STATUSES}
    statuts["conflit"] = 0
    motifs: Counter = Counter()
    for canonical in retained:
        records = grouped.get(canonical) or []
        status = _cluster_status(records)
        if status == "conflit":
            statuts["conflit"] += 1
            continue
        statuts[status] += 1
        if status == "exclu":
            for record in records:
                if str(record.get("status") or "") != "exclu":
                    continue
                try:
                    code = canonical_exclusion_reason(record.get("exclusion_reason"), required=True)
                except FulltextError:
                    code = "autre"
                motifs[code] += 1
                break
    records = [record for items in grouped.values() for record in items]
    retained_records = [
        record for canonical in retained for record in (grouped.get(canonical) or [])
    ]
    outside = sorted(set(grouped) - set(canonical_keys))
    hors_parcours = 0
    for canonical in grouped:
        if screening_by_cluster.get(canonical) != "retenu":
            hors_parcours += len(grouped[canonical])
    warnings: list[str] = []
    if hors_parcours:
        warnings.append(
            f"{hors_parcours} enregistrement(s) de texte intégral portent sur une "
            "publication non retenue au screening ou hors corpus ; ils ne sont pas "
            "comptés dans le flux PRISMA."
        )
    included = statuts["inclus"]
    excluded = statuts["exclu"]
    motif_list = [
        {"motif": code, "libelle": EXCLUSION_REASON_LABELS.get(code, code), "nombre": number}
        for code, number in sorted(motifs.items(), key=lambda item: (-item[1], item[0]))
    ]
    sources = Counter(
        str(record.get("retrieval_source") or "")
        for record in retained_records if str(record.get("retrieval_source") or "")
    )
    licenses = Counter(
        str(record.get("license") or "")
        for record in retained_records if str(record.get("license") or "")
    )
    retrieved_dates = [
        str(record.get("retrieved_at") or "")
        for record in retained_records if str(record.get("retrieved_at") or "")
    ]
    decision_dates = [
        str(record.get("decided_at") or "")
        for record in retained_records if str(record.get("decided_at") or "")
    ]
    return {
        "statuts": statuts,
        "rapports_recherches": len(retained),
        "en_attente_recuperation": statuts["a_recuperer"],
        "non_recuperes": statuts["non_recupere"],
        "a_evaluer": statuts["a_evaluer"],
        "inclus": included,
        "exclus": excluded,
        "conflits": statuts["conflit"],
        "rapports_evalues": included + excluded,
        "motifs_exclusion": motif_list,
        "motifs_par_code": dict(sorted(motifs.items())),
        "recuperation": {
            "textes_stockes": sum(
                1 for record in retained_records
                if record.get("text_file") and record.get("text_sha256")
            ),
            "sources": dict(sorted(sources.items())),
            "licences": dict(sorted(licenses.items())),
            "derniere_recuperation": max(retrieved_dates) if retrieved_dates else "",
            "derniere_decision": max(decision_dates) if decision_dates else "",
        },
        "enregistrements": len(records),
        "enregistrements_hors_parcours": hors_parcours,
        "hors_corpus": len(outside),
        "avertissements": warnings,
    }


def summarize_fulltext_stage(publications, review_items, fulltext_records) -> dict:
    context = cluster_context(publications, review_items)
    canonical_keys = sorted(context["clusters"])
    return summarize_fulltext(
        context["key_to_canonical"], canonical_keys, context["screening"], fulltext_records
    )


def _worklist_row(canonical: str, pub: dict, record: dict | None, screening: str) -> dict:
    pub = pub if isinstance(pub, dict) else {}
    record = record if isinstance(record, dict) else {}
    status = str(record.get("status") or "a_recuperer")
    reason = str(record.get("exclusion_reason") or "")
    return {
        "id": record.get("id"),
        "item_key": canonical,
        "publication_key": publication_key(pub) if pub else "",
        "title": str(pub.get("title") or ""),
        "doi": str(pub.get("doi") or ""),
        "pmcid": publication_pmcid(pub),
        "url": str(pub.get("url") or ""),
        "status": status,
        "status_label": fulltext_status_label(status),
        "exclusion_reason": reason,
        "exclusion_reason_label": exclusion_reason_label(reason),
        "exclusion_detail": str(record.get("exclusion_detail") or ""),
        "retrieval_detail": str(record.get("retrieval_detail") or ""),
        "retrieval_source": str(record.get("retrieval_source") or ""),
        "retrieval_url": str(record.get("retrieval_url") or ""),
        "license": str(record.get("license") or ""),
        "text_file": str(record.get("text_file") or ""),
        "text_sha256": str(record.get("text_sha256") or ""),
        "text_chars": int(record.get("text_chars") or 0),
        "retrieved_at": str(record.get("retrieved_at") or ""),
        "decided_at": str(record.get("decided_at") or ""),
        "note": str(record.get("note") or ""),
        "screening_statut": screening,
        "synthetique": record.get("id") is None,
        "created_at": str(record.get("created_at") or ""),
        "updated_at": str(record.get("updated_at") or ""),
    }


def fulltext_record_view(record: dict) -> dict:
    """Vue publique d'un enregistrement persistant (avec libellés lisibles)."""
    item = dict(record or {})
    status = str(item.get("status") or "a_recuperer")
    reason = str(item.get("exclusion_reason") or "")
    item["status_label"] = fulltext_status_label(status)
    item["exclusion_reason_label"] = exclusion_reason_label(reason)
    return item


def build_fulltext_worklist(
    publications, review_items, fulltext_records, *, status=None, limit=None
) -> list[dict]:
    """Liste une fiche par grappe retenue au screening humain (statut effectif)."""
    context = cluster_context(publications, review_items)
    grouped = _records_by_cluster(fulltext_records, context["key_to_canonical"])
    rows: list[dict] = []
    for canonical in context["retenues"]:
        records = grouped.get(canonical) or []
        record = max(records, key=lambda item: (str(item.get("updated_at") or ""), int(item.get("id") or 0))) if records else None
        pub = _representative_publication(context["clusters"].get(canonical))
        rows.append(_worklist_row(canonical, pub, record, "retenu"))
    if status is not None:
        canonical_status = canonical_fulltext_status(status)
        rows = [row for row in rows if row["status"] == canonical_status]
    rows.sort(key=lambda row: (row["updated_at"] or "", row["item_key"]), reverse=True)
    if limit is not None and int(limit) > 0:
        rows = rows[: int(limit)]
    return rows


def _store_snapshot(store) -> tuple[list, list, list]:
    publications = (
        store.list_publications() if hasattr(store, "list_publications") else []
    )
    reviews = (
        store.list_review_items(limit=None)
        if hasattr(store, "list_review_items") else []
    )
    records = (
        store.list_fulltext_reviews()
        if hasattr(store, "list_fulltext_reviews") else []
    )
    return publications, reviews, records


def fulltext_worklist(store, *, status=None, limit=None) -> list[dict]:
    publications, reviews, records = _store_snapshot(store)
    return build_fulltext_worklist(
        publications, reviews, records, status=status, limit=limit
    )


def fulltext_csv_rows(rows) -> list[list]:
    """Lignes CSV alignées sur FULLTEXT_CSV_HEADERS."""
    field_map = {
        "cle": "item_key",
        "cle_publication": "publication_key",
        "titre": "title",
        "statut": "status",
        "libelle_statut": "status_label",
        "motif_exclusion": "exclusion_reason",
        "libelle_motif": "exclusion_reason_label",
        "detail_exclusion": "exclusion_detail",
        "detail_recuperation": "retrieval_detail",
        "source_recuperation": "retrieval_source",
        "url_recuperation": "retrieval_url",
        "licence": "license",
        "fichier_texte": "text_file",
        "empreinte_sha256": "text_sha256",
        "caracteres": "text_chars",
        "recupere_le": "retrieved_at",
        "decide_le": "decided_at",
        "statut_screening": "screening_statut",
        "cree_le": "created_at",
        "mis_a_jour_le": "updated_at",
    }
    output: list[list] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        values = []
        for header in FULLTEXT_CSV_HEADERS:
            value = row.get(field_map.get(header, header))
            if value is None:
                value = ""
            elif isinstance(value, bool):
                value = "oui" if value else "non"
            values.append(value)
        output.append(values)
    return output


def _resolve_target(store, key) -> tuple[str, dict]:
    publications, reviews, records = _store_snapshot(store)
    context = cluster_context(publications, reviews)
    raw_key = str(key or "").strip()
    if not raw_key:
        raise FulltextError("clé de publication vide")
    canonical = context["key_to_canonical"].get(raw_key)
    if canonical is None and raw_key in context["clusters"]:
        canonical = raw_key
    if canonical is None:
        for record in records:
            item_key = str(record.get("item_key") or "")
            if item_key == raw_key:
                canonical = context["key_to_canonical"].get(item_key, item_key)
                break
    if canonical is None:
        raise FulltextError(f"publication introuvable pour le texte intégral : {raw_key}")
    if context["screening"].get(canonical) != "retenu":
        statut = context["screening"].get(canonical, "hors_corpus")
        raise FulltextError(
            f"publication non retenue au screening humain ({statut}) : {raw_key}"
        )
    return canonical, context


def decide_fulltext(
    store,
    key,
    status,
    *,
    motif: str = "",
    detail: str = "",
    note=None,
    now=None,
) -> dict:
    """Enregistre une décision humaine de texte intégral (jamais automatique)."""
    canonical_status = canonical_fulltext_status(status)
    motif_text = str(motif or "").strip()
    if canonical_status == "exclu":
        reason = canonical_exclusion_reason(motif_text, required=True)
    else:
        if motif_text:
            raise FulltextError(
                "un motif d'exclusion n'est accepté qu'avec le statut exclu"
            )
        reason = ""
    detail_clean = _clean(detail, 2000)
    if canonical_status != "exclu" and detail_clean:
        raise FulltextError(
            "un détail d'exclusion n'est accepté qu'avec le statut exclu"
        )
    if note is not None:
        note = _clean(note, 2000)
    canonical, _context = _resolve_target(store, key)
    return store.decide_fulltext_review(
        canonical,
        canonical_status,
        exclusion_reason=reason,
        exclusion_detail=detail_clean,
        note=note,
        now=now,
    )


def decide_fulltext_by_id(
    store,
    record_id,
    status,
    *,
    motif: str = "",
    detail: str = "",
    note=None,
    now=None,
) -> dict:
    record = (
        store.get_fulltext_review_by_id(record_id)
        if hasattr(store, "get_fulltext_review_by_id") else None
    )
    if record is None:
        raise FulltextError(f"fiche texte intégral introuvable : {record_id}")
    return decide_fulltext(
        store,
        record.get("item_key"),
        status,
        motif=motif,
        detail=detail,
        note=note,
        now=now,
    )


def _safe_slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    return (slug or "texte")[:60]


def _stamp(now=None) -> str:
    if now:
        return str(now)
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def retrieve_open_fulltexts(
    store,
    client,
    *,
    keys=None,
    limit=None,
    apply: bool = True,
    refresh: bool = False,
    now=None,
    out_dir=None,
) -> dict:
    """Récupère les textes ouverts autorisés pour les publications retenues.

    Seuls les textes Europe PMC PMC OA avec licence ouverte explicite sont
    téléchargés. La fonction ne produit que `a_evaluer` ou `non_recupere` et
    ne modifie jamais une décision humaine `inclus` ou `exclu`.
    """
    publications, reviews, records = _store_snapshot(store)
    context = cluster_context(publications, reviews)
    grouped = _records_by_cluster(records, context["key_to_canonical"])
    timestamp = _stamp(now)
    fulltext_dir = Path(out_dir) if out_dir else Path(store.path).parent / "fulltext"
    key_filter = {str(key).strip() for key in (keys or []) if str(key).strip()}
    candidates = list(context["retenues"])
    matched_keys: set[str] = set()
    if key_filter:
        selected: list[str] = []
        for canonical in candidates:
            members = context["clusters"].get(canonical) or []
            member_keys = {publication_key(pub) for pub in members}
            existing_keys = {str(rec.get("item_key") or "") for rec in grouped.get(canonical) or []}
            available = member_keys | existing_keys | {canonical}
            if available & key_filter:
                selected.append(canonical)
                matched_keys.update(available & key_filter)
        unmatched = sorted(key_filter - matched_keys)
        if unmatched:
            raise FulltextError(
                "clé(s) de publication introuvable(s) pour la récupération : "
                + ", ".join(unmatched)
            )
        candidates = selected
    counters = {
        "recherches": len(candidates),
        "tentatives": 0,
        "recuperes": 0,
        "non_recuperes": 0,
        "deja_traites": 0,
        "decisions_humaines_preservees": 0,
        "conserve_existant": 0,
    }
    details: list[dict] = []
    prepared: list[tuple[str, dict | None, dict, dict]] = []
    for canonical in candidates:
        existing = grouped.get(canonical) or []
        latest = max(
            existing,
            key=lambda item: (str(item.get("updated_at") or ""), int(item.get("id") or 0)),
        ) if existing else None
        pub = _representative_publication(context["clusters"].get(canonical))
        detail_base = {
            "item_key": canonical,
            "publication_key": publication_key(pub) if pub else "",
            "titre": str(pub.get("title") or ""),
            "pmcid": publication_pmcid(pub),
        }
        if latest is not None and str(latest.get("status") or "") in HUMAN_FULLTEXT_STATUSES:
            counters["decisions_humaines_preservees"] += 1
            details.append({
                **detail_base,
                "statut": str(latest.get("status") or ""),
                "resultat": "decision_humaine_preservee",
            })
            continue
        if latest is not None and not refresh:
            if str(latest.get("status") or "") == "non_recupere":
                counters["deja_traites"] += 1
                details.append({
                    **detail_base,
                    "statut": "non_recupere",
                    "resultat": "deja_traite",
                })
                continue
            if str(latest.get("status") or "") == "a_evaluer" and latest.get("text_file"):
                text_path = fulltext_dir / str(latest.get("text_file"))
                if text_path.is_file():
                    counters["deja_traites"] += 1
                    details.append({
                        **detail_base,
                        "statut": "a_evaluer",
                        "resultat": "deja_traite",
                    })
                    continue
        prepared.append((canonical, latest, pub, detail_base))
    if limit is not None and int(limit) > 0:
        prepared = prepared[: int(limit)]
    counters["tentatives"] = len(prepared)
    for canonical, latest, pub, detail_base in prepared:
        pmcid = publication_pmcid(pub)
        if not pmcid:
            for member in context["clusters"].get(canonical) or []:
                pmcid = publication_pmcid(member)
                if pmcid:
                    break
        if not pmcid:
            failure = "aucun PMCID PMC ouvert identifié"
            if apply:
                store.save_fulltext_retrieval(
                    canonical,
                    status="non_recupere",
                    retrieval_detail=failure,
                    now=timestamp,
                )
            counters["non_recuperes"] += 1
            details.append({
                **detail_base,
                "statut": "non_recupere",
                "resultat": "non_recupere",
                "detail": failure,
            })
            continue
        try:
            document = fetch_epmc_open_text(client, pmcid)
        except Exception as exc:  # noqa: BLE001 - panne ou licence refusée = non récupéré
            failure = _clean(f"{type(exc).__name__}: {exc}", 400)
            kept = False
            if latest is not None and str(latest.get("status") or "") == "a_evaluer" and latest.get("text_file"):
                if (fulltext_dir / str(latest.get("text_file"))).is_file():
                    kept = True
                    counters["conserve_existant"] += 1
            if apply and not kept:
                store.save_fulltext_retrieval(
                    canonical,
                    status="non_recupere",
                    retrieval_detail=failure,
                    now=timestamp,
                )
            counters["non_recuperes"] += 1
            details.append({
                **detail_base,
                "statut": "a_evaluer" if kept else "non_recupere",
                "resultat": "conserve_existant" if kept else "non_recupere",
                "detail": failure,
            })
            continue
        filename = f"{_safe_slug(canonical)}_{document['sha256'][:12]}.txt"
        if apply:
            fulltext_dir.mkdir(parents=True, exist_ok=True)
            (fulltext_dir / filename).write_text(document["text"], encoding="utf-8")
            store.save_fulltext_retrieval(
                canonical,
                status="a_evaluer",
                retrieval_source=document["source"],
                retrieval_url=document["source_url"],
                license=document["license"],
                text_file=filename,
                text_sha256=document["sha256"],
                text_chars=document["chars"],
                retrieved_at=timestamp,
                now=timestamp,
            )
        counters["recuperes"] += 1
        details.append({
            **detail_base,
            "statut": "a_evaluer",
            "resultat": "recupere",
            "source": document["source"],
            "licence": document["license"],
            "fichier": filename if apply else "",
            "caracteres": document["chars"],
            "empreinte_sha256": document["sha256"],
        })
    warnings = [
        "La récupération ne s'applique qu'aux publications retenues au screening humain.",
        "Seuls les textes ouverts avec licence explicite (Europe PMC PMC OA) sont "
        "téléchargés ; aucun contournement de paywall ni scraping éditeur.",
        "La récupération ne décide jamais l'inclusion : elle s'arrête au statut "
        "a_evaluer ou non_recupere et ne modifie jamais un statut humain inclus ou exclu.",
    ]
    if not context["retenues"]:
        warnings.append(
            "Aucune publication retenue au screening humain : aucune récupération à lancer."
        )
    if not apply:
        warnings.append(
            "Simulation : aucun fichier ni statut n'a été écrit ; les compteurs "
            "décrivent ce qui serait fait."
        )
    payload = {
        "ok": True,
        "simulation": not apply,
        "dossier_textes": str(fulltext_dir) if apply else "",
        **counters,
        "details": details,
        "avertissements": warnings,
    }
    if hasattr(store, "fulltext_counts"):
        payload["compteurs"] = store.fulltext_counts()
    return payload
