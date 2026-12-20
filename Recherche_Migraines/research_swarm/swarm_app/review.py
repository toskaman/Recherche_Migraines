"""File de relecture humaine et seconde passe de qualification des nouveautés.

Chaque nouveauté utile (article, essai, élément de veille française, chiffre du
benchmark, action proposée par Neon) reçoit une clé stable, une classe de
qualification avec son motif et un statut humain (`a_verifier`, `retenu`,
`ecarte`). Les décisions humaines sont conservées d'un cycle à l'autre.
"""
from __future__ import annotations

import re
import unicodedata

REVIEW_STATUS_LABELS = {
    "a_verifier": "à vérifier",
    "retenu": "retenu",
    "ecarte": "écarté",
}
REVIEW_KIND_LABELS = {
    "publication": "Article",
    "essai": "Essai",
    "veille_fr": "Veille française",
    "benchmark": "Benchmark",
    "action": "Action",
}
QUALIFICATION_LABELS = {
    "pertinent": "pertinent",
    "a_verifier": "à vérifier",
    "hors_sujet": "hors sujet",
    "animal": "modèle animal",
    "preprint": "préprint",
    "doublon_probable": "doublon probable",
}
REVIEW_CLASSES = tuple(QUALIFICATION_LABELS.keys())

_ANIMAL_RE = re.compile(
    r"\b(mouse|mice|rat|rats|murine|rodent|ovariectom\w*|oestrous|estrous|oestral|œstral)\b",
    re.IGNORECASE,
)
_MIGRAINE_RE = re.compile(r"migrain|céphal|cephal|headache", re.IGNORECASE)
_CYCLE_RE = re.compile(
    r"menstru|hormon|contracept|catamenial|estrog|œstrog|oestr|ménopaus|menopaus|\bcycle\b",
    re.IGNORECASE,
)
_PREPRINT_SOURCES = ("medrxiv", "biorxiv", "research square", "preprint", "préprint")


