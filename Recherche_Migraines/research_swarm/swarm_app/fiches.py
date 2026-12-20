"""Fiches de lecture structurées et vérifiables, sans appel externe.

Chaque champ utile (type d'étude, population, lien hormonal, intervention,
comparateur, résultat chiffré, limites) est extrait par des règles simples.
La citation retenue doit être présente mot pour mot dans le texte source ;
sinon la fiche est marquée « à vérifier ».
"""
from __future__ import annotations

import re
import unicodedata

FICHE_STATUS_LABELS = {
    "a_relire": "à relire",
    "validee": "validée",
    "rejetee": "rejetée",
}
_FALLBACK = "à vérifier"

_DESIGN_RULES = (
    (r"meta[- ]?analys|méta[- ]?analys|systematic review|revue systématique", "méta-analyse / revue systématique"),
    (r"randomi[sz]ed|randomisé|essai randomisé|\brct\b", "essai randomisé"),
    (r"case[- ]control|cas[- ]témoin", "cas-témoin"),
    (r"\bcohort|cohorte", "cohorte"),
    (r"cross[- ]sectional|transversal", "étude transversale"),
    (r"survey|questionnaire|enquête", "enquête"),
    (r"qualitative|focus group|entretien", "étude qualitative"),
    (r"review|revue", "revue"),
)
_POPULATION_RULES = (
    (r"post[- ]?menopaus|ménopaus|menopaus", "femmes ménopausées"),
    (r"pregnan|grossesse|enceinte|postpartum|post-partum", "femmes enceintes ou post-partum"),
    (r"adolescen|jeunes filles|teenager", "adolescentes / jeunes filles"),
    (r"women|femmes|woman|femme|female", "femmes"),
    (r"patients|adultes|adults|migraineux|migraineuses", "adultes migraineux"),
)
_HORMONE_RULES = (
    (r"menstru|catamenial", "menstruel"),
    (r"contracept|pilule|progest|œstrog|oestrog|estrog", "contraception / hormones"),
    (r"ménopaus|menopaus|perimenopaus", "ménopause"),
    (r"grossesse|pregnan|postpartum|post-partum", "grossesse / post-partum"),
    (r"hormon", "hormonal"),
    (r"\bcycle\b", "cycle"),
)
_INTERVENTION_RULES = (
    (r"triptan|sumatriptan|zolmitriptan|rizatriptan|eletriptan|almotriptan|frovatriptan|naratriptan", "triptan"),
    (r"anti[- ]?cgrp|gépant|gepant|rimegepant|atogepant|erenumab|fremanezumab|galcanezumab|eptinezumab", "anti-CGRP / gépant"),
    (r"acupuncture|acuponcture", "acupuncture"),
    (r"relaxation|méditation|meditation|thérapie cognitivo|tcc|biofeedback|mindfulness", "approche non médicamenteuse"),
    (r"œstrog|oestrog|estrog|estradiol|progestérone|progesterone", "hormonothérapie"),
    (r"ains|ibuprof|naproxen|anti-inflammatoire", "anti-inflammatoire"),
    (r"éducation|education|information du patient|auto-gestion", "éducation / auto-gestion"),
    (r"placebo", "placebo"),
)
_COMPARISON_RULES = (
    (r"placebo", "placebo"),
    (r"comparateur|comparator|versus|\bvs\.?\b|compared with|comparé", "comparateur"),
    (r"témoin|temoin|control group|groupe contrôle", "groupe témoin"),
    (r"avant[- ]après|pre[- ]post|within[- ]subject", "avant-après"),
)
_RESULT_RE = re.compile(
    r"(?:p\s*[<=>]\s*0?\.\d+|IC\s*95|CI\s*95|confidence interval|réduction|reduction|"
    r"amélioration|amelioration|efficacité|efficacy|résultat|result|score|"
    r"\b\d+(?:[.,]\d+)?\s*%|\bORS?\b|\bHR\b|\bRR\b|\bMD\b)",
    re.I,
)
_LIMITS_RE = re.compile(
    r"limit|limitation|faible effectif|small sample|open[- ]label|observational|"
    r"biais|bias|preprint|préprint|non évalué|peer review|monocentrique|single[- ]cent",
    re.I,
)
_VERSION_PREPRINT_RE = re.compile(r"medrxiv|biorxiv|preprint|préprint|10\.1101/|10\.21203/", re.I)


def _normalize(text) -> str:
    value = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(ch for ch in value if not unicodedata.combining(ch))


def canonical_fiche_status(value) -> str:
    token = _normalize(str(value or "").strip()).replace("-", "_").replace(" ", "_")
    aliases = {
        "a_relire": "a_relire", "a_verifier": "a_relire", "a_revoir": "a_relire",
        "validee": "validee", "valide": "validee", "valider": "validee",
        "rejetee": "rejetee", "rejete": "rejetee", "rejeter": "rejetee",
    }
    if token not in aliases:
        raise ValueError(
            f"statut de fiche invalide : {value!r} (attendu : a_relire, validee, rejetee)"
        )
    return aliases[token]


