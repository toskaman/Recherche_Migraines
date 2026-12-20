"""Chef d'orchestre : enchaîne les agents, journalise et résume chaque exécution."""
from __future__ import annotations

import json
import os
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .agents import (
    AgentContext,
    CriticAgent,
    DiscoveryAgent,
    ReaderAgent,
    ScoutAgent,
    SynthesizerAgent,
    TesterAgent,
    VerifierAgent,
)
from .health import build_health_snapshot, format_health_log, write_health_snapshot
from .http import HttpClient
from .neon import NeonAgent
from .proposed_queries import validate_proposed_query
from .store import Store


def make_logger(path=None):
    log_path = Path(path) if path else config.LOG_PATH
    log_path.parent.mkdir(parents=True, exist_ok=True)

    def log(message: str) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{stamp}] {message}"
        print(line, flush=True)
        try:
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        except OSError:
            pass

    return log


def _pid_alive(pid: int) -> bool:
    """Indique si un processus avec ce PID existe encore."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
                return bool(ok) and code.value == 259
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        except Exception:  # noqa: BLE001
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def acquire_watch_lock(lock_path=None) -> tuple[bool, str]:
    """Crée un verrou d'instance unique pour le mode continu. Retourne (ok, message)."""
    path = Path(lock_path) if lock_path else config.WATCH_LOCK_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(f"{os.getpid()}\n")
            return True, f"verrou acquis (PID {os.getpid()})"
        except FileExistsError:
            try:
                content = path.read_text(encoding="utf-8").strip().splitlines()
                pid = int(content[0]) if content and content[0].strip().isdigit() else 0
            except OSError:
                pid = 0
            if pid and _pid_alive(pid):
                return False, f"une boucle continue tourne déjà (PID {pid}, verrou {path})"
            try:
                path.unlink()
            except OSError:
                return False, f"verrou présent mais illisible : {path}"
    return False, f"impossible d'acquérir le verrou {path}"


def release_watch_lock(lock_path=None) -> None:
    """Supprime le verrou s'il appartient au processus courant."""
    path = Path(lock_path) if lock_path else config.WATCH_LOCK_PATH
    try:
        content = path.read_text(encoding="utf-8").strip().splitlines()
        pid = int(content[0]) if content and content[0].strip().isdigit() else 0
        if pid in (0, os.getpid()):
            path.unlink(missing_ok=True)
    except OSError:
        pass


def select_neon_queries(
    store, base_queries, run_id=None, enabled: bool = True, log_fn=None
) -> tuple[list[str], list[str], list[int]]:
    """Réserve atomiquement les requêtes Neon en attente et les ajoute aux requêtes de base.

    Retourne (requêtes finales, requêtes Neon ajoutées, ids des requêtes ajoutées).
    Les requêtes invalides ou déjà présentes dans la base sont consommées sans être ajoutées.
    """
    base = list(base_queries or [])
    if not enabled:
        return base, [], []
    try:
        if hasattr(store, "claim_pending_neon_queries"):
            claimed = store.claim_pending_neon_queries(run_id)
        elif hasattr(store, "pending_neon_queries"):
            claimed = store.pending_neon_queries()
        else:
            claimed = []
    except Exception as exc:  # noqa: BLE001
        if log_fn:
            log_fn(f"Requêtes Neon ignorées : réservation impossible ({exc})")
        claimed = []
    seen = {config.normalize_query_key(q) for q in base}
    added: list[str] = []
    added_ids: list[int] = []
    for item in claimed:
        try:
            qid = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        raw_query = " ".join(str(item.get("query") or "").split())
        cleaned, reason = validate_proposed_query(raw_query)
        if reason:
            if log_fn:
                log_fn(f"Requête Neon ignorée ({reason}) : {raw_query[:80]}")
            continue
        key = config.normalize_query_key(cleaned)
        if key in seen:
            continue
        if len(added) >= config.NEON_MAX_PROPOSED_QUERIES:
            break
        added.append(cleaned)
        added_ids.append(qid)
        seen.add(key)
    if added and log_fn:
        log_fn(f"Requêtes Neon réinjectées ({len(added)}) : " + " ; ".join(added))
    return base + added, added, added_ids


