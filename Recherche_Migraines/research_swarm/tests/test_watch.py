"""Santé, verrou, watch et reprise de cycles."""
from __future__ import annotations

from tests.base import *  # noqa: F401,F403

class HealthTests(unittest.TestCase):
    def test_health_snapshot_alerts_and_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "health.sqlite")
            report = Path(tmp) / "RAPPORT_ESSAIM.md"
            report.write_text("# Rapport\n", encoding="utf-8")
            now = datetime(2026, 12, 17, 20, 0, tzinfo=timezone.utc)
            old = (now - timedelta(hours=10)).timestamp()
            os.utime(report, (old, old))
            for rid in (1, 2, 3):
                store.update_french_source_health(
                    [{"source": "sfetd", "label": "SFETD", "ok": True, "items": 0, "state": "vide"}],
                    run_id=rid,
                )
            for rid in (1, 2):
                store.update_french_source_health(
                    [{"source": "ansm", "label": "ANSM", "ok": True, "items": 0, "state": "vide"}],
                    run_id=rid,
                )
            store.update_french_source_health(
                [{"source": "sfemc", "label": "SFEMC", "ok": False, "items": 0, "state": "erreur",
                  "errors": [{"error": "panne"}]}],
                run_id=4,
            )
            sources = [
                {"source": "sfetd", "label": "SFETD", "ok": True, "items": 0, "state": "vide"},
                {"source": "ansm", "label": "ANSM", "ok": True, "items": 0, "state": "vide"},
                {"source": "sfemc", "label": "SFEMC", "ok": False, "items": 0, "state": "erreur"},
            ]
            results = {
                "scout": {"summary": {"veille_fr_sources": sources}},
                "neon": {
                    "ok": True, "status": "ok", "elapsed_s": 1300.0,
                    "prompt_chars": config.NEON_MAX_PROMPT_CHARS - 3000,
                },
            }
            run_row = {
                "id": 4,
                "started_at": "2026-12-17T19:20:00+00:00",
                "finished_at": "2026-12-17T20:00:00+00:00",
            }
            snap = build_health_snapshot(
                run_id=4, run_row=run_row, results=results, report_path=report, store=store, now=now
            )
            self.assertEqual(snap["statut"], "alerte")
            alerts = " ".join(snap["alertes"])
            self.assertIn("Cycle long : 2400 s", alerts)
            self.assertIn("Analyse Neon lente : 1300 s", alerts)
            self.assertIn("Marge du prompt faible : 3000 caractères", alerts)
            self.assertIn("Sources en erreur : SFEMC", alerts)
            self.assertIn("Sources sans élément : ANSM", alerts)
            self.assertNotIn("Sources sans élément : ANSM, SFETD", alerts)
            self.assertIn("Silence prolongé (seuil 3 cycles) : SFETD (3 cycles)", alerts)
            self.assertNotIn("ANSM (", alerts)
            self.assertIn("Rapport ancien : 10.0 h", alerts)
            indicators = snap["indicateurs"]
            self.assertEqual(indicators["duree_cycle_s"], 2400.0)
            self.assertEqual(indicators["duree_neon_s"], 1300.0)
            self.assertEqual(indicators["marge_prompt_chars"], 3000)
            self.assertEqual(indicators["sources_vides"], ["SFETD", "ANSM"])
            self.assertEqual(indicators["sources_erreur"], ["SFEMC"])
            self.assertEqual(indicators["silences_prolonges"], [{"source": "SFETD", "cycles": 3}])
            target = write_health_snapshot(snap, Path(tmp) / "etat_veille.json")
            self.assertEqual(load_health_snapshot(target), snap)
            self.assertTrue(format_health_log(snap).startswith("ALERTE VEILLE :"))

    def test_health_snapshot_counts_http_errors_per_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "RAPPORT_ESSAIM.md"
            report.write_text("# Rapport\n", encoding="utf-8")
            now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
            by_source = {
                "pubmed": {"requetes": 4, "erreurs": 2, "429": 2, "403": 0, "autres": 0},
                "theses_fr": {"requetes": 1, "erreurs": 1, "429": 0, "403": 1, "autres": 0},
                "hal": {"requetes": 2, "erreurs": 0, "429": 0, "403": 0, "autres": 0},
            }
            client_stats = {
                "requests": 3, "cache_hits": 0, "errors": 3,
                "http_429": 2, "http_403": 1, "by_source": by_source,
            }
            run_row = {
                "id": 12,
                "started_at": "2026-12-18T11:50:00+00:00",
                "finished_at": "2026-12-18T12:00:00+00:00",
            }
            snap = build_health_snapshot(
                run_id=12, run_row=run_row, results={"scout": {"summary": {}}},
                report_path=report, now=now, client_stats=client_stats,
            )
            counters = snap["indicateurs"]["compteurs_erreurs_sources"]
            self.assertEqual(counters["pubmed"]["429"], 2)
            self.assertEqual(counters["pubmed"]["requetes"], 4)
            self.assertEqual(counters["theses_fr"]["403"], 1)
            self.assertEqual(counters["hal"]["erreurs"], 0)
            alerts = " ".join(snap["alertes"])
            self.assertIn(
                "Quota ou accès limité par source : pubmed (429 : 2, 403 : 0), theses_fr (429 : 0, 403 : 1).",
                alerts,
            )
            self.assertNotIn("hal (", alerts)
            self.assertEqual(snap["statut"], "alerte")
            self.assertEqual(snap["seuils"]["erreurs_quota_par_source"], 1)
            target = write_health_snapshot(snap, Path(tmp) / "etat_veille.json")
            stored = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(stored["indicateurs"]["compteurs_erreurs_sources"]["pubmed"]["429"], 2)
            fallback = build_health_snapshot(
                run_id=12, run_row=run_row,
                results={"scout": {"summary": {"compteurs_erreurs_sources": by_source}}},
                report_path=report, now=now,
            )
            self.assertEqual(fallback["indicateurs"]["compteurs_erreurs_sources"], counters)
            resumed = build_health_snapshot(
                run_id=12, run_row=run_row,
                results={"scout": {"summary": {"compteurs_erreurs_sources": by_source}}},
                report_path=report, now=now, client_stats={"by_source": {}},
            )
            self.assertEqual(resumed["indicateurs"]["compteurs_erreurs_sources"], counters)
            partial = build_health_snapshot(
                run_id=12, run_row=run_row,
                results={"scout": {"summary": {"compteurs_erreurs_sources": by_source}}},
                report_path=report, now=now,
                client_stats={"by_source": {"pubmed": {
                    "requetes": 2, "erreurs": 0, "429": 0, "403": 0, "autres": 0,
                }}},
            )
            self.assertEqual(partial["indicateurs"]["compteurs_erreurs_sources"], counters)

    def test_orchestrator_writes_health_file_next_to_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "RAPPORT_ESSAIM.md"
            report.write_text("# Rapport\n", encoding="utf-8")

            class DummyAgent:
                def __init__(self, report_path=""):
                    self.report_path = report_path

                def run(self, _ctx):
                    if self.report_path:
                        return {"ok": True, "summary": {}, "report_path": self.report_path}
                    return {"ok": True, "summary": {}}

            store = Store(Path(tmp) / "orch.sqlite")
            client = RouterClient()
            client.stats = {
                "requests": 2, "cache_hits": 0, "errors": 0, "http_429": 0, "http_403": 0,
                "by_source": {"pubmed": {"requetes": 2, "erreurs": 0, "429": 0, "403": 0, "autres": 0}},
            }
            orch = Orchestrator(store=store, client=client, log=lambda *_: None)
            patches = {
                "ScoutAgent": lambda: DummyAgent(),
                "ReaderAgent": lambda: DummyAgent(),
                "DiscoveryAgent": lambda: DummyAgent(),
                "VerifierAgent": lambda: DummyAgent(),
                "TesterAgent": lambda: DummyAgent(),
                "NeonAgent": lambda: DummyAgent(),
                "SynthesizerAgent": lambda: DummyAgent(str(report)),
                "CriticAgent": lambda: DummyAgent(),
            }
            with ExitStack() as stack:
                for name, factory in patches.items():
                    stack.enter_context(patch(f"swarm_app.orchestrator.{name}", factory))
                result = orch.run(run_tests=False, link_check=False, run_neon=False, use_neon_queries=False)
            health_file = Path(tmp) / "etat_veille.json"
            self.assertTrue(health_file.exists())
            payload = json.loads(health_file.read_text(encoding="utf-8"))
            self.assertEqual(payload["cycle"], result["run_id"])
            self.assertEqual(payload["statut"], "ok")
            self.assertEqual(payload["indicateurs"]["rapport"], str(report))
            self.assertEqual(
                payload["indicateurs"]["compteurs_erreurs_sources"]["pubmed"]["requetes"], 2
            )

    def test_health_snapshot_partial_cycle_and_orchestrator_writes_on_failure(self):
        snap = build_health_snapshot(
            run_id=9,
            run_row={"status": "partial"},
            results={"scout": {"ok": True}, "synthesize": {"ok": False, "error": "boom"}},
            report_path=None,
            now=datetime(2026, 12, 17, 20, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(snap["statut"], "alerte")
        joined = " ".join(snap["alertes"])
        self.assertIn("Cycle partiel : synthesize.", joined)
        self.assertIn("Rapport non produit pour ce cycle", joined)

        with tempfile.TemporaryDirectory() as tmp:
            class DummyAgentFail:
                def run(self, _ctx):
                    return {"ok": False, "error": "boom", "summary": {}}

            store = Store(Path(tmp) / "orch_fail.sqlite")
            health_path = Path(tmp) / "etat_veille.json"
            classes = [
                ("ScoutAgent", "scout"), ("ReaderAgent", "reader"), ("DiscoveryAgent", "discover"),
                ("VerifierAgent", "verify"), ("TesterAgent", "test"), ("NeonAgent", "neon"),
                ("SynthesizerAgent", "synthesize"), ("CriticAgent", "critic"),
            ]
            with ExitStack() as stack:
                for cls_name, agent_name in classes:
                    if agent_name == "synthesize":
                        stack.enter_context(patch(f"swarm_app.orchestrator.{cls_name}", DummyAgentFail))
                    else:
                        stack.enter_context(patch(
                            f"swarm_app.orchestrator.{cls_name}",
                            lambda: type("DummyOk", (), {
                                "run": lambda self, _ctx: {"ok": True, "summary": {}}
                            })(),
                        ))
                orch = Orchestrator(
                    store=store, client=RouterClient(), log=lambda *_: None, health_path=health_path
                )
                result = orch.run(run_tests=False, link_check=False, run_neon=False, use_neon_queries=False)
            self.assertEqual(result["status"], "partial")
            self.assertEqual(result["report_path"], "")
            self.assertTrue(health_path.exists())
            payload = json.loads(health_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["statut"], "alerte")
            alerts = " ".join(payload["alertes"])
            self.assertIn("Cycle partiel : synthesize.", alerts)
            self.assertIn("Rapport non produit pour ce cycle", alerts)

class WatchLockTests(unittest.TestCase):
    def test_lock_blocks_duplicate_and_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "watch.lock"
            ok1, _ = acquire_watch_lock(lock)
            self.assertTrue(ok1)
            self.assertTrue(lock.exists())
            ok2, msg2 = acquire_watch_lock(lock)
            self.assertFalse(ok2)
            self.assertIn("déjà", msg2)
            release_watch_lock(lock)
            self.assertFalse(lock.exists())
            ok3, _ = acquire_watch_lock(lock)
            self.assertTrue(ok3)
            release_watch_lock(lock)

    def test_stale_lock_is_replaced_and_foreign_lock_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "watch.lock"
            lock.write_text("999999\n", encoding="utf-8")
            ok, _ = acquire_watch_lock(lock)
            self.assertTrue(ok)
            release_watch_lock(lock)
            lock.write_text("12345\n", encoding="utf-8")
            release_watch_lock(lock)
            self.assertTrue(lock.exists())

class WatchCyclesTests(unittest.TestCase):
    def test_two_cycles_and_single_sleep(self):
        runs, sleeps, logs = [], [], []
        count = run_watch_cycles(
            run_once=lambda: runs.append(1),
            interval_seconds=60.0,
            max_cycles=2,
            sleep_fn=sleeps.append,
            log_fn=logs.append,
        )
        self.assertEqual(count, 2)
        self.assertEqual(len(runs), 2)
        self.assertEqual(sleeps, [60.0])

    def test_exception_in_cycle_continues(self):
        attempts = {"n": 0}
        sleeps, logs = [], []

        def flaky():
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise RuntimeError("panne temporaire")

        count = run_watch_cycles(
            flaky,
            interval_seconds=5.0,
            max_cycles=2,
            sleep_fn=sleeps.append,
            log_fn=logs.append,
        )
        self.assertEqual(count, 2)
        self.assertEqual(attempts["n"], 2)
        self.assertEqual(sleeps, [5.0])
        self.assertTrue(any("panne temporaire" in line for line in logs))

    def test_keyboard_interrupt_exits_cleanly(self):
        logs = []

        def stop_now():
            raise KeyboardInterrupt()

        count = run_watch_cycles(
            stop_now,
            interval_seconds=10.0,
            max_cycles=5,
            sleep_fn=lambda _: None,
            log_fn=logs.append,
        )
        self.assertEqual(count, 0)
        self.assertTrue(any("arrêt propre" in line.lower() for line in logs))

class CycleResumeTests(unittest.TestCase):
    STEP_NAMES = (
        "scout", "reader", "discover", "verify", "test", "neon", "synthesize", "critic",
    )
    AGENT_CLASSES = (
        "ScoutAgent", "ReaderAgent", "DiscoveryAgent", "VerifierAgent",
        "TesterAgent", "NeonAgent", "SynthesizerAgent", "CriticAgent",
    )

    class FakeClock:
        def __init__(self):
            self.value = 0.0

        def now(self):
            return self.value

    class FakeAgent:
        def __init__(self, name, calls, clock=None, delays=None, interrupts=None,
                     extra_seen=None, report_path=None):
            self.name = name
            self.calls = calls
            self.clock = clock
            self.delays = delays
            self.interrupts = interrupts
            self.extra_seen = extra_seen
            self.report_path = report_path

        def run(self, ctx):
            self.calls.append(self.name)
            if self.extra_seen is not None:
                self.extra_seen[self.name] = {
                    "extra": sorted((getattr(ctx, "extra", None) or {}).keys()),
                    "neon_queries": list(getattr(ctx, "neon_queries", []) or []),
                    "queries": list(getattr(ctx, "queries", []) or []),
                    "run_id": getattr(ctx, "run_id", None),
                    "max_papers": getattr(ctx, "max_papers", None),
                    "max_trials": getattr(ctx, "max_trials", None),
                    "out_path": str(getattr(ctx, "out_path", "")),
                    "docs_dir": str(getattr(ctx, "docs_dir", "")),
                    "force_refresh": getattr(getattr(ctx, "client", None), "force_refresh", None),
                }
            if self.clock is not None:
                self.clock.value += float((self.delays or {}).get(self.name, 0))
            if self.name in (self.interrupts or set()):
                raise KeyboardInterrupt()
            out = {"ok": True, "summary": {"agent": self.name}}
            if self.name == "synthesize" and self.report_path:
                out["report_path"] = str(self.report_path)
            return out

    def _preparer(self, tmp):
        store = Store(Path(tmp) / "cycle.sqlite")
        health_path = Path(tmp) / "etat_veille.json"
        report_path = Path(tmp) / "RAPPORT_ESSAIM.md"
        report_path.write_text("# Rapport\n", encoding="utf-8")
        orch = Orchestrator(
            store=store, client=RouterClient(), log=lambda *_: None, health_path=health_path,
        )
        return store, orch, health_path, report_path

    def _patcher_agents(self, stack, calls, clock=None, delays=None, interrupts=None,
                        extra_seen=None, report_path=None):
        for cls_name, step_name in zip(self.AGENT_CLASSES, self.STEP_NAMES):
            stack.enter_context(patch(
                f"swarm_app.orchestrator.{cls_name}",
                lambda step_name=step_name: self.FakeAgent(
                    step_name, calls, clock=clock, delays=delays, interrupts=interrupts,
                    extra_seen=extra_seen, report_path=report_path,
                ),
            ))

    def test_budget_stops_cycle_and_resume_finishes_without_repeating_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, orch, health_path, report_path = self._preparer(tmp)
            calls = []
            clock = self.FakeClock()
            delays = {"scout": 4, "reader": 4, "discover": 4, "verify": 1}
            seen = {}
            selection_calls = []

            def fake_select(_store, base_queries, run_id=None, enabled=True, log_fn=None):
                selection_calls.append(run_id)
                return list(base_queries) + ["requete neon"], ["requete neon"], [101]

            with ExitStack() as stack:
                self._patcher_agents(
                    stack, calls, clock=clock, delays=delays, extra_seen=seen,
                    report_path=report_path,
                )
                stack.enter_context(patch("swarm_app.orchestrator.time.monotonic", side_effect=clock.now))
                stack.enter_context(patch("swarm_app.orchestrator.select_neon_queries", side_effect=fake_select))
                result = orch.run(
                    topic="Cycle borné", queries=["q1"], max_duration_seconds=10,
                    run_tests=False, link_check=False, run_neon=False,
                )
                self.assertEqual(result["status"], "partial")
                self.assertEqual(result["stop_reason"], "budget")
                self.assertEqual(result["next_step"], "verify")
                self.assertEqual(result["steps_executed"], ["scout", "reader", "discover"])
                self.assertEqual(result["steps_reused"], [])
                self.assertEqual(result["budget_seconds"], 10)
                self.assertTrue(result["resume"]["possible"])
                self.assertEqual(calls, ["scout", "reader", "discover"])
                run_id = result["run_id"]
                row = store.get_run(run_id)
                self.assertEqual(row["status"], "partial")
                self.assertEqual(row["summary"]["_arret"]["prochaine_etape"], "verify")
                self.assertEqual(row["summary"]["_arret"]["budget_seconds"], 10)
                checkpoint = store.get_cycle_checkpoint(run_id)
                self.assertIsNotNone(checkpoint)
                self.assertEqual(checkpoint["status"], "interrompu")
                state = checkpoint["state"]
                self.assertEqual(state["steps_done"], ["scout", "reader", "discover"])
                self.assertEqual(state["prochaine_etape"], "verify")
                self.assertEqual(state["queries"], ["q1", "requete neon"])
                self.assertEqual(state["neon_queries"], ["requete neon"])
                self.assertEqual(state["neon_query_ids"], [101])
                self.assertEqual(set(state["results"].keys()), {"scout", "reader", "discover"})
                alerts = " ".join(result["health"]["alertes"])
                self.assertIn("Cycle borné", alerts)
                self.assertIn("run --reprendre", alerts)
                self.assertTrue(result["health"]["indicateurs"]["cycle_interrompu"])
                self.assertEqual(result["health"]["indicateurs"]["prochaine_etape"], "verify")
                self.assertEqual(result["health"]["seuils"]["budget_cycle_s"], config.CYCLE_BUDGET_SECONDS)
                payload = json.loads(health_path.read_text(encoding="utf-8"))
                self.assertEqual(payload["indicateurs"]["prochaine_etape"], "verify")
                self.assertEqual(selection_calls, [run_id])

                calls.clear()
                seen.clear()
                delays.clear()
                resumed = orch.resume_run(max_duration_seconds=0)
                self.assertEqual(resumed["status"], "ok")
                self.assertTrue(resumed["resumed"])
                self.assertEqual(resumed["run_id"], run_id)
                self.assertEqual(resumed["steps_reused"], ["scout", "reader", "discover"])
                self.assertEqual(
                    resumed["steps_executed"], ["verify", "test", "neon", "synthesize", "critic"]
                )
                self.assertEqual(calls, ["verify", "test", "neon", "synthesize", "critic"])
                self.assertEqual(selection_calls, [run_id])
                self.assertEqual(seen["verify"]["extra"], ["discover", "reader", "scout"])
                self.assertEqual(seen["verify"]["neon_queries"], ["requete neon"])
                self.assertEqual(seen["verify"]["queries"], ["q1", "requete neon"])
                self.assertEqual(seen["verify"]["run_id"], run_id)
                self.assertFalse(resumed["resume"]["possible"])
                self.assertEqual(resumed["report_path"], str(report_path))
                self.assertIsNone(store.get_cycle_checkpoint(run_id))
                row = store.get_run(run_id)
                self.assertEqual(row["status"], "ok")
                self.assertNotIn("_arret", row["summary"])
                with self.assertRaises(ValueError):
                    orch.resume_run()

    def test_keyboard_interrupt_keeps_checkpoint_and_explicit_resume_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, orch, _health_path, report_path = self._preparer(tmp)
            calls = []
            interrupts = {"reader"}
            with ExitStack() as stack:
                self._patcher_agents(
                    stack, calls, interrupts=interrupts, report_path=report_path,
                )
                with self.assertRaises(KeyboardInterrupt):
                    orch.run(
                        topic="Reprise manuelle", max_duration_seconds=0,
                        run_tests=False, link_check=False, run_neon=False, use_neon_queries=False,
                    )
                self.assertEqual(calls, ["scout", "reader"])
                checkpoint = store.latest_resumable_checkpoint()
                self.assertIsNotNone(checkpoint)
                run_id = checkpoint["run_id"]
                self.assertEqual(checkpoint["status"], "en_cours")
                self.assertEqual(checkpoint["state"]["steps_done"], ["scout"])
                self.assertEqual(checkpoint["state"]["prochaine_etape"], "reader")
                interrupts.clear()
                calls.clear()
                resumed = orch.resume_run(run_id=run_id, max_duration_seconds=0)
                self.assertEqual(resumed["status"], "ok")
                self.assertTrue(resumed["resumed"])
                self.assertEqual(resumed["steps_reused"], ["scout"])
                self.assertEqual(resumed["steps_executed"], list(self.STEP_NAMES[1:]))
                self.assertEqual(calls, list(self.STEP_NAMES[1:]))
                self.assertIsNone(store.get_cycle_checkpoint(run_id))
                self.assertEqual(store.get_run(run_id)["status"], "ok")
                with self.assertRaises(ValueError):
                    orch.resume_run(run_id=9999)
                with self.assertRaises(ValueError):
                    orch.resume_run()

    def test_zero_budget_runs_all_and_negative_budget_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, orch, _health_path, report_path = self._preparer(tmp)
            calls = []
            clock = self.FakeClock()
            delays = {name: 100 for name in self.STEP_NAMES}
            with ExitStack() as stack:
                self._patcher_agents(
                    stack, calls, clock=clock, delays=delays, report_path=report_path,
                )
                stack.enter_context(patch("swarm_app.orchestrator.time.monotonic", side_effect=clock.now))
                result = orch.run(
                    topic="Sans limite", max_duration_seconds=0,
                    run_tests=False, link_check=False, run_neon=False, use_neon_queries=False,
                )
                self.assertEqual(result["status"], "ok")
                self.assertEqual(result["budget_seconds"], 0)
                self.assertEqual(result["stop_reason"], "")
                self.assertEqual(result["steps_executed"], list(self.STEP_NAMES))
                self.assertEqual(calls, list(self.STEP_NAMES))
                self.assertFalse(result["resume"]["possible"])
                self.assertEqual(store.list_cycle_checkpoints(), [])
                last_run_before = store.last_run()["id"]
                with self.assertRaises(ValueError):
                    orch.run(max_duration_seconds=-1)
                with self.assertRaises(ValueError):
                    orch.resume_run(max_duration_seconds=-1)
                self.assertEqual(store.last_run()["id"], last_run_before)
                with self.assertRaises(ValueError):
                    orch.resume_run()

    def test_resume_can_be_bounded_again_then_finish(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, orch, _health_path, report_path = self._preparer(tmp)
            calls = []
            clock = self.FakeClock()
            delays = {
                "scout": 4, "reader": 4, "discover": 4, "verify": 4, "test": 4,
                "neon": 1, "synthesize": 1, "critic": 1,
            }
            with ExitStack() as stack:
                self._patcher_agents(
                    stack, calls, clock=clock, delays=delays, report_path=report_path,
                )
                stack.enter_context(patch("swarm_app.orchestrator.time.monotonic", side_effect=clock.now))
                first = orch.run(
                    topic="Deux arrêts", queries=["q1"], max_duration_seconds=10,
                    run_tests=False, link_check=False, run_neon=False, use_neon_queries=False,
                )
                self.assertEqual(first["status"], "partial")
                self.assertEqual(first["next_step"], "verify")
                run_id = first["run_id"]
                calls.clear()
                second = orch.resume_run(run_id=run_id, max_duration_seconds=6)
                self.assertEqual(second["status"], "partial")
                self.assertEqual(second["stop_reason"], "budget")
                self.assertEqual(second["next_step"], "neon")
                self.assertEqual(second["steps_reused"], ["scout", "reader", "discover"])
                self.assertEqual(second["steps_executed"], ["verify", "test"])
                self.assertEqual(calls, ["verify", "test"])
                self.assertEqual(second["budget_seconds"], 6)
                checkpoint = store.get_cycle_checkpoint(run_id)
                self.assertEqual(checkpoint["status"], "interrompu")
                self.assertEqual(checkpoint["state"]["prochaine_etape"], "neon")
                self.assertEqual(
                    checkpoint["state"]["steps_done"],
                    ["scout", "reader", "discover", "verify", "test"],
                )
                row = store.get_run(run_id)
                self.assertEqual(row["summary"]["_arret"]["budget_seconds"], 6)
                calls.clear()
                delays.clear()
                third = orch.resume_run(run_id=run_id, max_duration_seconds=0)
                self.assertEqual(third["status"], "ok")
                self.assertEqual(third["steps_reused"], list(self.STEP_NAMES[:5]))
                self.assertEqual(third["steps_executed"], ["neon", "synthesize", "critic"])
                self.assertEqual(calls, ["neon", "synthesize", "critic"])
                self.assertIsNone(store.get_cycle_checkpoint(run_id))

    def test_store_cycle_checkpoints_roundtrip_and_latest(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "ckpt.sqlite")
            run_a = store.start_run("A")
            run_b = store.start_run("B")
            store.save_cycle_checkpoint(
                run_a, {"steps_done": ["scout"], "prochaine_etape": "reader", "note": "éà"},
                now="2026-12-17T10:00:00+00:00",
            )
            store.save_cycle_checkpoint(
                run_b, {"steps_done": ["scout", "reader"], "prochaine_etape": "discover"},
                now="2026-12-17T11:00:00+00:00",
            )
            checkpoint_a = store.get_cycle_checkpoint(run_a)
            self.assertEqual(checkpoint_a["status"], "en_cours")
            self.assertEqual(checkpoint_a["state"]["note"], "éà")
            self.assertEqual(store.latest_resumable_checkpoint()["run_id"], run_b)
            listed = store.list_cycle_checkpoints()
            self.assertEqual([item["run_id"] for item in listed], [run_b, run_a])
            self.assertEqual(len(store.list_cycle_checkpoints(limit=1)), 1)
            store.save_cycle_checkpoint(
                run_a, {"steps_done": ["scout"], "prochaine_etape": "reader"},
                status="interrompu", now="2026-12-17T12:00:00+00:00",
            )
            self.assertEqual(store.latest_resumable_checkpoint()["run_id"], run_a)
            self.assertEqual(len(store.list_cycle_checkpoints()), 2)
            store.save_cycle_checkpoint(run_b, {"steps_done": list(self.STEP_NAMES)}, status="termine")
            resumable = store.list_cycle_checkpoints(resumable_only=True)
            self.assertEqual([item["run_id"] for item in resumable], [run_a])
            store.delete_cycle_checkpoint(run_a)
            self.assertIsNone(store.get_cycle_checkpoint(run_a))
            self.assertIsNone(store.latest_resumable_checkpoint())
            self.assertEqual(len(store.list_cycle_checkpoints()), 1)
            store.delete_cycle_checkpoint(run_b)
            self.assertEqual(store.list_cycle_checkpoints(), [])

    def test_store_prune_cycle_checkpoints_removes_obsolete_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "prune.sqlite")
            running = store.start_run("En cours")
            done = store.start_run("Terminé")
            store.finish_run(done, "ok", {"scout": {}})
            valid = store.start_run("Valide")
            terminated = store.start_run("Statut non reprenable")
            store.save_cycle_checkpoint(
                running, {"steps_done": ["scout"], "prochaine_etape": "reader"},
                now="2026-12-17T08:00:00+00:00",
            )
            store.save_cycle_checkpoint(
                done, {"steps_done": ["scout"], "prochaine_etape": "reader"},
                status="en_cours", now="2026-12-17T09:00:00+00:00",
            )
            store.save_cycle_checkpoint(
                9999, {"steps_done": []}, status="interrompu",
                now="2026-12-17T09:30:00+00:00",
            )
            store.save_cycle_checkpoint(
                terminated, {"steps_done": []}, status="termine",
                now="2026-12-17T09:45:00+00:00",
            )
            store.save_cycle_checkpoint(
                valid, {"steps_done": ["scout", "reader"], "prochaine_etape": "discover"},
                status="interrompu", now="2026-12-17T10:00:00+00:00",
            )
            self.assertEqual(store.latest_resumable_checkpoint()["run_id"], valid)
            self.assertEqual(
                [item["run_id"] for item in store.list_cycle_checkpoints(resumable_only=True)],
                [valid, running],
            )
            self.assertEqual(store.prune_cycle_checkpoints(), 4)
            self.assertEqual(
                [item["run_id"] for item in store.list_cycle_checkpoints()], [valid]
            )
            older = store.start_run("Autre")
            store.save_cycle_checkpoint(
                older, {"steps_done": [], "prochaine_etape": "scout"},
                status="interrompu", now="2026-12-17T07:00:00+00:00",
            )
            self.assertEqual(store.prune_cycle_checkpoints(keep_run_id=older), 1)
            self.assertIsNone(store.get_cycle_checkpoint(valid))
            self.assertIsNotNone(store.get_cycle_checkpoint(older))
            self.assertEqual(store.prune_cycle_checkpoints(keep_run_id=older), 0)

    def test_prune_releases_unused_neon_queries(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "prune_neon.sqlite")
            unused_run = store.start_run("Sans scout")
            store.save_neon_queries(1, 0, ["requete abandonnee"])
            claimed_unused = store.claim_pending_neon_queries(unused_run)
            used_run = store.start_run("Scout fait")
            store.save_neon_queries(1, 0, ["requete utilisee"])
            claimed_used = store.claim_pending_neon_queries(used_run)
            keep_run = store.start_run("Conservé")
            ids = [int(claimed_unused[0]["id"]), int(claimed_used[0]["id"])]
            store.save_cycle_checkpoint(
                unused_run,
                {"results": {}, "neon_query_ids": [ids[0]]},
                status="interrompu", now="2026-12-17T09:00:00+00:00",
            )
            store.save_cycle_checkpoint(
                used_run,
                {"results": {"scout": {"ok": True}}, "neon_query_ids": [ids[1]]},
                status="interrompu", now="2026-12-17T10:00:00+00:00",
            )
            self.assertEqual(store.prune_cycle_checkpoints(keep_run_id=keep_run), 2)
            pending = store.pending_neon_queries()
            self.assertEqual([int(item["id"]) for item in pending], [ids[0]])

    def test_new_cycle_prunes_previous_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, orch, _health_path, report_path = self._preparer(tmp)
            calls = []
            clock = self.FakeClock()
            delays = {"scout": 4, "reader": 4, "discover": 4}
            with ExitStack() as stack:
                self._patcher_agents(
                    stack, calls, clock=clock, delays=delays, report_path=report_path,
                )
                stack.enter_context(patch("swarm_app.orchestrator.time.monotonic", side_effect=clock.now))
                first = orch.run(
                    topic="Premier", max_duration_seconds=10,
                    run_tests=False, link_check=False, run_neon=False, use_neon_queries=False,
                )
                second = orch.run(
                    topic="Second", max_duration_seconds=10,
                    run_tests=False, link_check=False, run_neon=False, use_neon_queries=False,
                )
                self.assertEqual(first["status"], "partial")
                self.assertEqual(second["status"], "partial")
                self.assertNotEqual(first["run_id"], second["run_id"])
                self.assertIsNone(store.get_cycle_checkpoint(first["run_id"]))
                checkpoints = store.list_cycle_checkpoints()
                self.assertEqual(
                    [item["run_id"] for item in checkpoints], [second["run_id"]]
                )
                self.assertEqual(checkpoints[0]["status"], "interrompu")

    def test_resume_prunes_other_checkpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, orch, _health_path, report_path = self._preparer(tmp)
            calls = []
            clock = self.FakeClock()
            delays = {"scout": 4, "reader": 4, "discover": 4}
            with ExitStack() as stack:
                self._patcher_agents(
                    stack, calls, clock=clock, delays=delays, report_path=report_path,
                )
                stack.enter_context(patch("swarm_app.orchestrator.time.monotonic", side_effect=clock.now))
                first = orch.run(
                    topic="À reprendre", max_duration_seconds=10,
                    run_tests=False, link_check=False, run_neon=False, use_neon_queries=False,
                )
                rival_run = store.start_run("Rival")
                store.save_cycle_checkpoint(
                    rival_run, {"steps_done": [], "prochaine_etape": "scout"},
                    status="interrompu", now="2026-12-17T23:00:00+00:00",
                )
                delays.clear()
                resumed = orch.resume_run(run_id=first["run_id"], max_duration_seconds=0)
                self.assertEqual(resumed["status"], "ok")
                self.assertIsNone(store.get_cycle_checkpoint(rival_run))
                self.assertEqual(store.list_cycle_checkpoints(), [])

    def test_resume_skips_obsolete_newer_checkpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, orch, _health_path, report_path = self._preparer(tmp)
            calls = []
            clock = self.FakeClock()
            delays = {"scout": 4, "reader": 4, "discover": 4}
            with ExitStack() as stack:
                self._patcher_agents(
                    stack, calls, clock=clock, delays=delays, report_path=report_path,
                )
                stack.enter_context(patch("swarm_app.orchestrator.time.monotonic", side_effect=clock.now))
                first = orch.run(
                    topic="À reprendre", max_duration_seconds=10,
                    run_tests=False, link_check=False, run_neon=False, use_neon_queries=False,
                )
                finished = store.start_run("Terminé")
                store.finish_run(finished, "ok", {"scout": {}})
                store.save_cycle_checkpoint(
                    finished, {"steps_done": [], "prochaine_etape": "scout"},
                    status="interrompu", now="2026-12-17T23:00:00+00:00",
                )
                store.save_cycle_checkpoint(
                    9999, {"steps_done": [], "prochaine_etape": "scout"},
                    status="interrompu", now="2026-12-17T23:30:00+00:00",
                )
                delays.clear()
                resumed = orch.resume_run(max_duration_seconds=0)
                self.assertEqual(resumed["run_id"], first["run_id"])
                self.assertEqual(resumed["status"], "ok")
                self.assertIsNone(store.get_cycle_checkpoint(finished))
                self.assertIsNone(store.get_cycle_checkpoint(9999))
                self.assertEqual(store.list_cycle_checkpoints(), [])

    def test_cli_run_resume_errors_and_status_checkpoints(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            calls = {}

            class FakeOrch:
                def __init__(self, client=None, health_path=None):
                    calls["init"] = True

                def resume_run(self, run_id=None, max_duration_seconds=None):
                    calls["resume"] = (run_id, max_duration_seconds)
                    return {
                        "status": "ok", "results": {}, "report_path": "",
                        "resume": {"possible": False},
                    }

                def run(self, **kwargs):
                    calls["run"] = kwargs
                    return {
                        "status": "ok", "results": {}, "report_path": "",
                        "resume": {"possible": False},
                    }

            out, err = io.StringIO(), io.StringIO()
            with patch("swarm.HttpClient", lambda **kwargs: RouterClient()), \
                    patch("swarm.Orchestrator", FakeOrch), \
                    redirect_stdout(out), redirect_stderr(err):
                code = swarm.main(["run", "--reprendre", "--run-id", "7", "--budget-secondes", "12"])
            self.assertEqual(code, 0)
            self.assertEqual(calls["resume"], (7, 12.0))

            calls.clear()
            out, err = io.StringIO(), io.StringIO()
            with patch("swarm.HttpClient", lambda **kwargs: RouterClient()), \
                    patch("swarm.Orchestrator", FakeOrch), \
                    redirect_stdout(out), redirect_stderr(err):
                code = swarm.main(["run", "--run-id", "7"])
            self.assertEqual(code, 2)
            self.assertNotIn("resume", calls)
            self.assertIn("--run-id s'utilise avec --reprendre", err.getvalue())

            class FakeOrchError(FakeOrch):
                def resume_run(self, run_id=None, max_duration_seconds=None):
                    raise ValueError("aucun cycle interrompu à reprendre")

            out, err = io.StringIO(), io.StringIO()
            with patch("swarm.HttpClient", lambda **kwargs: RouterClient()), \
                    patch("swarm.Orchestrator", FakeOrchError), \
                    redirect_stdout(out), redirect_stderr(err):
                code = swarm.main(["run", "--reprendre"])
            self.assertEqual(code, 2)
            self.assertIn("aucun cycle interrompu à reprendre", err.getvalue())

            store = Store(Path(tmp) / "cli_status.sqlite")
            run_id = store.start_run("Statut")
            store.save_cycle_checkpoint(
                run_id,
                {"steps_done": ["scout", "reader"], "prochaine_etape": "discover"},
                status="interrompu", now="2026-12-17T12:30:00+00:00",
            )
            out = io.StringIO()
            with patch("swarm.Store", lambda: store), redirect_stdout(out):
                code = swarm.main(["status"])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(len(payload["checkpoints"]), 1)
            ckpt = payload["checkpoints"][0]
            self.assertEqual(ckpt["run_id"], run_id)
            self.assertEqual(ckpt["status"], "interrompu")
            self.assertEqual(ckpt["etapes_faites"], ["scout", "reader"])
            self.assertEqual(ckpt["prochaine_etape"], "discover")

    def test_cli_real_resume_restores_paths_options_and_refresh(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli_cycle.sqlite")
            custom_dir = Path(tmp) / "rapport_perso"
            custom_dir.mkdir()
            docs_dir = Path(tmp) / "docs"
            docs_dir.mkdir()
            out_path = (custom_dir / "RAPPORT_ESSAIM.md").resolve()
            docs_dir = docs_dir.resolve()
            health_path = out_path.with_name("etat_veille.json")
            calls, seen = [], {}
            clock = self.FakeClock()
            delays = {"scout": 4, "reader": 4, "discover": 4}

            class FakeHttp:
                def __init__(self, force_refresh=False):
                    self.force_refresh = force_refresh

            with ExitStack() as stack:
                self._patcher_agents(
                    stack, calls, clock=clock, delays=delays, extra_seen=seen,
                    report_path=out_path,
                )
                stack.enter_context(patch("swarm_app.orchestrator.time.monotonic", side_effect=clock.now))
                stack.enter_context(patch("swarm_app.orchestrator.Store", lambda: store))
                stack.enter_context(patch(
                    "swarm.HttpClient", lambda force_refresh=False: FakeHttp(force_refresh),
                ))
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = swarm.main([
                        "run", "--out", str(out_path), "--docs-dir", str(docs_dir),
                        "--max-papers", "0", "--max-trials", "0", "--budget-secondes", "10",
                        "--no-neon", "--skip-tests", "--no-links", "--no-neon-queries", "--refresh",
                    ])
                self.assertEqual(code, 2, err.getvalue())
                checkpoint = store.latest_resumable_checkpoint()
                self.assertIsNotNone(checkpoint)
                run_id = checkpoint["run_id"]
                state = checkpoint["state"]
                self.assertEqual(state["out_path"], str(out_path))
                self.assertEqual(state["docs_dir"], str(docs_dir))
                self.assertEqual(state["health_path"], str(health_path))
                self.assertEqual(state["max_papers"], 0)
                self.assertEqual(state["max_trials"], 0)
                self.assertTrue(state["refresh"])
                self.assertEqual(state["neon_query_ids"], [])
                self.assertTrue(health_path.exists())
                payload = json.loads(health_path.read_text(encoding="utf-8"))
                self.assertEqual(payload["indicateurs"]["prochaine_etape"], "verify")

                calls.clear()
                seen.clear()
                delays.clear()
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = swarm.main([
                        "run", "--reprendre", "--run-id", str(run_id), "--budget-secondes", "0",
                    ])
                self.assertEqual(code, 0, err.getvalue())
                self.assertEqual(calls, ["verify", "test", "neon", "synthesize", "critic"])
                info = seen["verify"]
                self.assertEqual(info["max_papers"], 0)
                self.assertEqual(info["max_trials"], 0)
                self.assertEqual(info["out_path"], str(out_path))
                self.assertEqual(info["docs_dir"], str(docs_dir))
                self.assertTrue(info["force_refresh"])
                self.assertEqual(info["extra"], ["discover", "reader", "scout"])
                self.assertIsNone(store.get_cycle_checkpoint(run_id))
                self.assertTrue(health_path.exists())
                payload = json.loads(health_path.read_text(encoding="utf-8"))
                self.assertEqual(payload["indicateurs"]["prochaine_etape"], "")
                self.assertFalse(payload["indicateurs"]["cycle_interrompu"])

    def test_cli_watch_auto_resumes_interrupted_cycle(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "watch_cycle.sqlite")
            out_path = (Path(tmp) / "RAPPORT_ESSAIM.md").resolve()
            calls, logs = [], []
            clock = self.FakeClock()
            delays = {name: 4 for name in self.STEP_NAMES}

            class FakeHttp:
                def __init__(self, force_refresh=False):
                    self.force_refresh = force_refresh

            # Point orphelin (exécution absente) : watch doit le supprimer.
            store.save_cycle_checkpoint(
                9999, {"steps_done": [], "prochaine_etape": "scout"},
                status="interrompu", now="2026-12-17T00:00:00+00:00",
            )
            with ExitStack() as stack:
                self._patcher_agents(
                    stack, calls, clock=clock, delays=delays, report_path=out_path,
                )
                stack.enter_context(patch("swarm_app.orchestrator.time.monotonic", side_effect=clock.now))
                stack.enter_context(patch("swarm_app.orchestrator.Store", lambda: store))
                stack.enter_context(patch(
                    "swarm.HttpClient", lambda force_refresh=False: FakeHttp(force_refresh),
                ))
                stack.enter_context(patch("swarm.acquire_watch_lock", lambda: (True, "test")))
                stack.enter_context(patch("swarm.release_watch_lock", lambda: None))
                stack.enter_context(patch("swarm.make_logger", lambda path=None: logs.append))
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = swarm.main([
                        "watch", "--max-cycles", "3", "--interval-minutes", "0",
                        "--budget-secondes", "10", "--out", str(out_path),
                        "--no-neon", "--skip-tests", "--no-links", "--no-neon-queries",
                    ])
            self.assertEqual(code, 0, err.getvalue())
            self.assertEqual(calls, list(self.STEP_NAMES))
            self.assertEqual(
                sum("détecté : reprise automatique" in line for line in logs), 2
            )
            self.assertTrue(any(
                "Points de reprise obsolètes supprimés : 1" in line for line in logs
            ))
            self.assertIsNone(store.get_cycle_checkpoint(9999))
            self.assertEqual(store.list_cycle_checkpoints(), [])
            run = store.last_run()
            self.assertEqual(run["id"], 1)
            self.assertEqual(run["status"], "ok")
            self.assertIsNone(store.get_run(2))

class FrenchSilenceDiagnosticTests(unittest.TestCase):
    def test_silence_counters_and_last_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fr.sqlite")
            client = RouterClient(FRENCH_RESPONSES)
            for run_no in (1, 2, 3):
                run_id = store.start_run(f"test {run_no}")
                res = collect_french_watch(client, store, run_id=run_id)
                by_source = {status["source"]: status for status in res["sources"]}
                self.assertEqual(by_source["ansm"]["silence_cycles"], run_no)
                self.assertEqual(by_source["ansm"]["last_success_at"], "")
                self.assertEqual(by_source["sfemc"]["silence_cycles"], 0)
                self.assertEqual(by_source["sfemc"]["last_success_run"], run_id)
                self.assertTrue(by_source["sfemc"]["last_success_at"])
            health = {row["source"]: row for row in store.list_french_source_health()}
            self.assertEqual(health["ansm"]["silence_cycles"], 3)
            self.assertEqual(health["ansm"]["last_success_run"], None)
            self.assertEqual(health["sfemc"]["silence_cycles"], 0)

    def test_sfetd_has_ansm_google_fallback(self):
        bruit = "".join(
            f"""<item><title>Annonce institutionnelle {i:02d}</title>
            <link>https://news.google.com/rss/articles/bruit-{i}</link>
            <guid>bruit-{i}</guid>
            <pubDate>Wed, 16 Dec 2026 09:00:00 +0100</pubDate>
            <description>Communiqué général.</description></item>"""
            for i in range(99)
        )
        # L'élément pertinent est au rang 100, comme les rangs 46 et 95 observés en réel.
        google_rss = f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><title>Google News</title>
        {bruit}
        <item><title>Migraine menstruelle : la SFETD publie un guide</title>
        <link>https://news.google.com/rss/articles/abc</link><guid>secours-1</guid>
        <pubDate>Wed, 16 Dec 2026 10:00:00 +0100</pubDate>
        <description>Prise en charge de la migraine et de la douleur.</description></item>
        </channel></rss>"""

        class FallbackClient:
            def get_text(self, url, params=None, **kwargs):
                if "news.google.com" in url:
                    return google_rss
                if "sfetd-douleur.org" in url:
                    raise RuntimeError("panne SFETD")
                if "has-sante.fr" in url:
                    return FRENCH_EMPTY_RSS
                if "ansm.sante.fr" in url:
                    return FRENCH_EMPTY_RSS if ("rss" in url or "feed" in url) else "<html><body></body></html>"
                return ""

        for fetcher in (fetch_sfetd, fetch_has, fetch_ansm):
            items, errors = fetcher(FallbackClient())
            self.assertEqual(errors, [])
            self.assertEqual(len(items), 1)
            self.assertIn("secours:Google News RSS", items[0]["tags"])
            self.assertIn("Migraine", items[0]["title"])

        class FailFallbackClient:
            def get_text(self, url, params=None, **kwargs):
                if "news.google.com" in url:
                    raise RuntimeError("repli indisponible")
                if "sfetd-douleur.org" in url:
                    return FRENCH_EMPTY_RSS
                return ""

        items, errors = fetch_sfetd(FailFallbackClient())
        self.assertEqual(items, [])
        self.assertEqual(errors, [])

        class BothFailClient:
            def get_text(self, url, params=None, **kwargs):
                if "sfetd-douleur.org" in url or "news.google.com" in url:
                    raise RuntimeError("panne")
                return ""

        items, errors = fetch_sfetd(BothFailClient())
        self.assertEqual(items, [])
        self.assertTrue(errors)

    def test_diagnose_sources_distinguishes_causes(self):
        healthy = RouterClient(FRENCH_RESPONSES)
        ok = diagnose_source("sfetd", healthy)
        self.assertEqual(ok["statut"], "ok")
        self.assertTrue(ok["joignable"])
        self.assertGreater(ok["elements"], 0)
        empty = diagnose_source("ansm", healthy)
        self.assertEqual(empty["statut"], "aucun_element_pertinent")
        self.assertTrue(empty["joignable"])
        self.assertEqual(empty["elements"], 0)
        down = diagnose_source("sfemc", RouterClient(fail=True))
        self.assertEqual(down["statut"], "panne")
        self.assertFalse(down["joignable"])

        class EmptyEndoClient:
            def get_text(self, url, params=None, **kwargs):
                if "news.google.com" in url:
                    return FRENCH_EMPTY_RSS
                if "endofrance.org" in url:
                    return "<html><body></body></html>"
                return ""

        suspect = diagnose_source("endofrance", EmptyEndoClient())
        self.assertEqual(suspect["statut"], "structure_suspecte")
        self.assertTrue(suspect["joignable"])
        results = diagnose_sources(healthy, sources=["sfetd", "ansm"])
        self.assertEqual([item["source"] for item in results], ["sfetd", "ansm"])
        with self.assertRaises(ValueError):
            diagnose_source("inconnue", healthy)

    def test_diagnose_theses_fr_source(self):
        ok = diagnose_source("theses_fr", RouterClient(FRENCH_RESPONSES))
        self.assertEqual(ok["statut"], "ok")
        self.assertEqual(ok["elements"], 3)
        empty_client = RouterClient({
            "theses.fr/api/v1/theses/recherche": json.dumps({"totalHits": 0, "theses": []})
        })
        empty = diagnose_source("theses_fr", empty_client)
        self.assertEqual(empty["statut"], "aucun_element_pertinent")
        self.assertTrue(empty["joignable"])
        down = diagnose_source("theses_fr", RouterClient(fail=True))
        self.assertEqual(down["statut"], "panne")
        self.assertFalse(down["joignable"])

    def test_report_shows_silence_and_last_success_columns(self):
        french_status = [
            {
                "source": "ansm", "label": "ANSM", "ok": True, "state": "vide", "items": 0,
                "errors": [], "silence_cycles": 4, "last_success_at": "", "last_success_run": None,
            },
            {
                "source": "sfetd", "label": "SFETD", "ok": True, "state": "ancien", "items": 2,
                "recents": 0, "anciens": 2, "sans_date": 0,
                "dernier_element": "2021-12-08", "dernier_element_recent": "",
                "errors": [], "silence_cycles": 3, "last_success_at": "", "last_success_run": None,
            },
            {
                "source": "lavoix", "label": "La Voix des Migraineux", "ok": True,
                "state": "sans_date", "items": 1, "recents": 0, "anciens": 0, "sans_date": 1,
                "dernier_element": "", "dernier_element_recent": "",
                "errors": [], "silence_cycles": 2, "last_success_at": "", "last_success_run": None,
            },
            {
                "source": "sfemc", "label": "SFEMC", "ok": True, "state": "ok", "items": 1,
                "recents": 1, "anciens": 0, "sans_date": 0,
                "dernier_element": "2026-12-16", "dernier_element_recent": "2026-12-16",
                "errors": [], "silence_cycles": 0,
                "last_success_at": "2026-12-17T10:00:00+00:00", "last_success_run": 5,
            },
        ]
        report = build_report(
            "Sujet", ["q"], [], [], [], [], {}, french_status=french_status, today=date(2026, 12, 16)
        )
        self.assertIn("Seuil de fraîcheur : 365 jours", report)
        self.assertIn(
            "| Source | État | Éléments lus | Récents | Anciens | Sans date | Silence (cycles) "
            "| Dernier élément récent | Dernier succès | Erreurs |",
            report,
        )
        self.assertIn("| ANSM | vide | 0 | — | — | — | 4 | — | — | — |", report)
        self.assertIn("| SFETD | ancien | 2 | 0 | 2 | 0 | 3 | — | — | — |", report)
        self.assertIn("| SFEMC | ok | 1 | 1 | 0 | 0 | 0 | 2026-12-16 | 2026-12-17 | — |", report)
        self.assertIn("Sources joignables sans élément migraine pertinent ce cycle : ANSM", report)
        self.assertIn("Sources joignables mais contenu ancien", report)
        self.assertIn("SFETD", report)
        self.assertIn("Sources joignables mais contenu sans date", report)
        self.assertNotIn("None", report)
        brief = build_cycle_brief(
            run_id=5, run_started_at="", pubs=[], trials=[], discoveries=[],
            verifications=[], test_result={}, neon_result={}, neon_queries=[],
            evaluated_deadlines=[], priority_actions=[], actions_registry=[],
            french_items=[], french_status=french_status,
        )
        french_line = next(line for line in brief["changed"] if "Veille française" in line)
        self.assertIn("1 au contenu ancien", french_line)
        self.assertIn("1 sans date", french_line)

    def test_fraicheur_classifies_items_and_respects_threshold(self):
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        items = [
            {"published_at": "2026-12-16"},
            {"published_at": "2025-12-17"},
            {"published_at": "2025-12-16"},
            {"published_at": "2021-12-10"},
            {"published_at": ""},
        ]
        result = evaluer_fraicheur(items, now=now)
        self.assertEqual(result["elements_recents"], 2)
        self.assertEqual(result["elements_anciens"], 2)
        self.assertEqual(result["elements_sans_date"], 1)
        self.assertEqual(result["dernier_element"], "2026-12-16")
        self.assertEqual(result["dernier_element_recent"], "2026-12-16")
        self.assertEqual(result["age_jours"], 1)
        self.assertEqual(result["seuil_jours"], 365)
        self.assertEqual(result["fraicheur"], "recente")
        strict = evaluer_fraicheur(items, now=now, max_age_days=30)
        self.assertEqual(strict["elements_recents"], 1)
        self.assertEqual(strict["elements_anciens"], 3)
        self.assertEqual(strict["seuil_jours"], 30)
        old_only = evaluer_fraicheur([{"published_at": "2021-12-10"}], now=now)
        self.assertEqual(old_only["fraicheur"], "ancienne")
        self.assertEqual(old_only["dernier_element_recent"], "")
        self.assertGreater(old_only["age_jours"], 1800)
        undated = evaluer_fraicheur([{"published_at": ""}], now=now)
        self.assertEqual(undated["fraicheur"], "sans_date")
        self.assertIsNone(undated["age_jours"])
        self.assertEqual(evaluer_fraicheur([], now=now)["fraicheur"], "aucune")
        with self.assertRaises(ValueError):
            evaluer_fraicheur(items, now=now, max_age_days=0)

    def test_freshness_only_recent_resets_silence(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fresh.sqlite")
            old_status = {
                "source": "sfetd", "label": "SFETD", "ok": True, "state": "ancien",
                "items": 2, "recents": 0, "anciens": 2, "sans_date": 0,
                "dernier_element": "2021-12-08", "dernier_element_recent": "", "errors": [],
            }
            store.update_french_source_health([old_status], run_id=1, now="2026-12-15T10:00:00+00:00")
            row = {r["source"]: r for r in store.list_french_source_health()}["sfetd"]
            self.assertEqual(row["silence_cycles"], 1)
            self.assertEqual(row["last_state"], "ancien")
            self.assertIsNone(row["last_success_run"])
            self.assertEqual(row["last_success_at"], "")
            self.assertEqual(row["last_items_recent"], 0)
            self.assertEqual(row["last_items_old"], 2)
            self.assertEqual(row["last_item_date"], "2021-12-08")
            self.assertEqual(row["last_recent_item_date"], "")
            store.update_french_source_health([old_status], run_id=2, now="2026-12-15T16:00:00+00:00")
            row = {r["source"]: r for r in store.list_french_source_health()}["sfetd"]
            self.assertEqual(row["silence_cycles"], 2)
            recent_status = dict(
                old_status, state="ok", recents=1, anciens=1,
                dernier_element="2026-12-16", dernier_element_recent="2026-12-16",
            )
            store.update_french_source_health(
                [recent_status], run_id=3, now="2026-12-16T12:00:00+00:00"
            )
            row = {r["source"]: r for r in store.list_french_source_health()}["sfetd"]
            self.assertEqual(row["silence_cycles"], 0)
            self.assertEqual(row["last_success_run"], 3)
            self.assertEqual(row["last_success_at"], "2026-12-16T12:00:00+00:00")
            self.assertEqual(row["last_recent_item_date"], "2026-12-16")
            self.assertEqual(row["last_items_recent"], 1)
            self.assertEqual(row["last_items_old"], 1)
            store.update_french_source_health(
                [recent_status], run_id=3, now="2026-12-16T12:00:00+00:00"
            )
            row = {r["source"]: r for r in store.list_french_source_health()}["sfetd"]
            self.assertEqual(row["silence_cycles"], 0)
            store.update_french_source_health(
                [old_status], run_id=4, now="2026-12-17T12:00:00+00:00"
            )
            row = {r["source"]: r for r in store.list_french_source_health()}["sfetd"]
            self.assertEqual(row["silence_cycles"], 1)
            self.assertEqual(row["last_state"], "ancien")
            self.assertEqual(row["last_success_run"], 3)
            self.assertEqual(row["last_success_at"], "2026-12-16T12:00:00+00:00")
            self.assertEqual(row["last_recent_item_date"], "2026-12-16")
            undated_status = {
                "source": "sfetd", "label": "SFETD", "ok": True, "state": "sans_date",
                "items": 1, "recents": 0, "anciens": 0, "sans_date": 1,
                "dernier_element": "", "dernier_element_recent": "", "errors": [],
            }
            store.update_french_source_health(
                [undated_status], run_id=5, now="2026-12-17T18:00:00+00:00"
            )
            row = {r["source"]: r for r in store.list_french_source_health()}["sfetd"]
            self.assertEqual(row["silence_cycles"], 2)
            self.assertEqual(row["last_state"], "sans_date")
            self.assertEqual(row["last_items_undated"], 1)
            self.assertEqual(row["last_success_run"], 3)
            store.update_french_source_health(
                [{"source": "legacy", "label": "Legacy", "ok": True, "items": 3, "state": "ok"}],
                run_id=6, now="2026-12-17T20:00:00+00:00",
            )
            legacy = {
                r["source"]: r for r in store.list_french_source_health()
            }["legacy"]
            self.assertEqual(legacy["silence_cycles"], 1)
            self.assertEqual(legacy["last_state"], "ok")
            self.assertEqual(legacy["last_items_recent"], 0)
            self.assertEqual(legacy["last_success_at"], "")
            self.assertIsNone(legacy["last_success_run"])

    def test_collect_marks_old_and_undated_sources(self):
        overrides = dict(FRENCH_RESPONSES)
        overrides["sfemc.fr/feed"] = FRENCH_OLD_RSS
        overrides["lavoixdesmigraineux.fr/feed"] = FRENCH_UNDATED_RSS
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "collect.sqlite")
            run_id = store.start_run("test")
            res = collect_french_watch(RouterClient(overrides), store, run_id=run_id, now=now)
            by_source = {status["source"]: status for status in res["sources"]}
            self.assertEqual(by_source["sfemc"]["state"], "ancien")
            self.assertEqual(by_source["sfemc"]["fraicheur"], "ancienne")
            self.assertEqual(by_source["sfemc"]["recents"], 0)
            self.assertEqual(by_source["sfemc"]["anciens"], 1)
            self.assertEqual(by_source["sfemc"]["dernier_element"], "2021-12-10")
            self.assertEqual(by_source["sfemc"]["dernier_element_recent"], "")
            self.assertEqual(by_source["sfemc"]["silence_cycles"], 1)
            self.assertEqual(by_source["sfemc"]["last_success_at"], "")
            self.assertIsNone(by_source["sfemc"]["last_success_run"])
            self.assertEqual(by_source["lavoix"]["state"], "sans_date")
            self.assertEqual(by_source["lavoix"]["fraicheur"], "sans_date")
            self.assertEqual(by_source["lavoix"]["sans_date"], 1)
            self.assertEqual(by_source["lavoix"]["silence_cycles"], 1)
            self.assertEqual(by_source["sfetd"]["state"], "ok")
            self.assertGreaterEqual(by_source["sfetd"]["recents"], 1)
            self.assertEqual(by_source["sfetd"]["silence_cycles"], 0)
            self.assertEqual(by_source["sfetd"]["last_success_run"], run_id)
            self.assertTrue(by_source["sfetd"]["dernier_element_recent"])
            self.assertGreaterEqual(res["summary"]["sources_contenu_ancien"], 1)
            self.assertGreaterEqual(res["summary"]["sources_sans_date"], 1)
            health = {row["source"]: row for row in store.list_french_source_health()}
            self.assertEqual(health["sfemc"]["last_state"], "ancien")
            self.assertEqual(health["sfemc"]["last_items_old"], 1)
            self.assertEqual(health["sfemc"]["last_success_at"], "")
            self.assertEqual(health["lavoix"]["last_state"], "sans_date")
            self.assertEqual(health["lavoix"]["last_items_undated"], 1)

    def test_diagnose_reports_freshness_and_records_history(self):
        overrides = dict(FRENCH_RESPONSES)
        overrides["sfemc.fr/feed"] = FRENCH_OLD_RSS
        overrides["lavoixdesmigraineux.fr/feed"] = FRENCH_UNDATED_RSS
        client = RouterClient(overrides)
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        fresh = diagnose_source("sfetd", client, now=now)
        self.assertEqual(fresh["statut"], "ok")
        self.assertEqual(fresh["fraicheur"], "recente")
        self.assertGreaterEqual(fresh["elements_recents"], 1)
        self.assertEqual(fresh["seuil_jours"], 365)
        self.assertEqual(fresh["alerte"], "")
        old = diagnose_source("sfemc", client, now=now)
        self.assertEqual(old["statut"], "ok")
        self.assertEqual(old["fraicheur"], "ancienne")
        self.assertEqual(old["elements_recents"], 0)
        self.assertEqual(old["elements_anciens"], 1)
        self.assertEqual(old["dernier_element"], "2021-12-10")
        self.assertEqual(old["dernier_element_recent"], "")
        self.assertIn("contenu ancien", old["alerte"])
        self.assertIn("ancien(s)", old["detail"])
        undated = diagnose_source("lavoix", client, now=now)
        self.assertEqual(undated["fraicheur"], "sans_date")
        self.assertEqual(undated["elements_sans_date"], 1)
        self.assertIn("sans date", undated["alerte"])
        later = diagnose_source("sfetd", client, now=datetime(2027, 12, 17, tzinfo=timezone.utc))
        self.assertEqual(later["fraicheur"], "ancienne")
        with self.assertRaises(ValueError):
            diagnose_source("sfetd", client, now=now, max_age_days=0)
        results = diagnose_sources(client, sources=["sfetd", "sfemc", "lavoix"], now=now)
        self.assertEqual([item["source"] for item in results], ["sfetd", "sfemc", "lavoix"])
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "diag.sqlite")
            saved = store.record_source_diagnostics(
                results, checked_at="2026-12-17T12:00:00+00:00"
            )
            self.assertEqual(saved, 3)
            rows = store.list_source_diagnostics(limit=10)
            self.assertEqual(len(rows), 3)
            by_source = {row["source"]: row for row in rows}
            self.assertEqual(by_source["sfemc"]["elements_anciens"], 1)
            self.assertIn("contenu ancien", by_source["sfemc"]["alerte"])
            self.assertTrue(by_source["sfetd"]["joignable"])
            self.assertEqual(by_source["sfemc"]["seuil_jours"], 365)
            self.assertEqual(by_source["sfemc"]["fraicheur"], "ancienne")
            self.assertEqual(by_source["sfemc"]["reference"], "2026-12-17")
            self.assertEqual(by_source["sfetd"]["fraicheur"], "recente")
            only = store.list_source_diagnostics(sources=["sfemc"])
            self.assertEqual([row["source"] for row in only], ["sfemc"])
            store.record_source_diagnostics(
                [results[0]], checked_at="2026-12-18T12:00:00+00:00"
            )
            latest = store.list_source_diagnostics(limit=1)
            self.assertEqual(latest[0]["checked_at"], "2026-12-18T12:00:00+00:00")
            self.assertEqual(store.list_source_diagnostics(sources=["sfetd"])[0]["source"], "sfetd")

    def test_cli_diagnostic_sources_history_and_flags(self):
        import swarm  # noqa: PLC0415

        overrides = dict(FRENCH_RESPONSES)
        overrides["sfemc.fr/feed"] = FRENCH_OLD_RSS
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli.sqlite")
            client = RouterClient(overrides)
            from swarm_app import french_watch  # noqa: PLC0415

            real_evaluer = french_watch.evaluer_fraicheur
            fixed_now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)

            def frozen_evaluer(items, now=None, max_age_days=None):
                return real_evaluer(items, now=now or fixed_now, max_age_days=max_age_days)

            out = io.StringIO()
            with patch.object(swarm, "HttpClient", lambda force_refresh=False: client), \
                    patch.object(swarm, "Store", lambda: store), \
                    patch.object(french_watch, "evaluer_fraicheur", frozen_evaluer), \
                    patch("sys.stdout", out):
                code = swarm.main([
                    "diagnostic-sources", "--source", "sfetd", "--sans-historique",
                    "--jours-fraicheur", "365",
                ])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["resume"], {"ok": 1})
            self.assertEqual(payload["fraicheur"], {"recente": 1})
            self.assertTrue(payload["historique"]["desactive"])
            self.assertEqual(store.list_source_diagnostics(), [])
            out = io.StringIO()
            with patch.object(swarm, "HttpClient", lambda force_refresh=False: client), \
                    patch.object(swarm, "Store", lambda: store), \
                    patch.object(french_watch, "evaluer_fraicheur", frozen_evaluer), \
                    patch("sys.stdout", out):
                code = swarm.main([
                    "diagnostic-sources", "--source", "sfetd", "--source", "sfemc",
                ])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["historique"]["enregistre"], 2)
            self.assertEqual(len(store.list_source_diagnostics()), 2)
            out = io.StringIO()
            with patch.object(swarm, "Store", lambda: store), \
                    patch.object(french_watch, "evaluer_fraicheur", frozen_evaluer), \
                    patch("sys.stdout", out):
                code = swarm.main([
                    "diagnostic-sources", "--historique", "--source", "sfemc", "--limite", "5",
                ])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(len(payload["historique"]), 1)
            self.assertEqual(payload["historique"][0]["source"], "sfemc")
            self.assertEqual(payload["historique"][0]["elements_anciens"], 1)
            self.assertEqual(payload["historique"][0]["fraicheur"], "ancienne")
            self.assertEqual(payload["historique"][0]["reference"], "2026-12-17")
            out = io.StringIO()
            with patch.object(swarm, "Store", lambda: store), patch("sys.stdout", out):
                code = swarm.main(["diagnostic-sources", "--historique", "--limite", "0"])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["limite"], 1)
            self.assertEqual(len(payload["historique"]), 1)

    def test_store_migrates_schema_one_to_freshness_and_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "old.sqlite"
            conn = sqlite3.connect(str(db))
            conn.executescript(
                "CREATE TABLE french_source_health ("
                "source TEXT PRIMARY KEY, label TEXT DEFAULT '', last_run_id INTEGER, "
                "last_run_at TEXT DEFAULT '', last_state TEXT DEFAULT '', last_items INTEGER DEFAULT 0, "
                "last_error TEXT DEFAULT '', last_success_run INTEGER, last_success_at TEXT DEFAULT '', "
                "silence_cycles INTEGER DEFAULT 0, error_cycles INTEGER DEFAULT 0);"
                "PRAGMA user_version = 1;"
            )
            conn.execute(
                "INSERT INTO french_source_health (source, label, last_run_id, last_state, last_items, "
                "last_success_run, last_success_at, silence_cycles) "
                "VALUES ('sfetd', 'SFETD', 12, 'ok', 2, 12, '2026-12-16T10:00:00+00:00', 12)"
            )
            conn.commit()
            conn.close()
            store = Store(db)
            conn = sqlite3.connect(str(db))
            columns = {row[1] for row in conn.execute("PRAGMA table_info(french_source_health)")}
            diagnostic_columns = {
                row[1] for row in conn.execute("PRAGMA table_info(source_diagnostics)")
            }
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            conn.close()
            self.assertEqual(version, SCHEMA_VERSION)
            self.assertEqual(SCHEMA_VERSION, 7)
            self.assertIn("cycle_checkpoints", tables)
            self.assertIn("review_items", tables)
            self.assertIn("pistes", tables)
            self.assertIn("app_state", tables)
            for table in (
                "evidence_links", "merge_candidates", "reading_sheets", "event_alerts",
                "review_decisions", "qualification_rules", "search_log", "fulltext_reviews",
            ):
                self.assertIn(table, tables)
            for column in (
                "last_items_recent", "last_items_old", "last_items_undated",
                "last_item_date", "last_recent_item_date",
            ):
                self.assertIn(column, columns)
            self.assertIn("fraicheur", diagnostic_columns)
            self.assertIn("reference", diagnostic_columns)
            self.assertIn("source_diagnostics", tables)
            row = {r["source"]: r for r in store.list_french_source_health()}["sfetd"]
            self.assertEqual(row["last_run_id"], 12)
            self.assertEqual(row["silence_cycles"], 12)
            self.assertEqual(row["last_items_recent"], 0)
            self.assertEqual(row["last_recent_item_date"], "")
            self.assertIsNone(row["last_success_run"])
            self.assertEqual(row["last_success_at"], "")

    def test_health_alerts_old_and_undated_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "health_fresh.sqlite")
            report = Path(tmp) / "RAPPORT_ESSAIM.md"
            report.write_text("# Rapport\n", encoding="utf-8")
            now = datetime(2026, 12, 17, 20, 0, tzinfo=timezone.utc)
            old_status = {
                "source": "has", "label": "HAS", "ok": True, "state": "ancien",
                "items": 2, "recents": 0, "anciens": 2, "sans_date": 0,
                "dernier_element": "2025-04-11", "dernier_element_recent": "", "errors": [],
            }
            undated_status = {
                "source": "lavoix", "label": "La Voix des Migraineux", "ok": True,
                "state": "sans_date", "items": 1, "recents": 0, "anciens": 0, "sans_date": 1,
                "dernier_element": "", "dernier_element_recent": "", "errors": [],
            }
            fresh_status = {
                "source": "ansm", "label": "ANSM", "ok": True, "state": "ok",
                "items": 1, "recents": 1, "anciens": 0, "sans_date": 0,
                "dernier_element": "2026-12-17", "dernier_element_recent": "2026-12-17",
                "errors": [],
            }
            for rid in (1, 2, 3):
                store.update_french_source_health(
                    [old_status, undated_status, fresh_status], run_id=rid,
                    now=now.isoformat(timespec="seconds"),
                )
            snap = build_health_snapshot(
                run_id=3,
                run_row={"id": 3, "started_at": "2026-12-17T19:00:00+00:00",
                         "finished_at": "2026-12-17T20:00:00+00:00"},
                results={"scout": {"summary": {"veille_fr_sources": [
                    old_status, undated_status, fresh_status,
                ]}}},
                report_path=report, store=store, now=now,
            )
            alerts = " ".join(snap["alertes"])
            self.assertIn("Sources joignables mais contenu ancien : HAS.", alerts)
            self.assertIn("Sources joignables mais contenu sans date : La Voix des Migraineux.", alerts)
            self.assertNotIn("Sources sans élément", alerts)
            indicators = snap["indicateurs"]
            self.assertEqual(indicators["sources_contenu_ancien"], ["HAS"])
            self.assertEqual(indicators["sources_sans_date"], ["La Voix des Migraineux"])
            self.assertEqual(indicators["sources_dernier_element_recent"], {"ANSM": "2026-12-17"})
            self.assertEqual(indicators["sources_vides"], [])
            prolonged = {item["source"]: item["cycles"] for item in indicators["silences_prolonges"]}
            self.assertEqual(prolonged.get("HAS"), 3)
            self.assertEqual(prolonged.get("La Voix des Migraineux"), 3)
            self.assertNotIn("ANSM", prolonged)
            self.assertEqual(snap["seuils"]["fraicheur_sources_jours"], 365)
