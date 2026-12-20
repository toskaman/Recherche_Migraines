"""Exports pour revue systématique : RIS, BibTeX, CSV ASReview et comptage PRISMA.

Les fichiers bibliographiques servent au tri humain en aveugle : une seule
fiche par grappe d'identité (doublons retirés), sans qualification automatique,
sans statut de relecture, sans note et sans décision d'inclusion. Le comptage
PRISMA ne compte que les décisions humaines (`retenu`/`ecarte` au screening,
`inclus`/`exclu` avec motif au texte intégral) ; les classes automatiques et la
récupération ouverte ne servent jamais à inclure ou exclure.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone

from .fulltext import cluster_context, fulltext_status_label, summarize_fulltext
from .identity import compute_identity, normalize_doi, publication_key
from .search_log import (
    SCOPE_LABELS,
    SCOPE_PUBLICATION,
    SOURCE_LABELS,
    build_journal_report,
)

REVIEW_EXPORT_WARNING = (
    "Exports bibliographiques pour un tri humain en aveugle, avec une seule fiche "
    "par grappe d'identité (doublons retirés). Aucune décision d'inclusion ou "
    "d'exclusion n'est automatisée : les classes automatiques, les statuts de "
    "relecture et les notes internes ne figurent pas dans les fichiers RIS, "
    "BibTeX et ASReview."
)
ASREVIEW_HEADERS = (
    "id", "title", "abstract", "authors", "year", "journal", "doi", "url",
)
PRISMA_SCOPE = (
    "publications scientifiques du corpus local (les essais et la veille "
    "française ne sont pas comptés dans ce flux)"
)


def _clean_line(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _authors(pub: dict) -> list[str]:
    raw = pub.get("authors") or []
    if isinstance(raw, str):
        candidates = [part for part in raw.split(";") if part.strip()]
    elif isinstance(raw, (list, tuple)):
        candidates = list(raw)
    else:
        candidates = []
    names: list[str] = []
    for author in candidates:
        cleaned = _clean_line(author)
        if cleaned and cleaned not in names:
            names.append(cleaned)
    return names


def _year_text(pub: dict) -> str:
    value = pub.get("year")
    if value in (None, ""):
        return ""
    text = _clean_line(value)
    return text if re.fullmatch(r"(19|20)\d{2}", text) else ""


def _url_text(pub: dict, doi: str) -> str:
    url = _clean_line(pub.get("url"))
    if url:
        return url
    return f"https://doi.org/{doi}" if doi else ""


def _is_preprint_record(pub: dict) -> bool:
    tags = {str(tag).lower() for tag in (pub.get("tags") or [])}
    doi = normalize_doi(pub.get("doi") or "")
    source_id = str(pub.get("source_id") or "")
    return (
        "preprint" in tags
        or "préprint" in tags
        or source_id.startswith("PPR")
        or doi.startswith(("10.1101/", "10.21203/", "10.31219/"))
    )


def select_unique_publications(publications) -> list[dict]:
    """Retient une fiche par grappe d'identité, la plus complète à égalité."""
    pubs = [pub for pub in (publications or []) if isinstance(pub, dict)]
    if not pubs:
        return []
    identity = compute_identity(pubs, [])
    links = {
        str(link.get("entity_key")): str(link.get("canonical_key"))
        for link in identity.get("links") or []
        if link.get("entity_type") == "publication"
        and link.get("entity_key") and link.get("canonical_key")
    }
    groups: dict[str, list[tuple[int, dict]]] = {}
    for index, pub in enumerate(pubs):
        canonical = links.get(publication_key(pub)) or f"publication:{index}"
        groups.setdefault(canonical, []).append((index, pub))

    def completeness(pub: dict) -> tuple[int, ...]:
        doi = normalize_doi(pub.get("doi") or "")
        return (
            0 if _is_preprint_record(pub) else 1,
            1 if doi and not doi.startswith(("10.1101/", "10.21203/", "10.31219/")) else 0,
            len(_clean_line(pub.get("abstract"))),
            len(_authors(pub)),
            1 if _clean_line(pub.get("journal")) else 0,
            1 if _year_text(pub) else 0,
            1 if _clean_line(pub.get("url")) else 0,
        )

    chosen: list[tuple[int, dict]] = []
    for members in groups.values():
        best_index, best_pub = max(members, key=lambda item: (completeness(item[1]), -item[0]))
        chosen.append((best_index, best_pub))
    chosen.sort(key=lambda item: item[0])
    return [pub for _index, pub in chosen]