def run_watch_cycles(
    run_once,
    interval_seconds: float,
    max_cycles: int = 0,
    sleep_fn=time.sleep,
    log_fn=print,
) -> int:
    """Exécute `run_once` en continu avec attente entre les cycles."""
    cycles = 0
    interval = max(0.0, float(interval_seconds))
    try:
        while True:
            cycle_num = cycles + 1
            log_fn(f"Début du cycle continu #{cycle_num}")
            try:
                run_once()
            except Exception as exc:  # noqa: BLE001
                log_fn(f"ERREUR durant le cycle #{cycle_num} : {type(exc).__name__}: {exc}")
            cycles += 1
            if max_cycles > 0 and cycles >= max_cycles:
                break
            now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            log_fn(f"Cycle #{cycles} terminé ({now_utc}). Attente de {interval:.0f} s avant le prochain cycle.")
            sleep_fn(interval)
    except KeyboardInterrupt:
        log_fn("Interruption reçue : arrêt propre du mode continu.")
        return 0
    return cycles


def _default_steps():
    return [
        ("scout", ScoutAgent()),
        ("reader", ReaderAgent()),
        ("discover", DiscoveryAgent()),
        ("verify", VerifierAgent()),
        ("test", TesterAgent()),
        ("neon", NeonAgent()),
        ("synthesize", SynthesizerAgent()),
        ("critic", CriticAgent()),
    ]


def _resolve_budget(max_duration_seconds=None) -> float | None:
    value = config.CYCLE_BUDGET_SECONDS if max_duration_seconds is None else max_duration_seconds
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("budget de cycle invalide") from exc
    if seconds < 0:
        raise ValueError("le budget de cycle doit être positif ou nul (0 = sans limite)")
    return seconds if seconds > 0 else None


def _option_int(options: dict, key: str, default: int) -> int:
    value = options.get(key)
    if value is None or value == "":
        return int(default)
    return int(value)