def _sentences(text: str) -> list[str]:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return []
    parts = re.split(r"(?<=[.!?;])\s+|\s+—\s+|\s+\|\s+", clean)
    return [part.strip() for part in parts if part.strip()]


def _find_label(rules, text: str):
    for pattern, label in rules:
        if re.search(pattern, text, re.I):
            return label
    return ""


def _extract_citation(text: str, title: str) -> tuple[str, bool]:
    source = re.sub(r"\s+", " ", str(text or "")).strip()
    if not source:
        return "", False
    preferred = None
    for sentence in _sentences(source):
        if re.search(r"menstru|hormon|contracept|ménopaus|menopaus|grossesse|cycle|migraine", sentence, re.I):
            preferred = sentence
            break
    citation = preferred or _sentences(source)[0]
    if len(citation) > 280:
        citation = citation[:279].rstrip() + "…"
    verified = _normalize(citation.rstrip("…")) in _normalize(source)
    if not verified and title:
        title_clean = re.sub(r"\s+", " ", str(title)).strip()
        if title_clean and _normalize(title_clean) in _normalize(source):
            return title_clean[:280], True
    return citation, verified


def _source_text(item: dict) -> str:
    parts = [
        str(item.get("title") or ""),
        str(item.get("abstract") or ""),
        str(item.get("summary") or ""),
        " ".join(str(v) for v in (item.get("conditions") or [])),
        " ".join(str(v) for v in (item.get("interventions") or [])),
        str(item.get("study_type") or ""),
        " ".join(str(v) for v in (item.get("tags") or [])),
    ]
    return " ".join(part for part in parts if part).strip()


def build_reading_sheet(item: dict, entity_type: str, entity_key: str) -> dict:
    """Construit une fiche structurée à partir d'un article ou d'un essai."""
    title = str(item.get("title") or "").strip()
    source = _source_text(item)
    normalized = _normalize(source)
    design = _find_label(_DESIGN_RULES, source)
    if not design and entity_type == "essai":
        design = "essai clinique"
    if not design and item.get("kind") == "these":
        design = "thèse / mémoire"
    if not design:
        design = _FALLBACK
    if _VERSION_PREPRINT_RE.search(source) and design != _FALLBACK:
        design = f"préprint — {design}"

    population = _find_label(_POPULATION_RULES, source) or _FALLBACK
    hormonal = _find_label(_HORMONE_RULES, source) or _FALLBACK
    interventions = [str(v).strip() for v in (item.get("interventions") or []) if str(v).strip()]
    if interventions:
        intervention = ", ".join(interventions[:3])
    else:
        intervention = _find_label(_INTERVENTION_RULES, source) or _FALLBACK
    comparison = _find_label(_COMPARISON_RULES, source) or _FALLBACK

    result = _FALLBACK
    for sentence in _sentences(str(item.get("abstract") or item.get("summary") or "")):
        if re.search(r"\d", sentence) and _RESULT_RE.search(sentence):
            result = sentence[:240].rstrip() + ("…" if len(sentence) > 240 else "")
            break
    limits = _FALLBACK
    for sentence in _sentences(source):
        if _LIMITS_RE.search(sentence):
            limits = sentence[:240].rstrip() + ("…" if len(sentence) > 240 else "")
            break
    body = " ".join(
        part for part in (str(item.get("abstract") or ""), str(item.get("summary") or ""))
        if part.strip()
    ).strip()
    if body:
        citation, verified = _extract_citation(body, title)
    else:
        citation = title[:280]
        verified = False
    return {
        "entity_key": entity_key,
        "entity_type": entity_type,
        "title": title,
        "design": design,
        "population": population,
        "hormonal_link": hormonal,
        "intervention": intervention,
        "comparison": comparison,
        "result": result,
        "limits": limits,
        "citation": citation,
        "verifie": bool(verified and normalized),
        "status": "a_relire",
        "note": "",
    }


def sync_reading_sheets(store, pubs=None, trials=None, now=None) -> dict:
    """Crée ou met à jour les fiches du corpus sans écraser les décisions humaines."""
    if not hasattr(store, "save_reading_sheet"):
        return {}
    for pub in pubs or []:
        key = f"publication:{pub.get('source') or '?'}:{pub.get('source_id') or '?'}"
        store.save_reading_sheet(build_reading_sheet(pub, "publication", key), now=now)
    for trial in trials or []:
        key = f"essai:{trial.get('source') or 'ctgov'}:{trial.get('source_id') or '?'}"
        store.save_reading_sheet(build_reading_sheet(trial, "essai", key), now=now)
    return store.fiche_counts() if hasattr(store, "fiche_counts") else {}


def format_fiches_summary(counts: dict) -> str:
    counts = counts or {}
    total = int(counts.get("total") or 0)
    if total <= 0:
        return ""
    return (
        f"**Fiches de lecture** : {total} fiche(s), "
        f"{int(counts.get('verifiees') or 0)} citation(s) vérifiée(s), "
        f"{int(counts.get('a_relire') or 0)} à relire (annexe §16)."
    )
