"""Tests internes : Mega prompt, BridgeNeon et requêtes Neon."""
from __future__ import annotations

from tests.base import *  # noqa: F401,F403
from tests.base import _relative_path  # noqa: F401

class MegaPromptTests(unittest.TestCase):
    def test_build_mega_prompt_content_and_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "m.sqlite")
            r1 = store.start_run("cycle 1")
            store.upsert_publication({
                "source": "pubmed",
                "source_id": "PMID777",
                "title": "Menstrual migraine and CGRP",
                "abstract": "Ligne un\nLigne deux de résumé.",
                "journal": "Headache",
                "year": 2026,
                "url": "https://pubmed.ncbi.nlm.nih.gov/777/",
            })
            store.upsert_trial({
                "source": "ctgov",
                "source_id": "NCT888",
                "title": "Menstrual migraine trial",
                "status": "RECRUITING",
                "year": 2026,
                "countries": ["France"],
                "interventions": ["Triptan"],
                "url": "https://clinicaltrials.gov/study/NCT888",
            })
            store.upsert_france_trial({
                "source_id": "NCT999",
                "title": "Migraine France watch",
                "status": "RECRUITING",
                "year": 2026,
                "countries": ["France"],
                "interventions": ["Éducation"],
                "url": "https://clinicaltrials.gov/study/NCT999",
            })
            store.save_discoveries(r1, [{
                "key": "france_trials",
                "title": "Piste France",
                "detail": "Essai actif en France",
                "score": 8.5,
                "evidence": ["NCT888"],
            }])
            store.save_verifications(r1, [
                {"target": "c1", "kind": "claim", "status": "confirme", "detail": "Chiffre vérifié", "source": "PMC1"},
                {"target": "c2", "kind": "claim", "status": "introuvable", "detail": "Motif absent", "source": "PMC2"},
                {"target": "https://ok.example", "kind": "link", "status": "ok", "detail": "HTTP 200", "source": "DOC.md"},
            ])
            store.save_neon_run({
                "run_id": r1,
                "started_at": "2020-01-01T00:00:00+00:00",
                "status": "ok",
                "model": "Neon",
                "thinking_level": "Élevé",
                "answer": "Analyse précédente du cycle 1.",
            })

            template = "# MODELE PERMANENT\nConsignes strictes à conserver intactes."
            digest = build_digest(store, run_id=r1)
            prompt = build_mega_prompt(template, digest, generated_at="2026-12-16 20:00 UTC")
            self.assertIn(template, prompt)
            self.assertIn("# DONNÉES DU CYCLE — 2026-12-16 20:00 UTC", prompt)
            self.assertIn("PMID777", prompt)
            self.assertIn("NCT888", prompt)
            self.assertIn("NCT999", prompt)
            self.assertIn("Analyse précédente du cycle 1.", prompt)
            self.assertNotIn("Ligne un\nLigne deux", prompt)

            big_digest = "Donnée de recherche importante. " * 2500
            truncated = build_mega_prompt(template, big_digest, generated_at="2026-12-16 20:00 UTC")
            self.assertLessEqual(len(truncated), config.NEON_MAX_PROMPT_CHARS)
            self.assertTrue(truncated.startswith(template))
            self.assertIn("(données tronquées à ", truncated)

    def test_relative_path_for_project_outputs(self):
        self.assertEqual(_relative_path(config.TOOL_DIR / "output" / "neon" / "x.md"), "output/neon/x.md")
        self.assertEqual(_relative_path(""), "")

    def test_load_prompt_template_validation_and_default_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(NeonError):
                load_prompt_template(Path(tmp) / "inexistant.md")
            empty = Path(tmp) / "vide.md"
            empty.write_text("   \n", encoding="utf-8")
            with self.assertRaises(NeonError):
                load_prompt_template(empty)
        content = load_prompt_template()
        reference = load_benchmark_reference()
        self.assertNotIn("Bases françaises à mobiliser", content)
        self.assertNotIn("Garde-fous pour « Ma fiche", reference)
        self.assertNotIn("## Comment utiliser ce résumé", reference)
        self.assertLess(len(content) + len(reference), 17200)
        for heading in (
            "## 1. Ce qui est nouveau",
            "## 2. Découvertes proposées",
            "## 3. Requêtes et vérifications à lancer",
            "## 4. Opportunités de financement et partenaires",
            "## 5. Actions prioritaires (7 jours / 30 jours)",
            "## 6. Limites",
        ):
            self.assertIn(heading, content)
        self.assertIn("requetes_collecte", content)
        self.assertIn("RÉFÉRENCE — Benchmark des outils et bases françaises", content)

    def test_benchmark_reference_loaded_and_injected_each_cycle(self):
        reference = load_benchmark_reference()
        for expected in (
            "ComPaRe", "FRAMIG", "E3N / E4N", "Constances", "NutriNet-Santé",
            "SNDS / Open Medic", "eDOL-CephaMig", "MIG-ESND",
            "Calendrier La Voix des Migraineux", "Agenda SFEMC", "Apo Migraine",
            "Migraine Buddy", "ID-Migraine", "HIT-6", "MIDAS", "MMAT",
            "J−2/J+3", "My-LIFE", "à reconfirmer",
        ):
            self.assertIn(expected, reference)
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "ref.sqlite")
            prompt = build_current_mega_prompt(store)
            self.assertIn("# RÉFÉRENCE — Benchmark des outils et bases françaises", prompt)
            self.assertIn("ComPaRe", prompt)
            self.assertIn("Calendrier La Voix des Migraineux", prompt)
            self.assertIn("# DONNÉES DU CYCLE", prompt)
            self.assertLess(prompt.index("# RÉFÉRENCE"), prompt.index("# DONNÉES DU CYCLE"))
            self.assertLessEqual(len(prompt), config.NEON_MAX_PROMPT_CHARS)

            template = "# Modèle\nConsignes."
            big_digest = "Donnée de recherche importante. " * 2500
            truncated = build_mega_prompt(template, big_digest, reference=reference)
            self.assertLessEqual(len(truncated), config.NEON_MAX_PROMPT_CHARS)
            self.assertTrue(truncated.startswith(template))
            self.assertIn("ComPaRe", truncated)
            self.assertIn("My-LIFE", truncated)
            self.assertIn("(données tronquées à ", truncated)

            missing = Path(tmp) / "absent.md"
            with self.assertRaises(NeonError):
                load_benchmark_reference(missing)
            with self.assertRaises(NeonError):
                build_current_mega_prompt(store, reference_path=missing)
            with self.assertRaises(NeonError):
                build_mega_prompt("x" * 80, "digest", reference="y" * 80, max_chars=120)

