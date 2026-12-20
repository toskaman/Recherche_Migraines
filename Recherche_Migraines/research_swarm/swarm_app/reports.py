"""Génération du rapport markdown de l'essaim."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from . import config
from .actions import (
    action_progress_short,
    actions_summary,
    default_priority_actions,
    is_closed_action_status,
    pluralize,
    review_actions,
)
from .benchmark import (
    BENCHMARK_STATUS_FR,
    REVIEW_STATUS_FR,
    format_reference_date,
    split_benchmark_detail,
    summarize_benchmark_checks,
)
from .alertes import ALERT_KIND_LABELS, format_alert_line
from .brief import split_neon_sections, summarize_changes, summarize_checks, summarize_implications, truncate_text
from .deadlines import count_calls, deadline_label, evaluate_deadlines, format_date_fr, resolve_today
from .fiches import FICHE_STATUS_LABELS
from .french_watch import SOURCE_LABELS
from .identity import MERGE_STATUS_LABELS
from .pistes import (
    PISTE_DECISION_LABELS,
    PISTE_STATUT_LABELS,
    format_evidence_short,
)
from .review import (
    QUALIFICATION_LABELS,
    REVIEW_KIND_LABELS,
    REVIEW_STATUS_LABELS,
)
from .review_exports import format_prisma_lines

STATUS_FR = {
    "recruiting": "Recrutement",
    "active not recruiting": "Actif, sans recrutement",
    "not yet recruiting": "Pas encore ouvert",
    "enrolling by invitation": "Sur invitation",
    "completed": "Terminé",
    "terminated": "Arrêté",
    "withdrawn": "Retiré",
    "suspended": "Suspendu",
    "unknown": "Statut inconnu",
    "unknown status": "Statut inconnu",
}


def status_fr(raw) -> str:
    key = str(raw or "").lower().replace("_", " ").replace(",", "").strip()
    return STATUS_FR.get(key, str(raw or "—"))

CLAIM_STATUS_FR = {
    "confirme": "confirmé",
    "introuvable": "introuvable",
    "erreur": "erreur",
}


def _cell(text, limit: int = 95) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip() or "—"
    value = value.replace("|", "\\|")
    if len(value) > limit:
        value = value[: limit - 1].rstrip() + "…"
    return value


def _tally(items: list[dict], key: str = "status") -> dict:
    out: dict[str, int] = {}
    for item in items or []:
        value = item.get(key) or "?"
        out[value] = out.get(value, 0) + 1
    return out


def _safe_text(value, fallback: str = "") -> str:
    if value is None:
        return fallback
    text = str(value).strip()
    if not text or text == "None":
        return fallback
    return text


def _demote_headings(text: str) -> str:
    """Rétrograde d'un niveau les titres markdown pour les intégrer sous la section 8."""
    return re.sub(r"(?m)^(#{2,5}) ", r"#\1 ", text or "")


def _source_cell(source) -> str:
    value = _safe_text(source, "—")
    if value.startswith(("http://", "https://")):
        return f"<{value.replace('|', '%7C')}>"
    return _cell(value, 80)


