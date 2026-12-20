"""Actions suivies : normalisation, rapprochement automatique et statuts."""
from __future__ import annotations

import difflib
import re
import unicodedata
from datetime import date, timedelta

from . import config
from .deadlines import deadline_label, format_date_fr, resolve_today

ACTION_STATUSES = ("à faire", "en cours", "faite", "abandonnée")
CLOSED_ACTION_STATUSES = frozenset({"faite", "abandonnée"})
ACTION_MATCH_THRESHOLD = 0.55
ACTION_DUPLICATE_REVIEW_THRESHOLD = 0.65
MAX_ACTIONS_PER_CYCLE = 10

_MONTHS = {
    "janv": 1, "janvier": 1, "fevr": 2, "fevrier": 2, "mars": 3,
    "avr": 4, "avril": 4, "mai": 5, "juin": 6, "juil": 7, "juillet": 7,
    "aout": 8, "sept": 9, "septembre": 9, "oct": 10, "octobre": 10,
    "nov": 11, "novembre": 11, "dec": 12, "decembre": 12,
}
_SLASH_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
_DAY_MONTH_RE = re.compile(
    r"\b(\d{1,2})\s+(janv|janvier|fevr|fevrier|mars|avr|avril|mai|juin|juil|juillet|"
    r"aout|sept|septembre|oct|octobre|nov|novembre|dec|decembre)\b\.?(?:\s+(20\d{2}))?"
)
_HORIZON_DAYS_RE = re.compile(r"\b(\d{1,2})\s*jours?\b")
_IMPACT_KEYWORDS = (
    "deposer", "soumettre", "candidature", "note d intention", "lettre d intention",
    "dossier complet", "echeance", "budget", "financement", "partenariat",
    "caution", "accord de principe", "verrouiller", "conformite", "reconfirmer",
    "appel", "guichet", "date limite",
)

GENERIC_FALLBACK_ACTIONS = (
    "Relire l'analyse du cycle et vérifier les points à contrôler",
    "Mettre à jour le statut des actions suivies dans le registre",
    "Préparer le prochain cycle : vérifier les échéances et les sources",
)

STOPWORDS = frozenset(
    "le la les de des du un une et ou pour avec sans sur dans au aux en par a d l est sont "
    "vers afin comme plus moins qui que quoi dont ce cette ces son sa ses leur leurs il elle "
    "on nous vous je tu ne pas se y".split()
)


def clean_markdown(text) -> str:
    """Retire le balisage Markdown simple et normalise les espaces."""
    value = str(text or "")
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    value = value.replace("**", "").replace("__", "").replace("`", "")
    return re.sub(r"\s+", " ", value).strip()


def pluralize(count, singular: str, plural: str | None = None) -> str:
    """Accorde un compteur : 0 et 1 au singulier, 2 et plus au pluriel."""
    word = singular if abs(int(count)) < 2 else (plural or singular + "s")
    return f"{count} {word}"


def normalize_action_text(text) -> str:
    """Clé normalisée d'une action : minuscules, sans accents, sans ponctuation."""
    decomposed = unicodedata.normalize("NFKD", clean_markdown(text).lower())
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", plain).strip()


def _similarity_views(text) -> list[str]:
    """Formes comparables d'une action : texte complet, sans parenthèses, puis amorce courte."""
    cleaned = clean_markdown(text)
    stripped = re.sub(r"\([^)]*\)", " ", cleaned)
    stripped = re.sub(r"\s+", " ", stripped).strip()
    candidates = [normalize_action_text(cleaned), normalize_action_text(stripped)]
    short = re.split(r"\s*[:;,]\s*", stripped, maxsplit=1)[0].strip()
    if len(short) >= 12:
        candidates.append(normalize_action_text(short))
    shorter = re.split(r"\s+et\s+", short, maxsplit=1, flags=re.I)[0].strip()
    if len(shorter) >= 12:
        candidates.append(normalize_action_text(shorter))
    views: list[str] = []
    for candidate in candidates:
        if candidate and candidate not in views:
            views.append(candidate)
    return views


