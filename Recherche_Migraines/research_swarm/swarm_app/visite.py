"""Synthèse « depuis votre dernière visite » : nouveautés, décisions et rappels."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import config
from .deadlines import evaluate_deadlines, format_date_fr, load_deadlines, resolve_today
from .health import load_health_snapshot

VISIT_STATE_KEY = "derniere_visite_le"


def _parse_dt(value):
    if value is None or str(value).strip() == "":
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            try:
                parsed = datetime.strptime(text[:10], "%Y-%m-%d")
            except ValueError as exc:
                raise ValueError(f"date de visite invalide : {value!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _short(text, limit: int = 120) -> str:
    value = " ".join(str(text or "").split())
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def build_since_last_visit(
    store,
    *,
    since=None,
    now=None,
    limit: int = 10,
    health_path=None,
) -> dict:
    """Résume ce qui a changé depuis la dernière visite marquée ou la date donnée."""
    reference = _parse_dt(now) if now is not None else datetime.now(timezone.utc)
    explicit = _parse_dt(since) if since is not None else None
    marker_raw = None
    if hasattr(store, "get_app_state"):
        marker_raw = store.get_app_state(VISIT_STATE_KEY)
    marker = explicit or _parse_dt(marker_raw)
    premiere_visite = marker is None
    if marker is None:
        marker = reference - timedelta(days=7)
    since_iso = marker.isoformat(timespec="seconds")
    try:
        cap = max(1, int(limit))
    except (TypeError, ValueError):
        cap = 10

    reviews = []
    if hasattr(store, "list_review_items"):
        reviews = store.list_review_items(limit=None)
    # Comparaison stricte : un élément créé ou relu dans la même seconde que le
    # marqueur de visite ne doit pas réapparaître comme nouveau.
    nouvelles_relectures_all = [
        item for item in reviews
        if str(item.get("created_at") or "") > since_iso
    ]
    nouvelles_relectures = nouvelles_relectures_all[:cap]
    decisions_all = [
        item for item in reviews
        if str(item.get("reviewed_at") or "") > since_iso
        and (
            str(item.get("status") or "a_verifier") != "a_verifier"
            or str(item.get("note") or "").strip()
        )
    ]
    decisions_recentes = decisions_all[:cap]

    pistes = store.list_pistes(limit=None) if hasattr(store, "list_pistes") else []
    pistes_nouvelles_all = [
        item for item in pistes if str(item.get("created_at") or "") > since_iso
    ]
    pistes_nouvelles = pistes_nouvelles_all[:cap]
    pistes_maj_all = [
        item for item in pistes
        if str(item.get("updated_at") or "") > since_iso
        and str(item.get("created_at") or "") <= since_iso
    ]
    pistes_maj = pistes_maj_all[:cap]

    action_events = []
    if hasattr(store, "list_actions"):
        for action in store.list_actions():
            for event in action.get("events") or []:
                if str(event.get("created_at") or "") <= since_iso:
                    continue
                action_events.append({
                    "action_id": action.get("id"),
                    "title": _short(action.get("title"), 120),
                    "event": str(event.get("event") or ""),
                    "detail": _short(event.get("detail"), 120),
                    "created_at": str(event.get("created_at") or ""),
                })
    action_events.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    action_events_total = len(action_events)
    action_events = action_events[:cap]

    echeances_proches = []
    try:
        items, _warnings = load_deadlines()
        evaluated = evaluate_deadlines(items, today=resolve_today(reference.date()))
        for item in evaluated:
            if item.get("clos"):
                continue
            days = item.get("jours_restants")
            if days is not None and int(days) <= 7:
                echeances_proches.append({
                    "appel": item.get("appel") or "",
                    "jalon": item.get("jalon") or "",
                    "date": item.get("date") or "",
                    "jours_restants": int(days),
                    "etat": item.get("etat_libelle") or "",
                })
    except Exception:  # noqa: BLE001
        echeances_proches = []
    echeances_proches.sort(key=lambda item: item.get("date") or "")
    echeances_proches = echeances_proches[:cap]

    health = None
    try:
        health = load_health_snapshot(health_path) if health_path else load_health_snapshot()
    except Exception:  # noqa: BLE001
        health = None
    alertes_sante = [str(a) for a in ((health or {}).get("alertes") or [])]

    derniere_sauvegarde = None
    try:
        from .backup import derniere_sauvegarde as _derniere_sauvegarde
        derniere_sauvegarde = _derniere_sauvegarde(config.BACKUP_DIR, now=reference)
    except Exception:  # noqa: BLE001
        derniere_sauvegarde = None

    counts = store.review_counts() if hasattr(store, "review_counts") else {}
    payload = {
        "depuis": since_iso,
        "jusqu_a": reference.isoformat(timespec="seconds"),
        "premiere_visite": premiere_visite,
        "marqueur_enregistre": marker_raw or "",
        "nouvelles_relectures": nouvelles_relectures,
        "nouvelles_relectures_total": len(nouvelles_relectures_all),
        "decisions_recentes": decisions_recentes,
        "decisions_recentes_total": len(decisions_all),
        "relecture_en_attente": int((counts or {}).get("a_verifier") or 0),
        "pistes_nouvelles": pistes_nouvelles,
        "pistes_nouvelles_total": len(pistes_nouvelles_all),
        "pistes_maj": pistes_maj,
        "pistes_maj_total": len(pistes_maj_all),
        "actions_evenements": action_events,
        "actions_evenements_total": action_events_total,
        "echeances_proches": echeances_proches,
        "alertes_sante": alertes_sante,
        "derniere_sauvegarde": derniere_sauvegarde,
    }
    payload["texte"] = format_since_text(payload)
    return payload


def format_since_text(payload: dict) -> str:
    payload = payload or {}
    try:
        since_dt = _parse_dt(payload.get("depuis"))
        since_label = since_dt.strftime("%d/%m/%Y %H:%M UTC") if since_dt else "date inconnue"
    except ValueError:
        since_label = str(payload.get("depuis") or "date inconnue")
    title = f"### Depuis le {since_label}"
    if payload.get("premiere_visite"):
        title += " (première visite : fenêtre de 7 jours)"
    lines = [title, ""]
    reviews_new = payload.get("nouvelles_relectures") or []
    decisions = payload.get("decisions_recentes") or []
    reviews_new_count = int(payload.get("nouvelles_relectures_total", len(reviews_new)))
    decisions_count = int(payload.get("decisions_recentes_total", len(decisions)))
    pending = int(payload.get("relecture_en_attente") or 0)
    if reviews_new or decisions or pending or reviews_new_count or decisions_count:
        lines.append(
            f"- **Relecture** : {reviews_new_count} nouvel(s) élément(s), "
            f"{decisions_count} décision(s) récente(s), {pending} en attente (annexe §12)."
        )
    pistes_new = payload.get("pistes_nouvelles") or []
    pistes_maj = payload.get("pistes_maj") or []
    pistes_new_count = int(payload.get("pistes_nouvelles_total", len(pistes_new)))
    pistes_maj_count = int(payload.get("pistes_maj_total", len(pistes_maj)))
    if pistes_new or pistes_maj or pistes_new_count or pistes_maj_count:
        lines.append(
            f"- **Pistes** : {pistes_new_count} nouvelle(s), {pistes_maj_count} mise(s) à jour (annexe §13)."
        )
    events = payload.get("actions_evenements") or []
    if events:
        snippets = [
            f"{_short(item.get('title'), 60)} ({item.get('event') or 'mise à jour'})"
            for item in events[:3]
        ]
        events_count = int(payload.get("actions_evenements_total", len(events)))
        lines.append(f"- **Actions** : {events_count} événement(s) — " + " ; ".join(snippets) + ".")
    deadlines = payload.get("echeances_proches") or []
    if deadlines:
        snippets = []
        for item in deadlines[:3]:
            label = " — ".join(part for part in (item.get("appel"), item.get("jalon")) if part)
            date_text = item.get("date") or ""
            try:
                date_text = format_date_fr(date_text)
            except (TypeError, ValueError):
                pass
            days = item.get("jours_restants")
            suffix = f" (dans {days} j)" if days is not None and days >= 0 else " (dépassée)"
            snippets.append(f"{_short(label, 70)} le {date_text}{suffix}")
        lines.append("- **Échéances proches** : " + " ; ".join(snippets) + ".")
    alerts = payload.get("alertes_sante") or []
    if alerts:
        lines.append("- **Alertes de santé** : " + " ; ".join(alerts[:3]) + ".")
    backup = payload.get("derniere_sauvegarde")
    if isinstance(backup, dict) and backup.get("nom"):
        age = backup.get("age_jours")
        age_text = f" (il y a {float(age):.1f} j)" if isinstance(age, (int, float)) else ""
        lines.append(f"- **Dernière sauvegarde** : {backup.get('nom')}{age_text}.")
    if len(lines) == 2:
        lines.append("- Aucun changement enregistré depuis cette date.")
    return "\n".join(lines)


def mark_visit(store, when=None, now=None) -> str:
    """Enregistre la date de visite courante dans l'état persistant."""
    reference = _parse_dt(when) if when is not None else _parse_dt(now) if now is not None else datetime.now(timezone.utc)
    stamp = reference.isoformat(timespec="seconds")
    if hasattr(store, "set_app_state"):
        store.set_app_state(VISIT_STATE_KEY, stamp, now=stamp)
    return stamp