class BridgeNeonClientTests(unittest.TestCase):
    def test_payload_and_inline_text_extraction(self):
        captured = {}
        payload_path_holder = {}

        def fake_runner(cmd, timeout_s):
            idx = cmd.index("--payload-file")
            pfile = Path(cmd[idx + 1])
            payload_path_holder["path"] = pfile
            captured["payload"] = json.loads(pfile.read_text(encoding="utf-8"))
            captured["cmd"] = cmd
            captured["timeout_s"] = timeout_s
            stdout = (
                'INFO BridgeNeon prêt\n'
                '{"ok": true, "model": "Neon", "thinkingLevel": "Élevé", '
                '"inline_text": "Réponse Neon directe", "session": "sess-1"}'
            )
            return 0, stdout, ""

        client = BridgeNeonClient(
            python_exe="python-simule",
            script="neon-simule.py",
            workspace="/ws/test",
            runner=fake_runner,
            sleep_fn=lambda _: None,
        )
        res = client.complete("Prompt de test")
        self.assertTrue(res["ok"])
        self.assertEqual(res["answer"], "Réponse Neon directe")
        self.assertEqual(res["attempts"], 1)
        self.assertEqual(res["session"], "sess-1")
        self.assertFalse(payload_path_holder["path"].exists())

        payload = captured["payload"]
        self.assertEqual(payload["task"], "Prompt de test")
        self.assertEqual(payload["workspace_dir"], "/ws/test")
        self.assertEqual(payload["mode"], "answer")
        self.assertTrue(payload["ephemeral"])
        self.assertEqual(payload["model"], "Neon")
        self.assertEqual(payload["thinking_level"], "Élevé")
        self.assertFalse(payload["tldr_only"])
        self.assertTrue(payload["new_chat"])

    def test_fallback_to_output_file_when_truncated(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "full_answer.md"
            out_file.write_text("Texte intégral lu depuis output_file.", encoding="utf-8")

            def fake_runner(cmd, timeout_s):
                data = {
                    "ok": True,
                    "model": "Neon",
                    "thinkingLevel": "high",
                    "inline_text": "Extrait tronqué...",
                    "truncated": True,
                    "output_file": str(out_file),
                }
                return 0, json.dumps(data), ""

            client = BridgeNeonClient(runner=fake_runner, sleep_fn=lambda _: None)
            res = client.complete("Prompt")
            self.assertTrue(res["ok"])
            self.assertEqual(res["answer"], "Texte intégral lu depuis output_file.")

    def test_retry_then_success(self):
        calls = {"n": 0}
        sleeps = []

        def fake_runner(cmd, timeout_s):
            calls["n"] += 1
            if calls["n"] == 1:
                return 1, "", "erreur temporaire"
            return 0, json.dumps({
                "ok": True,
                "model": "Neon",
                "thinkingLevel": "eleve",
                "inline_text": "Succès au 2e essai",
            }), ""

        client = BridgeNeonClient(runner=fake_runner, sleep_fn=sleeps.append, retries=3, retry_delay=5.0)
        res = client.complete("Prompt")
        self.assertTrue(res["ok"])
        self.assertEqual(res["attempts"], 2)
        self.assertEqual(sleeps, [5.0])
        self.assertEqual(res["answer"], "Succès au 2e essai")

    def test_total_failure_returns_error_and_stops_sleeping(self):
        sleeps = []

        def fake_runner(cmd, timeout_s):
            return 1, "", "bridge indisponible"

        client = BridgeNeonClient(runner=fake_runner, sleep_fn=sleeps.append, retries=3, retry_delay=5.0)
        res = client.complete("Prompt")
        self.assertFalse(res["ok"])
        self.assertEqual(res["attempts"], 3)
        self.assertEqual(sleeps, [5.0, 5.0])
        self.assertIn("bridge indisponible", res["error"])

    def test_unexpected_model_fails(self):
        def fake_runner(cmd, timeout_s):
            return 0, json.dumps({
                "ok": True,
                "model": "Flash",
                "thinkingLevel": "Élevé",
                "inline_text": "Réponse",
            }), ""

        client = BridgeNeonClient(runner=fake_runner, sleep_fn=lambda _: None, retries=1)
        res = client.complete("Prompt")
        self.assertFalse(res["ok"])
        self.assertIn("Flash", res["error"])

class NeonAgentAndStoreTests(unittest.TestCase):
    def test_neon_agent_success_and_second_cycle_continuity(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompt_file = Path(tmp) / "PROMPT_MEGA.md"
            prompt_file.write_text("# Méga prompt test\nConsignes.", encoding="utf-8")
            neon_out = Path(tmp) / "neon_out"
            neon_latest = Path(tmp) / "latest" / "neon_analysis.json"
            seen_prompts = []

            class FakeNeon:
                model = "Neon"
                thinking_level = "Élevé"

                def complete(self, prompt):
                    seen_prompts.append(prompt)
                    idx = len(seen_prompts)
                    answer = (
                        f"## 1. Ce qui est nouveau\nAnalyse cycle {idx}.\n\n"
                        "## 2. Découvertes proposées\n- **Note 8/10 — Test** : détail.\n\n"
                        "## 3. Requêtes et vérifications à lancer\n- Vérifier.\n\n"
                        "## 4. Opportunités de financement et partenaires\nTexte.\n\n"
                        "## 5. Actions prioritaires (7 jours / 30 jours)\n**À 7 jours**\n- Action test.\n\n"
                        "## 6. Limites\nTexte."
                    )
                    return {
                        "ok": True,
                        "answer": answer,
                        "model": "Neon",
                        "thinking_level": "Élevé",
                        "error": "",
                        "attempts": 1,
                        "elapsed_s": 1.2,
                        "session": f"s{idx}",
                    }

            ctx, store = make_ctx(
                tmp,
                run_neon=True,
                neon_client=FakeNeon(),
                prompt_path=prompt_file,
                neon_output_dir=neon_out,
                neon_latest_path=neon_latest,
            )
            res1 = NeonAgent().run(ctx)
            self.assertTrue(res1["ok"])
            self.assertEqual(res1["status"], "ok")
            self.assertTrue(Path(res1["prompt_path"]).exists())
            self.assertTrue(Path(res1["answer_path"]).exists())
            self.assertTrue(neon_latest.exists())
            self.assertEqual(store.last_neon_run(ok_only=True)["status"], "ok")
            self.assertTrue(store.last_neon_answer().startswith("## 1. Ce qui est nouveau\nAnalyse cycle 1."))

            res2 = NeonAgent().run(ctx)
            self.assertTrue(res2["ok"])
            self.assertEqual(len(seen_prompts), 2)
            self.assertIn("Analyse cycle 1.", seen_prompts[1])
            self.assertTrue(store.last_neon_answer().startswith("## 1. Ce qui est nouveau\nAnalyse cycle 2."))

    def test_neon_agent_rejects_unparseable_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompt_file = Path(tmp) / "PROMPT_MEGA.md"
            prompt_file.write_text("# Méga prompt test", encoding="utf-8")

            class RefusalNeon:
                model = "Neon"
                thinking_level = "Élevé"

                def complete(self, prompt):
                    return {
                        "ok": True,
                        "answer": "Je ne suis pas programmé pour faire ce type de chose.",
                        "model": "Neon",
                        "thinking_level": "Élevé",
                        "error": "",
                        "attempts": 1,
                        "elapsed_s": 0.5,
                        "session": "s1",
                    }

            ctx, store = make_ctx(
                tmp,
                run_neon=True,
                neon_client=RefusalNeon(),
                prompt_path=prompt_file,
                neon_output_dir=Path(tmp) / "neon_out",
                neon_latest_path=Path(tmp) / "latest" / "neon_analysis.json",
            )
            res = NeonAgent().run(ctx)
            self.assertFalse(res["ok"])
            self.assertEqual(res["status"], "erreur")
            self.assertIn("inexploitable", res["error"])
            self.assertIn("Je ne suis pas programmé", res["error"])
            self.assertEqual(store.last_neon_run()["status"], "erreur")
            self.assertEqual(store.last_neon_answer(), "")

    def test_neon_agent_failure_is_graceful(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompt_file = Path(tmp) / "PROMPT_MEGA.md"
            prompt_file.write_text("# Méga prompt", encoding="utf-8")

            class FailingNeon:
                model = "Neon"
                thinking_level = "Élevé"

                def complete(self, prompt):
                    return {"ok": False, "answer": "", "error": "Navigateur déconnecté", "elapsed_s": 0.4}

            ctx, store = make_ctx(
                tmp,
                run_neon=True,
                neon_client=FailingNeon(),
                prompt_path=prompt_file,
                neon_output_dir=Path(tmp) / "neon_out",
                neon_latest_path=Path(tmp) / "latest.json",
            )
            res = NeonAgent().run(ctx)
            self.assertFalse(res["ok"])
            self.assertEqual(res["status"], "erreur")
            self.assertIn("Navigateur déconnecté", res["error"])
            self.assertEqual(store.last_neon_run()["status"], "erreur")
            self.assertNotIn("None", json.dumps(res["summary"], ensure_ascii=False))

    def test_neon_agent_disabled_with_no_neon(self):
        with tempfile.TemporaryDirectory() as tmp:
            neon_out = Path(tmp) / "neon_out"
            ctx, _ = make_ctx(tmp, run_neon=False, neon_output_dir=neon_out)
            res = NeonAgent().run(ctx)
            self.assertTrue(res["ok"])
            self.assertEqual(res["status"], "ignore")
            self.assertFalse(neon_out.exists())

    def test_store_neon_runs_and_latest_fallbacks(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            r1 = store.start_run("cycle 1")
            store.save_discoveries(r1, [{"key": "k", "title": "T", "detail": "D", "score": 7.0, "evidence": ["P1"]}])
            store.save_verifications(r1, [{"target": "c1", "kind": "claim", "status": "confirme", "detail": "ok", "source": "PMC1"}])
            store.save_neon_run({"run_id": r1, "status": "ok", "model": "Neon", "thinking_level": "Élevé", "answer": "Bon résultat"})
            r2 = store.start_run("cycle 2")
            store.save_neon_run({"run_id": r2, "status": "erreur", "error": "timeout"})

            self.assertEqual(store.last_neon_run()["status"], "erreur")
            self.assertEqual(store.last_neon_run(ok_only=True)["status"], "ok")
            self.assertEqual(store.last_neon_answer(), "Bon résultat")
            self.assertEqual(len(store.latest_discoveries(r2)), 1)
            self.assertEqual(len(store.latest_verifications(r2)), 1)

    def test_synthesizer_and_critic_with_neon_ok_and_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx, store = make_ctx(tmp, out_path=out_path, topic="Migraine", queries=["menstrual migraine"])
            store.upsert_publication({
                "source": "pubmed",
                "source_id": "P1",
                "title": "Menstrual migraine study",
                "year": 2026,
                "url": "https://pubmed.ncbi.nlm.nih.gov/1/",
            })

            ctx.extra["neon"] = {
                "ok": True,
                "status": "ok",
                "model": "Neon",
                "thinking_level": "Élevé",
                "generated_at": "2026-12-16T22:00:00+00:00",
                "prompt_path": "p.md",
                "answer_path": "a.md",
                "error": "",
                "answer": "## 1. Ce qui est nouveau\nUn article pertinent (PMID : P1).",
            }
            synth = SynthesizerAgent().run(ctx)
            ctx.extra["synthesize"] = synth
            critic = CriticAgent().run(ctx)
            self.assertTrue(critic["ok"], critic.get("issues"))
            text = out_path.read_text(encoding="utf-8")
            self.assertIn("## 8. Analyse Neon (mega prompt)", text)
            self.assertIn("## 9. Méthode et limites", text)
            self.assertIn("Un article pertinent", text)
            self.assertIn("### 1. Ce qui est nouveau", text)
            self.assertNotIn("\n## 1. Ce qui est nouveau", text)
            self.assertNotIn("None", text)
            summary = json.loads((Path(tmp) / "run_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["neon"]["status"], "ok")
            self.assertIn("Un article pertinent", summary["neon"]["answer"])

            ctx.extra["neon"] = {
                "ok": False,
                "status": "erreur",
                "model": "Neon",
                "thinking_level": "Élevé",
                "prompt_path": "p.md",
                "answer_path": "",
                "error": "BridgeNeon hors ligne",
                "answer": "",
            }
            synth2 = SynthesizerAgent().run(ctx)
            ctx.extra["synthesize"] = synth2
            critic2 = CriticAgent().run(ctx)
            self.assertTrue(critic2["ok"], critic2.get("issues"))
            text2 = out_path.read_text(encoding="utf-8")
            self.assertIn("Analyse Neon indisponible : BridgeNeon hors ligne", text2)
            self.assertNotIn("None", text2)
            summary2 = json.loads((Path(tmp) / "run_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary2["neon"]["status"], "erreur")
            self.assertEqual(summary2["neon"]["answer"], "")

            report_ignored = build_report(
                "Migraine", ["q"], [], [], [], [], {}, version="0.3.0", neon_result={"ok": True, "status": "ignore"}
            )
            self.assertIn("désactivée pour ce cycle", report_ignored)
            self.assertNotIn("None", report_ignored)

    def test_orchestrator_neon_only_and_build_current_mega_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompt_file = Path(tmp) / "PROMPT_MEGA.md"
            prompt_file.write_text("# Méga prompt local\nRègles.", encoding="utf-8")
            store = Store(Path(tmp) / "orch.sqlite")
            prompt_text = build_current_mega_prompt(store, prompt_path=prompt_file)
            self.assertIn("# Méga prompt local", prompt_text)

            class FakeNeon:
                model = "Neon"
                thinking_level = "Élevé"

                def complete(self, prompt):
                    return {
                        "ok": True,
                        "answer": (
                            "## 1. Ce qui est nouveau\nSynthèse Neon seule.\n\n"
                            "## 2. Découvertes proposées\n- **Note 8/10 — Test** : détail.\n\n"
                            "## 3. Requêtes et vérifications à lancer\n- Vérifier.\n\n"
                            "## 4. Opportunités de financement et partenaires\nTexte.\n\n"
                            "## 5. Actions prioritaires (7 jours / 30 jours)\n**À 7 jours**\n- Action test.\n\n"
                            "## 6. Limites\nTexte."
                        ),
                        "model": "Neon",
                        "thinking_level": "Élevé",
                        "error": "",
                        "attempts": 1,
                        "elapsed_s": 0.2,
                        "session": "s1",
                    }

            orch = Orchestrator(store=store, client=FakeClient(), log=lambda *_: None)
            res = orch.neon_only(
                neon_client=FakeNeon(),
                prompt_path=prompt_file,
                neon_output_dir=Path(tmp) / "neon_out",
                neon_latest_path=Path(tmp) / "latest.json",
            )
            self.assertEqual(res["status"], "ok")
            self.assertTrue(res["results"]["neon"]["ok"])

class NeonQueryGuardTests(unittest.TestCase):
    def test_extract_queries_from_section3_and_guardrails(self):
        answer = """## 1. Ce qui est nouveau
Rien de neuf.

## 3. Requêtes et vérifications à lancer
Texte libre.
```json
{"requetes_collecte": [
  "menstrual migraine education",
  "migraine care pathway France",
  "menstrual migraine",
  "https://example.org/x",
  "bad; query",
  "x",
  "LONG_QUERY",
  "menstrual migraine education",
  "query 1",
  "migraine and pregnancy",
  "migraine and menopause",
  "migraine and contraception",
  "migraine and sleep"
]}
```

## 4. Opportunités
Suite.
"""
        answer = answer.replace("LONG_QUERY", "a" * 121)
        parsed = extract_proposed_queries(answer)
        self.assertTrue(parsed["found"])
        self.assertEqual(
            parsed["queries"],
            [
                "menstrual migraine education",
                "migraine care pathway France",
                "migraine and pregnancy",
                "migraine and menopause",
                "migraine and contraception",
            ],
        )
        reasons = [item["reason"] for item in parsed["rejected"]]
        for expected in ("doublon", "lien ou caractère interdit", "trop courte", "trop longue", "exemple générique", "plafond atteint"):
            self.assertIn(expected, reasons)

    def test_extract_requires_block_in_section3(self):
        self.assertEqual(extract_proposed_queries("## 3. Requêtes\n- menstrual migraine education")["queries"], [])
        empty = extract_proposed_queries('## 3. Requêtes\n```json\n{"requetes_collecte": []}\n```')
        self.assertTrue(empty["found"])
        self.assertEqual(empty["queries"], [])
        wrong_section = extract_proposed_queries(
            '## 1. Ce qui est nouveau\n```json\n{"requetes_collecte": ["menstrual migraine education"]}\n```\n## 3. Requêtes\nRien.'
        )
        self.assertEqual(wrong_section["queries"], [])
        no_section_three = extract_proposed_queries(
            '## 1. Ce qui est nouveau\n```json\n{"requetes_collecte": ["menstrual migraine education"]}\n```'
        )
        self.assertEqual(no_section_three["queries"], [])
        self.assertFalse(no_section_three["found"])
        raw = extract_proposed_queries('## 3. Requêtes\n{"requetes_collecte": ["migraine care pathway"]}\n## 4. Suite')
        self.assertEqual(raw["queries"], ["migraine care pathway"])

    def test_validate_query_rejects_bad_values(self):
        self.assertEqual(validate_proposed_query("menstrual migraine education"), ("menstrual migraine education", ""))
        for bad in (None, 123, "", "ab", "a" * 121, "https://x.org", "a;b", "a@b", "query 1", "a...b", "bad\nquery", "bad\tquery"):
            cleaned, reason = validate_proposed_query(bad)
            self.assertEqual(cleaned, "")
            self.assertTrue(reason)

class NeonQueryStoreTests(unittest.TestCase):
    def test_save_pending_and_consume_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            r1 = store.start_run("cycle 1")
            nid = store.save_neon_run({"run_id": r1, "status": "ok", "answer": "x"})
            saved = store.save_neon_queries(nid, r1, ["menstrual migraine education", "migraine care pathway France"])
            self.assertEqual(saved, ["menstrual migraine education", "migraine care pathway France"])
            self.assertEqual(store.save_neon_queries(nid, r1, ["Menstrual migraine education"]), [])
            pending = store.pending_neon_queries()
            self.assertEqual([p["query"] for p in pending], ["menstrual migraine education", "migraine care pathway France"])
            store.mark_neon_queries_used([pending[0]["id"]], r1)
            self.assertEqual([p["query"] for p in store.pending_neon_queries()], ["migraine care pathway France"])
            store.mark_neon_queries_used([pending[1]["id"]], r1)
            self.assertEqual(store.pending_neon_queries(), [])
            # Une requête déjà utilisée ne peut pas revenir dans l'historique.
            self.assertEqual(store.save_neon_queries(nid, r1, ["menstrual migraine education"]), [])

    def test_atomic_claim_and_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            r1 = store.start_run("cycle 1")
            r2 = store.start_run("cycle 2")
            nid = store.save_neon_run({"run_id": r1, "status": "ok", "answer": "x"})
            store.save_neon_queries(nid, r1, ["query alpha", "query beta"])
            claimed1 = store.claim_pending_neon_queries(r1)
            self.assertEqual([item["query"] for item in claimed1], ["query alpha", "query beta"])
            self.assertEqual(store.claim_pending_neon_queries(r2), [])
            store.release_neon_queries([claimed1[0]["id"]], r1)
            claimed2 = store.claim_pending_neon_queries(r2)
            self.assertEqual([item["query"] for item in claimed2], ["query alpha"])
            self.assertEqual(store.claim_pending_neon_queries(r2), [])
            self.assertEqual(store.pending_neon_queries(), [])

    def test_pending_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            r1 = store.start_run("cycle 1")
            nid = store.save_neon_run({"run_id": r1, "status": "ok", "answer": "x"})
            store.save_neon_queries(nid, r1, ["query alpha", "query beta", "query gamma"])
            self.assertEqual(len(store.pending_neon_queries(limit=2)), 2)
            self.assertEqual(store.pending_neon_queries(limit=0), [])

class NeonQuerySelectionTests(unittest.TestCase):
    def test_select_adds_pending_and_consumes_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            r1 = store.start_run("cycle 1")
            nid = store.save_neon_run({"run_id": r1, "status": "ok", "answer": "x"})
            store.save_neon_queries(nid, r1, ["menstrual migraine education", "menstrual migraine", "migraine care pathway France"])
            r2 = store.start_run("cycle 2")
            logs = []
            queries, added, ids = select_neon_queries(store, ["menstrual migraine"], run_id=r1, log_fn=logs.append)
            self.assertEqual(queries, ["menstrual migraine", "menstrual migraine education", "migraine care pathway France"])
            self.assertEqual(added, ["menstrual migraine education", "migraine care pathway France"])
            self.assertEqual(len(ids), 2)
            self.assertTrue(any("réinjectées" in line for line in logs))
            self.assertEqual(store.pending_neon_queries(), [])
            queries2, added2, ids2 = select_neon_queries(store, ["menstrual migraine"], run_id=r2)
            self.assertEqual(queries2, ["menstrual migraine"])
            self.assertEqual(added2, [])
            self.assertEqual(ids2, [])

    def test_select_disabled_leaves_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            r1 = store.start_run("cycle 1")
            nid = store.save_neon_run({"run_id": r1, "status": "ok", "answer": "x"})
            store.save_neon_queries(nid, r1, ["menstrual migraine education"])
            queries, added, ids = select_neon_queries(store, ["menstrual migraine"], run_id=r1, enabled=False)
            self.assertEqual(queries, ["menstrual migraine"])
            self.assertEqual(added, [])
            self.assertEqual(ids, [])
            self.assertEqual(len(store.pending_neon_queries()), 1)

class NeonQueryAgentTests(unittest.TestCase):
    def test_neon_agent_saves_proposed_queries(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompt_file = Path(tmp) / "PROMPT_MEGA.md"
            prompt_file.write_text("# Méga prompt test", encoding="utf-8")
            neon_latest = Path(tmp) / "latest" / "neon_analysis.json"

            class FakeNeon:
                model = "Neon"
                thinking_level = "Élevé"

                def complete(self, prompt):
                    return {
                        "ok": True,
                        "answer": (
                            "## 1. Ce qui est nouveau\nRien.\n\n"
                            "## 2. Découvertes proposées\n- **Note 8/10 — Test** : détail.\n\n"
                            "## 3. Requêtes et vérifications à lancer\n"
                            "```json\n{\"requetes_collecte\": [\"menstrual migraine education\", "
                            "\"migraine care pathway France\", \"https://bad.example\"]}\n```\n\n"
                            "## 4. Opportunités\nSuite.\n\n"
                            "## 5. Actions prioritaires (7 jours / 30 jours)\n**À 7 jours**\n- Action test.\n\n"
                            "## 6. Limites\nTexte."
                        ),
                        "model": "Neon",
                        "thinking_level": "Élevé",
                        "error": "",
                        "attempts": 1,
                        "elapsed_s": 1.0,
                        "session": "s1",
                    }

            ctx, store = make_ctx(
                tmp,
                run_neon=True,
                neon_client=FakeNeon(),
                prompt_path=prompt_file,
                neon_output_dir=Path(tmp) / "neon_out",
                neon_latest_path=neon_latest,
            )
            res = NeonAgent().run(ctx)
            self.assertTrue(res["ok"])
            self.assertEqual(res["proposed_queries"], ["menstrual migraine education", "migraine care pathway France"])
            self.assertEqual(res["summary"]["requetes_proposees"], 2)
            self.assertEqual(res["summary"]["requetes_ignorees"], 1)
            self.assertEqual([p["query"] for p in store.pending_neon_queries()], res["proposed_queries"])
            latest = json.loads(neon_latest.read_text(encoding="utf-8"))
            self.assertEqual(latest["proposed_queries"], res["proposed_queries"])

    def test_orchestrator_injects_and_consumes_queries(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            r1 = store.start_run("cycle 1")
            nid = store.save_neon_run({"run_id": r1, "status": "ok", "answer": "x"})
            store.save_neon_queries(nid, r1, ["menstrual migraine education"])
            seen = {}

            class DummyAgent:
                def __init__(self, name):
                    self.name = name

                def run(self, ctx):
                    if self.name == "scout":
                        seen["queries"] = list(ctx.queries)
                        seen["neon_queries"] = list(ctx.neon_queries)
                    return {"ok": True, "summary": {"agent": self.name}}

            classes = [
                ("ScoutAgent", "scout"),
                ("ReaderAgent", "reader"),
                ("DiscoveryAgent", "discover"),
                ("VerifierAgent", "verify"),
                ("TesterAgent", "test"),
                ("NeonAgent", "neon"),
                ("SynthesizerAgent", "synthesize"),
                ("CriticAgent", "critic"),
            ]
            with ExitStack() as stack:
                for cls_name, agent_name in classes:
                    stack.enter_context(
                        patch(f"swarm_app.orchestrator.{cls_name}", side_effect=lambda n=agent_name: DummyAgent(n))
                    )
                orch = Orchestrator(store=store, client=FakeClient(), log=lambda *_: None)
                result = orch.run(queries=["menstrual migraine"], run_tests=False, link_check=False, run_neon=False)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(seen["queries"], ["menstrual migraine", "menstrual migraine education"])
            self.assertEqual(seen["neon_queries"], ["menstrual migraine education"])
            self.assertEqual(store.pending_neon_queries(), [])

    def test_orchestrator_releases_queries_when_scout_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            r1 = store.start_run("cycle 1")
            nid = store.save_neon_run({"run_id": r1, "status": "ok", "answer": "x"})
            store.save_neon_queries(nid, r1, ["menstrual migraine education"])

            class DummyAgent:
                def __init__(self, name):
                    self.name = name

                def run(self, ctx):
                    return {"ok": self.name != "scout", "summary": {"agent": self.name}}

            classes = [
                ("ScoutAgent", "scout"),
                ("ReaderAgent", "reader"),
                ("DiscoveryAgent", "discover"),
                ("VerifierAgent", "verify"),
                ("TesterAgent", "test"),
                ("NeonAgent", "neon"),
                ("SynthesizerAgent", "synthesize"),
                ("CriticAgent", "critic"),
            ]
            with ExitStack() as stack:
                for cls_name, agent_name in classes:
                    stack.enter_context(
                        patch(f"swarm_app.orchestrator.{cls_name}", side_effect=lambda n=agent_name: DummyAgent(n))
                    )
                orch = Orchestrator(store=store, client=FakeClient(), log=lambda *_: None)
                result = orch.run(queries=["menstrual migraine"], run_tests=False, link_check=False, run_neon=False)
            self.assertEqual(result["status"], "partial")
            self.assertEqual([p["query"] for p in store.pending_neon_queries()], ["menstrual migraine education"])