def action_similarity(a, b) -> float:
    """Proximité entre deux libellés d'action (séquence ou mots communs, avec garde-fou)."""
    views_a, views_b = _similarity_views(a), _similarity_views(b)
    if not views_a or not views_b:
        return 0.0
    if views_a[0] == views_b[0]:
        return 1.0
    best = 0.0
    for na in views_a:
        tokens_a = {w for w in na.split() if len(w) > 2 and w not in STOPWORDS}
        for nb in views_b:
            sequence = difflib.SequenceMatcher(None, na, nb).ratio()
            tokens_b = {w for w in nb.split() if len(w) > 2 and w not in STOPWORDS}
            shared = len(tokens_a & tokens_b)
            union = tokens_a | tokens_b
            jaccard = shared / len(union) if union else 0.0
            overlap = shared / min(len(tokens_a), len(tokens_b)) if tokens_a and tokens_b else 0.0
            if jaccard >= 0.4 or sequence >= 0.65:
                score = max(sequence, jaccard)
            else:
                score = jaccard
            if shared >= 3 and overlap >= 0.7:
                score = max(score, overlap)
            if score > best:
                best = score
    return best


def canonical_action_status(value) -> str:
    """Retourne un statut canonique parmi ACTION_STATUSES ; lève ValueError sinon."""
    decomposed = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    key = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    key = re.sub(r"\s+", " ", key).strip()
    aliases = {
        "a faire": "à faire", "afaire": "à faire", "todo": "à faire",
        "ouverte": "à faire", "nouvelle": "à faire",
        "en cours": "en cours", "encours": "en cours", "in progress": "en cours",
        "faite": "faite", "fait": "faite", "terminee": "faite", "termine": "faite",
        "done": "faite", "close": "faite", "clos": "faite",
        "abandonnee": "abandonnée", "abandonne": "abandonnée", "abandon": "abandonnée",
        "abandoned": "abandonnée",
    }
    if key in aliases:
        return aliases[key]
    raise ValueError(f"Statut d'action invalide : {value!r} (attendu : {', '.join(ACTION_STATUSES)})")


def is_closed_action_status(value) -> bool:
    try:
        return canonical_action_status(value) in CLOSED_ACTION_STATUSES
    except ValueError:
        return False


def action_horizon_rank(horizon) -> int:
    text = clean_markdown(horizon).lower()
    if "7" in text:
        return 0
    if "30" in text:
        return 1
    if "échéance" in text or "echeance" in text:
        return 2
    return 3


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _action_date_text(text) -> str:
    """Texte d'action en minuscules sans accents, mais avec ponctuation (dates)."""
    value = clean_markdown(text).lower()
    decomposed = unicodedata.normalize("NFKD", value)
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", plain).strip()


def parse_action_deadline(action, today=None) -> date | None:
    """Estime l'échéance réelle d'une action depuis son texte ou son horizon."""
    reference = resolve_today(today)
    title = _action_date_text((action or {}).get("title") or (action or {}).get("text") or "")
    if title:
        slash = _SLASH_DATE_RE.search(title)
        if slash:
            day, month = int(slash.group(1)), int(slash.group(2))
            raw_year = slash.group(3)
            if raw_year:
                year = int(raw_year)
                if year < 100:
                    year += 2000
                candidate = _safe_date(year, month, day)
            else:
                candidate = _safe_date(reference.year, month, day)
                if candidate and candidate < reference - timedelta(days=30):
                    candidate = _safe_date(reference.year + 1, month, day)
            if candidate:
                return candidate
        day_month = _DAY_MONTH_RE.search(title)
        if day_month:
            day = int(day_month.group(1))
            month = _MONTHS.get(day_month.group(2))
            raw_year = day_month.group(3)
            if month:
                if raw_year:
                    candidate = _safe_date(int(raw_year), month, day)
                else:
                    candidate = _safe_date(reference.year, month, day)
                    if candidate and candidate < reference - timedelta(days=30):
                        candidate = _safe_date(reference.year + 1, month, day)
                if candidate:
                    return candidate
    horizon = normalize_action_text((action or {}).get("horizon") or "")
    days_match = _HORIZON_DAYS_RE.search(horizon) or _HORIZON_DAYS_RE.search(title)
    if days_match:
        return reference + timedelta(days=int(days_match.group(1)))
    return None


def action_impact_high(action) -> bool:
    """Repère les actions à fort enjeu (dépôt, financement, partenariat, conformité)."""
    text = normalize_action_text(
        f"{(action or {}).get('title') or (action or {}).get('text') or ''} "
        f"{(action or {}).get('horizon') or ''}"
    )
    return any(keyword in text for keyword in _IMPACT_KEYWORDS)


