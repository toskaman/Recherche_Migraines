"""Journal de recherche reproductible et rapprochement avec le comptage PRISMA.

Chaque requête API du scout est enregistrée avec sa source, sa requête, sa date,
ses compteurs (résultats, filtrés, retenus, nouveaux, doublons), ses paramètres
effectifs et son erreur éventuelle. Les doublons sont comptés par identité (DOI,
PMID, PMCID, NCT, EudraCT, titre ou clé source) contre le corpus présent avant le
cycle et contre les résultats déjà vus dans le cycle.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from .identity import identity_markers

SCOPE_PUBLICATION = "publication"
SCOPE_TRIAL = "essai"
SCOPE_FRANCE_TRIAL = "essai_france"
SCOPES = (SCOPE_PUBLICATION, SCOPE_TRIAL, SCOPE_FRANCE_TRIAL)

SCOPE_LABELS = {
    SCOPE_PUBLICATION: "Publications",
    SCOPE_TRIAL: "Essais cliniques",
    SCOPE_FRANCE_TRIAL: "Essais France (veille)",
}

SOURCE_LABELS = {
    "pubmed": "PubMed",
    "openalex": "OpenAlex",
    "europepmc": "Europe PMC (préprints)",
    "ctgov": "ClinicalTrials.gov",
    "ctis": "CTIS",
    "ictrp": "ICTRP (OMS)",
    "ctgov_france": "ClinicalTrials.gov (essais France)",
}

SOURCE_SCOPES = {
    "pubmed": SCOPE_PUBLICATION,
    "openalex": SCOPE_PUBLICATION,
    "europepmc": SCOPE_PUBLICATION,
    "ctgov": SCOPE_TRIAL,
    "ctis": SCOPE_TRIAL,
    "ictrp": SCOPE_TRIAL,
    "ctgov_france": SCOPE_FRANCE_TRIAL,
}

SOURCE_ORDER = (
    "pubmed", "openalex", "europepmc", "ctgov", "ctis", "ictrp", "ctgov_france",
)

SCOPE_METHODS = {
    SCOPE_PUBLICATION: "list_publications",
    SCOPE_TRIAL: "list_trials",
    SCOPE_FRANCE_TRIAL: "list_france_trials",
}

JOURNAL_PRINCIPLE = (
    "Le journal trace chaque requête API du scout (source, requête, date, "
    "résultats, filtrés, nouveaux, doublons, paramètres). Les doublons incluent "
    "les recoupements entre requêtes, les répétitions d'un même cycle et les "
    "notices déjà présentes dans le corpus. Ils ne sont pas identiques aux "
    "doublons exclus du flux PRISMA, qui regroupe les notices du corpus par identité."
)

JOURNAL_CSV_HEADERS = [
    "id", "cycle", "date", "source", "perimetre", "requete", "resultats",
    "filtres", "retenus", "nouveaux", "doublons", "doublons_corpus",
    "doublons_cycle", "erreur", "details",
]

_EMPTY_TOTALS = {
    "requetes": 0,
    "resultats": 0,
    "filtres": 0,
    "retenus": 0,
    "nouveaux": 0,
    "doublons": 0,
    "doublons_corpus": 0,
    "doublons_cycle": 0,
    "erreurs": 0,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _count(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _scope_for(source: str, scope=None) -> str:
    value = str(scope or SOURCE_SCOPES.get(source, SCOPE_PUBLICATION)).strip().lower()
    return value if value in SCOPES else SOURCE_SCOPES.get(source, SCOPE_PUBLICATION)


def normalize_search_entry(raw, *, run_id=None, default_time=None) -> dict | None:
    """Normalise une entrée de journal ; retourne None si source ou requête manque."""
    if not isinstance(raw, dict):
        return None
    source = str(raw.get("source") or "").strip().lower()
    query = str(raw.get("query") or "").strip()
    if not source or not query:
        return None
    scope = _scope_for(source, raw.get("scope"))
    results = _count(raw.get("results_count"))
    filtered = _count(raw.get("filtered_count"))
    retained = (
        _count(raw.get("retained_count"))
        if raw.get("retained_count") is not None
        else max(0, results - filtered)
    )
    duplicates = _count(raw.get("duplicate_count"))
    new_count = (
        _count(raw.get("new_count"))
        if raw.get("new_count") is not None
        else max(0, retained - duplicates)
    )
    error = str(raw.get("error") or "").strip()
    searched_at = str(raw.get("searched_at") or default_time or _now()).strip() or _now()
    entry_run = run_id if run_id is not None else raw.get("run_id")
    try:
        entry_run = int(entry_run) if entry_run is not None and str(entry_run).strip() != "" else None
    except (TypeError, ValueError):
        entry_run = None
    details = raw.get("details")
    if isinstance(details, str):
        try:
            parsed = json.loads(details) if details.strip() else {}
            details = parsed if isinstance(parsed, dict) else {}
        except (TypeError, json.JSONDecodeError):
            details = {}
    elif not isinstance(details, dict):
        details = {}
    return {
        "run_id": entry_run,
        "searched_at": searched_at,
        "source": source,
        "query": query,
        "scope": scope,
        "results_count": results,
        "filtered_count": filtered,
        "retained_count": retained,
        "new_count": new_count,
        "duplicate_count": duplicates,
        "error": error,
        "details": details,
    }


def _marker_token(kind: str, value: str) -> str:
    return hashlib.sha1(f"{kind}\0{value}".encode("utf-8")).hexdigest()[:16]


def _entity_markers(scope: str, item: dict) -> set[str]:
    entity = "publication" if scope == SCOPE_PUBLICATION else "essai"
    return {
        _marker_token(kind, str(value))
        for _entity, kind, value in identity_markers(entity, item)
    }


def _scope_rows(store, scope: str) -> list[dict]:
    if store is None:
        return []
    lister = getattr(store, SCOPE_METHODS.get(scope, ""), None)
    if not callable(lister):
        return []
    try:
        rows = lister() or []
    except Exception:  # noqa: BLE001
        return []
    return [row for row in rows if isinstance(row, dict)]


def corpus_markers(store) -> dict[str, set[str]]:
    """Marqueurs d'identité du corpus déjà présent avant le cycle."""
    return {
        scope: {
            token
            for row in _scope_rows(store, scope)
            for token in _entity_markers(scope, row)
        }
        for scope in SCOPES
    }