def _split_last_initials(name: str) -> tuple[str, str] | None:
    value = _clean_line(name)
    if not value or "," in value or " " not in value:
        return None
    last, token = value.rsplit(" ", 1)
    stem = token.replace(".", "")
    if 1 <= len(stem) <= 4 and all(char.isupper() for char in stem):
        return last.strip(), token
    return None


def _ris_author(name: str) -> str:
    value = _clean_line(name)
    split = _split_last_initials(value)
    return f"{split[0]}, {split[1]}" if split else value


def build_ris(publications) -> str:
    """Construit un fichier RIS (Zotero, Rayyan) sans décision interne."""
    records: list[str] = []
    for pub in publications or []:
        if not isinstance(pub, dict):
            continue
        title = _clean_line(pub.get("title")) or "(sans titre)"
        lines = ["TY  - JOUR", f"TI  - {title}"]
        for author in _authors(pub):
            lines.append(f"AU  - {_ris_author(author)}")
        year = _year_text(pub)
        if year:
            lines.append(f"PY  - {year}")
        journal = _clean_line(pub.get("journal"))
        if journal:
            # JO est lu par Rayyan ; JF donne le titre de revue dans Zotero.
            lines.append(f"JO  - {journal}")
            lines.append(f"JF  - {journal}")
        doi = normalize_doi(pub.get("doi") or "")
        if doi:
            lines.append(f"DO  - {doi}")
        url = _url_text(pub, doi)
        if url:
            lines.append(f"UR  - {url}")
        abstract = _clean_line(pub.get("abstract"))
        if abstract:
            lines.append(f"AB  - {abstract}")
        lines.append(f"ID  - {publication_key(pub)}")
        source = _clean_line(pub.get("source"))
        if source:
            lines.append(f"DB  - {source}")
        lines.append("ER  - ")
        records.append("\r\n".join(lines))
    return "\r\n\r\n".join(records) + ("\r\n" if records else "")


