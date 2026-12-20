"""Rapports, brief, historique, exports et benchmark."""
from __future__ import annotations

from tests.base import *  # noqa: F401,F403

class BriefReportTests(unittest.TestCase):
    def test_brief_comes_first_and_full_report_stays_in_annex(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "b.sqlite")
            r1 = store.start_run("cycle 1")
            tracked_r1 = store.sync_actions(r1, [
                {"text": "Rédiger la note d'intention APICIL", "horizon": "7 jours"},
                {"text": "Produire le cahier des charges V0", "horizon": "30 jours"},
            ])
            r2 = store.start_run("cycle 2")
            tracked_r2 = store.sync_actions(r2, [
                {"text": "Rédiger la note d'intention APICIL pour la fondation", "horizon": "7 jours"},
                {"text": "Produire le cahier des charges V1", "horizon": "30 jours"},
                {"text": "Contacter un CHU partenaire", "horizon": "30 jours"},
            ])
            store.update_action_status(tracked_r1[0]["id"], "en cours", note="Relue")
            all_actions = store.list_actions()
            priority = select_priority_actions(tracked_r2, all_actions, current_run=r2, max_actions=3)
            deadlines = [{"id": "apicil", "appel": "Fondation APICIL", "jalon": "Note d'intention",
                          "date": "2027-01-15", "heure": "", "source": "https://fondation-apicil.org/soumettre-un-projet/",
                          "statut": "à faire", "responsable": "Association", "note": ""}]
            evaluated = evaluate_deadlines(deadlines, today=date(2026, 12, 16))
            pubs = [
                {"source": "pubmed", "source_id": "PMID1", "title": "Menstrual migraine evidence", "journal": "Headache",
                 "year": 2026, "cited_by": 2, "pmcid": "PMC1", "fetched_at": "2026-12-16T05:00:00+00:00"},
                {"source": "pubmed", "source_id": "PMID2", "title": "Ancien article", "journal": "Cephalalgia",
                 "year": 2024, "cited_by": 8, "pmcid": "", "fetched_at": "2026-12-15T05:00:00+00:00"},
            ]
            trials = [{"source": "ctgov", "source_id": "NCT1", "title": "Essai", "status": "Recruiting",
                       "year": 2026, "countries": ["France"], "fetched_at": "2026-12-16T05:00:00+00:00"}]
            discoveries = [{"key": "k", "title": "Piste", "detail": "Détail", "score": 8.0}]
            verifications = [{"target": "c1", "kind": "claim", "status": "confirme", "detail": "ok"},
                             {"target": "l1", "kind": "link", "status": "ok", "detail": "200"}]
            neon_result = {"ok": True, "status": "ok", "model": "Neon", "answer": NEON_BRIEF_ANSWER,
                           "summary": {"secondes": 120.0}, "proposed_queries": ["menstrual migraine education"]}
            brief = build_cycle_brief(
                run_id=r2, run_started_at="2026-12-16T05:00:00+00:00",
                pubs=pubs, trials=trials, discoveries=discoveries, verifications=verifications,
                test_result={"tests": "ok", "message": "68 tests"}, neon_result=neon_result, neon_queries=["q"],
                evaluated_deadlines=evaluated, priority_actions=priority, actions_registry=all_actions,
            )
            report = build_report(
                "Migraine", ["menstrual migraine"], pubs, trials, discoveries, verifications,
                {"tests": "ok", "message": "68 tests"}, version=config.VERSION,
                neon_result=neon_result, neon_queries=["q"], evaluated_deadlines=evaluated,
                today=date(2026, 12, 16), brief=brief, actions=all_actions,
            )
            for heading in (
                "# Brief de décision — Migraine", "## 1. Ce qui a changé",
                "## 2. Ce que cela change pour le dossier", "## 3. Trois actions prioritaires",
                "## 4. Points à vérifier", "# Annexe — Rapport complet", "## 1. Résumé",
                "## 10. Registre des actions suivies",
            ):
                self.assertIn(heading, report)
            self.assertLess(report.index("## 1. Ce qui a changé"), report.index("# Annexe — Rapport complet"))
            self.assertLess(report.index("# Annexe — Rapport complet"), report.index("## 1. Résumé"))
            brief_text = report.split("\n---\n", 1)[0]
            self.assertLess(len(brief_text), 2400, f"brief trop long : {len(brief_text)} caractères")
            self.assertIn("Brief court ; rapport complet en annexe.", brief_text)
            self.assertIn("Requêtes : 1 (1 réinjectée par Neon) ; détail en annexe.", brief_text)
            self.assertIn("1 appel, 1 échéance", brief_text)
            self.assertIn("1 échéance avec rappel actif", brief_text)
            self.assertIn("+1 ce cycle", report)
            self.assertIn("PMID1 — Menstrual migraine evidence", report)
            self.assertIn("Note 9.2/10 — Consensus EHF 2026", report)
            self.assertIn("Consensus EHF 2026", report)
            self.assertIn("Fondation APICIL", report)
            self.assertIn("**en cours**, revue", report)
            self.assertIn("| ID | Action | Statut | Première vue | Dernière vue | Cycles vus | Historique |", report)
            self.assertIn("à faire → en cours", report)
            self.assertIn("Reconfirmer les montants 2027", report)
            self.assertNotIn("None", report)

    def test_unparseable_neon_answer_is_flagged_and_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx, store = make_ctx(tmp, out_path=out_path, topic="Migraine", queries=["q"])
            store.upsert_publication({"source": "pubmed", "source_id": "P1", "title": "Menstrual migraine",
                                      "year": 2026, "url": "https://pubmed.ncbi.nlm.nih.gov/1/"})
            ctx.extra["neon"] = {
                "ok": True, "status": "ok", "model": "Neon",
                "answer": "Je ne suis pas programmé pour faire ce type de chose.",
                "proposed_queries": [],
            }
            res = SynthesizerAgent().run(ctx)
            self.assertTrue(res["ok"])
            self.assertEqual(res["summary"]["actions_suivies"], 0)
            self.assertEqual(res["summary"]["actions_prioritaires"], 3)
            text = out_path.read_text(encoding="utf-8")
            self.assertIn("réponse inexploitable reçue", text)
            self.assertIn("Analyse Neon : réponse inexploitable", text)
            self.assertIn("Réponse Gemini Neon reçue mais inexploitable", text)
            self.assertIn("Je ne suis pas programmé", text)
            self.assertIn("**Actions suivies** : aucune action enregistrée", text)
            self.assertIn("Relire l'analyse du cycle", text)
            self.assertNotIn("None", text)
            summary = json.loads((Path(tmp) / "run_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["actions"], [])
            self.assertEqual(len(summary["brief"]["priority_actions"]), 3)
            self.assertTrue(all(item["id"] is None for item in summary["brief"]["priority_actions"]))
            self.assertTrue(all("source" not in item for item in summary["actions"]))
            ctx.extra["synthesize"] = res
            critic = CriticAgent().run(ctx)
            self.assertTrue(critic["ok"], critic.get("issues"))

    def test_synthesizer_tracks_actions_across_cycles(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx, store = make_ctx(tmp, out_path=out_path, topic="Migraine", queries=["menstrual migraine"])
            Path(ctx.deadlines_path).write_text(json.dumps({"appels": [{
                "id": "apicil", "appel": "Fondation APICIL", "jalon": "Note d'intention",
                "date": "2027-01-15", "heure": "", "source": "https://fondation-apicil.org/soumettre-un-projet/",
                "statut": "à faire", "responsable": "Association", "note": "",
            }]}), encoding="utf-8")
            store.upsert_publication({"source": "pubmed", "source_id": "P1", "title": "Menstrual migraine study",
                                      "year": 2026, "url": "https://pubmed.ncbi.nlm.nih.gov/1/"})
            ctx.extra["test"] = {"summary": {"tests": "ok", "message": "68 tests", "problemes_donnees": 0}}
            ctx.extra["neon"] = {"ok": True, "status": "ok", "model": "Neon", "thinking_level": "Élevé",
                                 "answer": NEON_BRIEF_ANSWER, "proposed_queries": ["menstrual migraine education"]}
            res1 = SynthesizerAgent().run(ctx)
            self.assertTrue(res1["ok"])
            self.assertEqual(res1["summary"]["actions_suivies"], 5)
            self.assertEqual(res1["summary"]["actions_prioritaires"], 3)
            summary1 = json.loads((Path(tmp) / "run_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(len(summary1["actions"]), 5)
            self.assertEqual(len(summary1["brief"]["priority_actions"]), 3)
            self.assertEqual(summary1["brief"]["priority_actions"][0]["horizon"], "7 jours")
            text1 = out_path.read_text(encoding="utf-8")
            self.assertIn("# Brief de décision — Migraine", text1)
            self.assertIn("## 10. Registre des actions suivies", text1)
            self.assertIn("Rédiger la note d'intention APICIL", text1)
            ctx.extra["synthesize"] = res1
            critic1 = CriticAgent().run(ctx)
            self.assertTrue(critic1["ok"], critic1.get("issues"))

            run2 = store.start_run("test 2")
            ctx.run_id = run2
            ctx.extra["neon"] = {
                "ok": True, "status": "ok", "model": "Neon", "thinking_level": "Élevé",
                "answer": (
                    "## 2. Ce que cela change pour le dossier\n"
                    "- **Note 9.0/10 — Suite du dossier** : texte.\n\n"
                    "## 5. Actions prioritaires\n**À 7 jours**\n"
                    "1. Rédiger la note d'intention APICIL pour la fondation.\n"
                    "2. Identifier un partenaire CHU.\n\n"
                    "**À 30 jours**\n- Préparer le dossier UPSA.\n"
                ),
            }
            res2 = SynthesizerAgent().run(ctx)
            self.assertTrue(res2["ok"])
            self.assertEqual(res2["summary"]["actions_suivies"], 7)
            actions2 = store.list_actions()
            first_action = next(item for item in actions2 if item["title"].startswith("Rédiger la note d'intention APICIL"))
            self.assertEqual(first_action["first_seen_run"], ctx.run_id - 1)
            self.assertEqual(first_action["last_seen_run"], run2)
            self.assertEqual(first_action["seen_count"], 2)
            self.assertIn("revue", [event["event"] for event in first_action["events"]])
            text2 = out_path.read_text(encoding="utf-8")
            self.assertIn("cycle 1 : apparue", text2)
            self.assertIn("**à faire**, revue", text2)
            self.assertIn("Identifier un partenaire CHU", text2)
            ctx.extra["synthesize"] = res2
            critic2 = CriticAgent().run(ctx)
            self.assertTrue(critic2["ok"], critic2.get("issues"))
            self.assertNotIn("None", text2)

            store.update_action_status(first_action["id"], "faite", note="Note déposée")
            updated = next(item for item in store.list_actions() if item["id"] == first_action["id"])
            self.assertEqual(updated["status"], "faite")
            self.assertEqual(updated["events"][-1]["event"], "statut")
            self.assertIn("Note déposée", updated["events"][-1]["detail"])

    def test_cli_actions_list_update_and_error(self):
        import swarm  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli.sqlite")
            r1 = store.start_run("cycle 1")
            store.sync_actions(r1, [{"text": "Action CLI", "horizon": "7 jours"}])
            r2 = store.start_run("cycle 2")
            store.sync_actions(r2, [{"text": "Action en double", "horizon": "30 jours"}])
            with patch.object(swarm, "Store", lambda: store):
                out = io.StringIO()
                with patch("sys.stdout", out):
                    code = swarm.main(["actions", "--id", "1", "--statut", "en cours", "--note", "suivi"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(payload["status"], "en cours")
                self.assertEqual(payload["events"][-1]["event"], "statut")

                listed = io.StringIO()
                with patch("sys.stdout", listed):
                    code_list = swarm.main(["actions"])
                self.assertEqual(code_list, 0)
                self.assertEqual(json.loads(listed.getvalue())["actions"][0]["title"], "Action CLI")

                err = io.StringIO()
                with patch("sys.stderr", err):
                    code_err = swarm.main(["actions", "--id", "999", "--statut", "faite"])
                self.assertEqual(code_err, 2)
                self.assertIn("introuvable", err.getvalue())

                merged_out = io.StringIO()
                with patch("sys.stdout", merged_out):
                    code_merge = swarm.main(["actions", "--id", "1", "--fusionner", "2", "--note", "doublon"])
                self.assertEqual(code_merge, 0)
                merged_payload = json.loads(merged_out.getvalue())
                self.assertEqual(merged_payload["id"], 1)
                self.assertEqual(merged_payload["seen_count"], 2)
                self.assertEqual(merged_payload["horizon"], "30 jours")
                self.assertIn("fusion de l'action #2", merged_payload["events"][-1]["detail"])
                self.assertEqual(len(store.list_actions()), 1)

class HistoryExportsTests(unittest.TestCase):
    def test_history_record_trends_and_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "hist.sqlite")
            r1 = store.start_run("cycle 1")
            r2 = store.start_run("cycle 2")
            store.record_cycle_history({
                "run_id": r1, "recorded_at": "2026-12-09T10:00:00+00:00",
                "papers": 100, "trials": 10, "french_unique": 50, "actions_closed": 2,
                "benchmark_ecarts": 1,
            })
            store.record_cycle_history({
                "run_id": r2, "recorded_at": "2026-12-16T10:00:00+00:00",
                "papers": 120, "trials": 11, "french_unique": 55, "actions_closed": 2,
                "benchmark_ecarts": 1,
            })
            now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
            current = {
                "run_id": 3, "papers": 130, "trials": 12, "french_unique": 60,
                "actions_closed": 3, "benchmark_ecarts": 0, "next_deadline_date": "2027-01-05",
            }
            trends = summarize_trends(
                store.list_cycle_history(), current=current, days=7, now=now,
                default_next_deadline="2027-01-05",
            )
            self.assertTrue(trends["available"])
            self.assertEqual(trends["depuis_cycle"], r1)
            self.assertEqual(trends["span_hours"], 194.0)
            self.assertEqual(trends["articles_delta"], 30)
            self.assertEqual(trends["essais_delta"], 2)
            self.assertEqual(trends["french_unique_delta"], 10)
            self.assertEqual(trends["actions_closes"], 3)
            self.assertEqual(trends["benchmark_ecarts"], 0)
            line = format_trends_line(trends)
            self.assertEqual(
                line,
                "**Tendance 7 j** : +30 articles, +2 essais, +1 action close, "
                "0 écart benchmark ; prochaine échéance 05/01/2027.",
            )
            self.assertEqual(format_trends_line({"available": False}), "")
            self.assertEqual(format_trends_line(None), "")
            record = build_history_record(
                run_id=3,
                run_row={
                    "status": "ok", "started_at": "2026-12-17T10:00:00+00:00",
                    "finished_at": "2026-12-17T10:10:00+00:00",
                },
                counts={"papers": 130, "trials": 12, "french_unique": 60},
                actions=[{
                    "id": 1, "title": "Action faite", "status": "faite",
                    "first_seen_run": 3, "last_seen_run": 3, "seen_count": 1,
                }],
                evaluated_deadlines=[{
                    "appel": "Fondation test", "jalon": "Note", "date": "2027-01-05",
                    "jours_restants": 19, "clos": False,
                }],
                verifications=[{"kind": "benchmark", "status": "a_reconfirmer"}],
                neon_result={"status": "ok", "elapsed_s": 30.0, "summary": {"prompt_chars": 1000}},
                french_status=[
                    {"ok": True, "items": 2}, {"ok": True, "items": 0}, {"ok": False, "items": 0},
                ],
                now=now,
            )
            self.assertEqual(record["duration_s"], 600.0)
            self.assertEqual(record["actions_closed"], 1)
            self.assertEqual(record["next_deadline_date"], "2027-01-05")
            self.assertEqual(record["benchmark_a_reconfirmer"], 1)
            self.assertEqual(record["sources_ok"], 2)
            self.assertEqual(record["sources_empty"], 1)
            self.assertEqual(record["sources_error"], 1)
            self.assertEqual(record["prompt_chars"], 1000)
            self.assertEqual(record["prompt_margin"], config.NEON_MAX_PROMPT_CHARS - 1000)

    def test_backfill_cycle_history_and_source_health(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "backfill.sqlite")
            r1 = store.start_run("cycle 1")
            store.finish_run(r1, "ok", {
                "scout": {
                    "papers": 5, "trials": 1, "french_watch": 3, "french_watch_duplicates": 1,
                    "veille_fr_sources": [
                        {"source": "sfemc", "label": "SFEMC", "ok": True, "items": 2, "state": "ok"},
                        {"source": "ansm", "label": "ANSM", "ok": True, "items": 0, "state": "vide"},
                    ],
                },
                "verify": {"benchmark": {"ecart": 1, "a_reconfirmer": 13}},
                "neon": {"statut": "ok", "secondes": 12.0},
                "synthesize": {"octets": 1000},
            })
            self.assertEqual(backfill_cycle_history(store), 1)
            self.assertEqual(backfill_cycle_history(store), 0)
            history = store.list_cycle_history()
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["papers"], 5)
            self.assertEqual(history[0]["french_unique"], 2)
            self.assertEqual(history[0]["benchmark_ecarts"], 1)
            self.assertEqual(backfill_french_source_health(store), 1)
            self.assertEqual(backfill_french_source_health(store), 1)
            health = {h["source"]: h for h in store.list_french_source_health()}
            # Un ancien relevé sans fraîcheur ne prouve pas un contenu récent :
            # il ne remet pas le silence à zéro et ne crée pas de faux succès.
            self.assertEqual(health["sfemc"]["silence_cycles"], 1)
            self.assertEqual(health["sfemc"]["last_success_at"], "")
            self.assertEqual(health["sfemc"]["last_items_recent"], 0)
            self.assertEqual(health["ansm"]["silence_cycles"], 1)
            self.assertEqual(health["ansm"]["last_success_at"], "")

    def test_synthesizer_archives_brief_exports_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx, store = make_ctx(tmp, out_path=out_path, topic="Migraine", queries=["menstrual migraine"])
            Path(ctx.deadlines_path).write_text(json.dumps({"appels": [{
                "id": "avenir", "appel": "Fondation de l'Avenir", "jalon": "Lettre d'intention",
                "date": "2027-01-05", "heure": "17:00", "source": "https://example.org/appel",
                "statut": "à faire", "responsable": "À attribuer", "note": "",
            }]}), encoding="utf-8")
            store.upsert_publication({
                "source": "pubmed", "source_id": "P1", "title": "Menstrual migraine study",
                "year": 2026, "url": "https://pubmed.ncbi.nlm.nih.gov/1/",
            })
            store.upsert_trial({
                "source": "ctgov", "source_id": "NCT1", "title": "Essai migraine", "status": "Recruiting",
                "year": 2026, "countries": ["France"], "url": "https://clinicaltrials.gov/study/NCT1",
            })
            ctx.extra["test"] = {"summary": {"tests": "ok", "message": "8 tests", "problemes_donnees": 0}}
            res1 = SynthesizerAgent().run(ctx)
            self.assertTrue(res1["ok"])
            archive1 = Path(tmp) / "briefs" / "brief_cycle_001.md"
            self.assertTrue(archive1.exists())
            self.assertTrue(archive1.read_text(encoding="utf-8").startswith("# Brief de décision — Migraine"))
            html_path = Path(tmp) / "brief_decision.html"
            pdf_path = Path(tmp) / "brief_decision.pdf"
            self.assertTrue(html_path.exists())
            self.assertTrue(pdf_path.exists())
            html = html_path.read_text(encoding="utf-8")
            self.assertIn("À relire avant usage", html)
            self.assertIn("Fondation de l&#x27;Avenir", html)
            self.assertNotIn("<script", html)
            pdf = pdf_path.read_bytes()
            self.assertTrue(pdf.startswith(b"%PDF-1.4"))
            self.assertTrue(pdf.endswith(b"%%EOF\n"))
            self.assertIn(b"/Type /Page ", pdf)
            articles_csv = Path(tmp) / "articles.csv"
            text_csv = articles_csv.read_text(encoding="utf-8-sig")
            self.assertIn("titre", text_csv.splitlines()[0])
            self.assertIn("Menstrual migraine study", text_csv)
            self.assertIn("Essai migraine", (Path(tmp) / "essais.csv").read_text(encoding="utf-8-sig"))
            self.assertIn("Fondation de l'Avenir", (Path(tmp) / "echeances.csv").read_text(encoding="utf-8-sig"))
            self.assertEqual(len(json.loads((Path(tmp) / "articles.json").read_text(encoding="utf-8"))), 1)
            self.assertEqual(len(json.loads((Path(tmp) / "essais.json").read_text(encoding="utf-8"))), 1)
            summary1 = json.loads((Path(tmp) / "run_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary1["exports"]["compteurs"], {
                "articles": 1, "essais": 1, "echeances": 1, "relecture": 2, "pistes": 0,
                "fiches": 2, "alertes": 1, "journal_recherche": 0,
                "texte_integral": 0,
            })
            self.assertEqual(len(summary1["exports"]["fichiers"]), 26)
            self.assertTrue((Path(tmp) / "relecture.csv").exists())
            self.assertTrue((Path(tmp) / "pistes.json").exists())
            self.assertTrue((Path(tmp) / "fiches.csv").exists())
            self.assertTrue((Path(tmp) / "alertes.json").exists())
            self.assertTrue((Path(tmp) / "tableau_bord.html").exists())
            self.assertTrue((Path(tmp) / "tableau_bord.json").exists())
            self.assertEqual(summary1["brief_archive"], str(archive1))
            self.assertFalse(summary1["tendance"]["available"])
            history = store.list_cycle_history()
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["run_id"], 1)
            self.assertGreater(history[0]["brief_chars"], 0)
            self.assertGreater(history[0]["report_chars"], 0)

            run2 = store.start_run("test 2")
            ctx.run_id = run2
            res2 = SynthesizerAgent().run(ctx)
            self.assertTrue(res2["ok"])
            self.assertTrue(Path(tmp) / "briefs" / "brief_cycle_002.md" and (Path(tmp) / "briefs" / "brief_cycle_002.md").exists())
            text2 = out_path.read_text(encoding="utf-8")
            self.assertIn("**Tendance 7 j**", text2)
            summary2 = json.loads((Path(tmp) / "run_summary.json").read_text(encoding="utf-8"))
            self.assertTrue(summary2["tendance"]["available"])

    def test_short_html_and_pdf_escape_content_and_warn(self):
        brief = (
            "# Brief test\n\n"
            "- **Action** : <script>alert(1)</script> [source](https://example.org/a?x=1&y=2). "
            "Cœur Œuvre « test » — 10 €.\n"
        )
        deadlines = [{
            "appel": "Fondation test", "date": "2027-01-05", "heure": "17:00",
            "statut": "à faire", "responsable": "Moi", "etat_libelle": "dans 19 j", "clos": False,
        }]
        html = build_short_html(brief, topic="Migraine", generated_at="2026-12-17 12:00 UTC",
                                evaluated_deadlines=deadlines)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn('href="https://example.org/a?x=1&amp;y=2"', html)
        self.assertIn("À relire avant usage", html)
        self.assertIn("pas un avis médical", html)
        self.assertIn("Dates clés", html)
        self.assertIn("Fondation test", html)
        self.assertIn("05/01/2027 17:00", html)
        self.assertIn("Cœur Œuvre", html)
        pdf = build_short_pdf(brief, topic="Migraine", generated_at="2026-12-17 12:00 UTC",
                              evaluated_deadlines=deadlines)
        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertTrue(pdf.endswith(b"%%EOF\n"))
        self.assertIn(b"Brief test", pdf)
        self.assertIn(b"Dates cl", pdf)
        self.assertIn(b"Coeur OEuvre", pdf)
        self.assertIn(b"10 EUR", pdf)
        self.assertNotIn(b"10 ?", pdf)
        self.assertIn(b"Helvetica", pdf)
        self.assertEqual(pdf.count(b"/Type /Font "), 2)

class BenchmarkReviewTests(unittest.TestCase):
    def _copy_reviews_without_compare_date(self, path: Path) -> Path:
        fixture = json.loads(config.BENCHMARK_REVIEWS_PATH.read_text(encoding="utf-8"))
        for review in fixture["reviews"].values():
            review["statut"] = "a_revoir"
            review["verifie_le"] = ""
            review["prochaine_revue"] = "2027-01-15"
        path.write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
        return path

    def _run(self, tmp: Path, reviews_path: Path, today=date(2026, 12, 17)):
        store = Store(tmp / "bench.sqlite")
        run_id = store.start_run("test")
        store.upsert_french_item({
            "source": "open_medic", "source_id": "om-2025",
            "title": "Open Medic : base complète — Open Medic 2025",
            "summary": "Ressource 2025.", "url": "https://data.gouv.fr/om-2025",
            "published_at": "2026-12-16", "kind": "donnees",
        }, run_id=run_id)
        store.upsert_french_item({
            "source": "edol_cephamig", "source_id": "edol-page",
            "title": "eDOL-CephaMig — page mise à jour",
            "summary": "En 2027, lancement d'une cohorte nichée céphalées / migraine de 5 000 patients.",
            "url": "https://example.org/edol", "published_at": "2026-12-17", "kind": "projet",
        }, run_id=run_id)
        store.upsert_french_item({
            "source": "mig_esnd", "source_id": "mig-page",
            "title": "MIG-ESND — page mise à jour", "summary": "Calendrier du projet.",
            "url": "https://example.org/mig-esnd", "published_at": "2026-12-17", "kind": "projet",
        }, run_id=run_id)
        data = load_benchmark_checks()
        benchmark_text = config.BENCHMARK_REFERENCE_PATH.read_text(encoding="utf-8")
        report_text = config.DEEP_RESEARCH_REPORT_PATH.read_text(encoding="utf-8")
        return store, run_benchmark_checks(
            store, benchmark_text, report_text, data, reviews_path=reviews_path, today=today
        )

    def test_review_updates_override_status_and_flag_due_reviews(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            default_reviews = self._copy_reviews_without_compare_date(base / "reviews.json")
            _store, checks = self._run(base, default_reviews)
            summary = summarize_benchmark_checks(checks)
            self.assertEqual(summary["total"], 14)
            self.assertEqual(summary["ecarts"], 0)
            self.assertEqual(summary["confirmes"], 0)
            self.assertEqual(summary["ecartes"], 0)
            self.assertEqual(summary["revue_due"], 0)
            compare = next(item for item in checks if item["target"] == "compare")
            self.assertEqual(compare["status"], "a_reconfirmer")
            self.assertEqual(compare["review_status"], "a_revoir")
            self.assertEqual(compare["proof_next_review"], "2027-01-15")
            self.assertFalse(compare["review_due"])

            entry = update_benchmark_review(
                "compare", "confirmé", source_url="https://example.org/compare",
                note="Relu sur la page officielle", path=default_reviews, today=date(2026, 12, 17),
            )
            self.assertEqual(entry["statut"], "confirme")
            self.assertEqual(entry["verifie_le"], "2026-12-17")
            self.assertEqual(entry["prochaine_revue"], "2027-01-15")
            loaded = load_benchmark_reviews(default_reviews)
            self.assertEqual(loaded["reviews"]["compare"]["source_url"], "https://example.org/compare")
            _store2, checks2 = self._run(base, default_reviews)
            compare2 = next(item for item in checks2 if item["target"] == "compare")
            self.assertEqual(compare2["status"], "confirme")
            self.assertEqual(compare2["auto_status"], "a_reconfirmer")
            self.assertIn("Revu et confirmé le 17 décembre 2026", compare2["detail"])
            self.assertIn("https://example.org/compare", compare2["detail"])
            self.assertIn("contrôle automatique précédent : à reconfirmer", compare2["detail"])
            self.assertNotIn("chiffre daté à reconfirmer avant usage", compare2["detail"])
            self.assertEqual(compare2["proof_source"], "https://example.org/compare")
            self.assertEqual(compare2["proof_note"], "Relu sur la page officielle")
            summary2 = summarize_benchmark_checks(checks2)
            self.assertEqual(summary2["confirmes"], 1)
            self.assertEqual(summary2["ecarts"], 0)
            self.assertEqual(summary2["a_reconfirmer"], 13)

            store3 = Store(base / "digest.sqlite")
            run_id = store3.start_run("test")
            store3.save_verifications(run_id, [compare2])
            digest = build_digest(store3, run_id=run_id)
            self.assertIn("Confirmés à la revue humaine : ComPaRe", digest)
            self.assertNotIn("À reconfirmer : ComPaRe", digest)

            update_benchmark_review("compare", "ecarte", path=default_reviews, today=date(2026, 12, 17))
            _store4, checks4 = self._run(base, default_reviews)
            compare4 = next(item for item in checks4 if item["target"] == "compare")
            self.assertEqual(compare4["status"], "ecarte")
            self.assertIn("Chiffre écarté à la revue humaine", compare4["detail"])
            self.assertEqual(compare4["proof_source"], "https://example.org/compare")
            summary4 = summarize_benchmark_checks(checks4)
            self.assertEqual(summary4["ecartes"], 1)
            self.assertEqual(summary4["confirmes"], 0)
            self.assertEqual(summary4["a_reconfirmer"], 13)

            update_benchmark_review(
                "compare", "a_revoir", prochaine_revue="2026-12-16",
                path=default_reviews, today=date(2026, 12, 17),
            )
            _store5, checks5 = self._run(base, default_reviews)
            compare5 = next(item for item in checks5 if item["target"] == "compare")
            self.assertEqual(compare5["status"], "a_reconfirmer")
            self.assertTrue(compare5["review_due"])
            self.assertEqual(summarize_benchmark_checks(checks5)["revue_due"], 1)
            self.assertEqual(canonical_review_status(" Confirmée "), "confirme")
            self.assertEqual(canonical_review_status("écarté"), "ecarte")
            with self.assertRaises(ValueError):
                canonical_review_status("peut-etre")
            with self.assertRaises(ValueError):
                update_benchmark_review("inconnu", "confirme", path=default_reviews)

    def test_update_review_without_status_preserves_and_corrupt_file_refused(self):
        import swarm  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            reviews_path = self._copy_reviews_without_compare_date(Path(tmp) / "reviews.json")
            update_benchmark_review(
                "compare", "confirme", source_url="https://example.org/compare",
                note="Relu", path=reviews_path, today=date(2026, 12, 17),
            )
            entry = update_benchmark_review(
                "compare", None, note="Deuxième note", path=reviews_path, today=date(2026, 12, 17)
            )
            self.assertEqual(entry["statut"], "confirme")
            self.assertEqual(entry["source_url"], "https://example.org/compare")
            self.assertEqual(entry["note"], "Deuxième note")
            self.assertEqual(entry["verifie_le"], "2026-12-17")

            out = io.StringIO()
            with patch("sys.stdout", out):
                code = swarm.main([
                    "benchmark", "--id", "compare", "--note", "Note CLI", "--path", str(reviews_path)
                ])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["statut"], "confirme")
            self.assertEqual(payload["note"], "Note CLI")
            self.assertEqual(payload["source_url"], "https://example.org/compare")

            corrupt = Path(tmp) / "corrupt.json"
            corrupt_text = "{pas du json"
            corrupt.write_text(corrupt_text, encoding="utf-8")
            err = io.StringIO()
            with patch("sys.stderr", err):
                code_bad = swarm.main([
                    "benchmark", "--id", "compare", "--statut", "confirme", "--path", str(corrupt)
                ])
            self.assertEqual(code_bad, 2)
            self.assertIn("Erreur", err.getvalue())
            self.assertEqual(corrupt.read_text(encoding="utf-8"), corrupt_text)
            with self.assertRaises(ValueError):
                update_benchmark_review("compare", "confirme", path=corrupt)
            self.assertEqual(corrupt.read_text(encoding="utf-8"), corrupt_text)
