"""Historique des cycles et calcul des tendances sur 7 jours."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from . import config
from .actions import actions_summary, pluralize
from .benchmark import summarize_benchmark_checks


def _parse_dt(value) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _iso_now(now=None) -> datetime:
    if isinstance(now, datetime):
        return now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def _duration_seconds(run_row) -> float:
    row = run_row or {}
    start = _parse_dt(row.get("started_at"))
    end = _parse_dt(row.get("finished_at"))
    if start and end:
        return max(0.0, round((end - start).total_seconds(), 1))
    return 0.0


def build_history_record(
    *,
    run_id,
    run_row=None,
    counts=None,
    actions=None,
    evaluated_deadlines=None,
    verifications=None,
    neon_result=None,
    french_status=None,
    report_chars: int = 0,
    brief_chars: int = 0,
    now=None,
) -> dict:
    """Construit le relevé d'un cycle à partir des données du rapport."""
    counts = counts or {}
    actions = list(actions or [])
    evaluated_deadlines = list(evaluated_deadlines or [])
    verifications = list(verifications or [])
    action_info = actions_summary(actions, run_id)
    benchmark_checks = [v for v in verifications if v.get("kind") == "benchmark"]
    bench = summarize_benchmark_checks(benchmark_checks)
    open_deadlines = [
        d for d in evaluated_deadlines
        if not d.get("clos") and (d.get("jours_restants") or 0) >= 0
    ]
    open_deadlines.sort(key=lambda d: (d.get("date") or "", d.get("heure") or ""))
    next_deadline = open_deadlines[0].get("date") if open_deadlines else ""
    neon = neon_result or {}
    neon_summary = neon.get("summary") or {}
    neon_status = str(neon.get("status") or neon_summary.get("statut") or "")
    neon_elapsed = neon.get("elapsed_s")
    if neon_elapsed in (None, ""):
        neon_elapsed = neon_summary.get("secondes")
    try:
        neon_elapsed = float(neon_elapsed or 0.0)
    except (TypeError, ValueError):
        neon_elapsed = 0.0
    prompt_chars = int(
        neon.get("prompt_chars")
        or neon_summary.get("prompt_chars")
        or counts.get("prompt_chars")
        or 0
    )
    statuses = [s for s in (french_status or []) if isinstance(s, dict)]
    sources_ok = sum(1 for s in statuses if s.get("ok"))
    sources_empty = sum(1 for s in statuses if s.get("ok") and int(s.get("items") or 0) == 0)
    sources_error = sum(1 for s in statuses if not s.get("ok"))
    details = {
        "actions_review_points": action_info.get("points_revue", 0),
        "next_deadline_label": (
            f"{open_deadlines[0].get('appel') or ''} — {open_deadlines[0].get('jalon') or ''}".strip(" —")
            if open_deadlines else ""
        ),
        "french_unique": int(counts.get("french_unique") or 0),
    }
    return {
        "run_id": int(run_id) if run_id is not None else None,
        "recorded_at": _iso_now(now).isoformat(timespec="seconds"),
        "cycle_status": str((run_row or {}).get("status") or counts.get("cycle_status") or ""),
        "duration_s": _duration_seconds(run_row),
        "papers": int(counts.get("papers") or 0),
        "trials": int(counts.get("trials") or 0),
        "pmc_papers": int(counts.get("pmc_papers") or 0),
        "french_unique": int(counts.get("french_unique") or 0),
        "french_duplicates": int(counts.get("french_duplicates") or 0),
        "actions_total": int(action_info.get("total") or 0),
        "actions_open": int(action_info.get("ouvertes") or 0),
        "actions_closed": int(action_info.get("cloturees") or 0),
        "benchmark_total": int(bench.get("total") or 0),
        "benchmark_ecarts": int(bench.get("ecarts") or 0),
        "benchmark_a_reconfirmer": int(bench.get("a_reconfirmer") or 0),
        "benchmark_confirmes": int(bench.get("confirmes") or 0),
        "deadlines_open": len(open_deadlines),
        "next_deadline_date": str(next_deadline or ""),
        "neon_status": neon_status,
        "neon_elapsed_s": neon_elapsed,
        "prompt_chars": prompt_chars,
        "prompt_margin": int(config.NEON_MAX_PROMPT_CHARS - prompt_chars) if prompt_chars else 0,
        "sources_ok": sources_ok,
        "sources_empty": sources_empty,
        "sources_error": sources_error,
        "report_chars": int(report_chars or 0),
        "brief_chars": int(brief_chars or 0),
        "details": details,
    }