def action_priority_key(action, today=None) -> tuple:
    """Clé de tri par échéance réelle puis impact (les actions datées proches d'abord)."""
    reference = resolve_today(today)
    action = action or {}
    deadline = parse_action_deadline(action, reference)
    impact = 0 if action_impact_high(action) else 1
    if deadline:
        days = (deadline - reference).days
        bucket = 0 if days <= 7 else 1 if days <= 30 else 2
        return (bucket, deadline.toordinal(), impact)
    rank = action_horizon_rank(action.get("horizon"))
    if rank == 2:
        return (3, reference.toordinal() + 3650, impact)
    return (4, reference.toordinal() + 3650, impact)


def fallback_action_items(evaluated_deadlines, max_actions: int = 3) -> list[dict]:
    """Actions de repli quand Neon n'a pas fourni d'actions : échéances ouvertes puis actions génériques."""
    items: list[dict] = []
    for item in evaluated_deadlines or []:
        if item.get("clos") or (item.get("jours_restants") is not None and item.get("jours_restants") < 0):
            continue
        due = format_date_fr(item["date"]) if item.get("date") else ""
        state = item.get("etat_libelle") or ""
        suffix = ""
        if due:
            suffix = f" (échéance {due}" + (f", {state})" if state else ")")
        items.append({
            "text": f"Préparer {deadline_label(item)}{suffix}",
            "horizon": "échéance",
            "source": "echeance",
        })
        if len(items) >= max_actions:
            break
    for text in GENERIC_FALLBACK_ACTIONS:
        if len(items) >= max_actions:
            break
        items.append({"text": text, "horizon": "veille", "source": "veille"})
    return items[:max_actions]


def action_view(action: dict, current_run=None, today=None) -> dict:
    """Vue normalisée d'une action pour l'affichage."""
    deadline = parse_action_deadline(action, today)
    return {
        "id": action.get("id"),
        "title": action.get("title") or action.get("text") or "",
        "status": action.get("status") or "à faire",
        "horizon": action.get("horizon") or "",
        "first_seen_run": action.get("first_seen_run"),
        "last_seen_run": action.get("last_seen_run"),
        "seen_count": int(action.get("seen_count") or 0),
        "is_new": current_run is not None and action.get("first_seen_run") == current_run,
        "deadline_estimee": deadline.isoformat() if deadline else "",
        "impact_eleve": action_impact_high(action),
        "events": action.get("events") or [],
    }


def fill_priority_actions(priority_actions, evaluated_deadlines, max_actions: int = 3) -> list[dict]:
    """Complète les trois priorités avec des actions de repli, sans les enregistrer dans le registre."""
    selected = list(priority_actions or [])[:max_actions]
    seen = {normalize_action_text(item.get("title") or "") for item in selected}
    for item in fallback_action_items(evaluated_deadlines, max_actions=max_actions * 2):
        if len(selected) >= max_actions:
            break
        key = normalize_action_text(item["text"])
        if not key or key in seen:
            continue
        selected.append(action_view({
            "id": None,
            "title": item["text"],
            "status": "à faire",
            "horizon": item.get("horizon") or "",
            "first_seen_run": None,
            "last_seen_run": None,
            "seen_count": 0,
        }, None))
        seen.add(key)
    return selected[:max_actions]


def default_priority_actions(evaluated_deadlines, max_actions: int = 3) -> list[dict]:
    """Trois actions par défaut (sans registre) quand le rapport est construit hors cycle complet."""
    return fill_priority_actions([], evaluated_deadlines, max_actions=max_actions)


def select_priority_actions(tracked_cycle, all_actions, current_run=None, max_actions: int = 3, today=None) -> list[dict]:
    """Sélectionne jusqu'à max_actions actions ouvertes, triées par échéance réelle puis impact."""
    reference = resolve_today(today)
    selected: list[dict] = []
    seen: set = set()
    current_by_id = {
        action.get("id"): action
        for action in (all_actions or [])
        if action.get("id") is not None
    }
    ordered_cycle = []
    for index, item in enumerate(tracked_cycle or []):
        current = current_by_id.get(item.get("id"), item)
        ordered_cycle.append((index, current))
    ordered_cycle.sort(
        key=lambda pair: (action_priority_key(pair[1], reference), pair[0])
    )
    for _, current in ordered_cycle:
        if is_closed_action_status(current.get("status")):
            continue
        action_id = current.get("id")
        if action_id is not None and action_id in seen:
            continue
        selected.append(action_view(current, current_run, today=reference))
        if action_id is not None:
            seen.add(action_id)
        if len(selected) >= max_actions:
            break
    if len(selected) < max_actions:
        open_actions = [
            action for action in (all_actions or [])
            if not is_closed_action_status(action.get("status"))
            and action.get("id") not in seen
        ]
        open_actions.sort(
            key=lambda action: (
                action_priority_key(action, reference),
                -int(action.get("last_seen_run") or 0),
                -int(action.get("seen_count") or 0),
                -int(action.get("id") or 0),
            )
        )
        for action in open_actions:
            selected.append(action_view(action, current_run, today=reference))
            seen.add(action.get("id"))
            if len(selected) >= max_actions:
                break
    return selected[:max_actions]