def baseline_for_resumed_run(store, previous_entries) -> dict[str, set[str]]:
    """Corpus de référence d'un cycle déjà journalisé (reprise idempotente).

    Les identités nouvelles enregistrées lors d'une première exécution du même
    cycle sont retirées du corpus courant, avec les notices de la même grappe,
    pour ne pas les reclasser en doublons de corpus.
    """
    exclude: dict[str, set[str]] = {scope: set() for scope in SCOPES}
    for entry in previous_entries or []:
        if not isinstance(entry, dict):
            continue
        scope = _scope_for(str(entry.get("source") or ""), entry.get("scope"))
        tokens = _entry_details(entry).get("_marqueurs_nouveaux")
        if isinstance(tokens, list):
            exclude[scope].update(str(token) for token in tokens if token)
    baseline: dict[str, set[str]] = {}
    for scope in SCOPES:
        row_sets = [_entity_markers(scope, row) for row in _scope_rows(store, scope)]
        all_tokens: set[str] = set().union(*row_sets) if row_sets else set()
        excluded = set(exclude[scope])
        changed = bool(excluded)
        while changed:
            changed = False
            for markers in row_sets:
                if markers and markers & excluded and not markers <= excluded:
                    excluded.update(markers)
                    changed = True
        baseline[scope] = all_tokens - excluded
    return baseline