def summarize_trends(
    history,
    current=None,
    days: int = 7,
    now=None,
    default_next_deadline: str = "",
) -> dict:
    """Compare le cycle courant au relevé le plus proche de la fenêtre (7 jours par défaut)."""
    window = max(1, int(days or 7))
    now_dt = _iso_now(now)
    target = now_dt - timedelta(days=window)
    prior: list[tuple[datetime, dict]] = []
    current_run = (current or {}).get("run_id")
    for record in history or []:
        if current_run is not None and record.get("run_id") == current_run:
            continue
        recorded = _parse_dt(record.get("recorded_at"))
        if recorded is None:
            continue
        prior.append((recorded, record))
    prior.sort(key=lambda pair: (pair[0], int(pair[1].get("run_id") or 0)))
    if not prior:
        return {"available": False, "days": window, "raise": "historique insuffisant"}
    older = [pair for pair in prior if pair[0] <= target]
    baseline_dt, baseline = older[-1] if older else prior[0]
    current = current or {}
    def value(key: str) -> int:
        val = current.get(key)
        if val is None:
            val = baseline.get(key) or 0
        try:
            return int(val or 0)
        except (TypeError, ValueError):
            return 0
    articles_delta = value("papers") - int(baseline.get("papers") or 0)
    trials_delta = value("trials") - int(baseline.get("trials") or 0)
    french_delta = value("french_unique") - int(baseline.get("french_unique") or 0)
    closed_now = value("actions_closed")
    closed_delta = closed_now - int(baseline.get("actions_closed") or 0)
    return {
        "available": True,
        "days": window,
        "depuis_cycle": baseline.get("run_id"),
        "enregistre_le": baseline.get("recorded_at"),
        "span_hours": round(max(0.0, (now_dt - baseline_dt).total_seconds() / 3600.0), 1),
        "articles_delta": articles_delta,
        "essais_delta": trials_delta,
        "french_unique_delta": french_delta,
        "actions_closes": closed_now,
        "actions_closes_delta": closed_delta,
        "benchmark_ecarts": value("benchmark_ecarts"),
        "next_deadline_date": str(current.get("next_deadline_date") or default_next_deadline or ""),
    }


def format_trends_line(trends: dict | None) -> str:
    """Phrase compacte pour le brief (aucune ligne si l'historique manque)."""
    if not trends or not trends.get("available"):
        return ""
    def signed(count: int, singular: str, plural: str) -> str:
        prefix = "+" if count > 0 else ""
        word = plural if abs(count) >= 2 else singular
        return f"{prefix}{count} {word}"
    parts = [
        signed(int(trends.get("articles_delta") or 0), "article", "articles"),
        signed(int(trends.get("essais_delta") or 0), "essai", "essais"),
        signed(int(trends.get("actions_closes_delta") or 0), "action close", "actions closes"),
        pluralize(int(trends.get("benchmark_ecarts") or 0), "écart benchmark", "écarts benchmark"),
    ]
    deadline = str(trends.get("next_deadline_date") or "")
    tail = ""
    if deadline:
        try:
            y, m, d = deadline[:10].split("-")
            tail = f" ; prochaine échéance {d}/{m}/{y}"
        except ValueError:
            tail = ""
    return f"**Tendance {int(trends.get('days') or 7)} j** : " + ", ".join(parts) + tail + "."