def _date_label(value) -> str:
    text = str(value or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return ""
    try:
        return format_date_fr(text)
    except (TypeError, ValueError):
        return ""


def _event_history(events) -> str:
    events = events or []
    parts: list[str] = []
    for event in events:
        kind = str(event.get("event") or "").strip()
        detail = _safe_text(event.get("detail"), "")
        if kind in ("apparue", "revue"):
            label = f"cycle {event.get('run_id')} : {kind}"
            if detail:
                label += f" ({detail})"
        else:
            label = f"{kind} {detail}".strip()
            stamp = _date_label(event.get("created_at"))
            if stamp:
                label = f"{stamp} : {label}"
        parts.append(label)
    return " ; ".join(parts) if parts else "—"


def _cell_full(text) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip() or "—"
    return value.replace("|", "\\|")


def _ordered_registry(actions) -> list[dict]:
    return sorted(
        actions or [],
        key=lambda action: (
            1 if is_closed_action_status(action.get("status")) else 0,
            -int(action.get("last_seen_run") or 0),
            int(action.get("id") or 0),
        ),
    )


def _default_brief(pubs, trials, discoveries, verifications, test_result, neon_result, neon_queries, evaluated_deadlines, deadline_warnings, french_items=None, french_status=None) -> dict:
    neon_result = neon_result or {}
    answer = str(neon_result.get("answer") or "") if neon_result.get("ok") and neon_result.get("status") == "ok" else ""
    return {
        "cycle": None,
        "changed": summarize_changes(
            pubs, trials, None, None, verifications, test_result, neon_result, neon_queries,
            french_items=french_items, french_status=french_status,
        ),
        "implications": summarize_implications(answer, discoveries, evaluated_deadlines),
        "priority_actions": default_priority_actions(evaluated_deadlines),
        "checks": summarize_checks(answer, verifications, deadline_warnings, neon_result),
        "actions_summary": actions_summary([], None),
    }


def build_report(
    topic,
    queries,
    pubs,
    trials,
    discoveries,
    verifications,
    test_result,
    version="0.1.0",
    neon_result=None,
    neon_queries=None,
    deadlines=None,
    deadline_warnings=None,
    today=None,
    evaluated_deadlines=None,
    brief=None,
    actions=None,
    french_items=None,
    french_status=None,
    actions_review=None,
    review_items=None,
    review_counts=None,
    pistes=None,
    pistes_counts=None,
    since_summary=None,
    identity_counts=None,
    merge_candidates=None,
    fiche_items=None,
    fiche_counts=None,
    alert_items=None,
    alert_counts=None,
    followup_items=None,
    prisma_counts=None,
    dashboard_summary=None,
) -> str:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    neon_queries = [str(q) for q in (neon_queries or []) if str(q).strip()]
    deadline_warnings = [str(w) for w in (deadline_warnings or []) if str(w).strip()]
    ref_date = resolve_today(today)
    if evaluated_deadlines is None:
        evaluated_deadlines = evaluate_deadlines(deadlines or [], today=ref_date)
    else:
        evaluated_deadlines = list(evaluated_deadlines)
    pubs = pubs or []
    trials = trials or []
    discoveries = discoveries or []
    verifications = verifications or []
    test_result = test_result or {}
    actions = list(actions or [])
    french_items = list(french_items or [])
    french_unique = [item for item in french_items if not item.get("duplicate_of")]
    french_dups = [item for item in french_items if item.get("duplicate_of")]
    french_by_source: dict[str, int] = {}
    for item in french_unique:
        source = str(item.get("source") or "?")
        french_by_source[source] = french_by_source.get(source, 0) + 1
    if brief is None:
        brief = _default_brief(
            pubs, trials, discoveries, verifications, test_result,
            neon_result, neon_queries, evaluated_deadlines, deadline_warnings,
            french_items=french_items, french_status=french_status,
        )

    source_counts = _tally(pubs, "source")
    n_p, n_t = len(pubs), len(trials)
    pmc_count = sum(1 for p in pubs if p.get("pmcid"))
    france_count = sum(1 for t in trials if any("france" in str(c).lower() for c in (t.get("countries") or [])))
    recruiting_count = sum(1 for t in trials if config.normalize_status(t.get("status")) in config.ACTIVE_TRIAL_STATUSES)
    claims = [v for v in verifications if v.get("kind") == "claim"]
    links = [v for v in verifications if v.get("kind") == "link"]
    benchmark_checks = [v for v in verifications if v.get("kind") == "benchmark"]
    claims_tally = _tally(claims)
    links_tally = _tally(links)
    benchmark_tally = summarize_benchmark_checks(benchmark_checks)
    benchmark_ref_label = next(
        (format_reference_date(c.get("reference_date")) for c in benchmark_checks if c.get("reference_date")),
        "",
    )
    broken_links = [l for l in links if l.get("status") == "casse"]

    lines: list[str] = []
    add = lines.append
    cycle = brief.get("cycle")
    add(f"# Brief de décision — {topic}")
    add("")
    meta = f"Généré le {generated}"
    if cycle is not None:
        meta += f" — cycle {cycle}"
    add(meta + ". Brief court ; rapport complet en annexe.")
    if neon_queries:
        word = "réinjectée" if len(neon_queries) == 1 else "réinjectées"
        add(f"Requêtes : {len(queries)} ({len(neon_queries)} {word} par Neon) ; détail en annexe.")
    else:
        add(f"Requêtes : {len(queries)} ; détail en annexe.")
    add("")
    add("## 1. Ce qui a changé")
    add("")
    changed_lines = brief.get("changed") or []
    for line in changed_lines:
        add(f"- {line}")
    if not changed_lines:
        add("- Aucun changement enregistré pour ce cycle.")
    add("")
    add("## 2. Ce que cela change pour le dossier")
    add("")
    implication_lines = brief.get("implications") or []
    for line in implication_lines:
        add(f"- {line}")
    if not implication_lines:
        add("- Aucune implication nouvelle identifiée ce cycle.")
    add("")
    summary_actions = actions_summary(actions, cycle) if actions else (brief.get("actions_summary") or actions_summary([], cycle))
    if summary_actions.get("total"):
        tally = summary_actions.get("statuts") or {}
        parts = [
            pluralize(tally.get(key, 0), singular, plural)
            for key, singular, plural in (
                ("à faire", "à faire", "à faire"),
                ("en cours", "en cours", "en cours"),
                ("faite", "faite", "faites"),
                ("abandonnée", "abandonnée", "abandonnées"),
            )
            if tally.get(key, 0)
        ]
        views = summary_actions.get("vues_ce_cycle", 0)
        review_points = int(summary_actions.get("points_revue") or 0)
        review_part = (
            f" ; {pluralize(review_points, 'point de revue', 'points de revue')}"
            if review_points else ""
        )
        add(
            f"**Actions suivies** : {summary_actions['total']} ({', '.join(parts)} ; "
            f"{pluralize(views, 'revue', 'revues')}{review_part}) — annexe §10."
        )
    else:
        add("**Actions suivies** : aucune action enregistrée ; le registre sera alimenté au prochain cycle avec analyse Neon.")
    add("")
    add("## 3. Trois actions prioritaires")
    add("")
    priority_actions = brief.get("priority_actions") or []
    if priority_actions:
        for index, action in enumerate(priority_actions[:3], 1):
            title = truncate_text(action.get("title") or "", 140).rstrip(".")
            add(f"{index}. **{title}** — {action_progress_short(action, cycle)}.")
    else:
        add("Aucune action prioritaire disponible pour ce cycle.")
    add("")
    add("## 4. Points à vérifier")
    add("")
    check_lines = brief.get("checks") or []
    for line in check_lines:
        add(f"- {line}")
    if not check_lines:
        add("- Repères et dates à reconfirmer avant tout dépôt.")
    add("")
    add("---")
    add("")
    add("# Annexe — Rapport complet")
    add("")
    add(f"Généré le {generated} par migraine-research-swarm v{version}.")
    add("Requêtes envoyées : " + " ; ".join(f"« {q} »" for q in queries) + ".")
    if neon_queries:
        add(
            "Dont requêtes réinjectées depuis l'analyse Neon précédente (garde-fou, usage unique) : "
            + " ; ".join(f"« {q} »" for q in neon_queries) + "."
        )
    add("")
    add("## 1. Résumé")
    add("")
    sources_text = ", ".join(f"{name} : {count}" for name, count in sorted(source_counts.items())) or "aucune"
    add(f"- **Articles** : {n_p} ({sources_text}) ; avec texte libre PMC : {pmc_count}.")
    add(f"- **Essais cliniques** : {n_t} ; avec un site en France (corpus) : {france_count} ; en recrutement ou actifs : {recruiting_count}.")
    add(f"- **Découvertes** : {len(discoveries)} piste(s), notées de 0 à 10.")
    add(
        "- **Vérifications** : affirmations confirmées "
        f"{claims_tally.get('confirme', 0)}/{len(claims)} ; liens ok {links_tally.get('ok', 0)}, "
        f"protégés {links_tally.get('protege', 0)}, cassés {links_tally.get('casse', 0)}"
        + (f", autres {links_tally.get('erreur', 0) + links_tally.get('erreur reseau', 0)}." if links else ".")
    )
    tests_label = _safe_text(test_result.get("tests"), "non exécutés")
    tests_msg = _safe_text(test_result.get("message"), "")
    add(f"- **Tests internes** : {tests_label}" + (f" — {tests_msg}" if tests_msg else "") + ".")
    if benchmark_checks:
        add(
            f"- **Benchmark (repère daté)** : {benchmark_tally['total']} chiffre(s) clé(s) contrôlé(s) ; "
            f"{benchmark_tally['ecarts']} écart(s), {benchmark_tally['a_reconfirmer']} à reconfirmer "
            "(détail section 6.3)."
        )
    if french_items or french_status:
        add(
            f"- **Veille sources françaises** : {len(french_unique)} élément(s) unique(s) sur "
            f"{len(french_items)} collecté(s) ; {len(french_dups)} doublon(s) écarté(s) ; "
            f"{len(french_by_source)} source(s) avec éléments."
        )
    if evaluated_deadlines:
        upcoming = [d for d in evaluated_deadlines if not d["clos"] and d["jours_restants"] >= 0]
        overdue = [d for d in evaluated_deadlines if not d["clos"] and d["jours_restants"] < 0]
        active_count = sum(1 for d in evaluated_deadlines if d["rappels_actifs"])
        if upcoming:
            nxt = upcoming[0]
            next_text = f"{deadline_label(nxt)} le {format_date_fr(nxt['date'])} ({nxt['etat_libelle']})"
        else:
            next_text = "aucune échéance ouverte à venir"
        call_count = count_calls(evaluated_deadlines)
        add(
            f"- **Échéances** : {call_count} appel(s) suivi(s) pour {len(evaluated_deadlines)} échéance(s) ; "
            f"prochaine : {next_text} ; "
            f"{active_count} avec rappel actif ; {len(overdue)} échéance(s) dépassée(s) sans statut final (voir section 2)."
        )
    else:
        add("- **Échéances** : aucun appel suivi (voir `appels.json`).")
    if neon_queries:
        add(
            f"- **Requêtes Neon réinjectées** : {len(neon_queries)} — "
            + " ; ".join(f"« {q} »" for q in neon_queries) + "."
        )
    add("")

    add("## 2. Suivi des échéances et des appels")
    add("")
    add(
        f"Date de référence des rappels : {format_date_fr(ref_date)} (heure de Paris). "
        "Rappels calculés en jours calendaires à J−30, J−7 et J−1 ; état calculé à la journée, l'heure limite étant affichée pour information. "
        "Ce suivi est affiché dans le rapport à chaque cycle : aucun e-mail n'est envoyé et aucune tâche planifiée n'est créée. "
        "Les statuts et responsables s'éditent dans `appels.json`."
    )
    add("")
    if evaluated_deadlines:
        add("| Appel | Échéance | Source | Statut | Responsable | J−30 | J−7 | J−1 |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for item in evaluated_deadlines:
            name = deadline_label(item)
            due = format_date_fr(item["date"])
            if item.get("heure"):
                due += f" {item['heure']}"
            due_label = f"{due} — {item['etat_libelle']}"
            status = _cell(item.get("statut") or "—", 40)
            if not item["clos"] and item["jours_restants"] < 0:
                status += " (en retard)"
            reminder_cells = [
                _cell(f"{format_date_fr(r['date'])} ({r['state_label']})", 45)
                for r in item.get("rappels") or []
            ]
            add(
                "| " + " | ".join([
                    f"**{_cell(name, 120)}**",
                    _cell(due_label, 70),
                    _source_cell(item.get("source")),
                    status,
                    _cell(item.get("responsable") or "—", 45),
                    *reminder_cells,
                ]) + " |"
            )
        add("")
        active_lines = []
        for item in evaluated_deadlines:
            if item.get("rappels_actifs"):
                active_lines.append(f"**{deadline_label(item)}** ({', '.join(item['rappels_actifs'])})")
        if active_lines:
            add("- **Rappels actifs** : " + " ; ".join(active_lines) + ".")
        else:
            add("- **Rappels actifs** : aucun aujourd'hui.")
        today_items = [d for d in evaluated_deadlines if not d["clos"] and d["jours_restants"] == 0]
        overdue_items = [d for d in evaluated_deadlines if not d["clos"] and d["jours_restants"] < 0]
        if today_items:
            labels = [deadline_label(d) for d in today_items]
            add("- **Échéance aujourd'hui** : " + " ; ".join(labels) + ".")
        if overdue_items:
            labels = [deadline_label(d) for d in overdue_items]
            add("- **Échéance dépassée, statut non final** : " + " ; ".join(labels) + ". Mettre à jour `appels.json`.")
        for item in evaluated_deadlines:
            if item.get("note"):
                add(f"- **{deadline_label(item)}** : {item['note']}")
        add("- Légende : « actif » = palier atteint et échéance encore ouverte ; « à venir » = date du rappel ; « clos » = statut final ; « dépassé » = échéance dépassée.")
    else:
        add("Aucun appel suivi pour le moment (fichier `appels.json` absent, vide ou invalide).")
    add("")
    if deadline_warnings:
        add("Avertissements sur `appels.json` :")
        add("")
        for warning in deadline_warnings:
            add(f"- {warning}")
        add("")

    add("## 3. Articles")
    add("")
    if pubs:
        add("Sélection : les 12 premiers articles, triés par nombre de citations puis par année.")
        add("")
        add("| Titre | Année | Revue | Type | Citations | Lien |")
        add("| --- | --- | --- | --- | --- | --- |")
        for pub in pubs[:12]:
            add(
                f"| {_cell(pub.get('title'))} | {pub.get('year') or '—'} | {_cell(pub.get('journal'), 40)} | "
                f"{_cell(pub.get('study_type'), 30)} | {pub.get('cited_by') or 0} | {pub.get('url') or '—'} |"
            )
    else:
        add("Aucun article collecté.")
    add("")

    add("## 4. Essais cliniques")
    add("")
    if trials:
        ordered = sorted(
            trials,
            key=lambda t: (config.normalize_status(t.get("status")) in config.ACTIVE_TRIAL_STATUSES, t.get("year") or 0),
            reverse=True,
        )
        add("Tri : essais en recrutement d'abord, puis date de début la plus récente.")
        add("")
        add("| Identifiant | Titre | Statut | Début | Pays | Intervention | Lien |")
        add("| --- | --- | --- | --- | --- | --- | --- |")
        for trial in ordered[:15]:
            status = status_fr(trial.get("status"))
            countries = ", ".join((trial.get("countries") or [])[:4]) or "—"
            interventions = ", ".join((trial.get("interventions") or [])[:3]) or "—"
            add(
                f"| {trial.get('source_id')} | {_cell(trial.get('title'))} | {_cell(status, 30)} | {trial.get('year') or '—'} | "
                f"{_cell(countries, 50)} | {_cell(interventions, 45)} | {trial.get('url') or '—'} |"
            )
    else:
        add("Aucun essai clinique collecté.")
    add("")

    add("## 5. Découvertes")
    add("")
    if discoveries:
        add("Chaque piste est une heuristique calculée sur le corpus collecté. Un score élevé signale une piste à examiner, pas une conclusion.")
        add("")
        for item in discoveries:
            evidence = ", ".join(str(e) for e in (item.get("evidence") or [])[:6])
            suffix = f" (sources : {evidence})" if evidence else ""
            add(f"- **{float(item.get('score') or 0.0):.1f}/10 — {item.get('title') or item.get('key')}** : {item.get('detail') or ''}{suffix}")
    else:
        add("Aucune découverte enregistrée.")
    add("")

    add("## 6. Vérifications")
    add("")
    add("### 6.1 Affirmations chiffrées")
    add("")
    if claims:
        add("| Affirmation | Source | Statut |")
        add("| --- | --- | --- |")
        for claim in claims:
            status = CLAIM_STATUS_FR.get(claim.get("status"), claim.get("status") or "—")
            detail = claim.get("detail") or ""
            if claim.get("status") != "confirme" and " — " in detail:
                detail = detail.split(" — ", 1)[1].strip()
            add(f"| {_cell(detail, 140)} | {_cell(claim.get('source'), 30)} | {status} |")
    else:
        add("Aucune affirmation vérifiée.")
    add("")
    add("### 6.2 Liens des documents")
    add("")
    if links:
        add(
            f"- Total : {len(links)} ; ok : {links_tally.get('ok', 0)} ; protégés (blocage anti-robot) : "
            f"{links_tally.get('protege', 0)} ; cassés : {links_tally.get('casse', 0)} ; "
            f"autres : {links_tally.get('erreur', 0) + links_tally.get('erreur reseau', 0)}."
        )
        if broken_links:
            add("- Liens cassés :")
            for link in broken_links:
                add(f"  - {link.get('target')} ({link.get('detail')}, dans {link.get('source') or 'document'})")
        else:
            add("- Aucun lien cassé détecté.")
    else:
        add("Aucun lien vérifié.")
    add("")

    add("### 6.3 Chiffres clés du benchmark")
    add("")
    if benchmark_checks:
        ref_text = f"Repère daté du {benchmark_ref_label}" if benchmark_ref_label else "Repère daté"
        add(
            f"- Contrôle : {benchmark_tally['total']} chiffre(s) clé(s) ; "
            f"{benchmark_tally['ecarts']} écart(s), {benchmark_tally.get('confirmes', 0)} confirmé(s), "
            f"{benchmark_tally.get('ecartes', 0)} écarté(s), {benchmark_tally['a_reconfirmer']} à reconfirmer. "
            f"{ref_text} ; chiffres à confronter aux pages officielles avant usage."
        )
        add("")
        add("| Chiffre clé | Chiffre contrôlé | Statut | Contrôle |")
        add("| --- | --- | --- | --- |")
        for check in benchmark_checks:
            label, message = split_benchmark_detail(check)
            status = BENCHMARK_STATUS_FR.get(check.get("status"), check.get("status") or "—")
            add(
                f"| {_cell(label, 45)} | {_cell(check.get('figure'), 95)} | {status} | "
                f"{_cell(message, 400)} |"
            )
        add("")
        add("### 6.4 Fiches de preuve des chiffres clés")
        add("")
        add(
            "Fiches éditables dans `benchmark_reviews.json` (commande `python swarm.py benchmark --id <ID> --statut confirme|a_revoir|ecarte ...`). "
            "Une confirmation humaine est conservée d'un cycle à l'autre ; la date de prochaine revue déclenche un rappel dans le brief quand elle est dépassée. "
            "Aucune clôture ni validation n'est automatique."
        )
        add("")
        add("| Chiffre clé | Statut humain | Source officielle | Lue le | Prochaine revue | Note |")
        add("| --- | --- | --- | --- | --- | --- |")
        for check in benchmark_checks:
            label, _message = split_benchmark_detail(check)
            review_status = REVIEW_STATUS_FR.get(check.get("review_status"), "à revoir")
            due_mark = " (à faire)" if check.get("review_due") else ""
            add(
                "| " + " | ".join([
                    _cell(label, 45),
                    review_status + due_mark,
                    _cell(check.get("proof_source") or "—", 90),
                    _cell(format_date_fr(check.get("proof_checked_at")) if check.get("proof_checked_at") else "—", 14),
                    _cell(format_date_fr(check.get("proof_next_review")) if check.get("proof_next_review") else "—", 20),
                    _cell(check.get("proof_note") or "—", 120),
                ]) + " |"
            )
    else:
        add("Aucun contrôle des chiffres clés du benchmark enregistré.")
    add("")

    add("## 7. Tests")
    add("")
    add(f"- Suite interne : {tests_label}" + (f" — {tests_msg}" if tests_msg else "") + ".")
    issues_count = test_result.get("problemes_donnees", 0)
    add(f"- Contrôles de données : {issues_count} remarque(s).")
    add("")

    add("## 8. Analyse Neon (mega prompt)")
    add("")
    if not neon_result:
        add("Analyse Neon non exécutée.")
    elif neon_result.get("status") == "ignore":
        add("Analyse Neon non exécutée (désactivée pour ce cycle).")
    elif neon_result.get("status") == "erreur" or not neon_result.get("ok"):
        err_msg = _safe_text(
            neon_result.get("error") or (neon_result.get("summary") or {}).get("erreur"),
            "erreur non précisée",
        )
        add(f"Analyse Neon indisponible : {err_msg}. Le reste du cycle n'est pas affecté.")
    else:
        model = _safe_text(neon_result.get("model"), config.NEON_MODEL)
        thinking = _safe_text(neon_result.get("thinking_level"), config.NEON_THINKING_LEVEL)
        gen_at = _safe_text(neon_result.get("generated_at"), generated)
        raw_answer = _safe_text(neon_result.get("answer"), "")
        if raw_answer and not split_neon_sections(raw_answer):
            add(
                f"Réponse Gemini Neon reçue mais inexploitable : format des six sections attendu absent "
                f"({len(raw_answer)} caractères). Le brief du cycle a été construit sans elle. Réponse brute :"
            )
            add("")
            add(raw_answer)
        else:
            answer = _demote_headings(raw_answer)
            add(
                f"Analyse générée par Gemini Neon (modèle {model}, réflexion {thinking}, le {gen_at}) "
                "à partir de `PROMPT_MEGA.md` et des données du cycle. "
                "Ce texte est une aide au tri à revérifier avant usage."
            )
            add("")
            add(answer)
        add("")
        proposed = [str(q) for q in (neon_result.get("proposed_queries") or []) if str(q).strip()]
        if proposed:
            add(
                "Requêtes proposées pour le cycle suivant (bloc `requetes_collecte`, sous garde-fou) : "
                + " ; ".join(f"« {q} »" for q in proposed) + "."
            )
        else:
            add("Aucune requête de collecte valide proposée pour le cycle suivant.")
    add("")

    add("## 9. Méthode et limites")
    add("")
    add("- Sources : PubMed (E-utilities), ClinicalTrials.gov (API v2), OpenAlex (articles les plus cités), Europe PMC (préprints et textes intégraux ouverts pour vérifier les affirmations), liens des documents markdown.")
    add("- Les découvertes sont des heuristiques de comptage sur le corpus collecté ; elles ne remplacent pas une revue systématique.")
    add("- Analyse Neon : générée par Gemini Neon via BridgeNeon local, en conversations éphémères ; seules des données publiques de recherche sont envoyées (aucune donnée personnelle ni donnée de santé) ; sortie non vérifiée, relecture humaine obligatoire.")
    add("- Réinjection des requêtes Neon : seules les requêtes du bloc JSON `requetes_collecte` de la section 3 de l'analyse sont lues, puis validées (3 à 120 caractères, caractères simples, sans lien, sans doublon avec l'historique, 5 maximum). Chaque requête est réservée de façon atomique et utilisée une seule fois au cycle suivant ; une requête invalide ou déjà utilisée est écartée. L'option `--no-neon-queries` désactive cette réinjection.")
    benchmark_date = benchmark_ref_label or "repère daté"
    add(f"- Benchmark de référence : le prompt envoyé à Neon contient chaque cycle le résumé `BENCHMARK_OUTILS_BASES.md` (sections 4.5 et 4.6 du rapport de deep research du {benchmark_date}, avec des repères 4.1 et 4.7) pour les axes outil patient et bases de données françaises ; ce repère daté reste à reconfirmer.")
    add("- Suivi des échéances et des appels : lu dans `appels.json` (source, date, statut, responsable) et affiché à chaque cycle avec les rappels J−30, J−7 et J−1. Les rappels sont informatifs et restent dans le rapport : aucun e-mail n'est envoyé et aucune tâche planifiée n'est créée. Dates et modalités à reconfirmer avant chaque dépôt.")
    add("- Brief de décision et actions suivies : le brief court est en tête du rapport (changements du cycle, implications pour le dossier, trois actions prioritaires, points à vérifier) ; le rapport complet est conservé en annexe. Les actions sont stockées dans les tables SQLite `actions` et `action_events` : chaque cycle les rapproche (libellé normalisé puis similarité), note leur présence et conserve les changements de statut. Le brief est une aide au tri, à revérifier avant toute décision.")
    add("- Veille ciblée des sources françaises : Open Medic (Assurance Maladie), eDOL-CephaMig, MIG-ESND, SFEMC, SFETD, HAS, ANSM, La Voix des Migraineux, EndoFrance, AFC, HAL et thèses/mémoires (HAL/TEL). Les éléments sont dédoublonnés par DOI, URL canonique et similarité de titre contre le corpus et entre sources ; les doublons restent tracés dans la table `french_watch` mais sont exclus du prompt Neon et des synthèses. Les flux RSS et pages sont lus sans clé ; une source indisponible est signalée sans bloquer le cycle.")
    add("- Les liens « protégés » (403, 520, etc.) bloquent la vérification automatique ; ils ne sont pas comptés comme cassés.")
    add("- Les compteurs et horodatages sont stockés dans la base locale `data/swarm.sqlite` ; le rapport est régénérable.")
    add("- Santé de la veille : après chaque cycle, un contrôle local vérifie la durée du cycle, l'état et la durée de Neon, la marge du prompt, les sources françaises sans élément et l'âge du rapport. Le résultat est écrit dans `etat_veille.json` (à côté du rapport) et dans le journal ; une alerte reste locale, sans e-mail ni tâche planifiée.")
    add("- Historique et tendances : chaque cycle enregistre ses compteurs dans la table `cycle_history`, conserve une copie datée du brief dans `output/briefs/` et compare le cycle au relevé le plus proche de la fenêtre de 7 jours (le plus ancien disponible à défaut).")
    add("- Fiches de preuve du benchmark : `benchmark_reviews.json` porte pour chaque chiffre le statut humain (à revoir, confirmé, écarté), la source officielle, la date de lecture et la prochaine revue ; ces fiches sont affichées en section 6.4.")
    add("- Exports : le brief est aussi produit en HTML et PDF courts (`output/latest/brief_decision.html`, `brief_decision.pdf`), les articles, essais, échéances, éléments de relecture et pistes en CSV/JSON, les articles en RIS/BibTeX et CSV ASReview pour un tri humain en aveugle, et le comptage PRISMA (`prisma.json`) dans `output/latest/` ; ils reprennent des données publiques de recherche et restent soumis à relecture humaine.")
    add("- Relecture humaine, pistes et visite : la file de relecture (section 12) qualifie chaque nouveauté et conserve les décisions humaines ; les pistes (section 13) suivent leur évolution avec leurs preuves ; la section 14 résume les changements depuis la dernière visite. Ces aides au tri restent heuristiques et ne remplacent pas une décision humaine.")
    add("- Limites de l'analyse Neon : dépend de la disponibilité locale de BridgeNeon et du navigateur connecté ; en cas d'échec, le rapport signale l'indisponibilité et le reste du cycle demeure exploitable (statut `partial`).")
    add("- Aucun message n'est envoyé à des tiers en dehors de l'appel à Gemini Neon (via BridgeNeon local) ; aucune donnée de santé n'est collectée. Une relecture humaine reste nécessaire avant tout usage.")
    add("")

    add("## 10. Registre des actions suivies")
    add("")
    registry = _ordered_registry(actions)
    if registry:
        add(
            "Chaque action garde son identifiant et son historique d'un cycle à l'autre. "
            "Les actions proches sont rapprochées automatiquement (libellé normalisé puis similarité). "
            "Le statut s'édite avec `python swarm.py actions --id <ID> --statut <à faire|en cours|faite|abandonnée> --note \"...\"` ; "
            "un doublon se fusionne avec `python swarm.py actions --id <ID conservé> --fusionner <ID en double>`."
        )
        add("")
        if actions_review is None:
            actions_review = review_actions(actions, cycle)
        stale = actions_review.get("actions_sans_revue") or []
        duplicates = actions_review.get("doublons_probables") or []
        fallback_closed = actions_review.get("repli_abandonnees") or []
        review_bits: list[str] = []
        if stale:
            review_bits.append(
                f"{pluralize(len(stale), 'action sans passage depuis ' + str(actions_review.get('seuil_cycles') or 6) + ' cycles', 'actions sans passage depuis ' + str(actions_review.get('seuil_cycles') or 6) + ' cycles')} "
                "(" + ", ".join(f"#{it.get('id')}" for it in stale[:10]) + ")"
            )
        if duplicates:
            review_bits.append(
                f"{pluralize(len(duplicates), 'paire de doublons probables', 'paires de doublons probables')} "
                "(" + ", ".join(f"#{it.get('id_a')}/#{it.get('id_b')}" for it in duplicates[:10]) + ")"
            )
        if fallback_closed:
            review_bits.append(
                f"{pluralize(len(fallback_closed), 'action de repli abandonnée', 'actions de repli abandonnées')} "
                "(" + ", ".join(f"#{it.get('id')}" for it in fallback_closed[:10]) + ")"
            )
        if review_bits:
            add(
                "- **Revue périodique proposée (décision humaine, aucune clôture automatique)** : "
                + " ; ".join(review_bits) + ". Utiliser `actions --revue` pour le détail."
            )
        else:
            add("- **Revue périodique proposée** : aucune action à relire, aucun doublon probable, aucune action de repli abandonnée.")
        add("")
        add("| ID | Action | Statut | Première vue | Dernière vue | Cycles vus | Historique |")
        add("| --- | --- | --- | --- | --- | --- | --- |")
        for action in registry:
            first = action.get("first_seen_run")
            last = action.get("last_seen_run")
            first_text = f"cycle {first}" if first is not None else "—"
            last_text = f"cycle {last}" if last is not None else "—"
            add(
                "| " + " | ".join([
                    str(action.get("id") if action.get("id") is not None else "—"),
                    _cell_full(action.get("title")),
                    _cell(action.get("status") or "à faire", 30),
                    first_text,
                    last_text,
                    str(int(action.get("seen_count") or 0)),
                    _cell_full(_event_history(action.get("events"))),
                ]) + " |"
            )
    else:
        add("Aucune action suivie pour le moment.")
    add("")

    add("## 11. Veille ciblée des sources françaises")
    add("")
    add(
        "Sources suivies : Open Medic (Assurance Maladie), eDOL-CephaMig, MIG-ESND, SFEMC, SFETD, "
        "HAS, ANSM, La Voix des Migraineux, EndoFrance, AFC, HAL et thèses/mémoires (HAL/TEL). "
        "Dédoublonnage par DOI, URL canonique et similarité de titre contre le corpus et entre sources ; "
        "les doublons sont conservés avec leur référence mais exclus du prompt Neon. "
        "Pour HAL et les thèses, le titre doit contenir « migraine » ou « céphalalgie » ; "
        "les faux positifs génériques (headache + cycle/femme) sont écartés."
    )
    add("")
    if french_status:
        add(
            f"Seuil de fraîcheur : {config.FRENCH_SOURCE_FRESHNESS_DAYS} jours "
            "(un élément est récent s'il est daté d'au plus ce seuil)."
        )
        add("")
        add(
            "| Source | État | Éléments lus | Récents | Anciens | Sans date | Silence (cycles) "
            "| Dernier élément récent | Dernier succès | Erreurs |"
        )
        add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        empty_labels: list[str] = []
        old_labels: list[str] = []
        undated_labels: list[str] = []
        for status in french_status:
            source = str(status.get("source") or "?")
            label = SOURCE_LABELS.get(source, source)
            items = int(status.get("items") or 0)
            has_freshness = "recents" in status
            recents = int(status.get("recents") or 0) if has_freshness else None
            anciens = int(status.get("anciens") or 0) if has_freshness else None
            sans_date = int(status.get("sans_date") or 0) if has_freshness else None
            if not status.get("ok"):
                state = "erreur"
            elif items == 0:
                state = "vide"
                empty_labels.append(label)
            elif has_freshness:
                if recents > 0:
                    state = "ok"
                elif anciens > 0:
                    state = "ancien"
                    old_labels.append(label)
                else:
                    state = "sans_date"
                    undated_labels.append(label)
            else:
                state = "ok"
            errors = status.get("errors") or []
            error_text = " ; ".join(
                truncate_text(str(err.get("error") or ""), 80) for err in errors[:2]
            ) or "—"
            silence = status.get("silence_cycles")
            silence_text = str(int(silence)) if silence is not None else "—"
            recents_text = str(recents) if recents is not None else "—"
            anciens_text = str(anciens) if anciens is not None else "—"
            sans_date_text = str(sans_date) if sans_date is not None else "—"
            last_recent = _cell(
                str(status.get("dernier_element_recent") or status.get("last_recent_item_date") or "—")[:10],
                12,
            )
            last_success = _cell(str(status.get("last_success_at") or "—")[:10], 12)
            add(
                f"| {_cell(label, 55)} | {state} | {items} | {recents_text} | {anciens_text} | "
                f"{sans_date_text} | {silence_text} | {last_recent} | {last_success} | "
                f"{_cell(error_text, 90)} |"
            )
        if empty_labels or old_labels or undated_labels:
            add("")
        if empty_labels:
            add(
                "Sources joignables sans élément migraine pertinent ce cycle : "
                + ", ".join(empty_labels)
                + "."
            )
        if old_labels:
            add(
                "Sources joignables mais contenu ancien (aucun élément récent depuis "
                f"{config.FRENCH_SOURCE_FRESHNESS_DAYS} jours) : "
                + ", ".join(old_labels)
                + "."
            )
        if undated_labels:
            add(
                "Sources joignables mais contenu sans date (fraîcheur non vérifiable) : "
                + ", ".join(undated_labels)
                + "."
            )
        add("")
    if french_unique:
        source_order = list(SOURCE_LABELS.keys())
        ordered_french = sorted(
            french_unique,
            key=lambda item: (item.get("published_at") or "", int(item.get("id") or 0)),
            reverse=True,
        )
        ordered_french.sort(
            key=lambda item: source_order.index(str(item.get("source") or ""))
            if str(item.get("source") or "") in source_order else len(source_order)
        )
        add(f"### Éléments uniques ({len(french_unique)})")
        add("")
        add("| Source | Titre | Date | Type | Lien |")
        add("| --- | --- | --- | --- | --- |")
        for item in ordered_french[:120]:
            source = str(item.get("source") or "?")
            label = SOURCE_LABELS.get(source, source)
            add(
                "| " + " | ".join([
                    _cell(label, 45),
                    _cell(item.get("title"), 110),
                    _cell(item.get("published_at") or "—", 14),
                    _cell(item.get("kind") or "—", 20),
                    _cell(item.get("url") or "—", 90),
                ]) + " |"
            )
        if len(french_unique) > 120:
            add("")
            add(f"- … {len(french_unique) - 120} autre(s) élément(s) unique(s) dans la base.")
    else:
        add("Aucun élément unique collecté pour le moment.")
    add("")
    if french_dups:
        add(f"### Doublons écartés ({len(french_dups)})")
        add("")
        for item in french_dups[:15]:
            source = str(item.get("source") or "?")
            label = SOURCE_LABELS.get(source, source)
            add(
                f"- {label} — {_cell(item.get('title'), 100)} — doublon de "
                f"{_safe_text(item.get('duplicate_of'), '—')} — {_safe_text(item.get('url'), '—')}"
            )
        if len(french_dups) > 15:
            add(f"- … {len(french_dups) - 15} autre(s) doublon(s) dans la base.")
        add("")

    add("## 12. File de relecture humaine")
    add("")
    add(
        "Chaque nouveauté utile reçoit un identifiant stable et un statut humain ; "
        "la seconde passe de qualification signale les éléments limites (modèle animal, préprint, "
        "doublon probable, lien hormonal à vérifier). Le statut s'édite avec "
        "`python swarm.py revue --id <ID> --statut <a_verifier|retenu|ecarte> --note \"...\"` ; "
        "les décisions humaines sont conservées d'un cycle à l'autre. Les décisions prises dans "
        "Rayyan ou ASReview s'importent avec `python swarm.py revue --importer <fichier> "
        "--format rayyan|asreview` (CSV, ou ZIP Rayyan) ; seules les décisions explicites sont "
        "reprises. Les exports RIS, BibTeX et ASReview ne contiennent aucune qualification ni "
        "décision ; le comptage PRISMA ne compte que les décisions humaines."
    )
    add("")
    review_counts = review_counts or {}
    if review_counts.get("total"):
        add(
            f"- **Compteurs** : {int(review_counts.get('total') or 0)} élément(s) — "
            f"{int(review_counts.get('a_verifier') or 0)} à vérifier, "
            f"{int(review_counts.get('retenu') or 0)} retenu(s), "
            f"{int(review_counts.get('ecarte') or 0)} écarté(s)."
        )
        add("")
    review_items = list(review_items or [])
    if review_items:
        add("| ID | Type | Élément | Qualification | Motif | Statut | Note |")
        add("| --- | --- | --- | --- | --- | --- | --- |")
        for item in review_items[:25]:
            add(
                "| " + " | ".join([
                    str(item.get("id") if item.get("id") is not None else "—"),
                    _cell(REVIEW_KIND_LABELS.get(str(item.get("kind") or ""), item.get("kind")), 20),
                    _cell(item.get("title"), 90),
                    _cell(QUALIFICATION_LABELS.get(str(item.get("classe") or ""), item.get("classe")), 24),
                    _cell(item.get("motif"), 55),
                    _cell(REVIEW_STATUS_LABELS.get(str(item.get("status") or ""), item.get("status")), 18),
                    _cell(item.get("note"), 55),
                ]) + " |"
            )
        if len(review_items) > 25:
            add("")
            add(f"- … {len(review_items) - 25} autre(s) élément(s) dans la file.")
    else:
        add("Aucun élément dans la file de relecture pour le moment.")
    add("")
    if prisma_counts:
        for line in format_prisma_lines(prisma_counts):
            add(line)

    add("## 13. Pistes et preuves")
    add("")
    pistes_counts = pistes_counts or {}
    if pistes_counts.get("total"):
        add(
            f"- **Compteurs** : {int(pistes_counts.get('total') or 0)} piste(s) — "
            f"{int(pistes_counts.get('nouvelles') or 0)} nouvelle(s), "
            f"{int(pistes_counts.get('suivies') or 0)} suivie(s), "
            f"{int(pistes_counts.get('disparues') or 0)} disparue(s) ; "
            f"{int(pistes_counts.get('a_valider') or 0)} à valider, "
            f"{int(pistes_counts.get('confirmees') or 0)} confirmée(s), "
            f"{int(pistes_counts.get('infirmees') or 0)} infirmée(s)."
        )
        add("")
    pistes = list(pistes or [])
    if pistes:
        add("| ID | Piste | Score | Évolution | Décision | Cycles vus | Preuves | Note |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for piste in pistes[:25]:
            evidence = piste.get("evidence") if isinstance(piste.get("evidence"), list) else []
            add(
                "| " + " | ".join([
                    str(piste.get("id") if piste.get("id") is not None else "—"),
                    _cell_full(piste.get("title")),
                    f"{float(piste.get('score') or 0):.1f}/10",
                    _cell(PISTE_STATUT_LABELS.get(str(piste.get("statut") or ""), piste.get("statut")), 20),
                    _cell(PISTE_DECISION_LABELS.get(str(piste.get("decision") or ""), piste.get("decision")), 20),
                    str(int(piste.get("seen_count") or 0)),
                    _cell(format_evidence_short(evidence, limit=3), 70),
                    _cell(piste.get("note"), 45),
                ]) + " |"
            )
        if len(pistes) > 25:
            add("")
            add(f"- … {len(pistes) - 25} autre(s) piste(s) dans la base.")
        add("")
        add(
            "Décision humaine : `python swarm.py pistes --id <ID> "
            "--decision <a_valider|confirmee|infirmee> --note \"...\"`."
        )
    else:
        add("Aucune piste enregistrée pour le moment.")
    add("")

    add("## 14. Depuis la dernière visite")
    add("")
    add(
        "Changements enregistrés depuis la dernière visite marquée. "
        "`python swarm.py depuis --marquer` affiche la synthèse puis avance la date de visite."
    )
    add("")
    if since_summary:
        add(str(since_summary).strip())
    else:
        add("Aucune synthèse disponible pour le moment.")
    add("")

    add("## 15. Identité et doublons des preuves")
    add("")
    add(
        "Rapprochement par DOI, PMID, PMCID, numéro d'essai (NCT) ou titre normalisé. "
        "Les fusions incertaines restent à valider : `python swarm.py doublons --id <ID> "
        "--statut fusionnee|ecartee --note \"...\"`."
    )
    add("")
    identity_counts = identity_counts or {}
    if identity_counts.get("liens") or identity_counts.get("candidats"):
        add(
            f"- **Compteurs** : {int(identity_counts.get('liens') or 0)} lien(s), "
            f"{int(identity_counts.get('grappes') or 0)} grappe(s), "
            f"{int(identity_counts.get('candidats') or 0)} candidat(s) — "
            f"{int(identity_counts.get('a_valider') or 0)} à valider, "
            f"{int(identity_counts.get('fusionnees') or 0)} fusionnée(s), "
            f"{int(identity_counts.get('ecartees') or 0)} écartée(s)."
        )
        add("")
    merge_candidates = list(merge_candidates or [])
    if merge_candidates:
        add("| ID | Type | Élément A | Élément B | Raison | Confiance | Statut | Note |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for candidate in merge_candidates[:20]:
            add(
                "| " + " | ".join([
                    str(candidate.get("id") if candidate.get("id") is not None else "—"),
                    _cell(candidate.get("entity_type"), 16),
                    _cell(candidate.get("left_key"), 48),
                    _cell(candidate.get("right_key"), 48),
                    _cell(candidate.get("reason"), 55),
                    f"{float(candidate.get('confidence') or 0):.2f}",
                    _cell(MERGE_STATUS_LABELS.get(str(candidate.get("status") or ""), candidate.get("status")), 18),
                    _cell(candidate.get("note"), 40),
                ]) + " |"
            )
        if len(merge_candidates) > 20:
            add("")
            add(f"- … {len(merge_candidates) - 20} autre(s) candidat(s) dans la base.")
    else:
        add("Aucun candidat de fusion à valider pour le moment.")
    add("")

    add("## 16. Fiches de lecture structurées")
    add("")
    add(
        "Chaque fiche extrait type d'étude, population, lien hormonal, intervention, "
        "comparateur, résultat chiffré et limites. La citation est vérifiée mot pour mot "
        "dans le texte source ; sinon la fiche reste « à vérifier ». Validation humaine : "
        "`python swarm.py fiches --id <ID> --statut validee|a_relire|rejetee --note \"...\"`."
    )
    add("")
    fiche_counts = fiche_counts or {}
    if fiche_counts.get("total"):
        add(
            f"- **Compteurs** : {int(fiche_counts.get('total') or 0)} fiche(s), "
            f"{int(fiche_counts.get('verifiees') or 0)} citation(s) vérifiée(s), "
            f"{int(fiche_counts.get('a_verifier') or 0)} à vérifier, "
            f"{int(fiche_counts.get('validees') or 0)} validée(s), "
            f"{int(fiche_counts.get('rejetees') or 0)} rejetée(s)."
        )
        add("")
    fiche_items = list(fiche_items or [])
    if fiche_items:
        add("| ID | Titre | Design | Population | Lien hormonal | Intervention | Résultat | Citation | Statut |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for sheet in fiche_items[:20]:
            add(
                "| " + " | ".join([
                    str(sheet.get("id") if sheet.get("id") is not None else "—"),
                    _cell(sheet.get("title"), 60),
                    _cell(sheet.get("design"), 30),
                    _cell(sheet.get("population"), 28),
                    _cell(sheet.get("hormonal_link"), 24),
                    _cell(sheet.get("intervention"), 28),
                    _cell(sheet.get("result"), 45),
                    "vérifiée" if sheet.get("verifie") else "à vérifier",
                    _cell(FICHE_STATUS_LABELS.get(str(sheet.get("status") or ""), sheet.get("status")), 16),
                ]) + " |"
            )
        if len(fiche_items) > 20:
            add("")
            add(f"- … {len(fiche_items) - 20} autre(s) fiche(s) dans la base.")
    else:
        add("Aucune fiche de lecture pour le moment.")
    add("")

    add("## 17. Alertes d'événements")
    add("")
    add(
        "Alertes locales dédoublonnées : essai avec site en France, changement de statut, "
        "résultat publié, recommandation ou information de sécurité, rétractation "
        "(titre/résumé et détection structurée OpenAlex + Crossref des DOI du corpus), "
        "date précise publiée pour un sujet suivi (LUNA, MOSAIC, EMA, HAS, eDOL, MIG-ESND), échéance proche. "
        "`python swarm.py alertes` les liste ; `alertes --id <ID> --vue` marque une alerte comme vue."
    )
    add("")
    followup_items = list(followup_items or [])
    if followup_items:
        add("### Suivi des publications, avis et cohortes")
        add("")
        add("| Sujet | Constat | Date précise publiée | Source |")
        add("| --- | --- | --- | --- |")
        for item in followup_items:
            date_value = str(item.get("date_publiee") or "")
            date_text = format_date_fr(date_value) if date_value else "—"
            if date_value and item.get("source"):
                date_text += f" ({item.get('source')})"
            source_url = str(item.get("url") or item.get("source_url") or "")
            add(
                "| " + " | ".join([
                    _cell(item.get("label"), 70),
                    _cell(item.get("constat"), 110),
                    _cell(date_text, 40),
                    _source_cell(source_url) if source_url else "—",
                ]) + " |"
            )
        add("")
        if any(str(item.get("date_publiee") or "") for item in followup_items):
            add(
                "Une date précise publiée (jour, mois, année) déclenche une alerte locale "
                "dédoublonnée ; une année ou un mois seul ne suffit pas."
            )
        else:
            add(
                "Aucune date précise publiée pour ces sujets ; une année ou un mois seul "
                "ne déclenche pas d'alerte."
            )
        add("")
    alert_counts = alert_counts or {}
    if alert_counts.get("total"):
        add(
            f"- **Compteurs** : {int(alert_counts.get('total') or 0)} alerte(s) — "
            f"{int(alert_counts.get('nouvelles') or 0)} nouvelle(s), "
            f"{int(alert_counts.get('vues') or 0)} vue(s), "
            f"{int(alert_counts.get('nouvelles_ce_cycle') or 0)} créée(s) ce cycle."
        )
        add("")
    alert_items = list(alert_items or [])
    if alert_items:
        for alert in alert_items[:20]:
            add(format_alert_line(alert))
        if len(alert_items) > 20:
            add(f"- … {len(alert_items) - 20} autre(s) alerte(s) dans la base.")
    else:
        add("Aucune alerte enregistrée pour le moment.")
    add("")

    add("## 18. Tableau de bord longitudinal")
    add("")
    if dashboard_summary:
        add(str(dashboard_summary).strip())
    else:
        add("Aucune donnée de tableau de bord pour le moment.")
    add("")
    return "\n".join(lines)