def _normalize_token(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[\s\-]+", "_", text)


def canonical_review_status(value) -> str:
    token = _normalize_token(value)
    aliases = {
        "a_verifier": "a_verifier",
        "a_verifie": "a_verifier",
        "verifier": "a_verifier",
        "a_revoir": "a_verifier",
        "retenu": "retenu",
        "retenue": "retenu",
        "ecarte": "ecarte",
        "ecartee": "ecarte",
        "ecarter": "ecarte",
    }
    if token not in aliases:
        raise ValueError(
            f"statut de relecture invalide : {value!r} (attendu : a_verifier, retenu, ecarte)"
        )
    return aliases[token]


def canonical_review_classe(value) -> str:
    token = _normalize_token(value)
    aliases = {
        "pertinent": "pertinent", "pertinente": "pertinent",
        "a_verifier": "a_verifier", "a_verifie": "a_verifier", "incertain": "a_verifier",
        "hors_sujet": "hors_sujet", "horssujet": "hors_sujet",
        "animal": "animal", "modele_animal": "animal",
        "preprint": "preprint", "pre_preprint": "preprint",
        "doublon": "doublon_probable", "doublon_probable": "doublon_probable",
    }
    if token not in aliases:
        raise ValueError(
            f"classe de relecture invalide : {value!r} "
            f"(attendu : {', '.join(REVIEW_CLASSES)})"
        )
    return aliases[token]


def canonical_review_kind(value) -> str:
    token = _normalize_token(value)
    aliases = {"publication": "publication", "article": "publication", "essai": "essai",
               "trial": "essai", "veille_fr": "veille_fr", "french": "veille_fr",
               "benchmark": "benchmark", "action": "action"}
    if token not in aliases:
        raise ValueError(f"type de relecture invalide : {value!r}")
    return aliases[token]


def _qualification(kind: str, item: dict) -> tuple[str, str]:
    """Classe un élément et donne un motif lisible (seconde passe de tri)."""
    if kind == "veille_fr" and item.get("duplicate_of"):
        return "doublon_probable", f"doublon de {item.get('duplicate_of')}"
    text = " ".join(
        str(value or "")
        for value in (
            item.get("title"),
            item.get("abstract"),
            item.get("summary"),
            " ".join(item.get("conditions") or []),
            " ".join(item.get("interventions") or []),
            " ".join(item.get("tags") or []),
        )
    )
    if kind == "benchmark":
        detail = f"{item.get('status') or ''} {item.get('detail') or ''}".lower()
        if "ecart" in detail or "écart" in detail:
            return "a_verifier", "écart de chiffre à trancher"
        return "a_verifier", "repère daté à reconfirmer"
    if kind == "action":
        return "a_verifier", "action proposée par l'IA à valider"
    tags = [str(tag).lower() for tag in (item.get("tags") or [])]
    if "animal" in tags or _ANIMAL_RE.search(text):
        return "animal", "modèle animal (mot-clé)"
    doi = str(item.get("doi") or "").lower()
    journal = str(item.get("journal") or "").lower()
    source = str(item.get("source") or "").lower()
    source_id = str(item.get("source_id") or "")
    if (
        "preprint" in tags
        or "préprint" in tags
        or "preprint" in source
        or source_id.startswith("PPR")
        or any(marker in journal for marker in _PREPRINT_SOURCES)
        or doi.startswith(("10.1101/", "10.21203/", "10.31219/"))
    ):
        return "preprint", "préprint non évalué par les pairs"
    if not _MIGRAINE_RE.search(text):
        return "hors_sujet", "mot migraine ou céphalée absent"
    if not _CYCLE_RE.search(text):
        return "a_verifier", "lien avec le cycle hormonal à vérifier"
    return "pertinent", ""


def qualify_item(kind: str, item: dict) -> dict:
    """Retourne la classe de qualification et son motif pour un élément."""
    classe, motif = _qualification(kind, item)
    return {"classe": classe, "motif": motif}


def _short(text, limit: int = 240) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def _title_key(text) -> str:
    normalized = unicodedata.normalize("NFKD", str(text or "").lower())
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", normalized).strip()


def rule_key_for(pattern: str, kind: str = "") -> str:
    """Clé stable d'une règle humaine de qualification."""
    normalized = _title_key(pattern)
    return f"{(kind or 'tout').strip() or 'tout'}:{normalized}"


def apply_qualification_rules(candidate: dict, rules) -> dict:
    """Applique les règles humaines actives : le motif indique la règle utilisée."""
    title_key = _title_key(candidate.get("title"))
    kind = str(candidate.get("kind") or "")
    for rule in rules or []:
        if not int(rule.get("active") or 0):
            continue
        rule_kind = str(rule.get("kind") or "")
        if rule_kind and rule_kind != kind:
            continue
        pattern = _title_key(rule.get("pattern"))
        if not pattern or pattern not in title_key:
            continue
        candidate["classe"] = canonical_review_classe(rule.get("classe"))
        motif = str(rule.get("motif") or "").strip()
        candidate["motif"] = (
            f"règle humaine : {motif}" if motif else f"règle humaine ({candidate['classe']})"
        )
        candidate["regle_id"] = rule.get("id")
        return candidate
    return candidate


def collect_review_candidates(
    *,
    run_id,
    pubs=None,
    trials=None,
    french_items=None,
    verifications=None,
    actions=None,
    run_started_at: str = "",
) -> list[dict]:
    """Construit les éléments nouveaux du cycle à placer dans la file de relecture."""
    cutoff = str(run_started_at or "")
    candidates: dict[str, dict] = {}

    def put(item_key, kind, item, title, detail, source="", url="", classe=None, motif=None):
        if not item_key:
            return
        if classe is None or motif is None:
            qual = qualify_item(kind, item or {})
            classe = classe or qual["classe"]
            motif = motif or qual["motif"]
        candidates[item_key] = {
            "item_key": item_key,
            "kind": kind,
            "title": str(title or "")[:400],
            "detail": _short(detail),
            "source": str(source or ""),
            "url": str(url or ""),
            "classe": str(classe or ""),
            "motif": str(motif or ""),
            "first_seen_run": run_id,
            "last_seen_run": run_id,
        }

    for pub in pubs or []:
        if not cutoff or str(pub.get("fetched_at") or "") < cutoff:
            continue
        put(
            f"publication:{pub.get('source') or '?'}:{pub.get('source_id') or '?'}",
            "publication",
            pub,
            pub.get("title") or pub.get("source_id") or "Article",
            " ".join(
                part for part in (
                    str(pub.get("journal") or ""),
                    str(pub.get("year") or ""),
                    _short(pub.get("abstract"), 160),
                ) if part
            ),
            source=pub.get("source") or "publication",
            url=pub.get("url") or "",
        )
    for trial in trials or []:
        if not cutoff or str(trial.get("fetched_at") or "") < cutoff:
            continue
        put(
            f"essai:{trial.get('source') or 'ctgov'}:{trial.get('source_id') or '?'}",
            "essai",
            trial,
            trial.get("title") or trial.get("source_id") or "Essai",
            " ".join(
                part for part in (
                    str(trial.get("status") or ""),
                    str(trial.get("year") or ""),
                    ", ".join(trial.get("countries") or []),
                ) if part
            ),
            source=trial.get("source") or "ctgov",
            url=trial.get("url") or "",
        )
    for item in french_items or []:
        is_new = item.get("first_seen_run") == run_id or (
            cutoff and str(item.get("first_seen_at") or "") >= cutoff
        )
        if not is_new:
            continue
        put(
            f"veille_fr:{item.get('source') or '?'}:{item.get('source_id') or '?'}",
            "veille_fr",
            item,
            item.get("title") or item.get("source_id") or "Veille française",
            item.get("summary") or item.get("kind") or "",
            source=item.get("source") or "veille_fr",
            url=item.get("url") or "",
        )
    for check in verifications or []:
        if check.get("kind") != "benchmark":
            continue
        if str(check.get("status") or "") not in ("ecart", "a_reconfirmer"):
            continue
        target = str(check.get("target") or "?")
        put(
            f"benchmark:{target}",
            "benchmark",
            check,
            f"Benchmark — {target}",
            f"{check.get('status') or ''} : {check.get('detail') or ''}",
            source="benchmark",
            url=check.get("source") or "",
        )
    for action in actions or []:
        if action.get("first_seen_run") != run_id:
            continue
        aid = action.get("id")
        if aid is None:
            continue
        put(
            f"action:{aid}",
            "action",
            action,
            action.get("title") or f"Action #{aid}",
            f"{action.get('status') or 'à faire'} — {action.get('horizon') or ''}".strip(" —"),
            source=action.get("source") or "neon",
        )
    # Seconde passe : deux nouveautés de même titre normalisé sont signalées
    # comme doublon probable, même si la veille française ne les a pas rapprochées.
    seen_titles: dict[str, str] = {}
    for key, item in candidates.items():
        if item.get("classe") == "doublon_probable":
            continue
        title_key = _title_key(item.get("title"))
        if len(title_key) < 20:
            continue
        if title_key in seen_titles:
            item["classe"] = "doublon_probable"
            item["motif"] = f"titre identique à {seen_titles[title_key]}"
        else:
            seen_titles[title_key] = key
    return list(candidates.values())


def sync_review_items(
    store,
    run_id,
    *,
    pubs=None,
    trials=None,
    french_items=None,
    verifications=None,
    actions=None,
    run_started_at: str = "",
    now=None,
) -> int:
    """Met à jour la file de relecture du cycle courant ; retourne le nombre d'éléments vus."""
    if run_id is None or not hasattr(store, "save_review_item"):
        return 0
    candidates = collect_review_candidates(
        run_id=run_id,
        pubs=pubs,
        trials=trials,
        french_items=french_items,
        verifications=verifications,
        actions=actions,
        run_started_at=run_started_at,
    )
    rules = (
        store.list_qualification_rules(active_only=True)
        if hasattr(store, "list_qualification_rules") else []
    )
    for item in candidates:
        if rules:
            apply_qualification_rules(item, rules)
        store.save_review_item(
            item["item_key"], item["kind"], item["title"], item["detail"],
            item["source"], item["url"], item["first_seen_run"], item["last_seen_run"],
            classe=item["classe"], motif=item["motif"], now=now,
        )
    return len(candidates)


def format_review_summary(counts: dict) -> str:
    counts = counts or {}
    total = int(counts.get("total") or 0)
    if total <= 0:
        return ""
    return (
        f"**Relecture humaine** : {int(counts.get('a_verifier') or 0)} à vérifier, "
        f"{int(counts.get('retenu') or 0)} retenu(s), {int(counts.get('ecarte') or 0)} écarté(s) "
        f"(annexe §12)."
    )