def backfill_cycle_history(store) -> int:
    """Reconstruit l'historique des cycles déjà exécutés à partir de la table runs."""
    from .actions import canonical_action_status, is_closed_action_status

    with store._conn() as conn:
        existing = {int(row["run_id"]) for row in conn.execute("SELECT run_id FROM cycle_history")}
        run_rows = conn.execute("SELECT * FROM runs ORDER BY id ASC").fetchall()
    actions = store.list_actions() if hasattr(store, "list_actions") else []
    added = 0
    for row in run_rows:
        run = dict(row)
        run_id = int(run["id"])
        if run_id in existing:
            continue
        try:
            summary = json.loads(run.get("summary") or "{}")
        except (TypeError, json.JSONDecodeError):
            summary = {}
        if not isinstance(summary, dict):
            continue
        scout = summary.get("scout") if isinstance(summary.get("scout"), dict) else {}
        if "papers" not in scout and "trials" not in scout:
            continue
        papers = int(scout.get("papers") or 0)
        trials = int(scout.get("trials") or 0)
        pmc_papers = int(scout.get("pmc_papers") or 0)
        total_fr = int(scout.get("french_watch") or 0)
        fr_dups = int(scout.get("french_watch_duplicates") or 0)
        if total_fr == 0:
            total_fr = int(scout.get("veille_fr_total") or 0)
        french_unique = max(0, total_fr - fr_dups)
        total_actions, closed_actions = 0, 0
        for action in actions:
            first = action.get("first_seen_run")
            if first is None or int(first) > run_id:
                continue
            total_actions += 1
            if not is_closed_action_status(action.get("status")):
                continue
            status_runs = [
                int(event.get("run_id"))
                for event in (action.get("events") or [])
                if event.get("event") == "statut" and event.get("run_id") is not None
            ]
            if status_runs:
                if max(status_runs) <= run_id:
                    closed_actions += 1
            elif action.get("last_seen_run") is None or int(action.get("last_seen_run") or 0) <= run_id:
                closed_actions += 1
        verify = summary.get("verify") if isinstance(summary.get("verify"), dict) else {}
        bench = verify.get("benchmark") if isinstance(verify.get("benchmark"), dict) else {}
        benchmarks_ecarts = int(bench.get("ecart") or 0)
        benchmarks_reconfirm = int(bench.get("a_reconfirmer") or 0)
        neon = summary.get("neon") if isinstance(summary.get("neon"), dict) else {}
        synth = summary.get("synthesize") if isinstance(summary.get("synthesize"), dict) else {}
        started = _parse_dt(run.get("started_at"))
        finished = _parse_dt(run.get("finished_at"))
        duration = (finished - started).total_seconds() if started and finished else 0.0
        sources = scout.get("veille_fr_sources") or []
        statuses = [s for s in sources if isinstance(s, dict)]
        statuses_ok = sum(1 for s in statuses if s.get("ok"))
        statuses_empty = sum(1 for s in statuses if s.get("ok") and int(s.get("items") or 0) == 0)
        statuses_error = sum(1 for s in statuses if not s.get("ok"))
        record = {
            "run_id": run_id,
            "recorded_at": run.get("finished_at") or run.get("started_at") or "",
            "cycle_status": run.get("status") or "",
            "duration_s": max(0.0, round(duration, 1)),
            "papers": papers,
            "trials": trials,
            "pmc_papers": pmc_papers,
            "french_unique": french_unique,
            "french_duplicates": fr_dups,
            "actions_total": total_actions,
            "actions_open": max(0, total_actions - closed_actions),
            "actions_closed": closed_actions,
            "benchmark_total": benchmarks_ecarts + benchmarks_reconfirm,
            "benchmark_ecarts": benchmarks_ecarts,
            "benchmark_a_reconfirmer": benchmarks_reconfirm,
            "benchmark_confirmes": 0,
            "deadlines_open": 0,
            "next_deadline_date": "",
            "neon_status": str(neon.get("statut") or ""),
            "neon_elapsed_s": float(neon.get("secondes") or 0.0),
            "prompt_chars": 0,
            "prompt_margin": 0,
            "sources_ok": statuses_ok,
            "sources_empty": statuses_empty,
            "sources_error": statuses_error,
            "report_chars": int(synth.get("octets") or 0),
            "brief_chars": 0,
            "details": {"backfill": True},
        }
        if record["recorded_at"]:
            store.record_cycle_history(record)
            added += 1
    return added


def backfill_french_source_health(store) -> int:
    """Rejoue les états de sources des derniers runs pour initialiser les compteurs."""
    with store._conn() as conn:
        run_rows = conn.execute("SELECT * FROM runs ORDER BY id ASC").fetchall()
    updated = 0
    for row in run_rows:
        run = dict(row)
        try:
            summary = json.loads(run.get("summary") or "{}")
        except (TypeError, json.JSONDecodeError):
            continue
        scout = summary.get("scout") if isinstance(summary, dict) and isinstance(summary.get("scout"), dict) else {}
        statuses = scout.get("veille_fr_sources") or []
        if not statuses:
            continue
        # Les anciens relevés sans champ state restent exploitables via ok/items.
        normalized = []
        for status in statuses:
            if not isinstance(status, dict):
                continue
            item = dict(status)
            if not item.get("state"):
                if not item.get("ok"):
                    item["state"] = "erreur"
                else:
                    item["state"] = "ok" if int(item.get("items") or 0) > 0 else "vide"
            normalized.append(item)
        store.update_french_source_health(normalized, run_id=int(run["id"]), now=run.get("finished_at"))
        updated += 1
    return updated
