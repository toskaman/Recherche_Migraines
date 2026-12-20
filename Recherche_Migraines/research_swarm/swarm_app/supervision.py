"""Supervision locale de la veille planifiée : rapport, verrou, reprise, sauvegarde."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import config
from .backup import derniere_sauvegarde
from .health import load_health_snapshot, report_age_hours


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


def _age_hours(stamp, reference: datetime) -> float | None:
    parsed = _parse_dt(stamp)
    if parsed is None:
        return None
    return round(max(0.0, (reference - parsed).total_seconds() / 3600.0), 2)


def _lock_snapshot(lock_path=None) -> dict:
    path = Path(lock_path) if lock_path else config.WATCH_LOCK_PATH
    info = {"chemin": str(path), "present": False, "pid": None, "vivant": False}
    if not path.exists():
        return info
    info["present"] = True
    try:
        lines = path.read_text(encoding="utf-8").strip().splitlines()
        pid = int(lines[0]) if lines and lines[0].strip().isdigit() else 0
    except OSError:
        pid = 0
    info["pid"] = pid or None
    if pid > 0:
        from .orchestrator import _pid_alive

        info["vivant"] = bool(_pid_alive(pid))
    return info


def supervision_snapshot(
    store,
    *,
    now=None,
    report_path=None,
    lock_path=None,
    backup_dir=None,
    health_path=None,
) -> dict:
    """Contrôle l'état de la veille planifiée et produit des alertes locales."""
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    alerts: list[str] = []

    last_cycle = None
    if hasattr(store, "last_cycle_run"):
        try:
            last_cycle = store.last_cycle_run()
        except Exception:  # noqa: BLE001
            last_cycle = None
    cycle_info = {"run_id": None, "statut": None, "age_heures": None}
    if last_cycle:
        stamp = last_cycle.get("finished_at") or last_cycle.get("started_at") or ""
        age = _age_hours(stamp, reference)
        cycle_info = {
            "run_id": last_cycle.get("id"),
            "statut": last_cycle.get("status"),
            "age_heures": age,
        }
        if age is None or age > float(config.SUPERVISION_CYCLE_MAX_AGE_HOURS):
            alerts.append(
                f"Dernier cycle ancien : {age if age is not None else '?'} h "
                f"(seuil {config.SUPERVISION_CYCLE_MAX_AGE_HOURS:.0f} h)."
            )
        if str(last_cycle.get("status") or "") == "partial":
            alerts.append(f"Dernier cycle partiel (run {last_cycle.get('id')}).")
    else:
        alerts.append("Aucun cycle enregistré.")

    path = Path(report_path) if report_path else (config.DOCS_DIR_DEFAULT / "RAPPORT_ESSAIM.md")
    report_age = report_age_hours(path, reference)
    if report_age is None:
        alerts.append(f"Rapport introuvable : {path}.")
    elif report_age > float(config.SUPERVISION_REPORT_MAX_AGE_HOURS):
        alerts.append(
            f"Rapport ancien : {report_age:.1f} h "
            f"(seuil {config.SUPERVISION_REPORT_MAX_AGE_HOURS:.0f} h)."
        )

    checkpoint = None
    checkpoint_info = None
    if hasattr(store, "latest_resumable_checkpoint"):
        try:
            checkpoint = store.latest_resumable_checkpoint()
        except Exception:  # noqa: BLE001
            checkpoint = None
    if checkpoint:
        age = _age_hours(checkpoint.get("updated_at"), reference)
        state = checkpoint.get("state") if isinstance(checkpoint.get("state"), dict) else {}
        checkpoint_info = {
            "run_id": checkpoint.get("run_id"),
            "statut": checkpoint.get("status"),
            "age_heures": age,
            "prochaine_etape": state.get("prochaine_etape") or "",
        }
        if age is None or age > float(config.SUPERVISION_CHECKPOINT_MAX_AGE_HOURS):
            alerts.append(
                f"Point de reprise ancien : run {checkpoint.get('run_id')}, "
                f"étape {checkpoint_info['prochaine_etape'] or '?'} "
                f"({age if age is not None else '?'} h)."
            )

    lock = _lock_snapshot(lock_path)
    if lock["present"] and not lock["vivant"]:
        alerts.append(
            f"Verrou watch orphelin : {lock['chemin']} (PID {lock['pid'] or '?'})."
        )

    backup = derniere_sauvegarde(backup_dir, now=reference)
    if backup is None:
        alerts.append("Aucune sauvegarde trouvée.")
    elif backup.get("age_jours") is not None and float(backup["age_jours"]) > float(
        config.SUPERVISION_BACKUP_MAX_AGE_DAYS
    ):
        alerts.append(
            f"Sauvegarde ancienne : {backup['nom']} ({float(backup['age_jours']):.1f} j, "
            f"seuil {config.SUPERVISION_BACKUP_MAX_AGE_DAYS:.0f} j)."
        )

    health = None
    try:
        health = load_health_snapshot(health_path) if health_path else load_health_snapshot()
    except Exception:  # noqa: BLE001
        health = None
    health_alerts = [str(a) for a in ((health or {}).get("alertes") or [])]
    for alert in health_alerts:
        alerts.append(f"Alerte santé : {alert}")

    return {
        "genere_le": reference.isoformat(timespec="seconds"),
        "ok": not alerts,
        "alertes": alerts,
        "dernier_cycle": cycle_info,
        "rapport": {"chemin": str(path), "existe": path.exists(), "age_heures": report_age},
        "point_reprise": checkpoint_info,
        "verrou": lock,
        "derniere_sauvegarde": backup,
        "alertes_sante": health_alerts,
        "seuils": {
            "cycle_max_age_heures": config.SUPERVISION_CYCLE_MAX_AGE_HOURS,
            "rapport_max_age_heures": config.SUPERVISION_REPORT_MAX_AGE_HOURS,
            "point_reprise_max_age_heures": config.SUPERVISION_CHECKPOINT_MAX_AGE_HOURS,
            "sauvegarde_max_age_jours": config.SUPERVISION_BACKUP_MAX_AGE_DAYS,
        },
    }


def format_supervision_log(snapshot: dict) -> str:
    alerts = (snapshot or {}).get("alertes") or []
    if alerts:
        return "ALERTE SUPERVISION : " + " ; ".join(str(a) for a in alerts)
    return "Supervision veille : OK"
