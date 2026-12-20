"""Santé de la veille : contrôles après cycle et fichier etat_veille.json.

Aucun e-mail n'est envoyé et aucune tâche planifiée n'est créée : les alertes
restent locales (journal et fichier JSON).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .http import merge_source_counters


def _parse_dt(value):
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


def report_age_hours(report_path, now=None) -> float | None:
    path = Path(report_path) if report_path else None
    if not path or not path.exists():
        return None
    reference = now or datetime.now(timezone.utc)
    if isinstance(reference, datetime) and reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return round(max(0.0, (reference - mtime).total_seconds() / 3600.0), 2)


def build_health_snapshot(
    *,
    run_id=None,
    run_row=None,
    results=None,
    report_path=None,
    store=None,
    now=None,
    client_stats=None,
) -> dict:
    """Contrôle durée, Neon, marge du prompt, sources, erreurs HTTP et âge du rapport."""
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    run_row = run_row or {}
    results = dict(results or {})
    row_summary = run_row.get("summary") if isinstance(run_row.get("summary"), dict) else {}
    if "scout" not in results and "scout" in row_summary:
        results["scout"] = {"summary": row_summary.get("scout") or {}}
    if "neon" not in results and "neon" in row_summary:
        results["neon"] = {"summary": row_summary.get("neon") or {}}
    scout_summary = ((results.get("scout") or {}).get("summary") or {})
    neon_res = results.get("neon") or {}
    neon_summary = neon_res.get("summary") or {}

    client_by_source = client_stats.get("by_source") if isinstance(client_stats, dict) else None
    error_counters = merge_source_counters(
        client_by_source, scout_summary.get("compteurs_erreurs_sources")
    )

    start = _parse_dt(run_row.get("started_at"))
    end = _parse_dt(run_row.get("finished_at")) or reference
    duration_s = round(max(0.0, (end - start).total_seconds()), 1) if start else 0.0

    neon_status = str(
        neon_res.get("status")
        or neon_res.get("statut")
        or neon_summary.get("statut")
        or neon_summary.get("status")
        or ""
    )
    neon_ok = bool(neon_res.get("ok", neon_status == "ok"))
    neon_elapsed = neon_res.get("elapsed_s")
    if neon_elapsed in (None, ""):
        neon_elapsed = neon_summary.get("secondes")
    try:
        neon_elapsed = round(float(neon_elapsed or 0.0), 1)
    except (TypeError, ValueError):
        neon_elapsed = 0.0
    prompt_chars = int(
        neon_res.get("prompt_chars")
        or neon_summary.get("prompt_chars")
        or 0
    )
    if not prompt_chars and store is not None and hasattr(store, "neon_run_for") and run_id is not None:
        row = store.neon_run_for(run_id)
        if row:
            prompt_chars = int(row.get("prompt_chars") or 0)
            if not neon_status:
                neon_status = str(row.get("status") or "")
            if not neon_elapsed:
                neon_elapsed = round(float(row.get("elapsed_s") or 0.0), 1)
    prompt_margin = int(config.NEON_MAX_PROMPT_CHARS - prompt_chars) if prompt_chars else 0

    source_health = {}
    if store is not None and hasattr(store, "list_french_source_health"):
        source_health = {str(h.get("source")): h for h in store.list_french_source_health()}
    sources = [s for s in (scout_summary.get("veille_fr_sources") or []) if isinstance(s, dict)]
    empty_sources: list[str] = []
    error_sources: list[str] = []
    old_sources: list[str] = []
    undated_sources: list[str] = []
    recent_dates: dict[str, str] = {}
    prolonged: list[dict] = []
    prolonged_names: set[str] = set()
    for status in sources:
        source = str(status.get("source") or "?")
        label = str(status.get("label") or source)
        ok = bool(status.get("ok"))
        items = int(status.get("items") or 0)
        health = source_health.get(source) or {}
        if not ok:
            error_sources.append(label)
        elif items == 0:
            empty_sources.append(label)
        elif "recents" in status and int(status.get("recents") or 0) == 0:
            if int(status.get("anciens") or 0) > 0:
                old_sources.append(label)
            elif int(status.get("sans_date") or 0) > 0:
                undated_sources.append(label)
            elif str(status.get("state") or "") == "ancien":
                old_sources.append(label)
            elif str(status.get("state") or "") == "sans_date":
                undated_sources.append(label)
        recent_date = str(
            status.get("dernier_element_recent") or health.get("last_recent_item_date") or ""
        )
        if recent_date:
            recent_dates[label] = recent_date[:10]
        silence = int(status.get("silence_cycles") or health.get("silence_cycles") or 0)
        if silence >= int(config.FRENCH_SOURCE_SILENCE_ALERT_CYCLES):
            prolonged.append({"source": label, "cycles": silence})
            prolonged_names.add(label)
    empty_unprolonged = [label for label in empty_sources if label not in prolonged_names]

    report_missing_for_cycle = not report_path
    path = Path(report_path) if report_path else Path(config.DOCS_DIR_DEFAULT) / "RAPPORT_ESSAIM.md"
    age_hours = report_age_hours(path, reference)

    alerts: list[str] = []
    run_status = str(run_row.get("status") or "").strip()
    stop_info = row_summary.get("_arret") if isinstance(row_summary.get("_arret"), dict) else {}
    failed_agents = [
        str(name) for name, result in results.items()
        if isinstance(result, dict) and result.get("ok") is False
    ]
    if stop_info:
        alerts.append(
            f"Cycle borné : {stop_info.get('raison') or 'arrêt'} avant l'étape "
            f"{stop_info.get('prochaine_etape') or '?'} ; reprise automatique dans watch "
            "ou avec run --reprendre."
        )
    elif run_status and run_status != "ok":
        detail = ", ".join(failed_agents) if failed_agents else "voir journal"
        alerts.append(f"Cycle partiel : {detail}.")
    elif failed_agents:
        alerts.append("Agents en échec : " + ", ".join(failed_agents) + ".")
    if duration_s > float(config.HEALTH_MAX_CYCLE_SECONDS):
        alerts.append(
            f"Cycle long : {duration_s:.0f} s (seuil {config.HEALTH_MAX_CYCLE_SECONDS} s)."
        )
    if neon_status and neon_status != "ignore":
        if neon_status != "ok" or not neon_ok:
            err = str(neon_res.get("error") or neon_summary.get("erreur") or "erreur non précisée")
            alerts.append(f"Analyse Neon indisponible : {err[:120]}.")
        elif neon_elapsed > float(config.HEALTH_NEON_WARN_SECONDS):
            alerts.append(
                f"Analyse Neon lente : {neon_elapsed:.0f} s (seuil {config.HEALTH_NEON_WARN_SECONDS} s)."
            )
    if prompt_chars and prompt_margin < int(config.HEALTH_PROMPT_MARGIN_WARN):
        alerts.append(
            f"Marge du prompt faible : {prompt_margin} caractères (seuil {config.HEALTH_PROMPT_MARGIN_WARN})."
        )
    registry_errors = sorted({
        str(entry.get("source"))
        for entry in (scout_summary.get("erreurs") or [])
        if isinstance(entry, dict) and entry.get("source") in ("ctis", "ictrp")
    })
    if registry_errors:
        alerts.append("Registres d'essais en erreur : " + ", ".join(registry_errors) + ".")
    quota_sources = [
        (source, counts)
        for source, counts in error_counters.items()
        if counts["429"] + counts["403"] >= int(config.HEALTH_QUOTA_ERROR_ALERT_THRESHOLD)
    ]
    if quota_sources:
        detail = ", ".join(
            f"{source} (429 : {counts['429']}, 403 : {counts['403']})"
            for source, counts in quota_sources
        )
        alerts.append("Quota ou accès limité par source : " + detail + ".")
    if sources:
        if error_sources:
            alerts.append("Sources en erreur : " + ", ".join(error_sources) + ".")
        if empty_unprolonged:
            alerts.append("Sources sans élément : " + ", ".join(empty_unprolonged) + ".")
        if old_sources:
            alerts.append("Sources joignables mais contenu ancien : " + ", ".join(old_sources) + ".")
        if undated_sources:
            alerts.append("Sources joignables mais contenu sans date : " + ", ".join(undated_sources) + ".")
        if prolonged:
            detail = ", ".join(f"{item['source']} ({item['cycles']} cycles)" for item in prolonged)
            alerts.append(
                f"Silence prolongé (seuil {config.FRENCH_SOURCE_SILENCE_ALERT_CYCLES} cycles) : {detail}."
            )
    if report_missing_for_cycle:
        if age_hours is None:
            alerts.append(f"Rapport non produit pour ce cycle et introuvable : {path}.")
        else:
            alerts.append(
                f"Rapport non produit pour ce cycle (dernier rapport : {age_hours:.1f} h)."
            )
    elif age_hours is None:
        alerts.append(f"Rapport introuvable : {path}.")
    elif age_hours > float(config.HEALTH_REPORT_MAX_AGE_HOURS):
        alerts.append(
            f"Rapport ancien : {age_hours:.1f} h (seuil {config.HEALTH_REPORT_MAX_AGE_HOURS:.0f} h)."
        )

    return {
        "genere_le": reference.isoformat(timespec="seconds"),
        "cycle": run_id,
        "statut": "alerte" if alerts else "ok",
        "alertes": alerts,
        "indicateurs": {
            "duree_cycle_s": duration_s,
            "duree_neon_s": neon_elapsed,
            "neon_statut": neon_status or "non_execute",
            "prompt_chars": prompt_chars,
            "marge_prompt_chars": prompt_margin,
            "sources_vides": empty_sources,
            "sources_erreur": error_sources,
            "registres_essais_erreur": registry_errors,
            "compteurs_erreurs_sources": error_counters,
            "sources_contenu_ancien": old_sources,
            "sources_sans_date": undated_sources,
            "sources_dernier_element_recent": recent_dates,
            "silences_prolonges": prolonged,
            "cycle_interrompu": bool(stop_info),
            "prochaine_etape": str(stop_info.get("prochaine_etape") or ""),
            "age_rapport_heures": age_hours,
            "rapport": str(path),
        },
        "seuils": {
            "duree_cycle_s": config.HEALTH_MAX_CYCLE_SECONDS,
            "duree_neon_s": config.HEALTH_NEON_WARN_SECONDS,
            "marge_prompt_chars": config.HEALTH_PROMPT_MARGIN_WARN,
            "age_rapport_heures": config.HEALTH_REPORT_MAX_AGE_HOURS,
            "silence_sources_cycles": config.FRENCH_SOURCE_SILENCE_ALERT_CYCLES,
            "fraicheur_sources_jours": config.FRENCH_SOURCE_FRESHNESS_DAYS,
            "erreurs_quota_par_source": config.HEALTH_QUOTA_ERROR_ALERT_THRESHOLD,
            "budget_cycle_s": config.CYCLE_BUDGET_SECONDS,
        },
    }


def write_health_snapshot(snapshot: dict, path=None) -> Path:
    target = Path(path) if path else Path(config.HEALTH_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_health_snapshot(path=None) -> dict | None:
    target = Path(path) if path else Path(config.HEALTH_PATH)
    if not target.exists():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def format_health_log(snapshot: dict) -> str:
    alerts = snapshot.get("alertes") or []
    if alerts:
        return "ALERTE VEILLE : " + " ; ".join(str(a) for a in alerts)
    return "Santé veille : OK"
