#!/usr/bin/env python3
"""Point d'entrée en ligne de commande de l'essaim de recherche migraine.

Exemples :
    python swarm.py run
    python swarm.py run --no-neon
    python swarm.py run --reprendre
    python swarm.py run --queries "menstrual migraine;migraine treatment"
    python swarm.py neon
    python swarm.py mega-prompt
    python swarm.py mega-prompt --out apercu_prompt.md
    python swarm.py watch --interval-minutes 360
    python swarm.py verify
    python swarm.py actions
    python swarm.py actions --id 1 --statut "en cours" --note "Note de suivi"
    python swarm.py actions --id 7 --fusionner 14
    python swarm.py revue --importer export_rayyan.zip --format rayyan
    python swarm.py revue --importer export_asreview.csv --format asreview --simulation
    python swarm.py journal-recherche --limite 30
    python swarm.py texte-integral --recuperer
    python swarm.py texte-integral --cle publication:pubmed:123 --statut exclu --motif population_inadaptee
    python swarm.py sauvegarde
    python swarm.py restauration sauvegarde.zip --destination C:/chemin/restauration
    python swarm.py integrite
    python swarm.py comparer G:/Recherche_Migraines
    python swarm.py test
    python swarm.py status
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

from swarm_app import config  # noqa: E402
from swarm_app.actions import review_actions  # noqa: E402
from swarm_app.backup import (  # noqa: E402
    comparer_copies,
    creer_sauvegarde,
    empreinte_installation,
    inspecter_base,
    restaurer_sauvegarde,
    sauvegarde_auto_si_due,
)
from swarm_app.benchmark import (  # noqa: E402
    load_benchmark_checks,
    load_benchmark_reviews,
    update_benchmark_review,
)
from swarm_app.dashboard import build_dashboard  # noqa: E402
from swarm_app.deadlines import evaluate_deadlines, load_deadlines  # noqa: E402
from swarm_app.exports import export_data  # noqa: E402
from swarm_app.french_watch import diagnose_sources  # noqa: E402
from swarm_app.fulltext import (  # noqa: E402
    canonical_fulltext_status,
    cluster_context,
    decide_fulltext,
    decide_fulltext_by_id,
    fulltext_record_view,
    fulltext_worklist,
    retrieve_open_fulltexts,
)
from swarm_app.health import load_health_snapshot  # noqa: E402
from swarm_app.history import backfill_cycle_history, backfill_french_source_health  # noqa: E402
from swarm_app.http import HttpClient  # noqa: E402
from swarm_app.identity import (  # noqa: E402
    apply_merge_decision,
    canonical_merge_status,
)
from swarm_app.neon import NeonError, build_current_mega_prompt  # noqa: E402
from swarm_app.orchestrator import (  # noqa: E402
    Orchestrator,
    acquire_watch_lock,
    make_logger,
    release_watch_lock,
    run_watch_cycles,
)
from swarm_app.pistes import canonical_piste_decision  # noqa: E402
from swarm_app.review import (  # noqa: E402
    canonical_review_classe,
    canonical_review_kind,
    canonical_review_status,
    rule_key_for,
)
from swarm_app.research_web import (  # noqa: E402
    already_searched,
    effective_research_rows,
    format_report_lines,
    load_jsonl,
    summarize_research_log,
)
from swarm_app.reading_queue import (  # noqa: E402
    reading_queue_from_db,
    write_reading_queue_csv,
    write_reading_queue_markdown,
)
from swarm_app.review_exports import build_prisma_counts  # noqa: E402
from swarm_app.review_import import import_review_decisions  # noqa: E402
from swarm_app.search_log import (  # noqa: E402
    SCOPES,
    counts_from_summary,
    public_search_entry,
    summarize_search_log,
)
from swarm_app.store import Store  # noqa: E402
from swarm_app.supervision import format_supervision_log, supervision_snapshot  # noqa: E402
from swarm_app.visite import build_since_last_visit, mark_visit  # noqa: E402


def _add_run_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--topic", default=None, help="Sujet affiché (défaut : selon le périmètre de recherche)")
    parser.add_argument(
        "--perimetre",
        choices=config.SEARCH_SCOPES,
        default=config.DEFAULT_SCOPE,
        help=(
            "Périmètre de recherche : 'regles' (migraine liée au cycle, défaut) "
            "ou 'migraine' (tous les sujets migraine, sans filtre de cycle)"
        ),
    )
    parser.add_argument("--queries", default="", help="Requêtes séparées par des points-virgules (défaut : requêtes du périmètre)")
    parser.add_argument("--max-papers", type=int, default=config.DEFAULT_MAX_PAPERS, help="Résultats PubMed/OpenAlex par requête")
    parser.add_argument("--max-trials", type=int, default=config.DEFAULT_MAX_TRIALS, help="Essais max par requête")
    parser.add_argument("--refresh", action="store_true", help="Ignorer le cache HTTP et redemander les sources")
    parser.add_argument("--no-links", action="store_true", help="Ne pas vérifier les liens des documents")
    parser.add_argument("--skip-tests", action="store_true", help="Ne pas relancer la suite de tests")
    parser.add_argument("--no-neon", action="store_true", help="Ne pas exécuter l'analyse Gemini Neon")
    parser.add_argument("--no-neon-queries", action="store_true", help="Ne pas réinjecter les requêtes proposées par Neon")
    parser.add_argument("--docs-dir", default=None, help="Dossier contenant les documents markdown à vérifier")
    parser.add_argument("--out", default=None, help="Chemin du rapport markdown")
    parser.add_argument(
        "--budget-secondes",
        type=float,
        default=config.CYCLE_BUDGET_SECONDS,
        help=(
            "Budget maximal d'un cycle en secondes (0 = sans limite ; "
            f"défaut : {config.CYCLE_BUDGET_SECONDS})"
        ),
    )
    parser.add_argument(
        "--sauvegarde-auto",
        type=int,
        default=config.AUTO_BACKUP_EVERY_CYCLES,
        help=(
            "Créer une sauvegarde automatique après N cycles terminés "
            f"(0 = désactiver ; défaut : {config.AUTO_BACKUP_EVERY_CYCLES})"
        ),
    )


def _auto_backup(args, store, log) -> dict | None:
    if store is None:
        return None
    try:
        every = int(getattr(args, "sauvegarde_auto", 0) or 0)
    except (TypeError, ValueError):
        every = 0
    if every <= 0:
        return None
    try:
        # La sauvegarde automatique ne vise que la base réelle du dossier courant.
        if Path(store.path).resolve() != Path(config.DB_PATH).resolve():
            return None
    except (AttributeError, OSError):
        return None
    try:
        report = sauvegarde_auto_si_due(store, every=every)
    except Exception as exc:  # noqa: BLE001
        log(f"Sauvegarde automatique impossible : {exc}")
        return None
    if report:
        log(
            f"Sauvegarde automatique créée : {report.get('nom')} "
            f"({report.get('motif')})"
        )
    return report


def cmd_run(args) -> int:
    queries = [q.strip() for q in args.queries.split(";") if q.strip()] if args.queries else None
    docs_dir = Path(args.docs_dir).resolve() if args.docs_dir else None
    out_path = Path(args.out).resolve() if args.out else None
    health_path = (
        out_path.with_name("etat_veille.json") if out_path
        else (docs_dir / "etat_veille.json" if docs_dir else config.HEALTH_PATH)
    )
    reprendre = bool(getattr(args, "reprendre", False))
    # En reprise sans --out/--docs-dir explicite, le chemin de santé enregistré
    # dans le checkpoint est restauré par Orchestrator.resume_run.
    health_path_effectif = health_path if (not reprendre or out_path or docs_dir) else None
    orch = Orchestrator(
        client=HttpClient(force_refresh=args.refresh), health_path=health_path_effectif,
    )
    try:
        _auto_backup(args, getattr(orch, "store", None), getattr(orch, "log", print))
        if reprendre:
            result = orch.resume_run(
                run_id=getattr(args, "run_id", None),
                max_duration_seconds=getattr(args, "budget_secondes", None),
            )
        else:
            if getattr(args, "run_id", None) is not None:
                print("Erreur : --run-id s'utilise avec --reprendre.", file=sys.stderr)
                return 2
            result = orch.run(
                topic=args.topic,
                queries=queries,
                scope=getattr(args, "perimetre", config.DEFAULT_SCOPE),
                max_papers=args.max_papers,
                max_trials=args.max_trials,
                docs_dir=docs_dir,
                link_check=not args.no_links,
                run_tests=not args.skip_tests,
                out_path=out_path,
                run_neon=not args.no_neon,
                use_neon_queries=not args.no_neon_queries,
                max_duration_seconds=getattr(args, "budget_secondes", None),
            )
        _auto_backup(args, getattr(orch, "store", None), getattr(orch, "log", print))
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    print("\n=== RÉSULTAT ===")
    print("Statut :", result["status"])
    print("Rapport :", result.get("report_path"))
    for name, res in result["results"].items():
        snippet = json.dumps(res.get("summary", {}), ensure_ascii=False)
        print(f"- {name}: ok={res.get('ok')} {snippet[:240]}")
    resume_info = result.get("resume") if isinstance(result.get("resume"), dict) else {}
    if resume_info.get("possible"):
        print(
            f"Reprise possible : run {resume_info.get('run_id')} — prochaine étape "
            f"{resume_info.get('prochaine_etape') or '?'} (python swarm.py run --reprendre)"
        )
    return 0 if result["status"] == "ok" else 2


def cmd_neon(_args) -> int:
    orch = Orchestrator()
    result = orch.neon_only()
    res = result["results"]["neon"]
    print(json.dumps(
        {"status": result["status"], "ok": res.get("ok"), "summary": res.get("summary")},
        ensure_ascii=False, indent=2,
    ))
    return 0 if res.get("ok") else 2


def cmd_mega_prompt(args) -> int:
    try:
        prompt = build_current_mega_prompt(Store())
    except NeonError as exc:
        print(f"Erreur méga prompt : {exc}", file=sys.stderr)
        return 2
    if args.out:
        out_file = Path(args.out).resolve()
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(prompt, encoding="utf-8")
        print(f"Méga prompt écrit dans : {out_file} ({len(prompt)} caractères)")
    else:
        print(prompt)
    return 0


def cmd_watch(args) -> int:
    queries = [q.strip() for q in args.queries.split(";") if q.strip()] if args.queries else None
    docs_dir = Path(args.docs_dir).resolve() if args.docs_dir else None
    out_path = Path(args.out).resolve() if args.out else None
    health_path = (
        out_path.with_name("etat_veille.json") if out_path
        else (docs_dir / "etat_veille.json" if docs_dir else config.HEALTH_PATH)
    )
    log = make_logger()

    def run_once() -> None:
        budget = getattr(args, "budget_secondes", None)
        orch = Orchestrator(client=HttpClient(force_refresh=args.refresh), log=log)
        _auto_backup(args, orch.store, log)
        removed = orch.store.prune_cycle_checkpoints()
        if removed:
            log(f"Points de reprise obsolètes supprimés : {removed}")
        checkpoint = orch.store.latest_resumable_checkpoint()
        if checkpoint is not None:
            # En reprise sans --out/--docs-dir explicite, le chemin de santé
            # enregistré dans le checkpoint est restauré par resume_run.
            if out_path or docs_dir:
                orch.health_path = health_path
            state = checkpoint.get("state") if isinstance(checkpoint.get("state"), dict) else {}
            log(
                f"Cycle interrompu {checkpoint.get('run_id')} détecté : reprise automatique "
                f"(prochaine étape : {state.get('prochaine_etape') or '?'})."
            )
            result = orch.resume_run(max_duration_seconds=budget)
        else:
            orch.health_path = health_path
            result = orch.run(
                topic=args.topic,
                queries=queries,
                scope=getattr(args, "perimetre", config.DEFAULT_SCOPE),
                max_papers=args.max_papers,
                max_trials=args.max_trials,
                docs_dir=docs_dir,
                link_check=not args.no_links,
                run_tests=not args.skip_tests,
                out_path=out_path,
                run_neon=not args.no_neon,
                use_neon_queries=not args.no_neon_queries,
                max_duration_seconds=budget,
            )
        _auto_backup(args, orch.store, log)
        log(f"Cycle watch terminé : statut={result['status']} — rapport={result.get('report_path')}")

    acquired, lock_msg = acquire_watch_lock()
    if not acquired:
        log(f"Mode continu refusé : {lock_msg}")
        print(f"Mode continu déjà actif : {lock_msg}", file=sys.stderr)
        return 2
    log(f"Mode continu démarré : {lock_msg}")

    interval_seconds = max(0.0, float(args.interval_minutes) * 60.0)
    try:
        run_watch_cycles(
            run_once=run_once,
            interval_seconds=interval_seconds,
            max_cycles=args.max_cycles,
            log_fn=log,
        )
    except KeyboardInterrupt:
        log("Interruption reçue : arrêt propre du mode continu.")
    finally:
        release_watch_lock()
    return 0


def cmd_actions(args) -> int:
    store = Store()
    if getattr(args, "revue", False):
        last = store.last_cycle_run() or {}
        payload = {
            "revue": review_actions(store.list_actions(), current_run=last.get("id")),
            "cycle": last.get("id"),
            "consigne": "Proposition uniquement, aucune clôture automatique : utiliser --statut ou --fusionner pour décider.",
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        return 0
    if args.id is None and args.fusionner is None:
        print(json.dumps({"actions": store.list_actions()}, ensure_ascii=False, indent=2, default=str))
        return 0
    if args.fusionner is not None:
        if args.id is None:
            print("Indiquez --id (action conservée) avec --fusionner (action en double).", file=sys.stderr)
            return 2
        try:
            action = store.merge_actions(args.fusionner, args.id, note=args.note or "")
        except ValueError as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            return 2
        print(json.dumps(action, ensure_ascii=False, indent=2, default=str))
        return 0
    if args.id is None:
        print("Indiquez --id pour mettre à jour une action, ou --fusionner avec --id.", file=sys.stderr)
        return 2
    if args.statut is None and not args.note:
        print("Indiquez --statut et/ou --note, ou aucun --id pour lister les actions.", file=sys.stderr)
        return 2
    try:
        action = store.update_action_status(args.id, args.statut, note=args.note or "")
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    print(json.dumps(action, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_journal_recherche(args) -> int:
    store = Store()
    limit = getattr(args, "limite", None)
    source = getattr(args, "source", None)
    perimetre = getattr(args, "perimetre", None)
    matching = store.list_search_log(
        source=source, scope=perimetre, chronological=True,
    )
    summary = summarize_search_log(matching)
    counts = counts_from_summary(summary)
    filters_active = bool(source or perimetre)
    if filters_active:
        journal = {
            "filtre": {"source": source or "", "perimetre": perimetre or ""},
            "entrees": summary["total"],
            "periode": {"debut": summary["debut"], "fin": summary["fin"]},
            "cycles": summary["cycles"],
            "totaux": summary["totaux"],
            "par_source": summary["par_source"],
            "par_perimetre": summary["par_perimetre"],
            "avertissements": [
                "Vue filtrée : le rapprochement PRISMA n'est pas calculé sur un sous-ensemble filtré."
            ],
        }
    else:
        prisma = build_prisma_counts(store)
        journal = prisma.get("journal_recherche") or {}
    displayed = list(reversed(matching))
    if limit and int(limit) > 0:
        displayed = displayed[: int(limit)]
    print(json.dumps({
        "base": str(store.path),
        "compteurs": counts,
        "journal_recherche": journal,
        "entrees": [public_search_entry(entry) for entry in displayed],
    }, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_texte_integral(args) -> int:
    store = Store()
    try:
        raw_limit = getattr(args, "limite", None)
        limit = None if raw_limit in (None, 0) else int(raw_limit)
        if (
            getattr(args, "simulation", False) or getattr(args, "refresh", False)
        ) and not getattr(args, "recuperer", False):
            print(
                "--simulation et --refresh ne s'utilisent qu'avec --recuperer.",
                file=sys.stderr,
            )
            return 2
        if getattr(args, "recuperer", False):
            if (
                getattr(args, "statut", None)
                or getattr(args, "id", None)
                or getattr(args, "motif", None)
                or getattr(args, "detail", None)
                or getattr(args, "note", None)
            ):
                print(
                    "--recuperer ne s'utilise pas avec --id, --statut, --motif, --detail ni --note.",
                    file=sys.stderr,
                )
                return 2
            client = HttpClient(force_refresh=bool(getattr(args, "refresh", False)))
            result = retrieve_open_fulltexts(
                store,
                client,
                keys=[args.cle] if getattr(args, "cle", None) else None,
                limit=limit,
                apply=not bool(getattr(args, "simulation", False)),
                refresh=bool(getattr(args, "refresh", False)),
            )
            print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
            return 0
        if getattr(args, "id", None) is not None:
            if getattr(args, "statut", None) is None:
                record = store.get_fulltext_review_by_id(args.id)
                if record is None:
                    raise ValueError(f"fiche texte intégral introuvable : {args.id}")
                print(json.dumps(
                    fulltext_record_view(record), ensure_ascii=False, indent=2, default=str
                ))
                return 0
            record = decide_fulltext_by_id(
                store,
                args.id,
                args.statut,
                motif=getattr(args, "motif", None) or "",
                detail=getattr(args, "detail", None) or "",
                note=getattr(args, "note", None),
            )
            print(json.dumps(
                fulltext_record_view(record), ensure_ascii=False, indent=2, default=str
            ))
            return 0
        if getattr(args, "cle", None):
            if getattr(args, "statut", None) is None:
                rows = fulltext_worklist(store, limit=None)
                key = str(args.cle)
                context = cluster_context(
                    store.list_publications(), store.list_review_items(limit=None)
                )
                canonical = context["key_to_canonical"].get(
                    key, key if key in context["clusters"] else None
                )
                matched = [
                    row for row in rows
                    if row.get("item_key") in (key, canonical)
                    or key == row.get("publication_key")
                ]
                if not matched:
                    raise ValueError(f"publication introuvable pour le texte intégral : {key}")
                print(json.dumps(
                    {"elements": matched}, ensure_ascii=False, indent=2, default=str
                ))
                return 0
            record = decide_fulltext(
                store,
                args.cle,
                args.statut,
                motif=getattr(args, "motif", None) or "",
                detail=getattr(args, "detail", None) or "",
                note=getattr(args, "note", None),
            )
            print(json.dumps(
                fulltext_record_view(record), ensure_ascii=False, indent=2, default=str
            ))
            return 0
        status = (
            canonical_fulltext_status(args.statut)
            if getattr(args, "statut", None) else None
        )
        rows = fulltext_worklist(store, status=status, limit=limit)
        prisma = build_prisma_counts(store)
        print(json.dumps({
            "base": str(store.path),
            "compteurs": store.fulltext_counts(),
            "prisma_texte_integral": prisma.get("texte_integral") or {},
            "elements": rows,
        }, ensure_ascii=False, indent=2, default=str))
        return 0
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2


def cmd_recherches(args) -> int:
    rows = effective_research_rows(path=getattr(args, "journal", None) or None)
    source_filter = str(getattr(args, "source", None) or "").strip().lower()
    if source_filter:
        rows = [row for row in rows if str(row.get("source") or "").lower() == source_filter]
    batch_filter = getattr(args, "lot", None)
    if batch_filter is not None:
        rows = [row for row in rows if str(row.get("batch")) == str(batch_filter)]
    if getattr(args, "erreurs", False):
        rows = [row for row in rows if not row.get("ok")]
    query = getattr(args, "chercher", None)
    if query:
        found = already_searched(
            query, source=getattr(args, "source", None) or None,
            rows=load_jsonl(getattr(args, "journal", None) or None),
        )
        print(json.dumps({
            "requete": query,
            "source": getattr(args, "source", None) or "toutes",
            "deja_faite": found,
        }, ensure_ascii=False, indent=2))
        return 0
    if getattr(args, "synthese", False):
        summary = summarize_research_log(load_jsonl(getattr(args, "journal", None) or None))
        if getattr(args, "markdown", False):
            print("\n".join(format_report_lines(summary)))
        else:
            print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
        return 0
    raw_limit = getattr(args, "limite", 50)
    limit = None if raw_limit in (None, 0) else max(1, int(raw_limit))
    selected = rows[:limit] if limit is not None else rows
    print(json.dumps({
        "total_filtre": len(rows),
        "journal": getattr(args, "journal", None) or "RECHERCHES_INTERNET.jsonl",
        "recherches": selected,
    }, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_revue(args) -> int:
    store = Store()
    try:
        if getattr(args, "importer", None):
            summary = import_review_decisions(
                store,
                Path(args.importer),
                source=getattr(args, "format", "auto") or "auto",
                apply=not bool(getattr(args, "simulation", False)),
            )
            print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
            return 0
        if getattr(args, "desactiver_regle", None) is not None:
            rule = store.set_qualification_rule_active(args.desactiver_regle, False)
            print(json.dumps(rule, ensure_ascii=False, indent=2, default=str))
            return 0
        if getattr(args, "regles", False):
            print(json.dumps(
                {"regles": store.list_qualification_rules()},
                ensure_ascii=False, indent=2, default=str,
            ))
            return 0
        if getattr(args, "historique", False):
            print(json.dumps(
                {"decisions": store.list_review_decisions(item_id=args.id, limit=args.limite)},
                ensure_ascii=False, indent=2, default=str,
            ))
            return 0
        if getattr(args, "enregistrer_filtre", None):
            name = str(args.enregistrer_filtre).strip()
            if not name:
                raise ValueError("nom de filtre vide")
            saved = {
                "type": canonical_review_kind(args.type) if args.type else None,
                "statut": canonical_review_status(args.statut) if args.statut else None,
                "tous": bool(args.tous),
            }
            store.set_app_state(
                f"review_filter:{name}", json.dumps(saved, ensure_ascii=False)
            )
            print(json.dumps(
                {"filtre": name, "enregistre": saved},
                ensure_ascii=False, indent=2, default=str,
            ))
            return 0
        ids: list[int] = []
        if args.id is not None:
            ids.append(int(args.id))
        if getattr(args, "ids", None):
            for part in str(args.ids).split(","):
                if part.strip():
                    ids.append(int(part.strip()))
        if ids:
            if all(value is None for value in (
                args.statut, args.note, getattr(args, "classe", None),
                getattr(args, "motif", None),
            )):
                print(
                    "Indiquez --statut, --note, --classe et/ou --motif pour modifier un élément.",
                    file=sys.stderr,
                )
                return 2
            status = canonical_review_status(args.statut) if args.statut is not None else None
            classe = (
                canonical_review_classe(args.classe)
                if getattr(args, "classe", None) is not None else None
            )
            pattern = ""
            if getattr(args, "regle", None):
                if classe is None:
                    raise ValueError("--regle exige --classe")
                pattern = str(args.regle).strip()
                if not pattern:
                    raise ValueError("motif de règle vide")
            for item_id in ids:
                if store.get_review_item(item_id) is None:
                    raise ValueError(f"élément de relecture introuvable : {item_id}")
            updated = [
                store.update_review_item(
                    item_id, status=status, note=args.note, classe=classe,
                    motif=getattr(args, "motif", None),
                )
                for item_id in ids
            ]
            rule = None
            if pattern:
                rule = store.save_qualification_rule(
                    rule_key_for(pattern, ""), "", pattern, classe,
                    motif=getattr(args, "motif", None) or "", active=True,
                )
            if len(updated) == 1:
                payload = updated[0]
                if rule is not None:
                    payload["regle"] = rule
            else:
                payload = {"elements": updated}
                if rule is not None:
                    payload["regle"] = rule
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
            return 0
        kind = canonical_review_kind(args.type) if args.type else None
        status = canonical_review_status(args.statut) if args.statut else None
        tous = bool(args.tous)
        if getattr(args, "filtre", None):
            raw = store.get_app_state(f"review_filter:{args.filtre}")
            if not raw:
                raise ValueError(f"filtre introuvable : {args.filtre}")
            saved = json.loads(raw)
            kind = kind or saved.get("type")
            status = status or saved.get("statut")
            tous = tous or bool(saved.get("tous"))
        if tous or status:
            items = store.list_review_items(status=status, kind=kind, limit=args.limite)
        else:
            items = store.list_review_items(kind=kind, limit=args.limite, pending_only=True)
        print(json.dumps(
            {"compteurs": store.review_counts(), "elements": items},
            ensure_ascii=False, indent=2, default=str,
        ))
        return 0
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2


def cmd_pistes(args) -> int:
    store = Store()
    try:
        if args.id is not None:
            if args.decision is None and args.note is None:
                print("Indiquez --decision et/ou --note pour modifier une piste.", file=sys.stderr)
                return 2
            decision = canonical_piste_decision(args.decision) if args.decision is not None else None
            if decision is None:
                current = store.get_piste(args.id)
                if current is None:
                    raise ValueError(f"piste introuvable : {args.id}")
                decision = current.get("decision") or "a_valider"
            piste = store.update_piste_decision(args.id, decision, note=args.note)
            print(json.dumps(piste, ensure_ascii=False, indent=2, default=str))
            return 0
        decision = canonical_piste_decision(args.decision) if args.decision else None
        rows = store.list_pistes(limit=args.limite, decision=decision)
        print(json.dumps(
            {"compteurs": store.piste_counts(), "pistes": rows},
            ensure_ascii=False, indent=2, default=str,
        ))
        return 0
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2


def cmd_depuis(args) -> int:
    store = Store()
    try:
        payload = build_since_last_visit(store, since=args.date, limit=args.limite)
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    if args.marquer:
        payload["marquee_le"] = mark_visit(store)
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_doublons(args) -> int:
    store = Store()
    try:
        if args.id is not None:
            if args.statut is None and args.note is None:
                print("Indiquez --statut et/ou --note pour modifier un candidat.", file=sys.stderr)
                return 2
            if args.statut is None:
                current = store.get_merge_candidate(args.id)
                if current is None:
                    raise ValueError(f"candidat de fusion introuvable : {args.id}")
                status = current.get("status") or "a_valider"
            else:
                status = canonical_merge_status(args.statut)
            candidate = apply_merge_decision(store, args.id, status, note=args.note)
            print(json.dumps(candidate, ensure_ascii=False, indent=2, default=str))
            return 0
        status = canonical_merge_status(args.statut) if args.statut else None
        rows = store.list_merge_candidates(status=status, limit=args.limite)
        payload = {"compteurs": store.identity_counts(), "candidats": rows}
        if getattr(args, "liens", False):
            payload["liens"] = store.list_evidence_links(limit=args.limite)
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        return 0
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2


def cmd_fiches(args) -> int:
    store = Store()
    try:
        if args.id is not None:
            if args.statut is None and args.note is None:
                print("Indiquez --statut et/ou --note pour modifier une fiche.", file=sys.stderr)
                return 2
            sheet = store.update_reading_sheet_status(args.id, args.statut, note=args.note)
            print(json.dumps(sheet, ensure_ascii=False, indent=2, default=str))
            return 0
        status = args.statut
        if status is not None:
            from swarm_app.fiches import canonical_fiche_status
            status = canonical_fiche_status(status)
        verifie = False if getattr(args, "non_verifiees", False) else None
        rows = store.list_reading_sheets(status=status, verifie=verifie, limit=args.limite)
        print(json.dumps(
            {"compteurs": store.fiche_counts(), "fiches": rows},
            ensure_ascii=False, indent=2, default=str,
        ))
        return 0
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2


def cmd_file_lecture(args) -> int:
    try:
        base = Path(args.base) if getattr(args, "base", None) else config.DB_PATH
        payload = reading_queue_from_db(base, limit=args.limite)
        if getattr(args, "markdown", None):
            target = write_reading_queue_markdown(payload, args.markdown)
            payload["markdown_ecrit"] = str(target)
        if getattr(args, "csv", None):
            target = write_reading_queue_csv(payload.get("file") or [], args.csv)
            payload["csv_ecrit"] = str(target)
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        return 0
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2


def cmd_alertes(args) -> int:
    store = Store()
    try:
        if args.id is not None:
            if not getattr(args, "vue", False):
                print("Indiquez --vue pour marquer une alerte comme vue.", file=sys.stderr)
                return 2
            alert = store.mark_alert_seen(args.id)
            print(json.dumps(alert, ensure_ascii=False, indent=2, default=str))
            return 0
        status = "nouvelle" if getattr(args, "nouvelles", False) else None
        rows = store.list_alerts(status=status, kind=args.type, limit=args.limite)
        print(json.dumps(
            {"compteurs": store.alert_counts(), "alertes": rows},
            ensure_ascii=False, indent=2, default=str,
        ))
        return 0
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2


def cmd_tableau(args) -> int:
    store = Store()
    payload = build_dashboard(store, days=args.jours)
    html_text = payload.pop("html", "")
    if getattr(args, "html", None):
        target = Path(args.html).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html_text, encoding="utf-8")
        payload["html_ecrit"] = str(target)
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_controle(args) -> int:
    store = Store()
    snapshot = supervision_snapshot(
        store,
        report_path=getattr(args, "rapport", None),
        lock_path=getattr(args, "verrou", None),
        backup_dir=getattr(args, "sauvegardes", None),
        health_path=getattr(args, "sante", None),
    )
    print(json.dumps(snapshot, ensure_ascii=False, indent=2, default=str))
    log = make_logger()
    log(format_supervision_log(snapshot))
    return 0 if snapshot.get("ok") else 2


def cmd_verify(args) -> int:
    docs_dir = Path(args.docs_dir).resolve() if args.docs_dir else None
    orch = Orchestrator(client=HttpClient(force_refresh=args.refresh))
    result = orch.verify(docs_dir=docs_dir, link_check=not args.no_links)
    res = result["results"]["verify"]
    print(json.dumps({"ok": res.get("ok"), "summary": res.get("summary")}, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 2


def cmd_test(_args) -> int:
    cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(TOOL_DIR / "tests"), "-t", str(TOOL_DIR), "-v"]
    return subprocess.call(cmd, cwd=str(TOOL_DIR))


def cmd_status(_args) -> int:
    store = Store()
    web_summary = summarize_research_log()
    print(json.dumps(
        {
            "base": str(store.path),
            "compteurs": store.counts(),
            "derniere_execution": store.last_run(),
            "requetes_neon_en_attente": [q.get("query") for q in store.pending_neon_queries()],
            "etat_veille": str(config.HEALTH_PATH),
            "historique_cycles": len(store.list_cycle_history()) if hasattr(store, "list_cycle_history") else 0,
            "checkpoints": [
                {
                    "run_id": ckpt.get("run_id"),
                    "status": ckpt.get("status"),
                    "updated_at": ckpt.get("updated_at"),
                    "etapes_faites": (ckpt.get("state") or {}).get("steps_done") or [],
                    "prochaine_etape": (ckpt.get("state") or {}).get("prochaine_etape") or "",
                }
                for ckpt in store.list_cycle_checkpoints(limit=10, resumable_only=True)
            ],
            "file_relecture": store.review_counts() if hasattr(store, "review_counts") else {},
            "pistes": store.piste_counts() if hasattr(store, "piste_counts") else {},
            "identite": store.identity_counts() if hasattr(store, "identity_counts") else {},
            "fiches": store.fiche_counts() if hasattr(store, "fiche_counts") else {},
            "alertes": store.alert_counts() if hasattr(store, "alert_counts") else {},
            "journal_recherche": store.search_log_counts() if hasattr(store, "search_log_counts") else {},
            "texte_integral": store.fulltext_counts() if hasattr(store, "fulltext_counts") else {},
            "recherches_internet": {
                "total": web_summary.get("total", 0),
                "ok": web_summary.get("ok", 0),
                "erreurs": web_summary.get("erreurs", 0),
                "lots": len(web_summary.get("lots") or []),
                "lots_verification": len(web_summary.get("lots_verification") or []),
                "verifications": sum(
                    int(item.get("recherches") or 0)
                    for item in (web_summary.get("lots_verification") or [])
                ),
            },
        },
        ensure_ascii=False, indent=2, default=str,
    ))
    return 0


def cmd_sante(args) -> int:
    path = Path(args.path) if args.path else config.HEALTH_PATH
    snapshot = load_health_snapshot(path)
    if snapshot is None:
        print(json.dumps({
            "statut": "absent",
            "message": f"Aucun fichier de santé de veille : {path}. Lancer un cycle complet.",
        }, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))
    return 0 if snapshot.get("statut") == "ok" else 0


def cmd_benchmark(args) -> int:
    checks_data = load_benchmark_checks()
    if args.id is None:
        try:
            reviews = (load_benchmark_reviews(args.path).get("reviews") or {})
        except ValueError as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            return 2
        sheets = []
        for check in checks_data.get("checks", []):
            cid = str(check.get("id") or "")
            review = reviews.get(cid) or {}
            sheets.append({
                "id": cid,
                "label": check.get("label") or cid,
                "figure": check.get("figure") or "",
                "statut": review.get("statut") or "a_revoir",
                "source_url": review.get("source_url") or "",
                "note": review.get("note") or "",
                "verifie_le": review.get("verifie_le") or "",
                "prochaine_revue": review.get("prochaine_revue") or "",
            })
        print(json.dumps({"fiches": sheets}, ensure_ascii=False, indent=2))
        return 0
    if not args.id:
        print("Indiquez --id pour mettre à jour une fiche de preuve.", file=sys.stderr)
        return 2
    if not args.statut and not args.source_url and not args.note and not args.verifie_le and not args.prochaine_revue:
        print("Indiquez --statut et/ou un champ à mettre à jour.", file=sys.stderr)
        return 2
    try:
        entry = update_benchmark_review(
            args.id,
            args.statut,
            source_url=args.source_url,
            note=args.note,
            verifie_le=args.verifie_le,
            prochaine_revue=args.prochaine_revue,
            path=args.path,
        )
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    return 0


def cmd_diagnostic_sources(args) -> int:
    if getattr(args, "historique", False):
        raw_limite = getattr(args, "limite", 30)
        try:
            limite = max(1, int(30 if raw_limite is None else raw_limite))
        except (TypeError, ValueError):
            limite = 30
        store = Store()
        records = store.list_source_diagnostics(
            limit=limite, sources=getattr(args, "source", None) or None
        )
        print(json.dumps(
            {
                "historique": records,
                "limite": limite,
                "sources_filtrees": getattr(args, "source", None) or [],
            },
            ensure_ascii=False, indent=2,
        ))
        return 0
    max_age_days = (
        config.FRENCH_SOURCE_FRESHNESS_DAYS
        if getattr(args, "jours_fraicheur", None) is None
        else getattr(args, "jours_fraicheur")
    )
    client = HttpClient(force_refresh=bool(getattr(args, "refresh", False)))
    try:
        results = diagnose_sources(
            client,
            sources=getattr(args, "source", None) or None,
            max_age_days=max_age_days,
        )
    except ValueError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    summary: dict[str, int] = {}
    fraicheur_summary: dict[str, int] = {}
    for item in results:
        status = str(item.get("statut") or "?")
        summary[status] = summary.get(status, 0) + 1
        freshness = str(item.get("fraicheur") or "?")
        fraicheur_summary[freshness] = fraicheur_summary.get(freshness, 0) + 1
    payload = {"resume": summary, "fraicheur": fraicheur_summary, "sources": results}
    if getattr(args, "sans_historique", False):
        payload["historique"] = {"enregistre": 0, "desactive": True}
    else:
        checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            saved = Store().record_source_diagnostics(results, checked_at=checked_at)
            payload["historique"] = {"enregistre": saved, "horodatage": checked_at}
        except Exception as exc:  # noqa: BLE001
            payload["historique"] = {"enregistre": 0, "erreur": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if summary.get("panne", 0) == 0 else 2


def cmd_historique(args) -> int:
    store = Store()
    initialized = {"cycles_ajoutes": 0, "sources_rejouees": 0}
    if args.initialiser:
        initialized["cycles_ajoutes"] = backfill_cycle_history(store)
        initialized["sources_rejouees"] = backfill_french_source_health(store)
    records = store.list_cycle_history(limit=args.limite)
    print(json.dumps({
        "initialisation": initialized,
        "cycles": records,
        "sources": store.list_french_source_health(),
    }, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_export(args) -> int:
    store = Store()
    docs_dir = Path(args.docs_dir).resolve() if args.docs_dir else config.DOCS_DIR_DEFAULT
    report_path = docs_dir / "RAPPORT_ESSAIM.md"
    if not report_path.exists():
        print(f"Rapport introuvable : {report_path}", file=sys.stderr)
        return 2
    summary_path = config.OUTPUT_DIR / "latest" / "run_summary.json"
    summary = {}
    if summary_path.exists():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            summary = {}
    evaluated = (summary.get("echeances") or {}).get("appels")
    if not evaluated:
        items, _warnings = load_deadlines()
        evaluated = evaluate_deadlines(items)
    brief_markdown = report_path.read_text(encoding="utf-8").split("\n---\n", 1)[0].rstrip() + "\n"
    out_dir = Path(args.out_dir).resolve() if args.out_dir else (config.OUTPUT_DIR / "latest")
    manifest = export_data(
        store,
        out_dir,
        evaluated_deadlines=evaluated,
        topic=summary.get("topic") or config.DEFAULT_TOPIC,
        brief_markdown=brief_markdown,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def cmd_sauvegarde(args) -> int:
    try:
        report = creer_sauvegarde(racine=args.dossier, out_dir=args.out_dir, keep=args.garder)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Erreur sauvegarde : {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_restauration(args) -> int:
    try:
        report = restaurer_sauvegarde(args.archive, args.destination)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Erreur restauration : {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_integrite(args) -> int:
    base = inspecter_base(Path(args.base) if args.base else config.DB_PATH)
    dossier = Path(args.dossier).resolve() if args.dossier else config.DOCS_DIR_DEFAULT
    try:
        empreinte = empreinte_installation(dossier)
    except (OSError, ValueError) as exc:
        print(f"Erreur empreinte : {exc}", file=sys.stderr)
        return 2
    payload = {
        "ok": bool(base.get("ok")),
        "base": base,
        "empreinte_installation": empreinte,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0 if payload["ok"] else 2


def cmd_comparer(args) -> int:
    dossier_a = Path(args.dossier).resolve() if args.dossier else config.DOCS_DIR_DEFAULT
    try:
        report = comparer_copies(dossier_a, Path(args.autre).resolve())
    except (OSError, ValueError) as exc:
        print(f"Erreur comparaison : {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0 if report.get("identiques") else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="swarm",
        description="Essaim autonome de recherche sur la migraine : collecte, découvertes, vérifications, tests, analyse Neon, rapport et mode continu.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Lancer un cycle complet de l'essaim (borné et reprenable)")
    _add_run_arguments(p_run)
    p_run.add_argument("--reprendre", action="store_true", help="Reprendre le dernier cycle interrompu (ou celui de --run-id)")
    p_run.add_argument("--run-id", type=int, default=None, help="Identifiant du cycle à reprendre avec --reprendre")
    p_run.set_defaults(func=cmd_run)

    p_neon = sub.add_parser("neon", help="Lancer uniquement l'analyse Gemini Neon (méga prompt)")
    p_neon.set_defaults(func=cmd_neon)

    p_mp = sub.add_parser("mega-prompt", help="Construire et afficher le méga prompt actuel sans appeler Neon")
    p_mp.add_argument("--out", default=None, help="Chemin du fichier où écrire le méga prompt")
    p_mp.set_defaults(func=cmd_mega_prompt)

    p_watch = sub.add_parser("watch", help="Exécuter l'essaim en mode continu à intervalle régulier")
    p_watch.add_argument(
        "--interval-minutes",
        type=float,
        default=config.WATCH_DEFAULT_INTERVAL_MINUTES,
        help=f"Intervalle en minutes entre deux cycles (défaut : {config.WATCH_DEFAULT_INTERVAL_MINUTES})",
    )
    p_watch.add_argument("--max-cycles", type=int, default=0, help="Nombre maximal de cycles (0 = infini)")
    _add_run_arguments(p_watch)
    p_watch.set_defaults(func=cmd_watch)

    p_revue = sub.add_parser("revue", help="Lister ou mettre à jour la file de relecture humaine")
    p_revue.add_argument("--id", type=int, default=None, help="Identifiant de l'élément à mettre à jour")
    p_revue.add_argument(
        "--statut", default=None,
        help="Statut humain : a_verifier, retenu ou ecarte (filtre sans --id)",
    )
    p_revue.add_argument("--note", default=None, help="Note de relecture")
    p_revue.add_argument("--ids", default=None, help="Identifiants séparés par des virgules pour une décision en lot")
    p_revue.add_argument("--classe", default=None, help="Nouvelle qualification : pertinent, a_verifier, hors_sujet, animal, preprint, doublon_probable")
    p_revue.add_argument("--motif", default=None, help="Motif de correction ou de règle")
    p_revue.add_argument("--regle", default=None, help="Texte à retrouver dans le titre pour créer une règle réutilisable (avec --classe)")
    p_revue.add_argument("--filtre", default=None, help="Appliquer un filtre enregistré")
    p_revue.add_argument("--enregistrer-filtre", default=None, help="Enregistrer les filtres --type/--statut/--tous sous ce nom")
    p_revue.add_argument("--historique", action="store_true", help="Afficher l'historique des décisions")
    p_revue.add_argument("--regles", action="store_true", help="Lister les règles humaines de qualification")
    p_revue.add_argument("--desactiver-regle", type=int, default=None, help="Désactiver une règle de qualification")
    p_revue.add_argument("--importer", default=None, help="Importer les décisions humaines d'un export CSV Rayyan ou ASReview (ou ZIP Rayyan)")
    p_revue.add_argument("--format", default="auto", choices=("auto", "rayyan", "asreview"), help="Format du fichier d'import (défaut : détection automatique)")
    p_revue.add_argument("--simulation", action="store_true", help="Afficher le rapprochement et le comptage PRISMA sans modifier review_items")
    p_revue.add_argument("--type", default=None, help="Filtrer par type : publication, essai, veille_fr, benchmark, action")
    p_revue.add_argument("--limite", type=int, default=30, help="Nombre d'éléments affichés (défaut : 30)")
    p_revue.add_argument("--tous", action="store_true", help="Inclure aussi les éléments déjà traités")
    p_revue.set_defaults(func=cmd_revue)

    p_pistes = sub.add_parser("pistes", help="Lister les pistes suivies ou enregistrer une décision humaine")
    p_pistes.add_argument("--id", type=int, default=None, help="Identifiant de la piste à mettre à jour")
    p_pistes.add_argument(
        "--decision", default=None,
        help="Décision : a_valider, confirmee ou infirmee (filtre sans --id)",
    )
    p_pistes.add_argument("--note", default=None, help="Note de décision")
    p_pistes.add_argument("--limite", type=int, default=30, help="Nombre de pistes affichées (défaut : 30)")
    p_pistes.set_defaults(func=cmd_pistes)

    p_journal = sub.add_parser(
        "journal-recherche",
        aliases=["journal"],
        help="Lister le journal des requêtes API et son rapprochement PRISMA",
    )
    p_journal.add_argument("--source", default=None, help="Filtrer par source (pubmed, openalex, europepmc, ctgov, ctis, ictrp, ctgov_france)")
    p_journal.add_argument("--perimetre", default=None, choices=SCOPES, help="Filtrer par périmètre : publication, essai ou essai_france")
    p_journal.add_argument("--limite", type=int, default=50, help="Nombre d'entrées affichées (défaut : 50 ; 0 = toutes)")
    p_journal.set_defaults(func=cmd_journal_recherche)

    p_web = sub.add_parser(
        "recherches",
        help="Consulter le journal des recherches internet hors veille et vérifier les doublons",
    )
    p_web.add_argument("--journal", default=None, help="Chemin du journal JSONL (défaut : RECHERCHES_INTERNET.jsonl)")
    p_web.add_argument("--source", default=None, help="Filtrer par source (pubmed, europepmc, crossref, ctgov, hal, theses)")
    p_web.add_argument("--lot", default=None, help="Filtrer sur un lot de 50 recherches (1 à 40) ou sur le lot verif")
    p_web.add_argument("--erreurs", action="store_true", help="Afficher seulement les recherches en erreur")
    p_web.add_argument("--chercher", default=None, help="Vérifier si une requête a déjà été faite")
    p_web.add_argument("--synthese", action="store_true", help="Afficher la synthèse par source et par lot")
    p_web.add_argument("--markdown", action="store_true", help="Avec --synthese : sortie markdown")
    p_web.add_argument("--limite", type=int, default=50, help="Nombre d'entrées affichées (0 = toutes)")
    p_web.set_defaults(func=cmd_recherches)

    p_ft = sub.add_parser(
        "texte-integral",
        aliases=["plein-texte"],
        help="Gérer les statuts de l'étape texte intégral, les motifs d'exclusion et récupérer les textes ouverts autorisés",
    )
    p_ft.add_argument("--id", type=int, default=None, help="Identifiant d'une fiche texte intégral à mettre à jour ou afficher")
    p_ft.add_argument("--cle", default=None, help="Clé de publication (publication:...) ou clé canonique (doi:...) pour une décision ou une récupération ciblée")
    p_ft.add_argument("--statut", default=None, help="Statut : a_recuperer, non_recupere, a_evaluer, inclus ou exclu (filtre sans --id/--cle)")
    p_ft.add_argument("--motif", default=None, help="Motif d'exclusion normalisé (obligatoire pour exclu) : population_inadaptee, intervention_inadaptee, comparateur_inadapte, critere_jugement_inadapte, devis_inadapte, hors_sujet, autre")
    p_ft.add_argument("--detail", default=None, help="Détail libre du motif d'exclusion (statut exclu)")
    p_ft.add_argument("--note", default=None, help="Note humaine de relecture")
    p_ft.add_argument("--recuperer", action="store_true", help="Récupérer les textes ouverts autorisés (Europe PMC PMC OA, licence explicite) pour les publications retenues au screening")
    p_ft.add_argument("--refresh", action="store_true", help="Avec --recuperer : retenter les textes déjà traités (hors décisions humaines)")
    p_ft.add_argument("--simulation", action="store_true", help="Avec --recuperer : afficher le résultat sans écrire fichiers ni statuts")
    p_ft.add_argument("--limite", type=int, default=50, help="Nombre d'éléments traités ou affichés (défaut : 50 ; 0 = tous)")
    p_ft.set_defaults(func=cmd_texte_integral)

    p_depuis = sub.add_parser("depuis", help="Résumer les changements depuis la dernière visite")
    p_depuis.add_argument("--date", default=None, help="Date de départ (AAAA-MM-JJ ou ISO UTC)")
    p_depuis.add_argument("--marquer", action="store_true", help="Avancer la date de dernière visite après la synthèse")
    p_depuis.add_argument("--limite", type=int, default=10, help="Nombre d'éléments par section (défaut : 10)")
    p_depuis.set_defaults(func=cmd_depuis)

    p_controle = sub.add_parser("controle", help="Contrôler la veille planifiée (cycles, rapport, verrou, reprise, sauvegarde)")
    p_controle.add_argument("--rapport", default=None, help="Chemin du rapport à contrôler")
    p_controle.add_argument("--verrou", default=None, help="Chemin du verrou watch")
    p_controle.add_argument("--sauvegardes", default=None, help="Dossier des archives de sauvegarde")
    p_controle.add_argument("--sante", default=None, help="Chemin du fichier etat_veille.json")
    p_controle.set_defaults(func=cmd_controle)

    p_doublons = sub.add_parser("doublons", help="Lister les liens d'identité et valider les fusions incertaines")
    p_doublons.add_argument("--id", type=int, default=None, help="Candidat de fusion à mettre à jour")
    p_doublons.add_argument("--statut", default=None, help="Statut : a_valider, fusionnee ou ecartee (filtre sans --id)")
    p_doublons.add_argument("--note", default=None, help="Note de décision")
    p_doublons.add_argument("--liens", action="store_true", help="Inclure les liens d'identité")
    p_doublons.add_argument("--limite", type=int, default=50, help="Nombre de candidats affichés")
    p_doublons.set_defaults(func=cmd_doublons)

    p_fiches = sub.add_parser("fiches", help="Lister les fiches de lecture structurées ou les valider")
    p_fiches.add_argument("--id", type=int, default=None, help="Fiche à mettre à jour")
    p_fiches.add_argument("--statut", default=None, help="Statut : a_relire, validee ou rejetee (filtre sans --id)")
    p_fiches.add_argument("--note", default=None, help="Note de validation")
    p_fiches.add_argument("--non-verifiees", action="store_true", help="Filtrer les fiches dont la citation n'est pas vérifiée")
    p_fiches.add_argument("--limite", type=int, default=30, help="Nombre de fiches affichées")
    p_fiches.set_defaults(func=cmd_fiches)

    p_file = sub.add_parser(
        "file-lecture",
        help="Construire la file de lecture priorisée des textes intégraux restant à lire (lecture seule)",
    )
    p_file.add_argument("--base", default=None, help="Base SQLite à lire en mode lecture seule (défaut : data/swarm.sqlite)")
    p_file.add_argument("--limite", type=int, default=30, help="Nombre d'entrées affichées ou écrites (défaut : 30 ; 0 = toutes)")
    p_file.add_argument("--markdown", default=None, help="Écrire la file priorisée en Markdown dans ce fichier")
    p_file.add_argument("--csv", default=None, help="Écrire la file priorisée en CSV (séparateur ;) dans ce fichier")
    p_file.set_defaults(func=cmd_file_lecture)

    p_alertes = sub.add_parser("alertes", help="Lister les alertes d'événements ou en marquer une comme vue")
    p_alertes.add_argument("--id", type=int, default=None, help="Alerte à marquer comme vue")
    p_alertes.add_argument("--vue", action="store_true", help="Marquer l'alerte --id comme vue")
    p_alertes.add_argument("--nouvelles", action="store_true", help="Filtrer les alertes au statut nouvelle")
    p_alertes.add_argument("--type", default=None, help="Filtrer par type d'alerte")
    p_alertes.add_argument("--limite", type=int, default=50, help="Nombre d'alertes affichées")
    p_alertes.set_defaults(func=cmd_alertes)

    p_tableau = sub.add_parser("tableau", help="Tableau de bord longitudinal et comparaison de périodes")
    p_tableau.add_argument("--jours", type=int, default=config.DASHBOARD_DAYS_DEFAULT, help="Fenêtre en jours (défaut : 30)")
    p_tableau.add_argument("--html", default=None, help="Écrire le tableau de bord HTML dans ce fichier")
    p_tableau.set_defaults(func=cmd_tableau)

    p_actions = sub.add_parser("actions", help="Lister ou mettre à jour les actions suivies")
    p_actions.add_argument("--revue", action="store_true", help="Afficher la proposition de revue périodique (sans modification)")
    p_actions.add_argument("--id", type=int, default=None, help="Identifiant de l'action à mettre à jour")
    p_actions.add_argument("--statut", default=None, help="Nouveau statut : à faire, en cours, faite, abandonnée")
    p_actions.add_argument("--note", default="", help="Note ajoutée à l'historique de l'action")
    p_actions.add_argument("--fusionner", type=int, default=None, help="Identifiant de l'action en double à fusionner dans l'action --id")
    p_actions.set_defaults(func=cmd_actions)

    p_ver = sub.add_parser("verify", help="Vérifier les affirmations chiffrées et les liens")
    p_ver.add_argument("--docs-dir", default=None)
    p_ver.add_argument("--refresh", action="store_true", help="Ignorer le cache HTTP")
    p_ver.add_argument("--no-links", action="store_true")
    p_ver.set_defaults(func=cmd_verify)

    p_test = sub.add_parser("test", help="Lancer les tests internes")
    p_test.set_defaults(func=cmd_test)

    p_status = sub.add_parser("status", help="Afficher l'état de la base")
    p_status.set_defaults(func=cmd_status)

    p_sante = sub.add_parser("sante", help="Afficher le dernier état de santé de la veille (etat_veille.json)")
    p_sante.add_argument("--path", default=None, help="Chemin du fichier etat_veille.json")
    p_sante.set_defaults(func=cmd_sante)

    p_bench = sub.add_parser("benchmark", help="Lister ou mettre à jour les fiches de preuve des chiffres clés")
    p_bench.add_argument("--id", default=None, help="Identifiant du chiffre clé (ex. edol, open_medic)")
    p_bench.add_argument("--statut", default=None, help="Statut humain : a_revoir, confirme ou ecarte")
    p_bench.add_argument("--source-url", default=None, help="URL de la source officielle consultée")
    p_bench.add_argument("--note", default=None, help="Note de revue")
    p_bench.add_argument("--verifie-le", default=None, help="Date de lecture AAAA-MM-JJ")
    p_bench.add_argument("--prochaine-revue", default=None, help="Date de prochaine revue AAAA-MM-JJ")
    p_bench.add_argument("--path", default=None, help="Chemin du fichier benchmark_reviews.json")
    p_bench.set_defaults(func=cmd_benchmark)

    p_diag = sub.add_parser("diagnostic-sources", help="Tester les sources françaises (panne, structure, fraîcheur, historique)")
    p_diag.add_argument("--source", action="append", default=None, help="Source à tester ou filtrer dans l'historique (répétable)")
    p_diag.add_argument("--refresh", action="store_true", help="Ignorer le cache HTTP")
    p_diag.add_argument("--jours-fraicheur", type=int, default=None, help="Seuil de fraîcheur en jours (défaut : 365)")
    p_diag.add_argument("--sans-historique", action="store_true", help="Ne pas enregistrer le diagnostic dans l'historique")
    p_diag.add_argument("--historique", action="store_true", help="Lister l'historique des diagnostics sans interroger les sources")
    p_diag.add_argument("--limite", type=int, default=30, help="Nombre de lignes affichées avec --historique (défaut : 30)")
    p_diag.set_defaults(func=cmd_diagnostic_sources)

    p_hist = sub.add_parser("historique", help="Lister l'historique des cycles et initialiser les tables depuis runs")
    p_hist.add_argument("--initialiser", action="store_true", help="Reconstruire l'historique manquant depuis la table runs")
    p_hist.add_argument("--limite", type=int, default=20, help="Nombre de cycles affichés (défaut : 20)")
    p_hist.set_defaults(func=cmd_historique)

    p_export = sub.add_parser("export", help="Régénérer les exports HTML, PDF, CSV, JSON, RIS, BibTeX et PRISMA depuis le rapport courant")
    p_export.add_argument("--out-dir", default=None, help="Dossier de sortie (défaut : output/latest)")
    p_export.add_argument("--docs-dir", default=None, help="Dossier contenant RAPPORT_ESSAIM.md")
    p_export.set_defaults(func=cmd_export)

    p_backup = sub.add_parser("sauvegarde", help="Créer une sauvegarde datée compressée de la base, des JSON et des rapports")
    p_backup.add_argument("--out-dir", default=None, help="Dossier des archives (défaut : data/backups)")
    p_backup.add_argument("--dossier", default=None, help="Dossier Recherche_Migraines à sauvegarder (défaut : dossier courant)")
    p_backup.add_argument(
        "--garder", type=int, default=config.BACKUP_KEEP,
        help=f"Nombre de sauvegardes à conserver (défaut : {config.BACKUP_KEEP})",
    )
    p_backup.set_defaults(func=cmd_sauvegarde)

    p_restore = sub.add_parser("restauration", help="Restaurer et vérifier une sauvegarde dans un dossier nouveau ou vide")
    p_restore.add_argument("archive", help="Chemin de l'archive sauvegarde_*.zip")
    p_restore.add_argument("--destination", required=True, help="Dossier de restauration nouveau ou vide")
    p_restore.set_defaults(func=cmd_restauration)

    p_integrity = sub.add_parser("integrite", help="Contrôler la base SQLite, le schéma et l'empreinte de l'installation")
    p_integrity.add_argument("--base", default=None, help="Chemin de la base SQLite (défaut : data/swarm.sqlite)")
    p_integrity.add_argument("--dossier", default=None, help="Dossier Recherche_Migraines à empreindre (défaut : dossier courant)")
    p_integrity.set_defaults(func=cmd_integrite)

    p_compare = sub.add_parser("comparer", help="Comparer deux copies de Recherche_Migraines (hors caches, journaux et sauvegardes)")
    p_compare.add_argument("autre", help="Autre dossier Recherche_Migraines")
    p_compare.add_argument("--dossier", default=None, help="Premier dossier (défaut : dossier courant)")
    p_compare.set_defaults(func=cmd_comparer)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