def build_search_log_entries(
    observations,
    store=None,
    *,
    run_id=None,
    now=None,
    baseline=None,
) -> list[dict]:
    """Transforme les observations du scout en entrées de journal comptées."""
    stamp = str(now or _now())
    base = baseline if isinstance(baseline, dict) else corpus_markers(store)
    baseline_by_scope = {scope: set(base.get(scope) or set()) for scope in SCOPES}
    cycle_seen: dict[str, set[str]] = {scope: set() for scope in SCOPES}
    entries: list[dict] = []
    for obs in observations or []:
        if not isinstance(obs, dict):
            continue
        source = str(obs.get("source") or "").strip().lower()
        query = str(obs.get("query") or "").strip()
        if not source or not query:
            continue
        scope = _scope_for(source, obs.get("scope"))
        error = str(obs.get("error") or "").strip()
        results = _count(obs.get("results_count"))
        filtered = _count(obs.get("filtered_count"))
        kept = list(obs.get("kept") or []) if not error else []
        retained = len(kept) if "kept" in obs else max(0, results - filtered)
        new_count = duplicates = dup_corpus = dup_cycle = 0
        new_markers: set[str] = set()
        for item in kept:
            if not isinstance(item, dict):
                continue
            markers = _entity_markers(scope, item)
            if markers & baseline_by_scope[scope]:
                duplicates += 1
                dup_corpus += 1
            elif markers & cycle_seen[scope]:
                duplicates += 1
                dup_cycle += 1
            else:
                new_count += 1
                new_markers.update(markers)
            cycle_seen[scope].update(markers)
        if not error and kept and retained != len(kept):
            retained = len(kept)
        details = dict(obs.get("details") or {})
        if dup_corpus:
            details["doublons_corpus"] = dup_corpus
        if dup_cycle:
            details["doublons_cycle"] = dup_cycle
        if new_markers:
            details["_marqueurs_nouveaux"] = sorted(new_markers)
        entries.append({
            "run_id": int(run_id) if run_id is not None else None,
            "searched_at": stamp,
            "source": source,
            "query": query,
            "scope": scope,
            "results_count": results,
            "filtered_count": filtered,
            "retained_count": retained,
            "new_count": new_count,
            "duplicate_count": duplicates,
            "error": error,
            "details": details,
        })
    return entries


def _entry_details(entry: dict) -> dict:
    details = entry.get("details")
    if isinstance(details, dict):
        return details
    if isinstance(details, str) and details.strip():
        try:
            parsed = json.loads(details)
            return parsed if isinstance(parsed, dict) else {}
        except (TypeError, json.JSONDecodeError):
            return {}
    return {}


def public_entry_details(entry: dict) -> dict:
    """Détails publics d'une entrée (sans les empreintes internes de reprise)."""
    return {
        key: value for key, value in _entry_details(entry).items()
        if not str(key).startswith("_")
    }


def public_search_entry(entry: dict) -> dict:
    item = dict(entry)
    item["details"] = public_entry_details(entry)
    return item


def _accumulate(bucket: dict, entry: dict) -> None:
    details = _entry_details(entry)
    bucket["requetes"] += 1
    bucket["resultats"] += _count(entry.get("results_count"))
    bucket["filtres"] += _count(entry.get("filtered_count"))
    bucket["retenus"] += _count(entry.get("retained_count"))
    bucket["nouveaux"] += _count(entry.get("new_count"))
    bucket["doublons"] += _count(entry.get("duplicate_count"))
    bucket["doublons_corpus"] += _count(details.get("doublons_corpus"))
    bucket["doublons_cycle"] += _count(details.get("doublons_cycle"))
    if str(entry.get("error") or "").strip():
        bucket["erreurs"] += 1


