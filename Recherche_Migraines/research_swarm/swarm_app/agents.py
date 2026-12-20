"""Les 8 agents de l'essaim : scout, reader, discover, verifier, tester, neon, synthesizer, critic."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import config
from .actions import fill_priority_actions, review_actions, select_priority_actions
from .alertes import detect_retractions, format_alert_summary, sync_alerts
from .benchmark import load_benchmark_checks, run_benchmark_checks
from .brief import build_cycle_brief, extract_actions_from_answer
from .dashboard import build_dashboard, format_dashboard_short
from .deadlines import evaluate_deadlines, load_deadlines, resolve_today
from .exports import export_data
from .fiches import format_fiches_summary, sync_reading_sheets
from .french_watch import SOURCE_LABELS, collect_french_watch
from .history import build_history_record, summarize_trends
from .http import normalize_source_counters
from .identity import format_identity_summary, sync_identity
from .parsers import extract_links, strip_markup
from .pistes import format_pistes_summary, sync_pistes
from .reports import build_report
from .review import format_review_summary, sync_review_items
from .review_exports import build_prisma_counts
from .search_log import (
    SCOPE_FRANCE_TRIAL,
    SCOPE_PUBLICATION,
    SCOPE_TRIAL,
    SOURCE_ORDER,
    baseline_for_resumed_run,
    build_search_log_entries,
    summarize_search_log,
)
from .sources import (
    fetch_epmc_fulltext, search_ctgov, search_ctgov_france, search_ctis,
    search_epmc_preprints, search_ictrp, search_openalex, search_pubmed,
)
from .suivis import check_followups
from .visite import build_since_last_visit


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def truncate(text: str, limit: int = 90) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


@dataclass
class AgentContext:
    store: object
    client: object
    topic: str = config.DEFAULT_TOPIC
    queries: list = field(default_factory=lambda: list(config.DEFAULT_QUERIES))
    scope: str = config.DEFAULT_SCOPE
    neon_queries: list = field(default_factory=list)
    max_papers: int = config.DEFAULT_MAX_PAPERS
    max_trials: int = config.DEFAULT_MAX_TRIALS
    max_preprints: int = config.DEFAULT_MAX_PREPRINTS
    docs_dir: Path | None = None
    claims_path: Path | None = None
    deadlines_path: Path | None = None
    out_path: Path | None = None
    summary_path: Path | None = None
    run_id: int | None = None
    link_check: bool = True
    run_tests: bool = True
    run_neon: bool = True
    neon_client: object | None = None
    prompt_path: Path | None = None
    benchmark_path: Path | None = None
    deep_research_path: Path | None = None
    neon_output_dir: Path | None = None
    neon_latest_path: Path | None = None
    log: Callable = print
    extra: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Classification simple (sans IA) des articles et des essais.
# ---------------------------------------------------------------------------
STUDY_TYPE_RULES = [
    ("revue systématique / méta-analyse", r"systematic review|meta-analysis|meta analysis|metaanalysis"),
    ("essai randomisé", r"randomi[sz]ed|randomi[sz]ed controlled trial|randomi[sz]ed trial"),
    ("étude qualitative", r"qualitative|focus group|semi-structured interview|interviews"),
    ("étude observationnelle", r"cross-sectional|cohort|survey|observational|registry|retrospective|prospective"),
    ("cas clinique", r"case report|case series"),
    ("essai clinique", r"clinical trial|phase [1-4]|open-label|double-blind"),
    ("revue", r"\breview\b"),
]

TAG_RULES = {
    "triptan": r"triptan|sumatriptan|zolmitriptan|frovatriptan|rizatriptan|naratriptan|eletriptan|almotriptan",
    "gepant": r"gepant|rimegepant|ubrogepant|atogepant|zavegepant",
    "anti-CGRP": r"cgrp|erenumab|fremanezumab|galcanezumab|eptinezumab",
    "AINS": r"nsaid|ibuprofen|naproxen|naproxene|aspirin|aspirine|diclofenac|ketoprofen",
    "hormonal": r"hormon|estradiol|oestradiol|contracept|progest|menstrual cycle",
    "non médicamenteux": r"acupuncture|relaxation|cognitive|behavio|cbt\b|biofeedback|mindfulness|exercis|yoga|physiotherap|education",
    "diagnostic / parcours": r"diagnos|consultation|primary care|care pathway|barrier|delay|misdiagnos|underdiagnos|screening",
    "pédiatrie": r"\bchild|adolescen|pediatric|paediatric",
    "grossesse": r"pregnan|postpartum|lactation|breastfeed",
    "animal": r"\b(mice|mouse|murine|rats?|rodents?|souris|ovariectom\w*|estrous|oestrous|animal model)\b",
    "France": r"\bfrance\b|french",
}


def classify_study_type(text: str) -> str:
    lowered = (text or "").lower()
    for label, pattern in STUDY_TYPE_RULES:
        if re.search(pattern, lowered):
            return label
    return "autre / non classé"


def detect_tags(text: str) -> list[str]:
    lowered = (text or "").lower()
    return [tag for tag, pattern in TAG_RULES.items() if re.search(pattern, lowered)]


# Filtre de pertinence : un résultat doit parler de migraine/céphalée ET du cycle/ménstruel/hormonal.
RELEVANT_MIGRAINE_RE = re.compile(r"migraine|cephalalg|headache", re.I)
RELEVANT_CYCLE_RE = re.compile(
    r"menstrua|catamenial|period|cycle|hormon|contracept|estradiol|estrogen|progest|premenstrual|luteal|menopaus", re.I
)


def _publication_text(pub: dict) -> str:
    return f"{pub.get('title') or ''} {pub.get('abstract') or ''}"


def _trial_text(trial: dict) -> str:
    return " ".join([
        trial.get("title") or "",
        " ".join(trial.get("conditions") or []),
        " ".join(trial.get("interventions") or []),
    ])


def _is_relevant_text(text: str, scope: str) -> bool:
    if not RELEVANT_MIGRAINE_RE.search(text):
        return False
    if str(scope or config.DEFAULT_SCOPE) == "migraine":
        return True
    return bool(RELEVANT_CYCLE_RE.search(text))


def is_relevant_publication(pub: dict, scope: str = config.DEFAULT_SCOPE) -> bool:
    return _is_relevant_text(_publication_text(pub), scope)


def is_relevant_trial(trial: dict, scope: str = config.DEFAULT_SCOPE) -> bool:
    return _is_relevant_text(_trial_text(trial), scope)


# ---------------------------------------------------------------------------
class ScoutAgent:
    """Recherche en parallèle sur PubMed, ClinicalTrials.gov, OpenAlex et Europe PMC (préprints)."""

    name = "scout"

    def run(self, ctx: AgentContext) -> dict:
        errors: list[dict] = []
        searched_at = _now()

        def _observation(source, query, log_scope, raw, kept, error="", details=None):
            raw_items = list(raw or []) if not error else []
            kept_items = list(kept or []) if not error else []
            return {
                "source": source,
                "query": str(query or ""),
                "scope": log_scope,
                "results_count": len(raw_items),
                "filtered_count": max(0, len(raw_items) - len(kept_items)),
                "kept": kept_items,
                "items": raw_items,
                "error": str(error or ""),
                "details": dict(details or {}),
            }

        def _query_job(source, log_scope, queries, search_fn, relevance_fn, details=None):
            items = []
            observed = []
            for query in queries:
                try:
                    raw = list(search_fn(query) or [])
                    kept = [item for item in raw if relevance_fn(item)]
                    items.extend(raw)
                    observed.append(_observation(source, query, log_scope, raw, kept, details=details))
                except Exception as exc:  # noqa: BLE001
                    errors.append({"source": source, "query": query, "error": str(exc)})
                    observed.append(
                        _observation(source, query, log_scope, [], [], str(exc), details=details)
                    )
            return {"items": items, "observations": observed}

        pubmed_details = {"tri": "relevance", "limite": int(ctx.max_papers)}
        openalex_details = {
            "tri": "cited_by_count:desc", "limite": int(ctx.max_papers), "requetes_max": 2,
        }
        epmc_details = {
            "filtre": "SRC:PPR", "gabarit_requete": '("{query}") AND SRC:PPR',
            "limite": int(ctx.max_preprints), "resultType": "core",
        }
        ctgov_details = {"limite": int(ctx.max_trials)}
        ctis_details = {
            "limite": int(config.CTIS_PAGE_SIZE), "requetes_max": 2,
        }
        ictrp_details = {
            "limite": int(config.ICTRP_PAGE_SIZE), "requetes_max": 2,
        }

        def pubmed_job():
            return _query_job(
                "pubmed", SCOPE_PUBLICATION, ctx.queries,
                lambda query: search_pubmed(ctx.client, query, retmax=ctx.max_papers),
                lambda item: is_relevant_publication(item, ctx.scope), details=pubmed_details,
            )

        def ctgov_job():
            return _query_job(
                "ctgov", SCOPE_TRIAL, ctx.queries,
                lambda query: search_ctgov(ctx.client, query, page_size=ctx.max_trials),
                lambda item: is_relevant_trial(item, ctx.scope), details=ctgov_details,
            )

        def openalex_job():
            return _query_job(
                "openalex", SCOPE_PUBLICATION, ctx.queries[:2],
                lambda query: search_openalex(ctx.client, query, per_page=ctx.max_papers),
                lambda item: is_relevant_publication(item, ctx.scope), details=openalex_details,
            )

        def preprints_job():
            return _query_job(
                "europepmc", SCOPE_PUBLICATION, ctx.queries,
                lambda query: search_epmc_preprints(ctx.client, query, page_size=ctx.max_preprints),
                lambda item: is_relevant_publication(item, ctx.scope), details=epmc_details,
            )

        france_query = str(getattr(config, "FRANCE_WATCH_CONDITION", "migraine") or "migraine")
        france_details = {
            "filtre": "essais actifs avec au moins un site en France",
            "condition": france_query,
            "localisation": "France",
            "statuts": config.FRANCE_WATCH_STATUSES,
            "limite": int(config.FRANCE_WATCH_MAX),
        }

        def france_job():
            try:
                raw = list(search_ctgov_france(ctx.client, page_size=config.FRANCE_WATCH_MAX) or [])
                return {
                    "items": raw,
                    "observations": [
                        _observation(
                            "ctgov_france", france_query, SCOPE_FRANCE_TRIAL,
                            raw, raw, details=france_details,
                        )
                    ],
                }
            except Exception as exc:  # noqa: BLE001
                errors.append({"source": "ctgov_france", "error": str(exc)})
                return {
                    "items": [],
                    "observations": [
                        _observation(
                            "ctgov_france", france_query, SCOPE_FRANCE_TRIAL,
                            [], [], str(exc), details=france_details,
                        )
                    ],
                }

        def ctis_job():
            return _query_job(
                "ctis", SCOPE_TRIAL, ctx.queries[:2],
                lambda query: search_ctis(ctx.client, query),
                lambda item: is_relevant_trial(item, ctx.scope), details=ctis_details,
            )

        def ictrp_job():
            return _query_job(
                "ictrp", SCOPE_TRIAL, ctx.queries[:2],
                lambda query: search_ictrp(ctx.client, query),
                lambda item: is_relevant_trial(item, ctx.scope), details=ictrp_details,
            )

        def french_job():
            try:
                return collect_french_watch(ctx.client, ctx.store, run_id=ctx.run_id)
            except Exception as exc:  # noqa: BLE001
                return {
                    "items": [],
                    "new_items": [],
                    "summary": {
                        "recus": 0, "nouveaux": 0, "nouveaux_total": 0,
                        "doublons": 0, "doublons_total": 0, "total": 0,
                        "sources_ok": 0, "sources_erreur": len(SOURCE_LABELS),
                        "par_source": {}, "sources": [],
                        "erreurs": [{"source": "french_watch", "error": str(exc)}],
                    },
                    "errors": [{"source": "french_watch", "error": str(exc)}],
                    "sources": [],
                }

        jobs = {
            "pubmed": pubmed_job,
            "ctgov": ctgov_job,
            "openalex": openalex_job,
            "europepmc": preprints_job,
            "ctgov_france": france_job,
            "ctis": ctis_job,
            "ictrp": ictrp_job,
            "french_watch": french_job,
        }
        pubs: list[dict] = []
        trials: list[dict] = []
        france_items: list[dict] = []
        french_result: dict = {}
        source_results: dict[str, dict] = {}
        observations: list[dict] = []
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {pool.submit(job): source for source, job in jobs.items()}
            for future in as_completed(futures):
                source = futures[future]
                try:
                    payload = future.result()
                except Exception as exc:  # noqa: BLE001
                    errors.append({"source": source, "error": str(exc)})
                    continue
                if source == "french_watch":
                    french_result = payload or {}
                else:
                    source_results[source] = payload or {}

        # Ordre fixe des sources et des requêtes pour un journal reproductible.
        for source in SOURCE_ORDER:
            payload = source_results.get(source) or {}
            observations.extend(payload.get("observations") or [])
            items = list(payload.get("items") or [])
            if source == "ctgov_france":
                france_items.extend(items)
            elif source in ("ctgov", "ctis", "ictrp"):
                trials.extend(items)
            else:
                pubs.extend(items)

        kept_pubs = [p for p in pubs if is_relevant_publication(p, ctx.scope)]
        kept_trials = [t for t in trials if is_relevant_trial(t, ctx.scope)]
        filtered_out = (len(pubs) - len(kept_pubs)) + (len(trials) - len(kept_trials))
        pubs, trials = kept_pubs, kept_trials

        journal_entries: list[dict] = []
        journal_built = False
        if hasattr(ctx.store, "save_search_log"):
            try:
                previous_entries = []
                lister = getattr(ctx.store, "list_search_log", None)
                if ctx.run_id is not None and callable(lister):
                    previous_entries = lister(run_id=ctx.run_id, chronological=True)
                baseline = (
                    baseline_for_resumed_run(ctx.store, previous_entries)
                    if previous_entries else None
                )
                journal_entries = build_search_log_entries(
                    observations, ctx.store, run_id=ctx.run_id, now=searched_at,
                    baseline=baseline,
                )
                journal_built = True
            except Exception as exc:  # noqa: BLE001
                errors.append({"source": "journal_recherche", "error": str(exc)})

        new_pubs = 0
        for pub in pubs:
            try:
                if ctx.store.upsert_publication(pub):
                    new_pubs += 1
            except Exception as exc:  # noqa: BLE001
                errors.append({"source": pub.get("source"), "error": str(exc)})
        new_trials = 0
        for trial in trials:
            try:
                if ctx.store.upsert_trial(trial):
                    new_trials += 1
            except Exception as exc:  # noqa: BLE001
                errors.append({"source": trial.get("source"), "error": str(exc)})

        for trial in france_items:
            try:
                ctx.store.upsert_france_trial(trial)
            except Exception as exc:  # noqa: BLE001
                errors.append({"source": "ctgov_france", "error": str(exc)})

        if journal_built:
            try:
                ctx.store.save_search_log(
                    journal_entries, run_id=ctx.run_id, replace_run=True, now=searched_at
                )
            except Exception as exc:  # noqa: BLE001
                errors.append({"source": "journal_recherche", "error": str(exc)})

        counts = ctx.store.counts()
        journal_summary = summarize_search_log(journal_entries)
        journal_totals = journal_summary.get("totaux") or {}
        french_summary = french_result.get("summary", {}) if isinstance(french_result, dict) else {}
        french_errors = french_result.get("errors", []) if isinstance(french_result, dict) else []
        errors.extend(french_errors)
        fresh = len(pubs) + len(trials)
        french_new = int(french_summary.get("nouveaux", 0) or 0)
        ok = fresh > 0 or french_new > 0 or not errors
        client_stats = getattr(ctx.client, "stats", None)
        http_by_source = client_stats.get("by_source") if isinstance(client_stats, dict) else None
        http_counters = normalize_source_counters(http_by_source)
        summary = {
            "recus": fresh,
            "filtrés_hors_sujet": filtered_out,
            "nouveaux_articles": new_pubs,
            "nouveaux_essais": new_trials,
            "essais_france_tous_sujets": len(ctx.store.list_france_trials()),
            "veille_fr_recus": int(french_summary.get("recus", 0) or 0),
            "veille_fr_nouveaux": french_new,
            "veille_fr_doublons": int(french_summary.get("doublons", 0) or 0),
            "veille_fr_total": int(french_summary.get("total", 0) or 0),
            "veille_fr_sources_ok": int(french_summary.get("sources_ok", 0) or 0),
            "veille_fr_sources_erreur": int(french_summary.get("sources_erreur", 0) or 0),
            "veille_fr_par_source": french_summary.get("par_source", {}),
            "veille_fr_sources": french_summary.get("sources", []),
            "essais_ctis": sum(1 for t in trials if t.get("source") == "ctis"),
            "essais_ictrp": sum(1 for t in trials if t.get("source") == "ictrp"),
            "compteurs_erreurs_sources": http_counters,
            "requetes_neon": len(getattr(ctx, "neon_queries", []) or []),
            "journal_recherche": {
                "requetes": int(journal_summary.get("total") or 0),
                "resultats": int(journal_totals.get("resultats") or 0),
                "filtres": int(journal_totals.get("filtres") or 0),
                "retenus": int(journal_totals.get("retenus") or 0),
                "nouveaux": int(journal_totals.get("nouveaux") or 0),
                "doublons": int(journal_totals.get("doublons") or 0),
                "erreurs_requetes": int(journal_totals.get("erreurs") or 0),
            },
            "erreurs": errors,
            **counts,
        }
        return {"ok": ok, "summary": summary, "errors": errors}


class ReaderAgent:
    """Classe les articles et tague les essais (type d'étude, thèmes)."""

    name = "reader"

    def run(self, ctx: AgentContext) -> dict:
        pubs = ctx.store.list_publications()
        updated_p = 0
        for pub in pubs:
            text = f"{pub.get('title', '')} {pub.get('abstract', '')}"
            study_type = classify_study_type(text)
            tags = detect_tags(text)
            if study_type != (pub.get("study_type") or "") or tags != (pub.get("tags") or []):
                ctx.store.update_publication_analysis(pub["id"], study_type, tags)
                updated_p += 1
        trials = ctx.store.list_trials()
        updated_t = 0
        for trial in trials:
            text = " ".join([
                trial.get("title") or "",
                " ".join(trial.get("interventions") or []),
                " ".join(trial.get("conditions") or []),
            ])
            tags = detect_tags(text)
            if tags != (trial.get("tags") or []):
                ctx.store.update_trial_tags(trial["id"], tags)
                updated_t += 1
        return {
            "ok": True,
            "summary": {
                "articles_analyses": len(pubs),
                "articles_mis_a_jour": updated_p,
                "essais_analyses": len(trials),
                "essais_mis_a_jour": updated_t,
            },
        }


class DiscoveryAgent:
    """Analyse le corpus et propose des pistes (écarts entre recherche, essais et terrain)."""

    name = "discover"

    def run(self, ctx: AgentContext) -> dict:
        pubs = ctx.store.list_publications()
        trials = ctx.store.list_trials()
        year_now = datetime.now(timezone.utc).year
        recent_floor = year_now - 4
        n_p, n_t = len(pubs), len(trials)
        discoveries: list[dict] = []

        if n_p == 0 and n_t == 0:
            discoveries.append({
                "key": "corpus_vide",
                "title": "Aucune donnée collectée",
                "detail": "Lance l'agent scout avant l'analyse.",
                "score": 0.0,
                "evidence": [],
            })
            if ctx.run_id is not None:
                ctx.store.save_discoveries(ctx.run_id, discoveries)
            return {"ok": False, "summary": {"decouvertes": 1, "articles": 0, "essais": 0}, "discoveries": discoveries}

        years: dict[int, int] = {}
        for pub in pubs:
            year = pub.get("year")
            if year and 1990 <= int(year) <= year_now + 1:
                years[int(year)] = years.get(int(year), 0) + 1
        recent_papers = [p for p in pubs if (p.get("year") or 0) >= recent_floor]

        france_trials = [t for t in trials if any("france" in str(c).lower() for c in (t.get("countries") or []))]
        recruiting = [t for t in trials if config.normalize_status(t.get("status")) in config.ACTIVE_TRIAL_STATUSES]
        non_drug = [t for t in trials if "non médicamenteux" in (t.get("tags") or [])]
        diagnostic_trials = [t for t in trials if "diagnostic / parcours" in (t.get("tags") or [])]
        recent_diag = [p for p in recent_papers if "diagnostic / parcours" in (p.get("tags") or [])]

        ratio_fr = len(france_trials) / n_t if n_t else 0.0
        detail_fr = f"{len(france_trials)} essai(s) sur {n_t} incluent un site en France ({ratio_fr * 100:.0f} %)."
        if france_trials:
            detail_fr += " À suivre : " + ", ".join(t["source_id"] for t in france_trials[:6]) + "."
        else:
            detail_fr += " Aucun essai localisé en France dans le corpus : piste de partenariat hospitalier."
        scope = str(getattr(ctx, "scope", config.DEFAULT_SCOPE) or config.DEFAULT_SCOPE)
        scope_label = "tous sujets migraine" if scope == "migraine" else "migraine liée aux règles"
        discoveries.append({
            "key": "france_trials",
            "title": f"Essais du corpus avec un site en France : {len(france_trials)} sur {n_t}",
            "detail": f"Parmi les essais du corpus ({scope_label}) : {detail_fr}",
            "score": round(9.0 * (1.0 - ratio_fr), 1) if n_t else 0.0,
            "evidence": [t["source_id"] for t in france_trials[:10]],
        })

        france_watch = ctx.store.list_france_trials() if hasattr(ctx.store, "list_france_trials") else []
        if france_watch:
            watch_detail = (
                f"{len(france_watch)} essai(s) actif(s) sur la migraine avec au moins un site en France (tous sujets, registre ClinicalTrials.gov). "
                "Piste : partenariat avec les équipes françaises de ces essais. Exemples : "
                + ", ".join(t["source_id"] for t in france_watch[:6]) + "."
            )
            watch_score = 8.5
        else:
            watch_detail = "Aucun essai actif sur la migraine avec un site en France trouvé dans le registre."
            watch_score = 3.0
        discoveries.append({
            "key": "france_watch",
            "title": f"Essais migraine actifs avec site en France (tous sujets) : {len(france_watch)}",
            "detail": watch_detail,
            "score": watch_score,
            "evidence": [t["source_id"] for t in france_watch[:10]],
        })

        french_items = ctx.store.list_french_items() if hasattr(ctx.store, "list_french_items") else []
        french_unique = [item for item in french_items if not item.get("duplicate_of")]
        french_by_source: dict[str, int] = {}
        for item in french_unique:
            source = str(item.get("source") or "?")
            french_by_source[source] = french_by_source.get(source, 0) + 1
        if french_unique:
            latest_french = sorted(
                french_unique,
                key=lambda item: (item.get("published_at") or "", int(item.get("id") or 0)),
                reverse=True,
            )[:5]
            french_detail = (
                f"{len(french_unique)} élément(s) unique(s) issu(s) de {len(french_by_source)} source(s) française(s) "
                "(Open Medic, eDOL-CephaMig, MIG-ESND, SFEMC/SFETD, HAS/ANSM, La Voix des Migraineux, "
                "EndoFrance, AFC, HAL et thèses). "
                + "Répartition : "
                + ", ".join(f"{SOURCE_LABELS.get(source, source)} ({count})" for source, count in sorted(french_by_source.items()))
                + ". Derniers éléments : "
                + " ; ".join(
                    f"{SOURCE_LABELS.get(item.get('source'), item.get('source'))} — {truncate(item.get('title'), 70)}"
                    for item in latest_french
                )
                + "."
            )
            french_score = 8.0
        else:
            french_detail = (
                "Aucun élément unique dans la veille des sources françaises ciblées. "
                "Vérifier les connecteurs (Open Medic, eDOL-CephaMig, MIG-ESND, SFEMC/SFETD, HAS/ANSM, "
                "La Voix des Migraineux, EndoFrance, AFC, HAL et thèses)."
            )
            french_score = 3.0
        discoveries.append({
            "key": "french_watch",
            "title": f"Veille sources françaises : {len(french_unique)} élément(s) unique(s)",
            "detail": french_detail,
            "score": french_score,
            "evidence": [
                f"{item.get('source')}:{item.get('source_id')}" for item in french_unique[:10]
            ],
        })

        ratio_nd = len(non_drug) / n_t if n_t else 0.0
        detail_nd = f"{len(non_drug)} essai(s) sur {n_t} portent sur une approche non médicamenteuse ({ratio_nd * 100:.0f} %)."
        if non_drug:
            detail_nd += " Exemples : " + ", ".join(t["source_id"] for t in non_drug[:6]) + "."
        discoveries.append({
            "key": "non_drug_gap",
            "title": f"Approches non médicamenteuses dans les essais : {len(non_drug)} sur {n_t}",
            "detail": detail_nd,
            "score": round(8.0 * (1.0 - ratio_nd), 1) if n_t else 0.0,
            "evidence": [t["source_id"] for t in non_drug[:10]],
        })

        animal_papers = [p for p in pubs if "animal" in (p.get("tags") or [])]
        if animal_papers:
            animal_detail = (
                f"{len(animal_papers)} article(s) portent sur des modèles animaux (rongeurs, cycle œstral, retrait hormonal). "
                "Piste : collaborations précliniques sur les mécanismes (estradiol, CGRP, progestérone). Exemples : "
                + ", ".join(p["source_id"] for p in animal_papers[:6]) + "."
            )
            animal_score = 6.5
        else:
            animal_detail = (
                "Aucun modèle animal dans le corpus collecté. Piste : contacter les équipes précliniques "
                "(par exemple Neuro-Dol, Inserm U1107, Clermont-Ferrand) et lancer des requêtes dédiées."
            )
            animal_score = 5.0
        discoveries.append({
            "key": "animal_studies",
            "title": f"Études animales dans le corpus : {len(animal_papers)}",
            "detail": animal_detail,
            "score": animal_score,
            "evidence": [p["source_id"] for p in animal_papers[:10]],
        })

        pathway_score = 8.5 if (len(recent_diag) >= 5 and len(diagnostic_trials) <= 2) else 5.0
        discoveries.append({
            "key": "care_pathway_gap",
            "title": f"Parcours et diagnostic : {len(recent_diag)} article(s) récent(s), {len(diagnostic_trials)} essai(s)",
            "detail": (
                f"{len(recent_diag)} article(s) depuis {recent_floor} traitent du diagnostic ou du parcours de soins ; "
                f"{len(diagnostic_trials)} essai(s) du corpus portent sur ce thème."
            ),
            "score": pathway_score,
            "evidence": [p["source_id"] for p in recent_diag[:10]],
        })

        recruiting_detail = (
            " ; ".join(f"{t['source_id']} ({t.get('status')}) {truncate(t.get('title'), 70)}" for t in recruiting[:5])
            if recruiting else "Aucun essai en recrutement dans le corpus."
        )
        discoveries.append({
            "key": "recruiting_watch",
            "title": f"Essais en cours de recrutement ou actifs : {len(recruiting)}",
            "detail": recruiting_detail,
            "score": 7.0 if recruiting else 2.0,
            "evidence": [t["source_id"] for t in recruiting[:10]],
        })

        cited_pool = [p for p in pubs if (p.get("cited_by") or 0) > 0]
        if cited_pool:
            top = max(cited_pool, key=lambda p: (p.get("cited_by") or 0, p.get("year") or 0))
            discoveries.append({
                "key": "top_cited_paper",
                "title": f"Article le plus cité : {truncate(top.get('title'), 85)}",
                "detail": f"{top.get('journal') or 'Revue non renseignée'} ({top.get('year') or 'année ?'}) — "
                          f"{top.get('cited_by') or 0} citations — {top.get('url') or ''}",
                "score": 6.0,
                "evidence": [top.get("source_id", "")],
            })

        if years:
            recent_years = sorted(years)[-8:]
            discoveries.append({
                "key": "publication_trend",
                "title": "Tendance des publications (8 dernières années du corpus)",
                "detail": " ; ".join(f"{y} : {years[y]}" for y in recent_years),
                "score": 4.0,
                "evidence": [],
            })

        discoveries.sort(key=lambda d: d.get("score", 0.0), reverse=True)
        if ctx.run_id is not None:
            ctx.store.save_discoveries(ctx.run_id, discoveries)
        summary = {
            "decouvertes": len(discoveries),
            "articles": n_p,
            "essais": n_t,
            "essais_france": len(france_trials),
            "essais_recrutement": len(recruiting),
            "etudes_animales": len(animal_papers),
            "essais_france_tous_sujets": len(france_watch),
            "veille_fr_elements": len(french_unique),
            "veille_fr_sources": len(french_by_source),
        }
        return {"ok": True, "summary": summary, "discoveries": discoveries}


LINK_PROTECTED = {401, 403, 406, 412, 429, 451, 503, 520, 521, 522, 999}


def map_link_status(code: int) -> str:
    if 200 <= code < 400:
        return "ok"
    if code in LINK_PROTECTED:
        return "protege"
    if code in (404, 410):
        return "casse"
    if code == 0:
        return "erreur reseau"
    return "erreur"


class VerifierAgent:
    """Vérifie les affirmations chiffrées (textes ouverts Europe PMC / URL) et les liens des documents."""

    name = "verify"

    @staticmethod
    def normalize(text: str) -> str:
        return re.sub(r"\s+", " ", (text or "").replace("\u00a0", " ")).strip()

    @classmethod
    def missing_patterns(cls, text: str, patterns: list[str]) -> list[str]:
        normalized = cls.normalize(text)
        missing = []
        for pattern in patterns or []:
            try:
                if not re.search(pattern, normalized, flags=re.IGNORECASE):
                    missing.append(pattern)
            except re.error:
                missing.append(pattern)
        return missing

    def verify_claims(self, ctx: AgentContext) -> list[dict]:
        results: list[dict] = []
        if not ctx.claims_path:
            return results
        claims_file = Path(ctx.claims_path)
        if not claims_file.exists():
            return results
        data = json.loads(claims_file.read_text(encoding="utf-8"))
        for claim in data.get("claims", []) or []:
            cid = str(claim.get("id", "?"))
            source = claim.get("source") or {}
            stype = source.get("type", "epmc")
            locator = source.get("locator", "")
            patterns = claim.get("patterns") or []
            text, error = "", ""
            try:
                if stype == "epmc":
                    text = fetch_epmc_fulltext(ctx.client, locator)
                elif stype == "url":
                    text = strip_markup(ctx.client.get_text(locator))
                else:
                    error = f"type de source inconnu : {stype}"
            except Exception as exc:  # noqa: BLE001
                error = str(exc)
            if error:
                results.append({"target": cid, "kind": "claim", "status": "erreur",
                                "detail": f"{claim.get('claim', '')} — {error}", "source": locator})
            elif not text:
                results.append({"target": cid, "kind": "claim", "status": "erreur",
                                "detail": f"{claim.get('claim', '')} — texte source vide", "source": locator})
            else:
                missing = self.missing_patterns(text, patterns)
                if missing:
                    results.append({"target": cid, "kind": "claim", "status": "introuvable",
                                    "detail": f"{claim.get('claim', '')} — motifs absents : {', '.join(missing)}",
                                    "source": locator})
                else:
                    results.append({"target": cid, "kind": "claim", "status": "confirme",
                                    "detail": claim.get("claim", ""), "source": locator})
        return results

    def check_benchmark(self, ctx: AgentContext) -> list[dict]:
        """Contrôle les chiffres clés du benchmark contre le rapport source et la veille."""
        benchmark_path = Path(getattr(ctx, "benchmark_path", None) or config.BENCHMARK_REFERENCE_PATH)
        source_path = Path(getattr(ctx, "deep_research_path", None) or config.DEEP_RESEARCH_REPORT_PATH)
        try:
            benchmark_text = benchmark_path.read_text(encoding="utf-8")
            source_text = source_path.read_text(encoding="utf-8") if source_path.exists() else ""
            checks_data = load_benchmark_checks(config.BENCHMARK_CHECKS_PATH)
            return run_benchmark_checks(ctx.store, benchmark_text, source_text, checks_data)
        except Exception as exc:  # noqa: BLE001
            return [{
                "target": "benchmark",
                "kind": "benchmark",
                "status": "ecart",
                "detail": f"Contrôle des chiffres clés du benchmark impossible : {exc}",
                "source": "benchmark_checks.json",
            }]

    def check_links(self, ctx: AgentContext) -> list[dict]:
        results: list[dict] = []
        if not ctx.docs_dir:
            return results
        docs_dir = Path(ctx.docs_dir)
        links: dict[str, str] = {}
        for name in config.DOCS_TO_CHECK:
            path = docs_dir / name
            if not path.exists():
                continue
            for url in extract_links(path.read_text(encoding="utf-8", errors="replace")):
                links.setdefault(url, name)
        if not links:
            return results

        def probe_one(item):
            url, doc = item
            result = None
            for _attempt in range(2):
                try:
                    code, err = ctx.client.probe(url, timeout=config.LINK_PROBE_TIMEOUT)
                except Exception as exc:  # noqa: BLE001
                    code, err = 0, str(exc)
                status = map_link_status(code)
                detail = f"HTTP {code}" if code else f"Réseau : {truncate(err, 100)}"
                result = {"target": url, "kind": "link", "status": status, "detail": detail, "source": doc}
                if status != "erreur reseau":
                    return result
            return result

        with ThreadPoolExecutor(max_workers=6) as pool:
            for item in pool.map(probe_one, list(links.items())):
                results.append(item)
        return results

    def run(self, ctx: AgentContext) -> dict:
        claims = self.verify_claims(ctx)
        benchmark_checks = self.check_benchmark(ctx)
        links = self.check_links(ctx) if ctx.link_check else []
        if ctx.run_id is not None:
            ctx.store.save_verifications(ctx.run_id, claims + links + benchmark_checks)

        def tally(items: list[dict]) -> dict:
            out: dict[str, int] = {}
            for item in items:
                out[item["status"]] = out.get(item["status"], 0) + 1
            return out

        summary = {
            "affirmations": tally(claims),
            "liens": tally(links),
            "total_liens": len(links),
            "liens_casses": [it["target"] for it in links if it["status"] == "casse"],
            "benchmark": tally(benchmark_checks),
        }
        ok = (
            not any(it["status"] in ("erreur", "introuvable") for it in claims)
            and not any(it["status"] == "casse" for it in links)
        )
        return {
            "ok": ok,
            "summary": summary,
            "claims": claims,
            "links": links,
            "benchmark_checks": benchmark_checks,
        }


class TesterAgent:
    """Relance la suite de tests interne et contrôle la qualité des données."""

    name = "test"

    def run(self, ctx: AgentContext) -> dict:
        if not ctx.run_tests:
            return {"ok": True, "summary": {"tests": "ignorés", "code": None, "message": ""}, "issues": []}
        tool_dir = config.TOOL_DIR
        cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(tool_dir / "tests"), "-t", str(tool_dir), "-q"]
        try:
            proc = subprocess.run(cmd, cwd=str(tool_dir), capture_output=True, text=True, timeout=180)
            output = ((proc.stderr or "") + (proc.stdout or "")).strip()
            code = int(proc.returncode)
        except Exception as exc:  # noqa: BLE001
            output, code = str(exc), -1

        issues: list[str] = []
        seen_doi: set[str] = set()
        for pub in ctx.store.list_publications():
            doi = (pub.get("doi") or "").lower()
            if doi:
                if doi in seen_doi:
                    issues.append(f"DOI en double : {doi}")
                seen_doi.add(doi)
            if not (pub.get("title") or "").strip():
                issues.append(f"Article sans titre : {pub.get('source_id')}")
            if pub.get("year") is None:
                issues.append(f"Article sans année : {pub.get('source_id')}")
        if not ctx.store.list_publications() and not ctx.store.list_trials():
            issues.append("Corpus vide : aucun article ni essai.")

        critical = [i for i in issues if i.startswith(("DOI en double", "Article sans titre", "Corpus vide"))]
        ran = re.search(r"Ran (\d+) tests?", output or "")
        count = ran.group(1) if ran else "?"
        message = f"{count} tests — {'OK' if code == 0 else 'ÉCHEC'}"
        return {
            "ok": code == 0 and not critical,
            "summary": {
                "tests": "ok" if code == 0 else "echec",
                "code": code,
                "message": message,
                "problemes_donnees": len(issues),
            },
            "issues": issues[:50],
        }


