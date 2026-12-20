"""Journal persistant des recherches internet menées hors cycle de veille.

Le journal JSONL est append-only : une ligne par recherche (source, requête,
date UTC, URL, nombre de résultats, premiers résultats, erreur éventuelle).
Il sert à vérifier qu'une requête n'a pas déjà été faite et à résumer la
couverture par source, lot et thème.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


def default_log_path() -> Path:
    return Path(__file__).resolve().parents[2] / "RECHERCHES_INTERNET.jsonl"


def default_checkpoint_path() -> Path:
    return Path(__file__).resolve().parents[2] / "RECHERCHES_INTERNET_CHECKPOINTS.jsonl"


def load_jsonl(path=None) -> list[dict]:
    target = Path(path) if path else default_log_path()
    if not target.is_file():
        return []
    rows: list[dict] = []
    for line in target.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


def normalize_query(query) -> str:
    return " ".join(str(query or "").split()).lower()


def effective_research_map(rows=None, path=None) -> dict[tuple[str, str], dict]:
    """Dernière tentative par clé (source, requête normalisée)."""
    items = load_jsonl(path) if rows is None else list(rows or [])
    latest: dict[tuple[str, str], dict] = {}
    for row in items:
        if not isinstance(row, dict):
            continue
        key = (
            str(row.get("source") or "").strip().lower(),
            normalize_query(row.get("query")),
        )
        latest[key] = row
    return latest


def effective_research_rows(rows=None, path=None) -> list[dict]:
    """Une ligne par recherche : seule la dernière tentative (retry compris) compte."""
    latest = effective_research_map(rows=rows, path=path)
    return sorted(latest.values(), key=lambda item: int(item.get("num") or 0))


def already_searched(query, source=None, rows=None, path=None) -> bool:
    """Vrai si la même requête (même source si précisée) est déjà journalisée."""
    wanted = normalize_query(query)
    if not wanted:
        return False
    source_key = str(source or "").strip().lower()
    for row in load_jsonl(path) if rows is None else rows:
        if normalize_query(row.get("query")) != wanted:
            continue
        if source_key and str(row.get("source") or "").lower() != source_key:
            continue
        return True
    return False


def summarize_research_log(rows=None, path=None, checkpoints=None, checkpoint_path=None) -> dict:
    raw_items = load_jsonl(path) if rows is None else list(rows or [])
    items = effective_research_rows(rows=raw_items)
    checkpoints = (
        load_jsonl(checkpoint_path or default_checkpoint_path())
        if checkpoints is None else list(checkpoints or [])
    )
    by_source: Counter = Counter()
    by_batch: dict[str, dict] = {}
    errors: list[dict] = []
    total_hits = 0
    for row in items:
        if not isinstance(row, dict):
            continue
        source = str(row.get("source") or "inconnue")
        by_source[source] += 1
        batch = str(row.get("batch") or "?")
        campaign_lot = batch.isdigit()
        entry = by_batch.setdefault(batch, {
            "lot": batch, "recherches": 0, "ok": 0, "erreurs": 0,
            "resultats": 0, "theme": str(row.get("theme") or ""),
        })
        entry["recherches"] += 1
        if row.get("ok"):
            entry["ok"] += 1
            hits = int(row.get("hit_count") or 0) if campaign_lot else 0
            entry["resultats"] += hits
            total_hits += hits
        else:
            entry["erreurs"] += 1
            errors.append({
                "lot": batch, "source": source, "query": str(row.get("query") or ""),
                "error": str(row.get("error") or ""),
            })
    campaign_batches = [
        by_batch[key] for key in sorted((k for k in by_batch if k.isdigit()), key=int)
    ]
    verification_batches = [
        by_batch[key] for key in sorted(k for k in by_batch if not k.isdigit())
    ]
    checkpoint_batches = {
        str(item.get("batch")) for item in checkpoints if isinstance(item, dict)
        and str(item.get("batch") or "").isdigit()
    }
    return {
        "journal": str(Path(path) if path else default_log_path()),
        "tentatives_journalisees": len(raw_items),
        "total": len(items),
        "ok": sum(1 for row in items if isinstance(row, dict) and row.get("ok")),
        "erreurs": len(errors),
        "resultats_cumules": total_hits,
        "par_source": dict(sorted(by_source.items())),
        "lots": campaign_batches,
        "lots_verification": verification_batches,
        "lots_avec_point": sorted(checkpoint_batches, key=lambda val: int(val)),
        "erreurs_detail": errors[:20],
    }


def format_report_lines(summary: dict) -> list[str]:
    """Lignes markdown courtes pour le rapport de campagne."""
    lines = [
        "## Synthèse du journal de recherches internet",
        "",
        f"- **Recherches journalisées** : {int(summary.get('total') or 0)}",
        f"- **Réussies** : {int(summary.get('ok') or 0)} ; **erreurs** : {int(summary.get('erreurs') or 0)}",
        f"- **Résultats cumulés (compteurs des sources)** : {int(summary.get('resultats_cumules') or 0)}",
        "- **Par source** : " + ", ".join(
            f"`{source}` {count}" for source, count in (summary.get("par_source") or {}).items()
        ),
        "",
        "| Lot | Thème | Recherches | OK | Erreurs | Résultats |",
        "| ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    for item in list(summary.get("lots") or []) + list(summary.get("lots_verification") or []):
        lines.append(
            f"| {item.get('lot')} | {item.get('theme') or '—'} | {item.get('recherches', 0)} | "
            f"{item.get('ok', 0)} | {item.get('erreurs', 0)} | {item.get('resultats', 0)} |"
        )
    lines.append("")
    return lines
