"""Suivi des pistes : évolution par cycle, preuves liées et décision humaine."""
from __future__ import annotations

import re
import unicodedata

PISTE_STATUT_LABELS = {
    "nouvelle": "nouvelle",
    "suivie": "suivie",
    "disparue": "disparue",
}
PISTE_DECISION_LABELS = {
    "a_valider": "à valider",
    "confirmee": "confirmée",
    "infirmee": "infirmée",
}
_STOPWORDS = {
    "pour", "avec", "dans", "entre", "selon", "cette", "leur", "leurs", "plus", "moins",
    "sans", "sous", "sur", "les", "des", "une", "aux", "par", "que", "qui", "quoi",
    "dont", "est", "sont", "être", "avoir", "fait", "faire", "tous", "tout", "toute",
    "migraine", "migraines", "essais", "essai", "article", "articles", "étude", "études",
    "corpus", "cycle", "cycles", "france", "français", "françaises", "données", "niveau",
}


def _normalize_token(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[\s\-]+", "_", text)


def canonical_piste_decision(value) -> str:
    token = _normalize_token(value)
    aliases = {
        "a_valider": "a_valider",
        "a_confirmer": "a_valider",
        "confirmee": "confirmee",
        "confirme": "confirmee",
        "retenue": "confirmee",
        "retenu": "confirmee",
        "infirmee": "infirmee",
        "infirme": "infirmee",
        "ecartee": "infirmee",
        "ecarte": "infirmee",
    }
    if token not in aliases:
        raise ValueError(
            f"décision de piste invalide : {value!r} (attendu : a_valider, confirmee, infirmee)"
        )
    return aliases[token]


def _tokens(text) -> set[str]:
    normalized = unicodedata.normalize("NFKD", str(text or "").lower())
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    words = re.findall(r"[a-z]{5,}", normalized)
    return {word for word in words if word not in _STOPWORDS}


def _short(text, limit: int = 220) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def build_evidence(
    discovery: dict,
    *,
    pub_by_id: dict,
    trial_by_id: dict,
    french_by_key: dict,
    actions=None,
    evaluated_deadlines=None,
) -> list[dict]:
    """Relie une piste à ses preuves (articles, essais, veille, actions, échéances)."""
    evidence: list[dict] = []
    seen: set[str] = set()

    def add(entry: dict, key: str):
        if key in seen:
            return
        seen.add(key)
        evidence.append(entry)

    for raw in discovery.get("evidence") or []:
        ref = str(raw or "").strip()
        if not ref:
            continue
        if ref in pub_by_id:
            pub = pub_by_id[ref]
            add({
                "type": "article", "ref": ref, "id": pub.get("id"),
                "title": _short(pub.get("title"), 160),
            }, f"article:{ref}")
        elif ref in trial_by_id:
            trial = trial_by_id[ref]
            add({
                "type": "essai", "ref": ref, "id": trial.get("id"),
                "title": _short(trial.get("title"), 160),
            }, f"essai:{ref}")
        elif ref in french_by_key:
            item = french_by_key[ref]
            add({
                "type": "veille_fr", "ref": ref, "title": _short(item.get("title"), 160),
                "url": item.get("url") or "",
            }, f"veille_fr:{ref}")
        else:
            add({"type": "reference", "ref": ref}, f"reference:{ref}")

    piste_tokens = _tokens(
        f"{discovery.get('key') or ''} {discovery.get('title') or ''}"
    )
    if piste_tokens:
        for action in actions or []:
            overlap = piste_tokens & _tokens(action.get("title"))
            if len(overlap) >= 2 or (len(overlap) == 1 and any(len(token) >= 9 for token in overlap)):
                add({
                    "type": "action", "id": action.get("id"),
                    "title": _short(action.get("title"), 160),
                    "status": action.get("status") or "",
                }, f"action:{action.get('id')}")
                if len(evidence) >= 16:
                    break
        for deadline in evaluated_deadlines or []:
            if deadline.get("clos"):
                continue
            label_text = f"{deadline.get('appel') or ''} {deadline.get('jalon') or ''}"
            if piste_tokens & _tokens(label_text):
                add({
                    "type": "echeance",
                    "label": _short(deadline.get("jalon") or deadline.get("appel"), 120),
                    "date": deadline.get("date") or "",
                }, f"echeance:{deadline.get('id')}")
    return evidence


def build_piste_records(
    discoveries,
    *,
    pubs=None,
    trials=None,
    french_items=None,
    actions=None,
    evaluated_deadlines=None,
) -> list[dict]:
    pub_by_id = {str(p.get("source_id")): p for p in (pubs or []) if p.get("source_id")}
    trial_by_id = {str(t.get("source_id")): t for t in (trials or []) if t.get("source_id")}
    french_by_key = {
        f"{item.get('source')}:{item.get('source_id')}": item for item in (french_items or [])
    }
    records: list[dict] = []
    for discovery in discoveries or []:
        key = str(discovery.get("key") or discovery.get("title") or "").strip()
        if not key or key == "corpus_vide":
            continue
        evidence = build_evidence(
            discovery,
            pub_by_id=pub_by_id,
            trial_by_id=trial_by_id,
            french_by_key=french_by_key,
            actions=actions,
            evaluated_deadlines=evaluated_deadlines,
        )
        records.append({
            "piste_key": key,
            "title": _short(discovery.get("title") or key, 200),
            "detail": _short(discovery.get("detail"), 300),
            "score": float(discovery.get("score") or 0.0),
            "evidence": evidence,
        })
    return records


def sync_pistes(
    store,
    run_id,
    discoveries,
    *,
    pubs=None,
    trials=None,
    french_items=None,
    actions=None,
    evaluated_deadlines=None,
    now=None,
) -> dict:
    """Enregistre les pistes du cycle et retourne le résumé de leur évolution."""
    if run_id is None or not hasattr(store, "save_piste"):
        return {}
    records = build_piste_records(
        discoveries,
        pubs=pubs,
        trials=trials,
        french_items=french_items,
        actions=actions,
        evaluated_deadlines=evaluated_deadlines,
    )
    for record in records:
        record["first_seen_run"] = run_id
        record["last_seen_run"] = run_id
        store.save_piste(record, now=now)
    # Un cycle sans découverte exploitable ne doit pas faire disparaître les pistes suivies.
    if records and hasattr(store, "mark_pistes_disparues"):
        store.mark_pistes_disparues(run_id, now=now)
    return store.piste_counts() if hasattr(store, "piste_counts") else {}


def format_pistes_summary(counts: dict) -> str:
    counts = counts or {}
    total = int(counts.get("total") or 0)
    if total <= 0:
        return ""
    return (
        f"**Pistes** : {total} ({int(counts.get('nouvelles') or 0)} nouvelle(s), "
        f"{int(counts.get('suivies') or 0)} suivie(s), {int(counts.get('disparues') or 0)} disparue(s)) ; "
        f"{int(counts.get('a_valider') or 0)} à valider (annexe §13)."
    )


def format_evidence_short(evidence, limit: int = 3) -> str:
    evidence = evidence or []
    if not evidence:
        return "—"
    parts: list[str] = []
    for entry in evidence[:limit]:
        kind = str(entry.get("type") or "")
        if kind == "article":
            parts.append(f"article {entry.get('ref')}")
        elif kind == "essai":
            parts.append(f"essai {entry.get('ref')}")
        elif kind == "veille_fr":
            parts.append(f"veille {entry.get('ref')}")
        elif kind == "action":
            parts.append(f"action #{entry.get('id')}")
        elif kind == "echeance":
            parts.append(f"échéance {entry.get('label') or entry.get('date')}")
        else:
            parts.append(str(entry.get("ref") or "référence"))
    more = f" (+{len(evidence) - limit})" if len(evidence) > limit else ""
    return ", ".join(parts) + more
