"""Contrôle des chiffres clés du benchmark des outils et bases françaises.

Chaque chiffre est confronté au benchmark, au rapport de deep research qui le
source et, quand c'est possible, à la veille française du cycle. Un motif absent
ou modifié devient un « écart » ; un chiffre présent mais daté reste « à
reconfirmer » avant usage.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import config

BENCHMARK_STATUS_FR = {
    "ecart": "écart",
    "a_reconfirmer": "à reconfirmer",
    "confirme": "confirmé",
    "ecarte": "écarté",
}
REVIEW_STATUS_FR = {
    "a_revoir": "à revoir",
    "confirme": "confirmé",
    "ecarte": "écarté",
}
REVIEW_STATUSES = tuple(REVIEW_STATUS_FR.keys())

_MONTHS_FR = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)
_MONTHS_FR_SHORT = (
    "janv.", "févr.", "mars", "avr.", "mai", "juin",
    "juil.", "août", "sept.", "oct.", "nov.", "déc.",
)

_EDOL_LAUNCH_2027 = re.compile(
    r"(?:\b2027\b[^.;!?]{0,80}?\b(?:lancement|d[eé]marrage|ouverture|d[eé]but|inclusions?)\b"
    r"|\b(?:lancement|d[eé]marrage|ouverture|d[eé]but|inclusions?)\b[^.;!?]{0,80}?\b(?:en\s+)?2027\b)",
    re.IGNORECASE,
)
_EDOL_BENCHMARK_ALIGNED_2027 = re.compile(
    r"cohorte nichée CephaMig annoncé(?:e)? en 2027",
    re.IGNORECASE,
)


def load_benchmark_checks(path=None) -> dict:
    """Lit le fichier des chiffres clés à contrôler."""
    check_path = Path(path) if path else config.BENCHMARK_CHECKS_PATH
    if not check_path.exists():
        raise FileNotFoundError(f"Fichier de contrôle du benchmark introuvable : {check_path}")
    data = json.loads(check_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("checks"), list):
        raise ValueError("Format de contrôle du benchmark invalide (clé « checks » attendue)")
    return data


def canonical_review_status(value) -> str:
    """Normalise le statut humain : a_revoir, confirme ou ecarte."""
    if value is None or str(value).strip() == "":
        return "a_revoir"
    decomposed = unicodedata.normalize("NFKD", str(value).strip().lower())
    key = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    key = re.sub(r"[^a-z_]+", "_", key).strip("_")
    aliases = {
        "a_revoir": "a_revoir", "arevoir": "a_revoir", "revue": "a_revoir",
        "en_attente": "a_revoir",
        "confirme": "confirme", "confirmee": "confirme", "valide": "confirme",
        "validee": "confirme", "ok": "confirme",
        "ecarte": "ecarte", "ecartee": "ecarte", "rejete": "ecarte", "rejetee": "ecarte",
    }
    if key in aliases:
        return aliases[key]
    raise ValueError(
        f"Statut de revue invalide : {value!r} (attendu : à revoir, confirmé ou écarté)"
    )


def load_benchmark_reviews(path=None) -> dict:
    """Lit benchmark_reviews.json (fiches de preuve humaines)."""
    review_path = Path(path) if path else config.BENCHMARK_REVIEWS_PATH
    if not review_path.exists():
        return {"version": 1, "reviews": {}}
    data = json.loads(review_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Format de fiches de preuve invalide (objet JSON attendu)")
    reviews = data.get("reviews")
    if reviews is None:
        reviews = {}
    if not isinstance(reviews, dict):
        raise ValueError("Format de fiches de preuve invalide (clé « reviews » attendue)")
    return {"version": int(data.get("version") or 1), "reviews": reviews}


def update_benchmark_review(
    check_id: str,
    statut=None,
    *,
    source_url=None,
    note=None,
    verifie_le=None,
    prochaine_revue=None,
    path=None,
    checks_path=None,
    today: date | None = None,
) -> dict:
    """Met à jour la fiche de preuve d'un chiffre clé et l'enregistre.

    Sans statut fourni, le statut humain existant est conservé (ou « a_revoir »
    pour une nouvelle fiche). Un fichier de fiches illisible n'est jamais écrasé.
    """
    checks_data = load_benchmark_checks(checks_path)
    check = next(
        (c for c in checks_data.get("checks", []) if str(c.get("id")) == str(check_id)),
        None,
    )
    if check is None:
        raise ValueError(f"Chiffre clé introuvable : {check_id}")
    review_path = Path(path) if path else config.BENCHMARK_REVIEWS_PATH
    data = load_benchmark_reviews(review_path)
    reviews = data.setdefault("reviews", {})
    existing = reviews.get(check_id) or {}
    raw_status = statut if statut is not None else (existing.get("statut") or "a_revoir")
    canonical = canonical_review_status(raw_status)
    today_date = today or datetime.now(timezone.utc).date()
    checked_at = str(verifie_le if verifie_le is not None else existing.get("verifie_le") or "")[:10]
    if checked_at:
        try:
            date.fromisoformat(checked_at)
        except ValueError as exc:
            raise ValueError(f"Date de lecture invalide : {checked_at}") from exc
    elif canonical in ("confirme", "ecarte"):
        checked_at = today_date.isoformat()
    next_review = str(prochaine_revue if prochaine_revue is not None else existing.get("prochaine_revue") or "")[:10]
    if next_review:
        try:
            next_date = date.fromisoformat(next_review)
        except ValueError as exc:
            raise ValueError(f"Date de prochaine revue invalide : {next_review}") from exc
    else:
        next_date = today_date + timedelta(days=int(config.BENCHMARK_REVIEW_DEFAULT_DAYS))
        next_review = next_date.isoformat()
    entry = {
        "label": str(check.get("label") or check_id),
        "figure": str(check.get("figure") or ""),
        "reference_date": str((checks_data or {}).get("reference_date") or "")[:10],
        "statut": canonical,
        "source_url": str(source_url if source_url is not None else existing.get("source_url") or "").strip(),
        "note": str(note if note is not None else existing.get("note") or "").strip(),
        "verifie_le": checked_at,
        "prochaine_revue": next_review,
    }
    reviews[str(check_id)] = entry
    data["version"] = int(data.get("version") or 1)
    data["updated_at"] = today_date.isoformat()
    review_path.parent.mkdir(parents=True, exist_ok=True)
    review_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return entry


def apply_benchmark_review(item: dict, review, today: date | None = None) -> dict:
    """Ajoute la fiche de preuve à un contrôle et applique la décision humaine."""
    result = dict(item)
    result["auto_status"] = result.get("status") or ""
    review = review if isinstance(review, dict) else {}
    try:
        review_status = canonical_review_status(review.get("statut"))
    except ValueError:
        review_status = "a_revoir"
    today_date = today or datetime.now(timezone.utc).date()
    next_review = str(review.get("prochaine_revue") or "")[:10]
    result["review_status"] = review_status
    result["review_status_label"] = REVIEW_STATUS_FR.get(review_status, review_status)
    result["proof_source"] = str(review.get("source_url") or "").strip()
    result["proof_checked_at"] = str(review.get("verifie_le") or "")[:10]
    result["proof_next_review"] = next_review
    result["proof_note"] = str(review.get("note") or "").strip()
    result["review_due"] = bool(
        review_status != "ecarte" and next_review and next_review <= today_date.isoformat()
    )
    label = result.get("label") or result.get("target") or "?"
    auto_status = result.get("auto_status") or ""
    auto_label = BENCHMARK_STATUS_FR.get(auto_status, auto_status or "non contrôlé")
    if review_status == "confirme":
        extra = "Revu et confirmé"
        if result["proof_checked_at"]:
            extra += f" le {format_reference_date(result['proof_checked_at'])}"
        if result["proof_source"]:
            extra += f" (source : {result['proof_source']})"
        result["status"] = "confirme"
        result["detail"] = (
            f"{label} — {extra} ; contrôle automatique précédent : {auto_label}."
        )
    elif review_status == "ecarte":
        extra = "Chiffre écarté à la revue humaine"
        if result["proof_checked_at"]:
            extra += f" le {format_reference_date(result['proof_checked_at'])}"
        result["status"] = "ecarte"
        result["detail"] = (
            f"{label} — {extra} ; contrôle automatique précédent : {auto_label}."
        )
    return result


def format_reference_date(value, short: bool = False) -> str:
    """Formate la date de référence ISO du benchmark en français."""
    try:
        parsed = date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return ""
    months = _MONTHS_FR_SHORT if short else _MONTHS_FR
    return f"{parsed.day} {months[parsed.month - 1]} {parsed.year}"


def normalize_benchmark_text(text) -> str:
    """Réduit les espaces et retire le markdown léger pour comparer les motifs."""
    value = str(text or "").replace("\u00a0", " ").replace("\u202f", " ")
    value = re.sub(r"[*_`]+", "", value)
    return re.sub(r"\s+", " ", value).strip()


def _missing_patterns(text: str, patterns) -> list[str]:
    missing: list[str] = []
    for pattern in patterns or []:
        try:
            if not re.search(str(pattern), text, flags=re.IGNORECASE):
                missing.append(str(pattern))
        except re.error:
            missing.append(str(pattern))
    return missing


def split_benchmark_detail(item: dict) -> tuple[str, str]:
    """Sépare le libellé et le message stockés dans `detail`."""
    detail = str(item.get("detail") or "").strip()
    label, separator, message = detail.partition(" — ")
    if separator:
        return label.strip(), message.strip()
    return str(item.get("target") or "?"), detail


def summarize_benchmark_checks(items) -> dict:
    """Compte les écarts, les chiffres confirmés, écartés et à reconfirmer."""
    items = list(items or [])
    ecarts = [item for item in items if item.get("status") == "ecart"]
    confirmes = [item for item in items if item.get("status") == "confirme"]
    ecartes = [item for item in items if item.get("status") == "ecarte"]
    reconfirm = [
        item for item in items
        if item.get("status") not in ("ecart", "confirme", "ecarte")
    ]
    return {
        "total": len(items),
        "ecarts": len(ecarts),
        "a_reconfirmer": len(reconfirm),
        "confirmes": len(confirmes),
        "ecartes": len(ecartes),
        "revue_due": sum(1 for item in items if item.get("review_due")),
        "items": items,
    }


def _live_open_medic(french_items: list[dict]) -> tuple[str, str]:
    items = [
        item for item in french_items
        if item.get("source") == "open_medic" and not item.get("duplicate_of")
    ]
    hits = [item for item in items if re.search(r"\b2025\b", str(item.get("title") or ""))]
    if hits:
        latest = max(str(item.get("published_at") or "") for item in hits)
        return (
            "a_reconfirmer",
            "millésime 2025 présent dans la veille "
            f"(mise à jour {latest or 'date inconnue'}) ; totaux non recalculés "
            "dans le cycle — recalculer sur le CSV 2025.",
        )
    return (
        "a_reconfirmer",
        "contrôle incomplet : millésime 2025 non trouvé dans la veille ; "
        "vérifier le jeu de données Open Medic 2025.",
    )


def _edol_sentence(text: str, match: re.Match) -> str:
    """Extrait la phrase qui porte le lancement annoncé en 2027."""
    start = max(text.rfind(".", 0, match.start()), text.rfind("!", 0, match.start()), text.rfind("?", 0, match.start()))
    end_candidates = [pos for pos in (text.find(".", match.end()), text.find("!", match.end()), text.find("?", match.end())) if pos != -1]
    end = min(end_candidates) if end_candidates else len(text)
    sentence = text[start + 1:end].split(" Le projet", 1)[0].strip(" ;,")
    if len(sentence) > 180:
        sentence = sentence[:179].rstrip() + "…"
    return sentence


def _live_edol(french_items: list[dict], benchmark_aligned_2027: bool = False) -> tuple[str, str]:
    items = [
        item for item in french_items
        if item.get("source") == "edol_cephamig" and not item.get("duplicate_of")
    ]
    if not items:
        return (
            "a_reconfirmer",
            "contrôle incomplet : page eDOL-CephaMig absente de la veille ; "
            "calendrier des inclusions 2027 à revérifier.",
        )
    text = normalize_benchmark_text(
        " ".join(f"{item.get('title') or ''} {item.get('summary') or ''}" for item in items)
    )
    match = _EDOL_LAUNCH_2027.search(text)
    if match and re.search(r"cephamig|migraine|cephal|cohorte", text, re.I):
        sentence = _edol_sentence(text, match)
        if benchmark_aligned_2027:
            return (
                "a_reconfirmer",
                f"la page de la veille annonce : « {sentence} » ; cohérent avec le benchmark "
                "aligné sur 2027 ; date précise d'inclusion à confirmer.",
            )
        return (
            "ecart",
            f"la page de la veille annonce : « {sentence} » ; le benchmark annonce "
            "des inclusions CephaMig en 2026 — contradiction à trancher.",
        )
    return (
        "a_reconfirmer",
        "page eDOL-CephaMig présente dans la veille ; calendrier des inclusions 2027 à revérifier.",
    )


def _live_mig_esnd(french_items: list[dict]) -> tuple[str, str]:
    items = [
        item for item in french_items
        if item.get("source") == "mig_esnd" and not item.get("duplicate_of")
    ]
    if items:
        return (
            "a_reconfirmer",
            "page MIG-ESND présente dans la veille ; période 2016-2021 non revérifiée dans le cycle.",
        )
    return (
        "a_reconfirmer",
        "contrôle incomplet : page MIG-ESND absente de la veille ; période 2016-2021 à revérifier.",
    )


def run_benchmark_checks(
    store,
    benchmark_text: str,
    source_text: str,
    checks_data: dict,
    today: date | None = None,
    reviews_path=None,
) -> list[dict]:
    """Contrôle chaque chiffre clé et renvoie des résultats au format vérification."""
    checks = (checks_data or {}).get("checks") or []
    try:
        reviews = (load_benchmark_reviews(reviews_path).get("reviews") or {})
    except (ValueError, OSError, json.JSONDecodeError):
        reviews = {}
    benchmark_norm = normalize_benchmark_text(benchmark_text)
    source_norm = normalize_benchmark_text(source_text)
    french_items = store.list_french_items() if hasattr(store, "list_french_items") else []
    today_date = today or datetime.now(timezone.utc).date()

    reference_raw = str((checks_data or {}).get("reference_date") or "")[:10]
    reference_fr = format_reference_date(reference_raw)
    age_days: int | None = None
    try:
        ref_date = date.fromisoformat(reference_raw)
        age_days = (today_date - ref_date).days
    except ValueError:
        age_days = None
    age_note = ""
    if age_days is not None and age_days > 30:
        plural = "s" if age_days != 1 else ""
        age_note = f" Repère daté de {age_days} jour{plural}."

    results: list[dict] = []
    for check in checks:
        if not isinstance(check, dict):
            continue
        check_id = str(check.get("id") or "?")
        label = str(check.get("label") or check_id)
        figure = str(check.get("figure") or "").strip()
        benchmark_patterns = check.get("benchmark_patterns") or check.get("patterns") or []
        source_patterns = check.get("source_patterns") or benchmark_patterns
        reconfirm = str(check.get("reconfirm") or "").strip()
        tail = ((" " + reconfirm) if reconfirm else "") + age_note

        def result(status: str, message: str, source: str) -> dict:
            item = {
                "target": check_id,
                "label": label,
                "figure": figure,
                "reference_date": reference_raw,
                "kind": "benchmark",
                "status": status,
                "detail": f"{label} — {message}{tail}",
                "source": source,
            }
            return apply_benchmark_review(item, reviews.get(check_id), today_date)

        missing_benchmark = _missing_patterns(benchmark_norm, benchmark_patterns)
        if missing_benchmark:
            results.append(result(
                "ecart",
                f"chiffre absent ou modifié dans BENCHMARK_OUTILS_BASES.md : {missing_benchmark[0]}",
                "BENCHMARK_OUTILS_BASES.md",
            ))
            continue

        if not source_norm:
            results.append(result(
                "a_reconfirmer",
                f"contrôle incomplet : rapport source introuvable ; chiffre daté à reconfirmer."
                + (f" (repère source du {reference_fr})" if reference_fr else ""),
                "RAPPORT_DEEP_RESEARCH_2027.md",
            ))
            continue

        missing_source = _missing_patterns(source_norm, source_patterns)
        if missing_source:
            results.append(result(
                "ecart",
                "présent dans le benchmark mais introuvable dans le rapport source : "
                f"{missing_source[0]}",
                "BENCHMARK_OUTILS_BASES.md / RAPPORT_DEEP_RESEARCH_2027.md",
            ))
            continue

        status = "a_reconfirmer"
        message = (
            f"présent dans le benchmark et le repère source du {reference_fr} ; "
            "chiffre daté à reconfirmer avant usage."
            if reference_fr else
            "présent dans le benchmark et le repère source ; chiffre daté à reconfirmer avant usage."
        )
        live = check.get("live")
        if live == "open_medic_2025":
            status, message = _live_open_medic(french_items)
        elif live == "edol_cephamig":
            status, message = _live_edol(
                french_items, bool(_EDOL_BENCHMARK_ALIGNED_2027.search(benchmark_norm))
            )
        elif live == "mig_esnd":
            status, message = _live_mig_esnd(french_items)

        results.append(result(
            status,
            message,
            "BENCHMARK_OUTILS_BASES.md / RAPPORT_DEEP_RESEARCH_2027.md",
        ))
    return results