def summarize_search_log(entries) -> dict:
    """Compteurs agrégés du journal (tous périmètres, par source et périmètre)."""
    totals = dict(_EMPTY_TOTALS)
    by_source: dict[str, dict] = {}
    by_scope: dict[str, dict] = {}
    ordered = sorted(
        [entry for entry in (entries or []) if isinstance(entry, dict)],
        key=lambda entry: (str(entry.get("searched_at") or ""), int(entry.get("id") or 0)),
    )
    for entry in ordered:
        source = str(entry.get("source") or "?")
        scope = _scope_for(source, entry.get("scope"))
        if source not in by_source:
            by_source[source] = {
                **_EMPTY_TOTALS, "source": source,
                "libelle": SOURCE_LABELS.get(source, source),
            }
        if scope not in by_scope:
            by_scope[scope] = {
                **_EMPTY_TOTALS, "perimetre": scope,
                "libelle": SCOPE_LABELS.get(scope, scope),
            }
        _accumulate(totals, entry)
        _accumulate(by_source[source], entry)
        _accumulate(by_scope[scope], entry)
    cycle_ids = []
    for entry in ordered:
        value = entry.get("run_id")
        try:
            if value is not None and str(value).strip() != "":
                cycle_ids.append(int(value))
        except (TypeError, ValueError):
            continue
    return {
        "total": totals["requetes"],
        "totaux": totals,
        "par_source": by_source,
        "par_perimetre": by_scope,
        "debut": str(ordered[0].get("searched_at") or "") if ordered else "",
        "fin": str(ordered[-1].get("searched_at") or "") if ordered else "",
        "cycles": sorted(set(cycle_ids)),
    }


def counts_from_summary(summary: dict) -> dict:
    """Compteurs compacts d'un résumé de journal (même forme que Store)."""
    totals = (summary or {}).get("totaux") or {}
    return {
        "total": int((summary or {}).get("total") or 0),
        "resultats": int(totals.get("resultats") or 0),
        "filtres": int(totals.get("filtres") or 0),
        "retenus": int(totals.get("retenus") or 0),
        "nouveaux": int(totals.get("nouveaux") or 0),
        "doublons": int(totals.get("doublons") or 0),
        "erreurs": int(totals.get("erreurs") or 0),
        "par_source": {
            source: int(bucket.get("requetes") or 0)
            for source, bucket in ((summary or {}).get("par_source") or {}).items()
        },
        "par_perimetre": {
            scope: int(bucket.get("requetes") or 0)
            for scope, bucket in ((summary or {}).get("par_perimetre") or {}).items()
        },
    }


def _compact_entry(entry: dict) -> dict:
    return {
        "id": entry.get("id"),
        "run_id": entry.get("run_id"),
        "searched_at": str(entry.get("searched_at") or ""),
        "source": str(entry.get("source") or ""),
        "perimetre": _scope_for(str(entry.get("source") or ""), entry.get("scope")),
        "requete": str(entry.get("query") or ""),
        "resultats": _count(entry.get("results_count")),
        "filtres": _count(entry.get("filtered_count")),
        "retenus": _count(entry.get("retained_count")),
        "nouveaux": _count(entry.get("new_count")),
        "doublons": _count(entry.get("duplicate_count")),
        "erreur": str(entry.get("error") or ""),
        "details": public_entry_details(entry),
    }


def journal_csv_rows(entries) -> list[list]:
    rows = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        public = public_search_entry(entry)
        details = public.get("details") if isinstance(public.get("details"), dict) else {}
        rows.append([
            public.get("id") or "",
            public.get("run_id") if public.get("run_id") is not None else "",
            public.get("searched_at") or "",
            public.get("source") or "",
            public.get("scope") or "",
            public.get("query") or "",
            public.get("results_count") or 0,
            public.get("filtered_count") or 0,
            public.get("retained_count") or 0,
            public.get("new_count") or 0,
            public.get("duplicate_count") or 0,
            details.get("doublons_corpus", ""),
            details.get("doublons_cycle", ""),
            public.get("error") or "",
            json.dumps(details, ensure_ascii=False, sort_keys=True),
        ])
    return rows