def action_progress_short(action: dict, current_run=None) -> str:
    """Texte compact d'état et de suivi pour le brief court."""
    status = action.get("status") or "à faire"
    parts = [f"**{status}**"]
    if action.get("id") is None:
        return parts[0]
    first = action.get("first_seen_run")
    last = action.get("last_seen_run")
    count = int(action.get("seen_count") or 0)
    if current_run is not None and first == current_run:
        parts.append("**nouvelle**")
    if current_run is not None and last == current_run:
        if count > 1:
            parts.append("revue")
    elif last is not None:
        parts.append(f"vue au cycle {last}")
    return ", ".join(parts)


def is_fallback_action(action: dict) -> bool:
    """Indique une action de repli enregistrée par un ancien cycle (préfixe « Préparer »)."""
    title = normalize_action_text((action or {}).get("title") or "")
    horizon = normalize_action_text((action or {}).get("horizon") or "")
    return title.startswith("preparer ") and horizon in ("echeance", "", "veille")


def review_actions(
    actions,
    current_run=None,
    stale_cycles=None,
    duplicate_threshold: float = ACTION_DUPLICATE_REVIEW_THRESHOLD,
) -> dict:
    """Propose une revue périodique du registre, sans jamais fermer ni fusionner seul."""
    actions = list(actions or [])
    threshold = int(stale_cycles if stale_cycles is not None else config.ACTION_STALE_CYCLES)
    open_actions = [a for a in actions if not is_closed_action_status(a.get("status"))]
    stale: list[dict] = []
    if current_run is not None:
        for action in open_actions:
            last = action.get("last_seen_run")
            if last is None:
                continue
            gap = int(current_run) - int(last)
            if gap >= threshold:
                stale.append({
                    "id": action.get("id"),
                    "title": action.get("title") or "",
                    "last_seen_run": last,
                    "cycles_sans_revue": gap,
                })
    stale.sort(key=lambda item: (-int(item.get("cycles_sans_revue") or 0), int(item.get("id") or 0)))
    duplicate_pairs: list[dict] = []
    for index, first in enumerate(open_actions):
        for second in open_actions[index + 1:]:
            score = action_similarity(first.get("title") or "", second.get("title") or "")
            if score >= duplicate_threshold:
                duplicate_pairs.append({
                    "id_a": first.get("id"),
                    "id_b": second.get("id"),
                    "score": round(score, 2),
                    "titre_a": first.get("title") or "",
                    "titre_b": second.get("title") or "",
                })
    duplicate_pairs.sort(key=lambda p: (-float(p.get("score") or 0), int(p.get("id_a") or 0), int(p.get("id_b") or 0)))
    fallback_abandoned = [
        {
            "id": action.get("id"),
            "title": action.get("title") or "",
            "first_seen_run": action.get("first_seen_run"),
        }
        for action in actions
        if canonical_action_status(action.get("status") or "à faire") == "abandonnée"
        and is_fallback_action(action)
    ]
    return {
        "seuil_cycles": threshold,
        "actions_sans_revue": stale,
        "doublons_probables": duplicate_pairs,
        "repli_abandonnees": fallback_abandoned,
        "total_points": len(stale) + len(duplicate_pairs) + len(fallback_abandoned),
    }


def actions_summary(actions_registry, current_run=None) -> dict:
    """Compte les actions par statut, celles revues au cycle courant et les points de revue."""
    tally = {status: 0 for status in ACTION_STATUSES}
    for action in actions_registry or []:
        try:
            status = canonical_action_status(action.get("status"))
        except ValueError:
            status = "à faire"
        tally[status] = tally.get(status, 0) + 1
    closed = sum(tally.get(status, 0) for status in CLOSED_ACTION_STATUSES)
    review_points = review_actions(actions_registry, current_run).get("total_points", 0) if current_run is not None else 0
    return {
        "total": len(actions_registry or []),
        "statuts": tally,
        "ouvertes": len(actions_registry or []) - closed,
        "cloturees": closed,
        "vues_ce_cycle": sum(
            1 for action in (actions_registry or [])
            if current_run is not None and action.get("last_seen_run") == current_run
        ),
        "points_revue": review_points,
    }
