"""Extraction et validation des requêtes proposées par Gemini Neon."""
from __future__ import annotations

import json
import re

from . import config

PROPOSED_QUERIES_KEY = "requetes_collecte"
_ALLOWED_QUERY_RE = re.compile(r"^[\w\s\-'’().,/]+$", re.UNICODE)
_FORBIDDEN_QUERY_RE = re.compile(r"(https?://|www\.|@|;|\||[<>{}`$\\])", re.I)
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_PLACEHOLDER_QUERIES = frozenset({
    "requete 1",
    "requete 2",
    "query 1",
    "query 2",
    "terme de recherche 1",
    "terme de recherche 2",
    "exemple",
    "example",
})


def _short(raw, limit: int = 80) -> str:
    value = re.sub(r"\s+", " ", "" if raw is None else str(raw)).strip()
    if len(value) > limit:
        return value[: limit - 1].rstrip() + "…"
    return value


def validate_proposed_query(raw) -> tuple[str, str]:
    """Valide une requête proposée par Neon. Retourne (requête nettoyée, raison de refus)."""
    if not isinstance(raw, str):
        return "", "type non texte"
    if _CONTROL_CHAR_RE.search(raw):
        return "", "caractère de contrôle"
    value = re.sub(r"\s+", " ", raw).strip().strip("-•* \t")
    if len(value) < config.NEON_QUERY_MIN_CHARS:
        return "", "trop courte"
    if len(value) > config.NEON_MAX_QUERY_CHARS:
        return "", "trop longue"
    if _FORBIDDEN_QUERY_RE.search(value):
        return "", "lien ou caractère interdit"
    if not _ALLOWED_QUERY_RE.match(value):
        return "", "caractères non autorisés"
    if not re.search(r"[^\W\d_]", value, re.UNICODE):
        return "", "sans mot"
    key = config.normalize_query_key(value)
    if "..." in value or key in _PLACEHOLDER_QUERIES:
        return "", "exemple générique"
    return value, ""


def _iter_json_objects(text: str):
    """Produit les objets JSON des blocs de code, puis du texte brut contenant la clé."""
    for match in re.finditer(r"```(?:json)?\s*(.*?)```", text or "", flags=re.S | re.I):
        candidate = match.group(1).strip()
        if not candidate:
            continue
        try:
            obj = json.loads(candidate)
        except Exception:  # noqa: BLE001
            try:
                obj, _ = json.JSONDecoder().raw_decode(candidate)
            except Exception:  # noqa: BLE001
                continue
        if isinstance(obj, dict):
            yield obj
    for match in re.finditer(r'"requetes_collecte"\s*:', text or ""):
        start = (text or "").rfind("{", 0, match.start())
        if start == -1:
            continue
        try:
            obj, _ = json.JSONDecoder().raw_decode((text or "")[start:])
        except Exception:  # noqa: BLE001
            continue
        if isinstance(obj, dict) and PROPOSED_QUERIES_KEY in obj:
            yield obj


def _section_three_text(answer: str) -> str:
    """Retourne le contenu de la section 3 ; chaîne vide si le titre est absent."""
    match = re.search(r"(?ms)^##\s*3\.[^\n]*\n(.*?)(?=^##\s+\d+\.|\Z)", answer or "")
    return match.group(1) if match else ""


def extract_proposed_queries(answer: str, existing_queries=None) -> dict:
    """Lit le premier bloc JSON `requetes_collecte` de la section 3 et applique le garde-fou."""
    scope = _section_three_text(answer)
    existing = existing_queries if existing_queries is not None else config.DEFAULT_QUERIES
    seen = {config.normalize_query_key(q) for q in existing}
    queries: list[str] = []
    rejected: list[dict] = []
    found = False
    for obj in _iter_json_objects(scope):
        if PROPOSED_QUERIES_KEY not in obj:
            continue
        found = True
        raw_list = obj.get(PROPOSED_QUERIES_KEY)
        if not isinstance(raw_list, list):
            rejected.append({"query": _short(raw_list, 80), "reason": "liste attendue"})
            break
        for raw in raw_list:
            cleaned, reason = validate_proposed_query(raw)
            if reason:
                rejected.append({"query": _short(raw, 80), "reason": reason})
                continue
            key = config.normalize_query_key(cleaned)
            if key in seen:
                rejected.append({"query": cleaned, "reason": "doublon"})
                continue
            if len(queries) >= config.NEON_MAX_PROPOSED_QUERIES:
                rejected.append({"query": cleaned, "reason": "plafond atteint"})
                continue
            seen.add(key)
            queries.append(cleaned)
        break
    return {"queries": queries, "rejected": rejected, "found": found}
