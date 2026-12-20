"""Suivi des échéances et des appels : lecture de appels.json et calcul des rappels J−30, J−7, J−1.

Aucun e-mail n'est envoyé et aucune tâche planifiée n'est créée : les rappels sont affichés dans le rapport.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config

REMINDER_OFFSETS = (("J−30", 30), ("J−7", 7), ("J−1", 1))
CLOSED_STATUSES = frozenset({
    "depose", "soumis", "soumise", "envoye", "envoyee", "transmis", "transmise",
    "abandonne", "abandonnee", "clos", "close", "cloture", "cloturee",
    "fait", "faite", "termine", "terminee", "no-go", "no go", "non",
})
CLOSED_PREFIXES = (
    "depose", "soumis", "envoye", "envoyee", "abandonn", "clotur", "termin", "clos", "no-go", "no go",
)
HOUR_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _normalize_key(value) -> str:
    decomposed = unicodedata.normalize("NFKD", _clean(value).lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def is_closed_status(status) -> bool:
    """Indique si le statut est final (déposé, abandonné, clos, etc.) et coupe les rappels."""
    key = _normalize_key(status)
    return key in CLOSED_STATUSES or any(key.startswith(prefix) for prefix in CLOSED_PREFIXES)


def deadline_label(item: dict) -> str:
    """Libellé lisible « appel — jalon » (ou « appel » seul)."""
    name = _clean(item.get("appel"))
    mark = _clean(item.get("jalon"))
    return f"{name} — {mark}" if mark else name


def short_deadline_label(item: dict) -> str:
    """Libellé compact pour le brief : nom court de l'appel (avant « — ») et jalon."""
    name = _clean(item.get("appel"))
    mark = _clean(item.get("jalon"))
    short = name.split(" — ", 1)[0].strip() if name else ""
    if short and mark:
        return f"{short} — {mark}"
    return short or mark or name


def count_calls(items) -> int:
    """Compte les appels distincts représentés par les échéances."""
    return len({_clean(item.get("appel")) for item in (items or []) if isinstance(item, dict) and _clean(item.get("appel"))})


def resolve_today(value=None) -> date:
    """Date de référence des rappels : Europe/Paris par défaut, sinon date locale."""
    if value is None:
        try:
            return datetime.now(ZoneInfo("Europe/Paris")).date()
        except Exception:  # noqa: BLE001
            return datetime.now().astimezone().date()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = _clean(value)[:10]
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Date de référence invalide : {value}") from exc


def format_date_fr(value) -> str:
    """Formate une date ISO en JJ/MM/AAAA."""
    if isinstance(value, str):
        value = date.fromisoformat(value[:10])
    elif isinstance(value, datetime):
        value = value.date()
    return value.strftime("%d/%m/%Y")


def load_deadlines(path=None) -> tuple[list[dict], list[str]]:
    """Charge appels.json. Retourne (appels valides triés, avertissements) sans lever d'exception."""
    target = Path(path) if path else config.DEADLINES_PATH
    warnings: list[str] = []
    if not target.exists() or not target.is_file():
        return [], [f"Fichier des échéances introuvable : {target.name}"]
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [], [f"Fichier des échéances illisible ({target.name}) : {exc}"]
    raw_items = data.get("appels") if isinstance(data, dict) else data
    if not isinstance(raw_items, list):
        return [], [f"Format invalide dans {target.name} : une liste « appels » est attendue"]
    items: list[dict] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(raw_items, 1):
        if not isinstance(raw, dict):
            warnings.append(f"Entrée #{index} ignorée : objet JSON attendu")
            continue
        name = _clean(raw.get("appel") or raw.get("nom"))
        if not name:
            warnings.append(f"Entrée #{index} ignorée : champ « appel » manquant")
            continue
        date_text = _clean(raw.get("date"))
        try:
            deadline_date = date.fromisoformat(date_text)
        except ValueError:
            warnings.append(
                f"Appel « {name} » ignoré : date ISO AAAA-MM-JJ attendue (reçu : {date_text or 'vide'})"
            )
            continue
        hour = _clean(raw.get("heure"))
        if hour and not HOUR_RE.match(hour):
            warnings.append(f"Appel « {name} » : heure invalide « {hour} » ignorée")
            hour = ""
        raw_statut = _clean(raw.get("statut"))
        raw_responsable = _clean(raw.get("responsable"))
        source = _clean(raw.get("source"))
        if not source:
            warnings.append(f"Appel « {name} » : champ « source » manquant")
        if not raw_statut:
            warnings.append(f"Appel « {name} » : champ « statut » manquant (valeur par défaut « à faire »)")
        if not raw_responsable:
            warnings.append(f"Appel « {name} » : champ « responsable » manquant (valeur par défaut « À attribuer »)")
        item_id = _clean(raw.get("id")) or f"appel-{index}"
        if item_id in seen_ids:
            warnings.append(f"Appel « {name} » ignoré : identifiant en double « {item_id} »")
            continue
        seen_ids.add(item_id)
        items.append({
            "id": item_id,
            "appel": name,
            "jalon": _clean(raw.get("jalon")),
            "date": deadline_date.isoformat(),
            "heure": hour,
            "source": source or "non renseignée",
            "statut": raw_statut or "à faire",
            "responsable": raw_responsable or "À attribuer",
            "note": _clean(raw.get("note")),
        })
    items.sort(key=lambda item: (item["date"], item["heure"] or "23:59", item["appel"]))
    return items, warnings


def evaluate_deadlines(items, today=None) -> list[dict]:
    """Enrichit chaque appel : jours restants, état et rappels J−30, J−7, J−1."""
    reference = resolve_today(today)
    evaluated: list[dict] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        try:
            deadline_date = date.fromisoformat(str(item.get("date") or "")[:10])
        except ValueError:
            continue
        days_left = (deadline_date - reference).days
        closed = is_closed_status(item.get("statut"))
        reminders: list[dict] = []
        for label, offset in REMINDER_OFFSETS:
            remind_on = deadline_date - timedelta(days=offset)
            if closed:
                state, state_label = "clos", "clos"
            elif days_left < 0:
                state, state_label = "depasse", "dépassé"
            elif reference > remind_on:
                state, state_label = "actif", "actif"
            elif reference == remind_on:
                state, state_label = "aujourdhui", "aujourd'hui"
            else:
                state, state_label = "a_venir", "à venir"
            reminders.append({
                "label": label,
                "date": remind_on.isoformat(),
                "state": state,
                "state_label": state_label,
            })
        if closed:
            state, state_label = "clos", "clos"
        elif days_left < 0:
            state, state_label = "depasse", f"échéance dépassée de {-days_left} j"
        elif days_left == 0:
            state, state_label = "aujourdhui", "aujourd'hui"
        else:
            state, state_label = "ouvert", f"dans {days_left} j"
        active = (
            [r["label"] for r in reminders if r["state"] in ("actif", "aujourdhui")]
            if not closed and days_left >= 0 else []
        )
        evaluated.append({
            **item,
            "jours_restants": days_left,
            "clos": closed,
            "etat": state,
            "etat_libelle": state_label,
            "rappels": reminders,
            "rappels_actifs": active,
        })
    return evaluated