def build_journal_report(entries, flow: dict | None = None, *, recent_limit: int = 15) -> dict:
    """Résumé du journal et rapprochement explicite avec le flux PRISMA."""
    ordered = sorted(
        [entry for entry in (entries or []) if isinstance(entry, dict)],
        key=lambda entry: (str(entry.get("searched_at") or ""), int(entry.get("id") or 0)),
    )
    summary = summarize_search_log(ordered)
    flow = flow or {}
    identified = _count(flow.get("identifies"))
    screened = _count(flow.get("screenes"))
    prisma_dups = _count(flow.get("doublons_exclus"))
    pub_totals = dict(
        (summary.get("par_perimetre") or {}).get(SCOPE_PUBLICATION) or _EMPTY_TOTALS
    )
    pub_new = _count(pub_totals.get("nouveaux"))
    pub_requests = _count(pub_totals.get("requetes"))
    pub_errors = _count(pub_totals.get("erreurs"))
    warnings: list[str] = []
    if pub_requests == 0:
        if identified == 0 and screened == 0:
            status = "coherent"
            message = "Aucune requête de publication journalisée et corpus vide : comptage PRISMA cohérent."
        else:
            status = "corpus_anterieur_au_journal"
            message = (
                f"Le corpus contient {screened} identité(s) unique(s) et {identified} notice(s) "
                "PRISMA, mais aucune requête de publication n'est journalisée. "
                "L'historique antérieur au journal n'est pas reconstitué."
            )
            warnings.append(
                "Corpus antérieur au journal de recherche : les requêtes qui l'ont constitué "
                "ne sont pas connues et aucun historique n'est fabriqué."
            )
    else:
        ecart = screened - pub_new
        if ecart == 0 and pub_errors and screened == 0:
            status = "requetes_en_erreur"
            message = (
                f"Rapprochement PRISMA partiel : {pub_errors} requête(s) de publication en erreur ; "
                f"aucune identité screenée et aucune nouveauté journalisée."
            )
            warnings.append(message)
        elif ecart == 0:
            status = "coherent"
            message = (
                f"Les {pub_new} nouvel(les) identité(s) unique(s) journalisée(s) pour les "
                f"publications correspondent aux {screened} enregistrement(s) screené(s) PRISMA."
            )
            if pub_errors:
                warnings.append(
                    f"{pub_errors} requête(s) de publication en erreur figurent dans le journal ; "
                    "le rapprochement des identifiants connus reste cohérent."
                )
        else:
            status = "ecart"
            message = (
                f"Écart de rapprochement PRISMA : {screened} identité(s) screenée(s) contre "
                f"{pub_new} nouveauté(s) unique(s) journalisée(s) pour les publications "
                f"(écart {ecart:+d}). Le corpus peut être antérieur au journal, avoir été "
                "complété hors journal, ou une requête avoir échoué."
            )
            if pub_errors:
                message += f" {pub_errors} requête(s) de publication en erreur."
            warnings.append(message)
    if ordered:
        warnings.append(
            "Les doublons du journal comptent les recoupements entre requêtes, les répétitions "
            "d'un même cycle et les notices déjà présentes ; ils peuvent dépasser les doublons "
            "exclus du flux PRISMA, qui regroupe les notices du corpus par identité."
        )
    return {
        "principe": JOURNAL_PRINCIPLE,
        "entrees": summary["total"],
        "derniere_requete_le": summary["fin"],
        "periode": {"debut": summary["debut"], "fin": summary["fin"]},
        "cycles": summary["cycles"],
        "totaux": summary["totaux"],
        "par_source": summary["par_source"],
        "par_perimetre": summary["par_perimetre"],
        "publications": {
            "requetes": pub_requests,
            "resultats": _count(pub_totals.get("resultats")),
            "filtres": _count(pub_totals.get("filtres")),
            "retenus": _count(pub_totals.get("retenus")),
            "nouveaux": pub_new,
            "doublons": _count(pub_totals.get("doublons")),
            "doublons_corpus": _count(pub_totals.get("doublons_corpus")),
            "doublons_cycle": _count(pub_totals.get("doublons_cycle")),
            "erreurs": pub_errors,
        },
        "rapprochement": {
            "perimetre_prisma": "publications",
            "statut": status,
            "message": message,
            "prisma_identifies": identified,
            "prisma_screenes": screened,
            "prisma_doublons_exclus": prisma_dups,
            "journal_nouveaux": pub_new,
            "journal_doublons": _count(pub_totals.get("doublons")),
            "ecart_screenes": screened - pub_new,
        },
        "dernieres_requetes": [
            _compact_entry(entry) for entry in ordered[-max(1, int(recent_limit)):]
        ],
        "avertissements": warnings,
    }
