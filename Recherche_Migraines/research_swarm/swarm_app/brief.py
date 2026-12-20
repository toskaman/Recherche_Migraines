"""Brief de décision court : lecture de l'analyse Neon et synthèse du cycle."""
from __future__ import annotations

import re

from . import config
from .actions import (
    MAX_ACTIONS_PER_CYCLE,
    actions_summary,
    clean_markdown,
    normalize_action_text,
    pluralize,
)
from .benchmark import format_reference_date, split_benchmark_detail, summarize_benchmark_checks
from .deadlines import count_calls, deadline_label, format_date_fr, short_deadline_label
from .history import format_trends_line


def truncate_text(text, limit: int = 180) -> str:
    value = clean_markdown(text)
    if len(value) <= limit:
        return value
    cut = value[: limit - 1].rstrip()
    for marker, offset in (("), ", 1), ("; ", 0), (". ", 0)):
        index = cut.rfind(marker)
        if index >= max(20, int(limit * 0.6)):
            head = cut[: index + offset].rstrip(" ,;")
            if head.endswith((".", "!", "?")):
                return head
            return head + "…"
    space = cut.rfind(" ")
    if space >= max(16, limit // 2):
        cut = cut[:space].rstrip(" ,;:—-–(")
    if cut.endswith((".", "!", "?")):
        return cut
    return cut + "…"


def _source_short(status) -> str:
    name = str((status or {}).get("label") or (status or {}).get("source") or "?")
    return name.split(" (")[0].strip() or "?"


def condense_neon_text(text, limit: int = 145) -> str:
    """Retire les parenthèses (sources, réserves) d'un point Neon, puis tronque proprement."""
    value = clean_markdown(text)
    value = re.sub(r"\s*\([^)]*\)", "", value)
    value = re.sub(r"\s+([,.;:!?])", r"\1", value)
    value = re.sub(r"\s+", " ", value).strip(" ;,")
    if len(value) <= limit:
        return value
    best = ""
    for marker in (", ce qui", ", alors que", ", offrant", ", tandis que", " malgré "):
        index = value.lower().find(marker)
        if index >= 50:
            prefix = value[:index].rstrip(" ,;")
            if len(prefix) <= limit and len(prefix) > len(best):
                best = prefix + "."
    if best:
        return best
    return truncate_text(value, limit)


def split_neon_sections(answer) -> dict[int, str]:
    """Découpe la réponse Neon en sections numérotées 1 à 6."""
    text = str(answer or "")
    matches = list(re.finditer(r"(?m)^##\s+([1-6])\.\s+.*$", text))
    sections: dict[int, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[int(match.group(1))] = text[match.end():end].strip()
    return sections


def _strip_code_blocks(text) -> str:
    return re.sub(r"```.*?```", "", str(text or ""), flags=re.S)


def extract_actions_from_answer(answer, max_items: int = MAX_ACTIONS_PER_CYCLE) -> list[dict]:
    """Extrait les actions de la section 5 « Actions prioritaires » (7 jours puis 30 jours)."""
    section = split_neon_sections(answer).get(5, "")
    horizon = "prioritaire"
    items: list[dict] = []
    seen: set[str] = set()
    for raw in section.splitlines():
        line = raw.strip()
        if not line:
            continue
        bold = re.fullmatch(r"\*\*(.+?)\*\*\s*:?", line)
        if bold:
            label = clean_markdown(bold.group(1)).lower()
            if "7 jour" in label:
                horizon = "7 jours"
            elif "30 jour" in label:
                horizon = "30 jours"
            elif "action" in label:
                horizon = "prioritaire"
            continue
        match = re.match(r"^(?:[-*]|\d+\.)\s+(.+)", line)
        if not match:
            continue
        text = clean_markdown(match.group(1))
        if not text:
            continue
        key = normalize_action_text(text)
        if not key or key in seen:
            continue
        seen.add(key)
        items.append({"text": text, "horizon": horizon, "source": "neon"})
        if len(items) >= max_items:
            break
    return items


def extract_implications_from_answer(answer, max_items: int = 2) -> list[dict]:
    """Extrait les découvertes proposées (section 2) : note, titre, détail."""
    section = split_neon_sections(answer).get(2, "")
    items: list[dict] = []
    for raw in section.splitlines():
        match = re.match(r"^\s*[-*]\s+(.+)", raw)
        if not match:
            continue
        text = clean_markdown(match.group(1))
        if not text:
            continue
        parsed = re.match(
            r"^Note\s+([0-9]+(?:[.,][0-9]+)?)\s*/\s*10\s*[—–-]\s*(.+?)\s*:\s*(.*)$",
            text,
        )
        if parsed:
            items.append({
                "score": parsed.group(1).replace(",", "."),
                "title": parsed.group(2).strip(),
                "text": parsed.group(3).strip(),
            })
        else:
            items.append({"score": "", "title": text, "text": ""})
        if len(items) >= max_items:
            break
    return items


def extract_checks_from_answer(answer, max_items: int = 4, per_section: int = 2) -> list[str]:
    """Extrait les points à vérifier : section 3 puis section 6 de l'analyse Neon."""
    sections = split_neon_sections(answer)
    checks: list[str] = []
    for section_number, quota in ((3, per_section), (6, per_section)):
        section = _strip_code_blocks(sections.get(section_number, ""))
        taken = 0
        for raw in section.splitlines():
            match = re.match(r"^\s*[-*]\s+(.+)", raw)
            if not match:
                continue
            text = clean_markdown(match.group(1))
            if not text:
                continue
            checks.append(text)
            taken += 1
            if taken >= quota or len(checks) >= max_items:
                break
        if len(checks) >= max_items:
            break
    return checks[:max_items]


def _neon_change_line(neon_result, neon_queries) -> str:
    neon_result = neon_result or {}
    if not neon_result:
        return "**Analyse Neon** : non exécutée."
    status = str(neon_result.get("status") or "")
    if status == "ignore":
        return "**Analyse Neon** : désactivée pour ce cycle."
    if status == "erreur" or not neon_result.get("ok"):
        err = truncate_text(
            neon_result.get("error") or (neon_result.get("summary") or {}).get("erreur") or "erreur non précisée",
            90,
        )
        return f"**Analyse Neon** : indisponible ({err})."
    answer = str(neon_result.get("answer") or "")
    if not split_neon_sections(answer):
        return (
            f"**Analyse Neon** : réponse inexploitable reçue ({len(answer)} caractères) ; "
            "brief construit sans elle."
        )
    model = neon_result.get("model") or config.NEON_MODEL
    seconds = neon_result.get("elapsed_s") or (neon_result.get("summary") or {}).get("secondes")
    timing = f", {float(seconds):.0f} s" if isinstance(seconds, (int, float)) else ""
    proposed = len([q for q in (neon_result.get("proposed_queries") or []) if str(q).strip()])
    injected = len([q for q in (neon_queries or []) if str(q).strip()])
    detail = timing.lstrip(", ") if timing else ""
    status_part = f"OK ({detail})" if detail else "OK"
    return (
        f"**Analyse Neon** : {status_part} ; "
        f"{pluralize(injected, 'requête réinjectée', 'requêtes réinjectées')}, "
        f"{pluralize(proposed, 'proposée', 'proposées')}."
    )


def summarize_changes(
    pubs,
    trials,
    new_pubs,
    new_trials_count,
    verifications,
    test_result,
    neon_result,
    neon_queries,
    french_items=None,
    french_status=None,
    current_run=None,
) -> list[str]:
    """Construit les puces « Ce qui a changé » du brief."""
    pubs = pubs or []
    trials = trials or []
    lines: list[str] = []
    pmc = sum(1 for pub in pubs if pub.get("pmcid"))
    if new_pubs is None:
        articles_part = f"{len(pubs)} articles ({pmc} avec texte libre PMC)"
    else:
        delta = len(new_pubs)
        delta_text = "stable" if delta == 0 else f"{'+' if delta > 0 else ''}{delta} ce cycle"
        articles_part = f"{len(pubs)} articles ({delta_text} ; {pmc} avec texte libre PMC)"
    active = sum(1 for trial in trials if config.normalize_status(trial.get("status")) in config.ACTIVE_TRIAL_STATUSES)
    france = sum(1 for trial in trials if any("france" in str(c).lower() for c in (trial.get("countries") or [])))
    if new_trials_count is None:
        trials_part = f"{len(trials)} essais ({active} actifs, {france} avec site en France)"
    else:
        delta_trials = "stable" if new_trials_count == 0 else f"{'+' if new_trials_count > 0 else ''}{new_trials_count} ce cycle"
        trials_part = (
            f"{len(trials)} essais ({delta_trials} ; "
            f"{active} actifs, {france} avec site en France)"
        )
    lines.append(f"**Corpus** : {articles_part} ; {trials_part}.")

    if french_items is not None or french_status:
        french_items = list(french_items or [])
        french_unique = [item for item in french_items if not item.get("duplicate_of")]
        french_dups = [item for item in french_items if item.get("duplicate_of")]
        new_unique = [
            item for item in french_unique
            if current_run is not None and item.get("first_seen_run") == current_run
        ]
        sources = sorted({str(item.get("source") or "?") for item in french_unique})
        errors = [status for status in (french_status or []) if not status.get("ok")]
        french_line = (
            f"**Veille française** : {pluralize(len(french_unique), 'élément unique', 'éléments uniques')}"
            + (
                f" ({pluralize(len(new_unique), 'nouveau', 'nouveaux')} ce cycle)"
                if current_run is not None else ""
            )
            + f" ; {pluralize(len(french_dups), 'doublon écarté', 'doublons écartés')}"
            + f" ; {pluralize(len(sources), 'source pourvue', 'sources pourvues')}"
        )
        if errors:
            french_line += " ; sources en erreur : " + ", ".join(
                _source_short(status) for status in errors[:3]
            )
        empty = [
            status for status in (french_status or [])
            if status.get("ok") and int(status.get("items") or 0) == 0
        ]
        if empty:
            french_line += ", " + pluralize(len(empty), "sans élément", "sans élément")
            prolonged = [
                status for status in empty
                if int(status.get("silence_cycles") or 0) >= int(config.FRENCH_SOURCE_SILENCE_ALERT_CYCLES)
            ]
            if prolonged:
                french_line += f" dont {pluralize(len(prolonged), 'en silence prolongé', 'en silence prolongé')}"
        missing_recent = [
            status for status in (french_status or [])
            if status.get("ok") and int(status.get("items") or 0) > 0
            and status.get("recents") is not None and int(status.get("recents") or 0) == 0
        ]
        if missing_recent:
            old_only = [
                status for status in missing_recent
                if int(status.get("anciens") or 0) > 0 or status.get("state") == "ancien"
            ]
            undated_only = [status for status in missing_recent if status not in old_only]
            if old_only:
                french_line += ", " + pluralize(len(old_only), "au contenu ancien", "au contenu ancien")
            if undated_only:
                french_line += ", " + pluralize(len(undated_only), "sans date", "sans date")
        lines.append(french_line + ".")

    verifications = verifications or []
    claims = [v for v in verifications if v.get("kind") == "claim"]
    links = [v for v in verifications if v.get("kind") == "link"]
    confirmed = sum(1 for claim in claims if claim.get("status") == "confirme")
    broken = sum(1 for link in links if link.get("status") == "casse")
    claims_part = f"{confirmed}/{len(claims)} affirmations confirmées" if claims else "aucune affirmation vérifiée"
    links_part = f"{pluralize(broken, 'lien cassé', 'liens cassés')} sur {len(links)}" if links else "aucun lien vérifié"
    test_result = test_result or {}
    tests_msg = str(test_result.get("message") or "").strip()
    tests_label = str(test_result.get("tests") or "non exécutés").strip()
    compact_tests = re.fullmatch(r"(\d+) tests?(?: — (OK|ÉCHEC))?", tests_msg)
    if compact_tests:
        tests_part = f"{compact_tests.group(1)} tests" + (f" {compact_tests.group(2)}" if compact_tests.group(2) else "")
    else:
        tests_part = f"tests : {tests_msg}" if tests_msg else f"tests : {tests_label}"
    lines.append(f"**Vérifications** : {claims_part} ; {links_part} ; {tests_part}.")
    benchmark_checks = [v for v in verifications if v.get("kind") == "benchmark"]
    if benchmark_checks:
        bench = summarize_benchmark_checks(benchmark_checks)
        bench_ref = next(
            (format_reference_date(v.get("reference_date"), short=True) for v in benchmark_checks if v.get("reference_date")),
            "",
        )
        ref_part = f" (repère daté du {bench_ref})" if bench_ref else " (repère daté)"
        status_parts = []
        if bench.get("ecarts"):
            status_parts.append(pluralize(bench["ecarts"], "écart"))
        if bench.get("confirmes"):
            status_parts.append(pluralize(bench["confirmes"], "confirmé", "confirmés"))
        if bench.get("a_reconfirmer"):
            status_parts.append(f"{bench['a_reconfirmer']} à reconfirmer")
        if bench.get("ecartes"):
            status_parts.append(pluralize(bench["ecartes"], "écarté", "écartés"))
        lines.append(
            f"**Benchmark{ref_part}** : "
            f"{pluralize(bench['total'], 'chiffre clé contrôlé', 'chiffres clés contrôlés')} ; "
            + (", ".join(status_parts) or "aucun statut") + "."
        )
    lines.append(_neon_change_line(neon_result, neon_queries))

    if new_pubs:
        highlights = []
        ordered = sorted(
            new_pubs,
            key=lambda pub: (int(pub.get("year") or 0), int(pub.get("cited_by") or 0)),
            reverse=True,
        )
        for pub in ordered[:2]:
            sid = pub.get("source_id") or "?"
            title = truncate_text(pub.get("title") or "Sans titre", 58)
            journal = truncate_text(pub.get("journal") or "revue non renseignée", 28)
            year = pub.get("year") or "année ?"
            highlights.append(f"{sid} — {title} ({journal}, {year})")
        lines.append("**Nouveautés** : " + " ; ".join(highlights) + ".")
    else:
        lines.append("**Nouveautés** : aucun nouvel article.")
    return lines


def summarize_implications(neon_answer, discoveries, evaluated_deadlines) -> list[str]:
    """Construit les puces « Ce que cela change pour le dossier »."""
    lines: list[str] = []
    implications = extract_implications_from_answer(neon_answer, max_items=2) if str(neon_answer or "").strip() else []
    if implications:
        for item in implications:
            score = item.get("score") or ""
            raw_title = clean_markdown(item.get("title") or "")
            text = condense_neon_text(item.get("text") or "", 145).rstrip(".")
            if score and raw_title and len(raw_title) <= 60:
                prefix = f"Note {score}/10 — {truncate_text(raw_title, 60)}"
                suffix = f" : {text}" if text else ""
                lines.append(f"**{prefix}**{suffix} (Neon, à revérifier).")
            elif text:
                prefix = f"Note {score}/10" if score else "Piste Neon"
                lines.append(f"**{prefix}** : {text} (Neon, à revérifier).")
            else:
                prefix = f"Note {score}/10 — {truncate_text(raw_title, 60)}" if score else truncate_text(raw_title, 60)
                lines.append(f"**{prefix}** (Neon, à revérifier).")
    else:
        ordered = sorted(discoveries or [], key=lambda item: float(item.get("score") or 0), reverse=True)[:2]
        for item in ordered:
            title = truncate_text(item.get("title") or item.get("key") or "", 70)
            detail = truncate_text(item.get("detail") or "", 120)
            lines.append(f"**{float(item.get('score') or 0):.1f}/10 — {title}** : {detail}.")
        if not ordered:
            lines.append("Aucune découverte ni analyse exploitable ce cycle.")

    evaluated = evaluated_deadlines or []
    if evaluated:
        upcoming = [d for d in evaluated if not d.get("clos") and (d.get("jours_restants") or 0) >= 0]
        overdue = [d for d in evaluated if not d.get("clos") and (d.get("jours_restants") or 0) < 0]
        active_count = sum(1 for d in evaluated if d.get("rappels_actifs"))
        call_count = count_calls(evaluated)
        tail = f" ; {pluralize(len(overdue), 'échéance dépassée', 'échéances dépassées')}" if overdue else ""
        calls = pluralize(call_count, "appel")
        deadlines = pluralize(len(evaluated), "échéance")
        if upcoming:
            nxt = upcoming[0]
            due = f"{short_deadline_label(nxt)} le {format_date_fr(nxt['date'])} ({nxt.get('etat_libelle') or ''})"
            lines.append(
                f"**Échéances** : {calls}, {deadlines} ; prochaine : {due} ; "
                f"{pluralize(active_count, 'échéance avec rappel actif', 'échéances avec rappel actif')}{tail}."
            )
        else:
            lines.append(
                f"**Échéances** : {calls}, {deadlines}, aucune échéance ouverte à venir{tail}."
            )
    return lines


_BENCHMARK_ANNEX = " (voir annexe, section 6.3)."


def _short_benchmark_message(message, limit: int = 130) -> str:
    """Compacte un message de benchmark : citations réduites aux années, phrases entières."""
    value = clean_markdown(message)

    def _quote_years(match):
        years = list(dict.fromkeys(re.findall(r"\b20\d{2}\b", match.group(1))))
        return f" {'/'.join(years)} " if years else " "

    value = re.sub(r"«\s*([^»]+?)\s*»", _quote_years, value)
    value = re.sub(r"\s*:\s*;", " ;", value)
    value = re.sub(r"annonce\s*:\s*(\d{4})", r"annonce \1", value)
    value = re.sub(r"\s+", " ", value).strip(" ;,")
    if len(value) <= limit:
        return value
    kept = ""
    for sentence in re.split(r"(?<=[.!?])\s+", value):
        candidate = f"{kept} {sentence}".strip()
        if len(candidate) <= limit:
            kept = candidate
        elif kept:
            return kept
        else:
            return truncate_text(value, limit)
    return kept or truncate_text(value, limit)


def _is_benchmark_duplicate(text, benchmark_checks) -> bool:
    """Indique si un point Neon répète déjà le contrôle du benchmark."""
    if not benchmark_checks:
        return False
    low = clean_markdown(text).lower()
    if "benchmark" in low and any(word in low for word in ("contradiction", "reconfirmer", "écart", "ecart")):
        return True
    if "reconfirmer" in low and any(word in low for word in ("indicateur", "repère daté", "repere date")):
        return True
    labels = [
        split_benchmark_detail(item)[0].lower()
        for item in benchmark_checks
        if split_benchmark_detail(item)[0]
    ]
    if any(label in low for label in labels) and any(
        word in low for word in ("vérifier", "verifier", "contradiction", "écart", "ecart")
    ):
        return True
    return False


def summarize_checks(neon_answer, verifications, deadline_warnings, neon_result) -> list[str]:
    """Construit les puces « Points à vérifier » du brief, en version courte."""
    checks: list[str] = []
    verifications = verifications or []
    claims = [v for v in verifications if v.get("kind") == "claim" and v.get("status") != "confirme"]
    if claims:
        targets = ", ".join(str(c.get("target") or "?") for c in claims[:3])
        checks.append(f"Affirmations chiffrées non confirmées : {targets} (annexe §6).")
    benchmark_checks = [v for v in verifications if v.get("kind") == "benchmark"]
    benchmark_ecarts = [v for v in benchmark_checks if v.get("status") == "ecart"]
    if benchmark_ecarts:
        bench = summarize_benchmark_checks(benchmark_checks)
        details = []
        for item in benchmark_ecarts[:2]:
            label, message = split_benchmark_detail(item)
            details.append(f"{label} : {_short_benchmark_message(message).rstrip('.')}")
        reconfirm = f", {bench['a_reconfirmer']} à reconfirmer" if bench["a_reconfirmer"] else ""
        checks.append(
            f"Benchmark : {pluralize(len(benchmark_ecarts), 'écart')}{reconfirm} — "
            + " ; ".join(details) + _BENCHMARK_ANNEX
        )
    elif benchmark_checks:
        bench = summarize_benchmark_checks(benchmark_checks)
        bench_ref = next(
            (format_reference_date(v.get("reference_date"), short=True) for v in benchmark_checks if v.get("reference_date")),
            "",
        )
        ref_part = f"du {bench_ref}" if bench_ref else "daté"
        if bench.get("a_reconfirmer"):
            checks.append(
                f"Benchmark : {pluralize(bench['a_reconfirmer'], 'chiffre clé')} à reconfirmer "
                f"(repère {ref_part} ; voir annexe, section 6.3)."
            )
        elif bench.get("confirmes"):
            checks.append(
                f"Benchmark : {pluralize(bench['confirmes'], 'chiffre clé confirmé', 'chiffres clés confirmés')} "
                f"(repère {ref_part} ; voir annexe, section 6.3)."
            )
    if benchmark_checks:
        bench = summarize_benchmark_checks(benchmark_checks)
        if bench.get("revue_due"):
            checks.append(
                f"Fiches de preuve : {pluralize(bench['revue_due'], 'revue à faire', 'revues à faire')} (annexe §6.4)."
            )
    broken = [v for v in verifications if v.get("kind") == "link" and v.get("status") == "casse"]
    if broken:
        checks.append(f"Liens cassés : {len(broken)} (annexe §6).")
    if deadline_warnings:
        checks.append("Fichier appels.json : " + " ; ".join(str(w) for w in deadline_warnings[:2]))
    neon_result = neon_result or {}
    if neon_result and neon_result.get("status") != "ignore" and (
        neon_result.get("status") == "erreur" or not neon_result.get("ok")
    ):
        checks.append("Analyse Neon indisponible : vérifier les points du cycle manuellement.")
    answer = str(neon_answer or "").strip()
    if neon_result and neon_result.get("status") != "ignore" and neon_result.get("ok") and answer and not split_neon_sections(answer):
        checks.append("Analyse Neon : réponse inexploitable ; vérifier les points du cycle manuellement.")
    auto_count = len(checks)
    if answer and split_neon_sections(answer):
        added = 0
        for item in extract_checks_from_answer(answer, max_items=8, per_section=4):
            if _is_benchmark_duplicate(item, benchmark_checks):
                continue
            checks.append(item)
            added += 1
            if added >= 2:
                break
    unique: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(checks):
        raw = clean_markdown(item)
        if item.startswith("Benchmark :"):
            text = truncate_text(item, 450)
        else:
            text = truncate_text(item, 120)
            if index >= auto_count and len(raw) > 120 and "annexe" not in text.lower():
                text = f"{text} (annexe §6)."
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            unique.append(text)
    if not unique:
        unique = ["Repères, dates et montants du dossier à reconfirmer avant tout dépôt."]
    return unique[:4]


def build_cycle_brief(
    *,
    run_id,
    run_started_at,
    pubs,
    trials,
    discoveries,
    verifications,
    test_result,
    neon_result,
    neon_queries,
    evaluated_deadlines,
    priority_actions,
    actions_registry,
    deadline_warnings=None,
    french_items=None,
    french_status=None,
    history_trends=None,
    review_summary_line=None,
    pistes_summary_line=None,
    identity_summary_line=None,
    fiches_summary_line=None,
    alert_summary_line=None,
    dashboard_summary_line=None,
) -> dict:
    """Assemble le brief court à partir des données du cycle."""
    cutoff = str(run_started_at or "")
    new_pubs = [
        pub for pub in (pubs or [])
        if cutoff and (pub.get("fetched_at") or "") >= cutoff
    ]
    new_trials_count = sum(
        1 for trial in (trials or [])
        if cutoff and (trial.get("fetched_at") or "") >= cutoff
    )
    neon_result = neon_result or {}
    answer = (
        str(neon_result.get("answer") or "")
        if neon_result.get("ok") and neon_result.get("status") == "ok" else ""
    )
    changed = summarize_changes(
        pubs, trials, new_pubs, new_trials_count, verifications, test_result, neon_result, neon_queries,
        french_items=french_items, french_status=french_status, current_run=run_id,
    )
    trend_line = format_trends_line(history_trends)
    if trend_line:
        changed.insert(1 if changed else 0, trend_line)
    if review_summary_line:
        changed.append(review_summary_line)
    if pistes_summary_line:
        changed.append(pistes_summary_line)
    if identity_summary_line:
        changed.append(identity_summary_line)
    if fiches_summary_line:
        changed.append(fiches_summary_line)
    if alert_summary_line:
        changed.append(alert_summary_line)
    if dashboard_summary_line:
        changed.append(dashboard_summary_line)
    return {
        "cycle": run_id,
        "changed": changed,
        "trends": history_trends or {},
        "implications": summarize_implications(answer, discoveries, evaluated_deadlines),
        "priority_actions": list(priority_actions or []),
        "checks": summarize_checks(
            answer, verifications, deadline_warnings or [], neon_result
        ),
        "actions_summary": actions_summary(actions_registry or [], run_id),
    }