class Orchestrator:
    def __init__(self, store=None, client=None, log=None, health_path=None):
        self.store = store or Store()
        self.client = client or HttpClient()
        self.log = log or make_logger()
        self.health_path = Path(health_path) if health_path else None

    def _build_context(self, run_id, options, neon_client=None, prompt_path=None):
        """Construit le contexte d'un cycle à partir des options du checkpoint."""
        scope = str(options.get("scope") or config.DEFAULT_SCOPE)
        return AgentContext(
            store=self.store,
            client=self.client,
            topic=str(options.get("topic") or config.scope_topic(scope)),
            queries=list(options.get("queries") or config.queries_for_scope(scope)),
            scope=scope,
            neon_queries=list(options.get("neon_queries") or []),
            max_papers=_option_int(options, "max_papers", config.DEFAULT_MAX_PAPERS),
            max_trials=_option_int(options, "max_trials", config.DEFAULT_MAX_TRIALS),
            docs_dir=Path(options["docs_dir"]) if options.get("docs_dir") else config.DOCS_DIR_DEFAULT,
            claims_path=config.CLAIMS_PATH,
            deadlines_path=config.DEADLINES_PATH,
            out_path=(
                Path(options["out_path"]) if options.get("out_path")
                else (config.DOCS_DIR_DEFAULT / "RAPPORT_ESSAIM.md")
            ),
            summary_path=(
                Path(options["summary_path"]) if options.get("summary_path")
                else (config.OUTPUT_DIR / "latest" / "run_summary.json")
            ),
            run_id=run_id,
            link_check=bool(options.get("link_check", True)),
            run_tests=bool(options.get("run_tests", True)),
            run_neon=bool(options.get("run_neon", True)),
            neon_client=neon_client,
            prompt_path=(
                Path(prompt_path) if prompt_path
                else (Path(options["prompt_path"]) if options.get("prompt_path") else None)
            ),
            log=self.log,
        )

    def _checkpoint_state(self, options: dict, steps) -> dict:
        state = dict(options)
        state["results"] = {}
        state["steps_done"] = []
        state["prochaine_etape"] = steps[0][0] if steps else ""
        return state

    def _context_from_checkpoint(self, run_id, state, neon_client=None, prompt_path=None):
        raw_results = state.get("results") if isinstance(state.get("results"), dict) else {}
        results = {str(name): res for name, res in raw_results.items() if isinstance(res, dict)}
        state["results"] = results
        if state.get("refresh"):
            try:
                self.client.force_refresh = True
            except Exception:  # noqa: BLE001
                pass
        ctx = self._build_context(run_id, state, neon_client=neon_client, prompt_path=prompt_path)
        ctx.extra = dict(results)
        return ctx, results

    def _execute_cycle(
        self, *, run_id, ctx, state, steps, deadline, budget_seconds, resumed, reused_steps,
    ) -> dict:
        results: dict[str, dict] = state["results"]
        state["steps_done"] = [name for name, _ in steps if name in results]
        executed_steps: list[str] = []
        stop_reason = ""
        next_step = ""
        started = time.monotonic()
        for name, agent in steps:
            if name in results:
                continue
            if deadline is not None and time.monotonic() >= deadline:
                stop_reason = "budget"
                next_step = name
                self.log(
                    f"Budget de cycle épuisé ({budget_seconds:.0f} s) avant l'agent '{name}' ; "
                    "cycle mis en pause pour reprise."
                )
                break
            t0 = time.monotonic()
            self.log(f"Début de l'agent '{name}'")
            try:
                res = agent.run(ctx)
            except Exception as exc:  # noqa: BLE001
                res = {"ok": False, "error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc(limit=3)}
                self.log(f"ERREUR agent '{name}' : {exc}")
            results[name] = res
            ctx.extra[name] = res
            if name == "scout" and state.get("neon_query_ids") and not res.get("ok"):
                try:
                    if hasattr(self.store, "release_neon_queries"):
                        self.store.release_neon_queries(state["neon_query_ids"], run_id)
                        self.log("Requêtes Neon remises en attente (scout en échec).")
                        state["neon_query_ids"] = []
                    else:
                        self.log("Requêtes Neon conservées pour le prochain cycle (scout en échec).")
                except Exception as exc:  # noqa: BLE001
                    self.log(f"Requêtes Neon non remises en attente : {exc}")
            executed_steps.append(name)
            state["steps_done"] = [step for step, _ in steps if step in results]
            state["prochaine_etape"] = next((step for step, _ in steps if step not in results), "")
            self.store.save_cycle_checkpoint(run_id, state, status="en_cours")
            summary = json.dumps(res.get("summary", {}), ensure_ascii=False)
            self.log(f"Fin de l'agent '{name}' en {time.monotonic() - t0:.1f}s — ok={res.get('ok')} — {summary[:300]}")
        complete = all(name in results for name, _ in steps)
        if complete:
            stop_reason = ""
            next_step = ""
        status = "ok" if complete and all(results.get(name, {}).get("ok") for name, _ in steps) else "partial"
        summary = {name: results[name].get("summary", {}) for name, _ in steps if name in results}
        if stop_reason:
            summary["_arret"] = {
                "raison": stop_reason,
                "prochaine_etape": next_step,
                "budget_seconds": budget_seconds or 0,
            }
        self.store.finish_run(run_id, status, summary)
        if hasattr(self.store, "update_cycle_history_status"):
            try:
                self.store.update_cycle_history_status(run_id, status)
            except Exception:  # noqa: BLE001
                pass
        if complete:
            self.store.delete_cycle_checkpoint(run_id)
        else:
            state["results"] = results
            state["steps_done"] = [step for step, _ in steps if step in results]
            state["prochaine_etape"] = next_step
            self.store.save_cycle_checkpoint(run_id, state, status="interrompu")
        report_path = results.get("synthesize", {}).get("report_path", "")
        health_snapshot = build_health_snapshot(
            run_id=run_id,
            run_row=self.store.get_run(run_id) if hasattr(self.store, "get_run") else None,
            results=results,
            report_path=report_path or None,
            store=self.store,
            client_stats=getattr(self.client, "stats", None),
        )
        target = self.health_path
        if target is None and resumed and state.get("health_path"):
            target = Path(state["health_path"])
        if target is None and report_path:
            target = Path(report_path).with_name("etat_veille.json")
        if target is not None:
            try:
                write_health_snapshot(health_snapshot, target)
            except Exception as exc:  # noqa: BLE001
                self.log(f"Fichier etat_veille.json non écrit : {exc}")
        self.log(format_health_log(health_snapshot))
        elapsed = time.monotonic() - started
        label = "Cycle repris" if resumed else "Cycle"
        self.log(f"{label} terminé (run {run_id}, statut {status}, {elapsed:.1f}s)")
        return {
            "run_id": run_id,
            "status": status,
            "results": results,
            "report_path": report_path,
            "health": health_snapshot,
            "resumed": resumed,
            "steps_reused": list(reused_steps),
            "steps_executed": list(executed_steps),
            "budget_seconds": budget_seconds or 0,
            "stop_reason": stop_reason,
            "next_step": next_step,
            "resume": {
                "possible": not complete,
                "run_id": run_id if not complete else None,
                "prochaine_etape": next_step,
                "raison": stop_reason,
            },
            "elapsed_seconds": round(elapsed, 2),
        }

    def run(
        self,
        topic: str | None = None,
        queries: list[str] | None = None,
        scope: str = config.DEFAULT_SCOPE,
        max_papers: int = config.DEFAULT_MAX_PAPERS,
        max_trials: int = config.DEFAULT_MAX_TRIALS,
        docs_dir=None,
        link_check: bool = True,
        run_tests: bool = True,
        out_path=None,
        run_neon: bool = True,
        neon_client=None,
        prompt_path=None,
        use_neon_queries: bool = True,
        max_duration_seconds=None,
    ) -> dict:
        budget = _resolve_budget(max_duration_seconds)
        scope = str(scope or config.DEFAULT_SCOPE)
        if scope not in config.SEARCH_SCOPES:
            raise ValueError(
                f"périmètre de recherche inconnu : {scope} "
                f"(attendu : {', '.join(config.SEARCH_SCOPES)})"
            )
        if scope != config.DEFAULT_SCOPE:
            # Le méga prompt et les requêtes Neon sont propres au périmètre par défaut.
            if run_neon:
                self.log(
                    "Analyse Gemini Neon ignorée : le méga prompt est propre au périmètre "
                    f"'{config.DEFAULT_SCOPE}'."
                )
            run_neon = False
            use_neon_queries = False
        base_queries = list(queries) if queries else config.queries_for_scope(scope)
        topic = str(topic or config.scope_topic(scope))
        run_id = self.store.start_run(topic)
        removed = self.store.prune_cycle_checkpoints(keep_run_id=run_id)
        if removed:
            self.log(f"Points de reprise obsolètes supprimés : {removed}")
        queries, neon_queries, neon_query_ids = select_neon_queries(
            self.store, base_queries, run_id=run_id, enabled=use_neon_queries, log_fn=self.log
        )
        options = {
            "topic": topic,
            "scope": scope,
            "queries": list(queries),
            "neon_queries": list(neon_queries),
            "neon_query_ids": [int(q) for q in (neon_query_ids or [])],
            "max_papers": int(max_papers),
            "max_trials": int(max_trials),
            "docs_dir": str(Path(docs_dir) if docs_dir else config.DOCS_DIR_DEFAULT),
            "link_check": bool(link_check),
            "run_tests": bool(run_tests),
            "run_neon": bool(run_neon),
            "out_path": str(
                Path(out_path) if out_path else (config.DOCS_DIR_DEFAULT / "RAPPORT_ESSAIM.md")
            ),
            "summary_path": str(config.OUTPUT_DIR / "latest" / "run_summary.json"),
            "prompt_path": str(prompt_path) if prompt_path else "",
            "health_path": str(self.health_path) if self.health_path else "",
            "refresh": bool(getattr(self.client, "force_refresh", False)),
        }
        ctx = self._build_context(run_id, options, neon_client=neon_client, prompt_path=prompt_path)
        steps = _default_steps()
        state = self._checkpoint_state(options, steps)
        self.store.save_cycle_checkpoint(run_id, state, status="en_cours")
        deadline = (time.monotonic() + budget) if budget else None
        return self._execute_cycle(
            run_id=run_id,
            ctx=ctx,
            state=state,
            steps=steps,
            deadline=deadline,
            budget_seconds=budget,
            resumed=False,
            reused_steps=[],
        )

    def resume_run(
        self,
        run_id: int | None = None,
        max_duration_seconds=None,
        neon_client=None,
        prompt_path=None,
    ) -> dict:
        """Reprend un cycle interrompu sans refaire les étapes déjà enregistrées."""
        budget = _resolve_budget(max_duration_seconds)
        if run_id is not None:
            checkpoint = self.store.get_cycle_checkpoint(int(run_id))
        else:
            checkpoint = self.store.latest_resumable_checkpoint()
        if checkpoint is None:
            if run_id is not None:
                raise ValueError(f"aucun cycle à reprendre pour le run {run_id}")
            raise ValueError("aucun cycle interrompu à reprendre")
        checkpoint_run_id = int(checkpoint["run_id"])
        checkpoint_status = str(checkpoint.get("status") or "")
        if checkpoint_status not in ("en_cours", "interrompu"):
            raise ValueError(
                f"le cycle {checkpoint_run_id} n'est pas reprenable (statut {checkpoint_status})"
            )
        run_row = self.store.get_run(checkpoint_run_id)
        if run_row is None:
            raise ValueError(f"exécution {checkpoint_run_id} introuvable dans la base")
        if str(run_row.get("status") or "") == "ok":
            raise ValueError(f"le cycle {checkpoint_run_id} est déjà terminé")
        removed = self.store.prune_cycle_checkpoints(keep_run_id=checkpoint_run_id)
        if removed:
            self.log(f"Points de reprise obsolètes supprimés : {removed}")
        state = checkpoint.get("state") if isinstance(checkpoint.get("state"), dict) else {}
        state = dict(state)
        if self.health_path is not None:
            state["health_path"] = str(self.health_path)
        if getattr(self.client, "force_refresh", False):
            state["refresh"] = True
        ctx, results = self._context_from_checkpoint(
            checkpoint_run_id, state, neon_client=neon_client, prompt_path=prompt_path
        )
        steps = _default_steps()
        reused = [name for name, _ in steps if name in results]
        deadline = (time.monotonic() + budget) if budget else None
        self.log(
            f"Reprise du cycle {checkpoint_run_id} : {len(reused)} étape(s) déjà faite(s)"
            + (f", budget {budget:.0f} s" if budget else ", sans budget")
        )
        return self._execute_cycle(
            run_id=checkpoint_run_id,
            ctx=ctx,
            state=state,
            steps=steps,
            deadline=deadline,
            budget_seconds=budget,
            resumed=True,
            reused_steps=reused,
        )

    def verify(self, docs_dir=None, link_check: bool = True) -> dict:
        run_id = self.store.start_run("Vérification seule")
        ctx = AgentContext(
            store=self.store,
            client=self.client,
            docs_dir=Path(docs_dir) if docs_dir else config.DOCS_DIR_DEFAULT,
            claims_path=config.CLAIMS_PATH,
            run_id=run_id,
            link_check=link_check,
            run_tests=False,
            run_neon=False,
            log=self.log,
        )
        res = VerifierAgent().run(ctx)
        status = "ok" if res.get("ok") else "partial"
        self.store.finish_run(run_id, status, res.get("summary", {}))
        return {"run_id": run_id, "status": status, "results": {"verify": res}}

    def neon_only(
        self,
        neon_client=None,
        prompt_path=None,
        neon_output_dir=None,
        neon_latest_path=None,
    ) -> dict:
        run_id = self.store.start_run("Analyse Neon seule")
        ctx = AgentContext(
            store=self.store,
            client=self.client,
            run_id=run_id,
            link_check=False,
            run_tests=False,
            run_neon=True,
            neon_client=neon_client,
            prompt_path=Path(prompt_path) if prompt_path else None,
            neon_output_dir=Path(neon_output_dir) if neon_output_dir else None,
            neon_latest_path=Path(neon_latest_path) if neon_latest_path else None,
            log=self.log,
        )
        res = NeonAgent().run(ctx)
        status = "ok" if res.get("ok") else "partial"
        self.store.finish_run(run_id, status, res.get("summary", {}))
        return {"run_id": run_id, "status": status, "results": {"neon": res}}