def _briefs_dir(summary_path: Path) -> Path:
    """Dossier d'archive des briefs, à côté de output/latest ou du résumé de test."""
    base = Path(summary_path).parent
    if base.name == "latest":
        return base.parent / "briefs"
    return base / "briefs"


class SynthesizerAgent:
    """Écrit le rapport markdown et le résumé JSON de l'exécution."""

    name = "synthesize"

    def run(self, ctx: AgentContext) -> dict:
        pubs = ctx.store.list_publications()
        trials = ctx.store.list_trials()
        french_items = ctx.store.list_french_items() if hasattr(ctx.store, "list_french_items") else []
        raw_french_status = ((ctx.extra.get("scout") or {}).get("summary") or {}).get("veille_fr_sources", [])
        health_map: dict[str, dict] = {}
        if hasattr(ctx.store, "list_french_source_health"):
            try:
                health_map = {
                    str(row.get("source")): row for row in ctx.store.list_french_source_health()
                }
            except Exception:  # noqa: BLE001
                health_map = {}
        french_status = []
        for status in raw_french_status or []:
            if not isinstance(status, dict):
                continue
            item = dict(status)
            health = health_map.get(str(item.get("source"))) or {}
            if health:
                item["silence_cycles"] = int(health.get("silence_cycles") or 0)
                item["error_cycles"] = int(health.get("error_cycles") or 0)
                item["last_success_at"] = str(health.get("last_success_at") or "")
                item["last_success_run"] = health.get("last_success_run")
                if "recents" not in item and any((
                    int(health.get("last_items_recent") or 0) > 0,
                    int(health.get("last_items_old") or 0) > 0,
                    int(health.get("last_items_undated") or 0) > 0,
                    str(health.get("last_item_date") or "") != "",
                )):
                    item["recents"] = int(health.get("last_items_recent") or 0)
                    item["anciens"] = int(health.get("last_items_old") or 0)
                    item["sans_date"] = int(health.get("last_items_undated") or 0)
                    item["dernier_element"] = str(health.get("last_item_date") or "")
                    item["dernier_element_recent"] = str(health.get("last_recent_item_date") or "")
                item["last_recent_item_date"] = str(
                    health.get("last_recent_item_date") or item.get("dernier_element_recent") or ""
                )
            french_status.append(item)
        discoveries = ctx.store.get_discoveries(ctx.run_id) if ctx.run_id is not None else []
        verifications = ctx.store.get_verifications(ctx.run_id) if ctx.run_id is not None else []
        test_result = (ctx.extra.get("test") or {}).get("summary") or {}
        neon_result = ctx.extra.get("neon")
        deadline_path = getattr(ctx, "deadlines_path", None) or config.DEADLINES_PATH
        deadline_items, deadline_warnings = load_deadlines(deadline_path)
        today = resolve_today()
        evaluated_deadlines = evaluate_deadlines(deadline_items, today=today)
        neon_res = neon_result or {}
        neon_ok = bool(neon_res.get("ok")) and neon_res.get("status") == "ok"
        neon_answer = str(neon_res.get("answer") or "") if neon_ok else ""
        action_items = extract_actions_from_answer(neon_answer) if neon_ok else []
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat(timespec="seconds")
        tracked_cycle: list[dict] = []
        all_actions: list[dict] = []
        if ctx.run_id is not None and hasattr(ctx.store, "sync_actions") and action_items:
            tracked_cycle = ctx.store.sync_actions(
                ctx.run_id, action_items, source="neon", now=now_iso
            )
        if ctx.run_id is not None and hasattr(ctx.store, "list_actions"):
            all_actions = ctx.store.list_actions()
        priority_actions = select_priority_actions(
            tracked_cycle, all_actions, current_run=ctx.run_id, max_actions=3, today=today
        )
        priority_actions = fill_priority_actions(priority_actions, evaluated_deadlines, max_actions=3)
        run_row = ctx.store.get_run(ctx.run_id) if (ctx.run_id is not None and hasattr(ctx.store, "get_run")) else None
        actions_review = review_actions(all_actions, ctx.run_id)
        counts = ctx.store.counts()
        history_counts = {
            **counts,
            "french_unique": sum(1 for item in french_items if not item.get("duplicate_of")),
            "cycle_status": (run_row or {}).get("status") or "",
            "prompt_chars": (neon_res.get("summary") or {}).get("prompt_chars") or int((run_row or {}).get("prompt_chars") or 0),
        }
        run_started_at = str((run_row or {}).get("started_at") or "")
        discover_result = ctx.extra.get("discover")
        discover_ok = True if discover_result is None else bool(
            isinstance(discover_result, dict) and discover_result.get("ok")
        )
        usable_discoveries = [
            discovery for discovery in discoveries
            if str(discovery.get("key") or "") != "corpus_vide"
        ]
        if ctx.run_id is not None:
            sync_review_items(
                ctx.store, ctx.run_id, pubs=pubs, trials=trials, french_items=french_items,
                verifications=verifications, actions=all_actions,
                run_started_at=run_started_at, now=now_iso,
            )
            if discover_ok and usable_discoveries:
                pistes_counts = sync_pistes(
                    ctx.store, ctx.run_id, usable_discoveries, pubs=pubs, trials=trials,
                    french_items=french_items, actions=all_actions,
                    evaluated_deadlines=evaluated_deadlines, now=now_iso,
                )
            else:
                pistes_counts = (
                    ctx.store.piste_counts() if hasattr(ctx.store, "piste_counts") else {}
                )
        else:
            pistes_counts = {}
        identity_counts = sync_identity(ctx.store, pubs, trials, now=now_iso)
        fiches_counts = sync_reading_sheets(ctx.store, pubs, trials, now=now_iso)
        retraction_check = detect_retractions(ctx.client, pubs)
        try:
            followup_check = check_followups(ctx.client, pubs=pubs, french_items=french_items)
        except Exception as exc:  # noqa: BLE001
            followup_check = {
                "sujets": [], "signaux": [],
                "erreurs": [{"source": "suivis", "error": str(exc)}],
            }
        alert_counts = sync_alerts(
            ctx.store, ctx.run_id, pubs=pubs, trials=trials, french_items=french_items,
            evaluated_deadlines=evaluated_deadlines, run_started_at=run_started_at,
            now=now_iso, retraction_signals=retraction_check.get("signaux"),
            followup_signals=followup_check.get("signaux"),
        )
        review_counts = ctx.store.review_counts() if hasattr(ctx.store, "review_counts") else {}
        review_items = ctx.store.list_review_items(limit=None) if hasattr(ctx.store, "list_review_items") else []
        prisma_counts = build_prisma_counts(ctx.store, publications=pubs, generated_at=now_iso)
        review_line = format_review_summary(review_counts)
        pistes_items = ctx.store.list_pistes(limit=None) if hasattr(ctx.store, "list_pistes") else []
        pistes_line = format_pistes_summary(pistes_counts)
        identity_line = format_identity_summary(identity_counts)
        fiches_line = format_fiches_summary(fiches_counts)
        alert_line = format_alert_summary(alert_counts)
        merge_candidates = (
            ctx.store.list_merge_candidates(limit=None)
            if hasattr(ctx.store, "list_merge_candidates") else []
        )
        fiche_items = (
            ctx.store.list_reading_sheets(limit=None)
            if hasattr(ctx.store, "list_reading_sheets") else []
        )
        alert_items = (
            ctx.store.list_alerts(limit=None)
            if hasattr(ctx.store, "list_alerts") else []
        )
        dashboard_payload = build_dashboard(
            ctx.store, days=config.DASHBOARD_DAYS_DEFAULT, now=now
        )
        dashboard_line = format_dashboard_short(dashboard_payload)
        since_payload: dict = {}
        since_summary = ""
        try:
            since_payload = build_since_last_visit(ctx.store, now=now, limit=5)
            since_summary = str(since_payload.get("texte") or "")
        except Exception:  # noqa: BLE001
            since_payload = {}
            since_summary = ""
        history_record = build_history_record(
            run_id=ctx.run_id,
            run_row=run_row,
            counts=history_counts,
            actions=all_actions,
            evaluated_deadlines=evaluated_deadlines,
            verifications=verifications,
            neon_result=neon_result,
            french_status=french_status,
            now=now,
        )
        history_rows = ctx.store.list_cycle_history() if hasattr(ctx.store, "list_cycle_history") else []
        history_trends = summarize_trends(
            history_rows,
            current=history_record,
            days=7,
            now=now,
            default_next_deadline=history_record.get("next_deadline_date") or "",
        )
        brief = build_cycle_brief(
            run_id=ctx.run_id,
            run_started_at=(run_row or {}).get("started_at") or "",
            pubs=pubs,
            trials=trials,
            discoveries=discoveries,
            verifications=verifications,
            test_result=test_result,
            neon_result=neon_result,
            neon_queries=getattr(ctx, "neon_queries", None) or [],
            evaluated_deadlines=evaluated_deadlines,
            priority_actions=priority_actions,
            actions_registry=all_actions,
            deadline_warnings=deadline_warnings,
            french_items=french_items,
            french_status=french_status,
            history_trends=history_trends,
            review_summary_line=review_line,
            pistes_summary_line=pistes_line,
            identity_summary_line=identity_line,
            fiches_summary_line=fiches_line,
            alert_summary_line=alert_line,
            dashboard_summary_line=dashboard_line,
        )
        report = build_report(
            topic=ctx.topic,
            queries=ctx.queries,
            pubs=pubs,
            trials=trials,
            discoveries=discoveries,
            verifications=verifications,
            test_result=test_result,
            version=config.VERSION,
            neon_result=neon_result,
            neon_queries=getattr(ctx, "neon_queries", None) or [],
            deadline_warnings=deadline_warnings,
            today=today,
            evaluated_deadlines=evaluated_deadlines,
            brief=brief,
            actions=all_actions,
            french_items=french_items,
            french_status=french_status,
            actions_review=actions_review,
            review_items=review_items,
            review_counts=review_counts,
            pistes=pistes_items,
            pistes_counts=pistes_counts,
            since_summary=since_summary,
            identity_counts=identity_counts,
            merge_candidates=merge_candidates,
            fiche_items=fiche_items,
            fiche_counts=fiches_counts,
            alert_items=alert_items,
            alert_counts=alert_counts,
            followup_items=followup_check.get("sujets"),
            prisma_counts=prisma_counts,
            dashboard_summary=str(dashboard_payload.get("texte") or ""),
        )
        out_path = Path(ctx.out_path) if ctx.out_path else (config.DOCS_DIR_DEFAULT / "RAPPORT_ESSAIM.md")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        brief_markdown = report.split("\n---\n", 1)[0].rstrip() + "\n"
        summary_path = Path(ctx.summary_path) if ctx.summary_path else (config.OUTPUT_DIR / "latest" / "run_summary.json")
        brief_archive = ""
        if ctx.run_id is not None:
            archive_dir = _briefs_dir(summary_path)
            archive_dir.mkdir(parents=True, exist_ok=True)
            archive_path = archive_dir / f"brief_cycle_{int(ctx.run_id):03d}.md"
            archive_path.write_text(brief_markdown, encoding="utf-8")
            brief_archive = str(archive_path)
        history_record["report_chars"] = len(report)
        history_record["brief_chars"] = len(brief_markdown)
        if ctx.run_id is not None and hasattr(ctx.store, "record_cycle_history"):
            try:
                ctx.store.record_cycle_history(history_record)
            except Exception:  # noqa: BLE001
                pass
        export_manifest: dict = {}
        try:
            export_manifest = export_data(
                ctx.store,
                summary_path.parent,
                evaluated_deadlines=evaluated_deadlines,
                topic=ctx.topic,
                generated_at=_now(),
                brief_markdown=brief_markdown,
                dashboard_payload=dashboard_payload,
                prisma_counts=prisma_counts,
            )
        except Exception as exc:  # noqa: BLE001
            export_manifest = {"erreur": f"{type(exc).__name__}: {exc}"}

        neon_json = {
            "status": str(neon_res.get("status") or ("non_execute" if not neon_res else "")),
            "model": str(neon_res.get("model") or ""),
            "thinking_level": str(neon_res.get("thinking_level") or ""),
            "prompt_path": str(neon_res.get("prompt_path") or ""),
            "answer_path": str(neon_res.get("answer_path") or ""),
            "error": str(neon_res.get("error") or ""),
            "answer": str(neon_res.get("answer") or "") if neon_ok else "",
            "proposed_queries": [str(q) for q in (neon_res.get("proposed_queries") or [])] if neon_ok else [],
        }

        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(
            json.dumps({
                "topic": ctx.topic,
                "queries": ctx.queries,
                "neon_queries": [str(q) for q in (getattr(ctx, "neon_queries", None) or [])],
                "generated_at": _now(),
                "counts": ctx.store.counts(),
                "discoveries": discoveries,
                "verifications": verifications,
                "benchmark_checks": [v for v in verifications if v.get("kind") == "benchmark"],
                "tests": test_result,
                "tendance": history_trends,
                "actions_review": actions_review,
                "relecture": {"compteurs": review_counts, "elements": review_items},
                "pistes": {"compteurs": pistes_counts, "elements": pistes_items},
                "identite": {"compteurs": identity_counts, "candidats": merge_candidates},
                "fiches": {"compteurs": fiches_counts, "elements": fiche_items},
                "alertes": {"compteurs": alert_counts, "elements": alert_items},
                "retractations": {
                    "dois_verifies": int(retraction_check.get("dois_verifies") or 0),
                    "dois_total": int(retraction_check.get("dois_total") or 0),
                    "signaux": len(retraction_check.get("signaux") or []),
                    "openalex_ok": bool(retraction_check.get("openalex_ok")),
                    "crossref_ok": bool(retraction_check.get("crossref_ok")),
                    "erreurs": retraction_check.get("erreurs") or [],
                },
                "suivis": {
                    "sujets": followup_check.get("sujets") or [],
                    "signaux": followup_check.get("signaux") or [],
                    "erreurs": followup_check.get("erreurs") or [],
                },
                "prisma": prisma_counts,
                "tableau_bord": dashboard_payload,
                "depuis_derniere_visite": since_payload,
                "brief_archive": brief_archive,
                "exports": export_manifest,
                "echeances": {
                    "date_reference": today.isoformat(),
                    "appels": evaluated_deadlines,
                    "avertissements": deadline_warnings,
                },
                "neon": neon_json,
                "brief": brief,
                "actions": all_actions,
                "french_watch": {
                    "total": len(french_items),
                    "uniques": sum(1 for item in french_items if not item.get("duplicate_of")),
                    "doublons": sum(1 for item in french_items if item.get("duplicate_of")),
                    "sources": french_status,
                    "items": french_items,
                },
            }, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return {
            "ok": True,
            "summary": {
                "rapport": str(out_path),
                "octets": len(report.encode("utf-8")),
                "resume_json": str(summary_path),
                "actions_suivies": len(all_actions),
                "actions_prioritaires": len(priority_actions),
                "relecture_a_verifier": int((review_counts or {}).get("a_verifier") or 0),
                "pistes": len(pistes_items),
                "alertes_nouvelles": int((alert_counts or {}).get("nouvelles_ce_cycle") or 0),
                "suivis_dates_publiees": len(followup_check.get("signaux") or []),
                "fiches": int((fiches_counts or {}).get("total") or 0),
                "fusions_a_valider": int((identity_counts or {}).get("a_valider") or 0),
                "exports": len((export_manifest or {}).get("fichiers") or {}),
                "brief_archive": brief_archive,
            },
            "report_path": str(out_path),
        }


class CriticAgent:
    """Relit le rapport final et signale les manques (sections, liens, marqueurs incomplets)."""

    name = "critic"
    SECTIONS = [
        "# Brief de décision",
        "## 1. Ce qui a changé",
        "## 2. Ce que cela change pour le dossier",
        "## 3. Trois actions prioritaires",
        "## 4. Points à vérifier",
        "# Annexe — Rapport complet",
        "## 1. Résumé",
        "## 2. Suivi des échéances et des appels",
        "## 3. Articles",
        "## 4. Essais cliniques",
        "## 5. Découvertes",
        "## 6. Vérifications",
        "### 6.3 Chiffres clés du benchmark",
        "## 7. Tests",
        "## 8. Analyse Neon (mega prompt)",
        "## 9. Méthode et limites",
        "## 10. Registre des actions suivies",
        "## 11. Veille ciblée des sources françaises",
        "## 12. File de relecture humaine",
        "## 13. Pistes et preuves",
        "## 14. Depuis la dernière visite",
        "## 15. Identité et doublons des preuves",
        "## 16. Fiches de lecture structurées",
        "## 17. Alertes d'événements",
        "## 18. Tableau de bord longitudinal",
    ]

    def run(self, ctx: AgentContext) -> dict:
        report_path = (ctx.extra.get("synthesize") or {}).get("report_path")
        issues: list[str] = []
        if not report_path or not Path(report_path).exists():
            return {"ok": False, "summary": {"problemes": 1}, "issues": ["Rapport absent"]}
        text = Path(report_path).read_text(encoding="utf-8")
        for section in self.SECTIONS:
            if section not in text:
                issues.append(f"Section manquante : {section}")
        if "TODO" in text or "None" in text:
            issues.append("Marqueur incomplet dans le rapport (TODO ou None)")
        counts = ctx.store.counts()
        if counts["papers"] == 0 and counts["trials"] == 0:
            issues.append("Corpus vide")
        if "https://" not in text:
            issues.append("Aucun lien dans le rapport")
        return {
            "ok": not issues,
            "summary": {"problemes": len(issues), "octets_rapport": len(text.encode("utf-8"))},
            "issues": issues,
        }