def _bibtex_escape(value) -> str:
    text = _clean_line(value)
    replacements = {
        "\\": r"\textbackslash{}",
        "{": r"\{",
        "}": r"\}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in text)


def _bibtex_verbatim(value) -> str:
    """Valeur DOI/URL gardée brute (Zotero lit l'URL brute), accolades neutralisées."""
    return _clean_line(value).replace("\\", "").replace("{", "%7B").replace("}", "%7D")


def _bibtex_author(name: str) -> str:
    value = _clean_line(name)
    if not value:
        return ""
    if "," in value:
        return _bibtex_escape(value)
    split = _split_last_initials(value)
    if split:
        return _bibtex_escape(f"{split[0]}, {split[1]}")
    if " " in value:
        # Nom collectif : accolades pour éviter le découpage prénom/nom.
        return "{" + _bibtex_escape(value) + "}"
    return _bibtex_escape(value)


def _bibtex_key(pub: dict, index: int, used: set[str]) -> str:
    source = _clean_line(pub.get("source") or "pub")
    source_id = _clean_line(pub.get("source_id") or str(index))
    raw = re.sub(r"[^A-Za-z0-9]+", "_", f"{source}_{source_id}").strip("_")
    base = ("pub_" + raw) if raw else f"pub_{index}"
    candidate = base[:80]
    suffix = 2
    while candidate in used:
        candidate = f"{base[:72]}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def build_bibtex(publications) -> str:
    """Construit un fichier BibTeX (Zotero, LaTeX) sans décision interne."""
    entries: list[str] = []
    used_keys: set[str] = set()
    for index, pub in enumerate(publications or [], 1):
        if not isinstance(pub, dict):
            continue
        key = _bibtex_key(pub, index, used_keys)
        title = _clean_line(pub.get("title")) or "(sans titre)"
        fields: list[tuple[str, str]] = [("title", _bibtex_escape(title))]
        authors = [_bibtex_author(name) for name in _authors(pub)]
        authors = [name for name in authors if name]
        if authors:
            fields.append(("author", " and ".join(authors)))
        journal = _clean_line(pub.get("journal"))
        if journal:
            fields.append(("journal", _bibtex_escape(journal)))
        year = _year_text(pub)
        if year:
            fields.append(("year", year))
        doi = normalize_doi(pub.get("doi") or "")
        if doi:
            fields.append(("doi", _bibtex_verbatim(doi)))
        url = _url_text(pub, doi)
        if url:
            fields.append(("url", _bibtex_verbatim(url)))
        abstract = _clean_line(pub.get("abstract"))
        if abstract:
            fields.append(("abstract", _bibtex_escape(abstract)))
        body = ",\n".join(f"  {name} = {{{value}}}" for name, value in fields)
        entries.append(f"@article{{{key},\n{body}\n}}")
    return "\n\n".join(entries) + ("\n" if entries else "")


def build_asreview_csv(publications) -> str:
    """CSV à virgules pour ASReview : métadonnées bibliographiques, sans étiquette."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(ASREVIEW_HEADERS)
    for pub in publications or []:
        if not isinstance(pub, dict):
            continue
        title = _clean_line(pub.get("title")) or "(sans titre)"
        doi = normalize_doi(pub.get("doi") or "")
        writer.writerow([
            publication_key(pub),
            title,
            _clean_line(pub.get("abstract")),
            ";".join(_authors(pub)),
            _year_text(pub),
            _clean_line(pub.get("journal")),
            doi,
            _url_text(pub, doi),
        ])
    return buffer.getvalue()


def build_prisma_counts(
    store=None,
    *,
    publications=None,
    review_items=None,
    search_log_entries=None,
    fulltext_reviews=None,
    generated_at: str | None = None,
) -> dict:
    """Compte les étapes PRISMA à partir des publications et des décisions humaines.

    Les doublons sont regroupés par identité (DOI, PMID, PMCID, titre) avant le
    comptage. Seuls les statuts humains `retenu` et `ecarte` sont comptés ; le
    statut `a_verifier`, l'absence de fiche et les classes automatiques restent
    en attente. Un conflit (même grappe avec `retenu` et `ecarte`) n'est jamais
    tranché automatiquement.
    """
    if publications is None:
        publications = (
            store.list_publications()
            if store is not None and hasattr(store, "list_publications") else []
        )
    pubs = [pub for pub in (publications or []) if isinstance(pub, dict)]
    if review_items is None:
        review_items = (
            store.list_review_items(limit=None)
            if store is not None and hasattr(store, "list_review_items") else []
        )
    reviews = [item for item in (review_items or []) if isinstance(item, dict)]
    if fulltext_reviews is None:
        lister_ft = getattr(store, "list_fulltext_reviews", None) if store is not None else None
        if callable(lister_ft):
            try:
                fulltext_reviews = lister_ft()
            except Exception:  # noqa: BLE001
                fulltext_reviews = []
        else:
            fulltext_reviews = []
    fulltext_records = [
        record for record in (fulltext_reviews or []) if isinstance(record, dict)
    ]
    context = cluster_context(pubs, reviews)
    key_to_canonical = context["key_to_canonical"]
    canonical_keys = sorted(context["clusters"])
    screening_par_grappe = context["screening"]
    screened = len(canonical_keys)
    identified = len(pubs)
    duplicates_removed = max(0, identified - screened)

    status_counts = {"a_verifier": 0, "retenu": 0, "ecarte": 0}
    reviewed_clusters: set[str] = set()
    unmatched_items = 0
    for item in reviews:
        if str(item.get("kind") or "") != "publication":
            continue
        key = str(item.get("item_key") or "").strip()
        if not key:
            continue
        canonical = key_to_canonical.get(key)
        if canonical is None:
            unmatched_items += 1
            continue
        reviewed_clusters.add(canonical)
        status = str(item.get("status") or "a_verifier")
        status_counts[status] = status_counts.get(status, 0) + 1

    retained = sum(1 for value in screening_par_grappe.values() if value == "retenu")
    excluded = sum(1 for value in screening_par_grappe.values() if value == "ecarte")
    conflicts = sum(1 for value in screening_par_grappe.values() if value == "conflit")
    pending = sum(1 for value in screening_par_grappe.values() if value == "en_attente")
    fulltext_report = summarize_fulltext(
        key_to_canonical, canonical_keys, screening_par_grappe, fulltext_records
    )

    if search_log_entries is None:
        lister = getattr(store, "list_search_log", None) if store is not None else None
        if callable(lister):
            try:
                search_log_entries = lister(chronological=True)
            except Exception:  # noqa: BLE001
                search_log_entries = []
        else:
            search_log_entries = []
    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    flow = {
        "identifies": identified,
        "doublons_exclus": duplicates_removed,
        "exclus_par_automatisation": 0,
        "screenes": screened,
        "exclus_screening_humain": excluded,
        "retenus_humain": retained,
        "en_attente_screening_humain": pending,
        "conflits_humains": conflicts,
        "rapports_recherches": fulltext_report["rapports_recherches"],
        "rapports_non_recuperes": fulltext_report["non_recuperes"],
        "rapports_a_evaluer": fulltext_report["a_evaluer"],
        "rapports_en_attente_recuperation": fulltext_report["en_attente_recuperation"],
        "rapports_evalues": fulltext_report["rapports_evalues"],
        "rapports_exclus_plein_texte": fulltext_report["exclus"],
        "etudes_incluses_humain": fulltext_report["inclus"],
        "conflits_plein_texte": fulltext_report["conflits"],
        "motifs_exclusion_plein_texte": fulltext_report["motifs_par_code"],
    }
    journal_report = build_journal_report(search_log_entries, flow)
    warnings = [
        "Aucune inclusion ou exclusion automatique : seuls les statuts humains "
        "`retenu` et `ecarte` au screening, puis `inclus` et `exclu` au texte "
        "intégral, sont comptés.",
        "Un conflit (même grappe avec des décisions humaines opposées) reste en "
        "attente ; aucune décision n'est tranchée automatiquement.",
        "Les étapes de récupération et d'évaluation du texte intégral sont "
        "comptées ; l'inclusion finale et l'exclusion avec motif sont des décisions "
        "humaines explicites, jamais automatisées.",
        "La récupération automatique ne lit que des textes ouverts avec licence "
        "explicite (Europe PMC PMC OA) et ne modifie jamais un statut humain "
        "`inclus` ou `exclu`.",
    ]
    for warning in [
        *(journal_report.get("avertissements") or []),
        *(fulltext_report.get("avertissements") or []),
    ]:
        if warning not in warnings:
            warnings.append(warning)
    return {
        "version": "PRISMA 2020 — comptage local adapté",
        "genere_le": stamp,
        "perimetre": PRISMA_SCOPE,
        "principe": REVIEW_EXPORT_WARNING,
        "flux": flow,
        "prisma_2020": {
            "identification": {
                "records_identified_from_databases": identified,
                "records_identified_from_registers": 0,
                "duplicate_records_removed": duplicates_removed,
                "records_marked_ineligible_by_automation_tools": 0,
                "records_removed_for_other_reasons": 0,
            },
            "screening": {
                "records_screened": screened,
                "records_excluded_by_human": excluded,
                "records_pending_human_decision": pending,
                "human_decision_conflicts": conflicts,
                "records_retained_by_human": retained,
                "reports_sought_for_retrieval": fulltext_report["rapports_recherches"],
                "reports_not_retrieved": fulltext_report["non_recuperes"],
                "reports_assessed_for_eligibility": fulltext_report["rapports_evalues"],
                "reports_excluded": fulltext_report["exclus"],
                "reports_excluded_with_reasons": fulltext_report["motifs_exclusion"],
                "reports_retrieval_pending": fulltext_report["en_attente_recuperation"],
                "reports_assessment_pending": fulltext_report["a_evaluer"],
                "reports_fulltext_conflicts": fulltext_report["conflits"],
            },
            "included": {
                "records_retained_by_human": fulltext_report["inclus"],
                "studies_included_by_human_decision": fulltext_report["inclus"],
                "reports_of_included_studies": fulltext_report["inclus"],
            },
            "etapes_non_suivies": [],
        },
        "decisions_humaines": {
            "source": "review_items (kind=publication, statut humain uniquement)",
            "statuts_par_fiche": status_counts,
            "publications_avec_fiche_relecture": len(reviewed_clusters),
            "publications_sans_fiche_relecture": max(0, screened - len(reviewed_clusters)),
            "fiches_hors_corpus": unmatched_items,
        },
        "journal_recherche": journal_report,
        "texte_integral": fulltext_report,
        "avertissements": warnings,
    }


def _journal_cell(value, limit: int = 70) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip() or "—"
    text = text.replace("|", "\\|")
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def format_prisma_lines(counts: dict) -> list[str]:
    """Lignes markdown du comptage PRISMA et du journal pour le rapport (sans None)."""
    if not isinstance(counts, dict):
        return []
    flow = counts.get("flux") or {}
    if not flow:
        return []
    lines = [
        "### Comptage PRISMA (tri humain)",
        "",
        "| Étape PRISMA | Nombre |",
        "| --- | ---: |",
        f"| Enregistrements identifiés | {int(flow.get('identifies') or 0)} |",
        f"| Doublons exclus | {int(flow.get('doublons_exclus') or 0)} |",
        f"| Exclus par outil automatique | {int(flow.get('exclus_par_automatisation') or 0)} |",
        f"| Enregistrements screenés | {int(flow.get('screenes') or 0)} |",
        f"| Exclus au screening (décision humaine) | {int(flow.get('exclus_screening_humain') or 0)} |",
        f"| En attente de décision humaine | {int(flow.get('en_attente_screening_humain') or 0)} |",
        f"| Conflits de décisions humaines | {int(flow.get('conflits_humains') or 0)} |",
        f"| Retenus au screening (décision humaine) | {int(flow.get('retenus_humain') or 0)} |",
        f"| Rapports recherchés pour récupération | {int(flow.get('rapports_recherches') or 0)} |",
        f"| Rapports non récupérés | {int(flow.get('rapports_non_recuperes') or 0)} |",
        f"| Rapports en attente de récupération | {int(flow.get('rapports_en_attente_recuperation') or 0)} |",
        f"| Rapports récupérés à évaluer | {int(flow.get('rapports_a_evaluer') or 0)} |",
        f"| Rapports évalués pour éligibilité (décision humaine) | {int(flow.get('rapports_evalues') or 0)} |",
        f"| Rapports exclus après texte intégral (décision humaine) | {int(flow.get('rapports_exclus_plein_texte') or 0)} |",
        f"| Conflits de décisions au texte intégral | {int(flow.get('conflits_plein_texte') or 0)} |",
        f"| Inclus après texte intégral (décision humaine) | {int(flow.get('etudes_incluses_humain') or 0)} |",
        "",
        "Seuls les statuts humains `retenu` et `ecarte` au screening, puis `inclus` "
        "et `exclu` avec motif au texte intégral, sont comptés ; les classes "
        "automatiques (`pertinent`, `animal`, `preprint`, etc.) ne décident jamais "
        "l'inclusion ou l'exclusion. La récupération des textes ouverts (licence "
        "explicite) ne produit que `a_evaluer` ou `non_recupere` : elle ne modifie "
        "jamais une décision humaine `inclus` ou `exclu`.",
        "",
        "Exports pour tri humain en aveugle : `articles.ris`, `articles.bib`, "
        "`asreview.csv` ; comptage : `prisma.json` ; journal : "
        "`journal_recherche.csv/json` ; étape texte intégral : "
        "`texte_integral.csv/json`.",
        "",
    ]
    fulltext_block = counts.get("texte_integral") or {}
    motifs = fulltext_block.get("motifs_exclusion") or []
    if motifs:
        lines.extend([
            "| Motif d'exclusion (texte intégral) | Nombre |",
            "| --- | ---: |",
        ])
        for item in motifs:
            label = str(item.get("libelle") or item.get("motif") or "").replace("|", "\\|")
            lines.append(f"| {label} | {int(item.get('nombre') or 0)} |")
        lines.append("")
    else:
        lines.extend(["Aucun motif d'exclusion au texte intégral enregistré.", ""])
    statuts_ft = fulltext_block.get("statuts") or {}
    if statuts_ft:
        status_line = "; ".join(
            f"{fulltext_status_label(status)} : {int(count or 0)}"
            for status, count in statuts_ft.items()
        )
        lines.extend([f"- **Statuts texte intégral** : {status_line}.", ""])
    journal = counts.get("journal_recherche")
    if isinstance(journal, dict):
        totals = journal.get("totaux") or {}
        rappro = journal.get("rapprochement") or {}
        lines.extend([
            "### Journal de recherche (requêtes API)",
            "",
            (
                f"- **Requêtes** : {int(totals.get('requetes') or 0)} ; "
                f"résultats {int(totals.get('resultats') or 0)}, "
                f"filtrés {int(totals.get('filtres') or 0)}, "
                f"retenus {int(totals.get('retenus') or 0)}, "
                f"nouveaux {int(totals.get('nouveaux') or 0)}, "
                f"doublons {int(totals.get('doublons') or 0)}, "
                f"erreurs {int(totals.get('erreurs') or 0)}."
            ),
            (
                "- **Rapprochement PRISMA (publications)** : "
                f"{rappro.get('message') or 'non disponible'} "
                f"(statut : `{rappro.get('statut') or 'inconnu'}`)."
            ),
            "",
        ])
        recent = journal.get("dernieres_requetes") or []
        if recent:
            lines.extend([
                "| Date | Source | Périmètre | Requête | Résultats | Filtrés | Nouveaux | Doublons |",
                "| --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
            ])
            for entry in recent:
                source = str(entry.get("source") or "")
                scope = str(entry.get("perimetre") or SCOPE_PUBLICATION)
                date_label = str(entry.get("searched_at") or "")[:19].replace("T", " ")
                query = _journal_cell(entry.get("requete"), 70)
                if entry.get("erreur"):
                    query += f" — erreur : {_journal_cell(entry.get('erreur'), 45)}"
                lines.append(
                    "| " + " | ".join([
                        date_label or "—",
                        _journal_cell(SOURCE_LABELS.get(source, source), 30),
                        _journal_cell(SCOPE_LABELS.get(scope, scope), 24),
                        query,
                        str(int(entry.get("resultats") or 0)),
                        str(int(entry.get("filtres") or 0)),
                        str(int(entry.get("nouveaux") or 0)),
                        str(int(entry.get("doublons") or 0)),
                    ]) + " |"
                )
            total_entries = int(journal.get("entrees") or 0)
            if total_entries > len(recent):
                lines.append("")
                lines.append(
                    f"- … {total_entries - len(recent)} autre(s) requête(s) dans "
                    "`journal_recherche.csv/json` et `python swarm.py journal-recherche`."
                )
            lines.append("")
        for warning in journal.get("avertissements") or []:
            lines.append(f"- {warning}")
        if journal.get("avertissements"):
            lines.append("")
    return lines
