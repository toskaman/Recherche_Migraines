"""Tests internes : relecture humaine, pistes, visite, supervision et sauvegarde auto."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from tests.base import *  # noqa: F401,F403

from swarm_app.backup import derniere_sauvegarde, sauvegarde_auto_si_due  # noqa: E402
from swarm_app.pistes import (  # noqa: E402
    canonical_piste_decision,
    format_evidence_short,
    sync_pistes,
)
from swarm_app.review import (  # noqa: E402
    canonical_review_status,
    qualify_item,
    sync_review_items,
)
from swarm_app.supervision import (  # noqa: E402
    format_supervision_log,
    supervision_snapshot,
)
from swarm_app.visite import build_since_last_visit, mark_visit  # noqa: E402


class ReviewQueueTests(unittest.TestCase):
    def test_qualify_item_classes_and_motifs(self):
        animal = qualify_item("publication", {
            "title": "Menstrual migraine in ovariectomized mice",
            "tags": ["animal"],
        })
        self.assertEqual(animal["classe"], "animal")
        self.assertIn("animal", animal["motif"])
        preprint = qualify_item("publication", {
            "title": "Menstrual migraine and CGRP",
            "journal": "medRxiv",
            "doi": "10.1101/2026.01.01.1",
        })
        self.assertEqual(preprint["classe"], "preprint")
        off_topic = qualify_item("publication", {
            "title": "The sources of normativity",
            "abstract": "Philosophy of action.",
        })
        self.assertEqual(off_topic["classe"], "hors_sujet")
        a_verifier = qualify_item("publication", {
            "title": "Triptans and migraine in women",
            "abstract": "Response to treatment.",
        })
        self.assertEqual(a_verifier["classe"], "a_verifier")
        self.assertIn("cycle hormonal", a_verifier["motif"])
        ok = qualify_item("publication", {
            "title": "Menstrual migraine treatment with triptans",
            "abstract": "Randomized trial in menstrual migraine.",
        })
        self.assertEqual(ok["classe"], "pertinent")
        duplicate = qualify_item("veille_fr", {
            "title": "Migraine menstruelle",
            "duplicate_of": "publication:1",
        })
        self.assertEqual(duplicate["classe"], "doublon_probable")
        self.assertIn("publication:1", duplicate["motif"])
        self.assertEqual(canonical_review_status("à vérifier"), "a_verifier")
        self.assertEqual(canonical_review_status("Écarté"), "ecarte")
        with self.assertRaises(ValueError):
            canonical_review_status("inconnu")

    def test_sync_review_items_and_human_decision_is_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "review.sqlite")
            run_id = store.start_run("Cycle relecture")
            run_started = store.get_run(run_id)["started_at"]
            store.upsert_publication({
                "source": "pubmed", "source_id": "P1",
                "title": "Menstrual migraine treatment study", "year": 2026,
                "journal": "Headache", "url": "https://example.org/p1",
            })
            store.upsert_trial({
                "source": "ctgov", "source_id": "NCT1",
                "title": "Acupuncture for menstrual migraine", "status": "Recruiting",
                "year": 2026, "countries": ["France"], "url": "https://example.org/n1",
            })
            store.upsert_french_item({
                "source": "sfemc", "source_id": "fr1",
                "title": "Migraine menstruelle : enquête", "summary": "Cycle hormonal et migraine.",
                "url": "https://example.org/fr1",
            }, run_id=run_id)
            store.upsert_french_item({
                "source": "sfemc", "source_id": "fr2",
                "title": "Migraine menstruelle : enquête (doublon)",
                "summary": "Cycle hormonal et migraine.", "url": "https://example.org/fr2",
            }, run_id=run_id, duplicate_of="publication:1")
            store.save_verifications(run_id, [{
                "target": "edol", "kind": "benchmark", "status": "ecart",
                "detail": "page 2027 contre inclusions 2026", "source": "https://example.org/edol",
            }])
            store.sync_actions(run_id, [{
                "title": "Vérifier le calendrier eDOL-CephaMig", "horizon": "7 jours",
            }])
            verifications = store.get_verifications(run_id)
            actions = store.list_actions()
            self.assertEqual(
                sync_review_items(
                    store, run_id, pubs=store.list_publications(), trials=store.list_trials(),
                    french_items=store.list_french_items(), verifications=verifications,
                    actions=actions, run_started_at=run_started,
                    now="2026-12-17T10:00:00+00:00",
                ),
                6,
            )
            counts = store.review_counts()
            self.assertEqual(counts["total"], 6)
            self.assertEqual(counts["a_verifier"], 6)
            items = store.list_review_items(limit=None)
            by_key = {item["item_key"]: item for item in items}
            self.assertIn("publication:pubmed:P1", by_key)
            self.assertIn("essai:ctgov:NCT1", by_key)
            self.assertIn("benchmark:edol", by_key)
            self.assertIn("veille_fr:sfemc:fr2", by_key)
            self.assertEqual(by_key["publication:pubmed:P1"]["classe"], "pertinent")
            self.assertEqual(by_key["veille_fr:sfemc:fr2"]["classe"], "doublon_probable")
            self.assertIn("écart", by_key["benchmark:edol"]["motif"])
            action_item = next(item for item in items if item["kind"] == "action")
            self.assertIn("IA", action_item["motif"])
            updated = store.update_review_item(
                by_key["publication:pubmed:P1"]["id"], status="retenu", note="À lire",
                now="2026-12-17T11:00:00+00:00",
            )
            self.assertEqual(updated["status"], "retenu")
            self.assertEqual(updated["note"], "À lire")
            self.assertTrue(updated["reviewed_at"])
            sync_review_items(
                store, run_id, pubs=store.list_publications(), trials=store.list_trials(),
                french_items=store.list_french_items(), verifications=verifications,
                actions=actions, run_started_at=run_started, now="2026-12-17T12:00:00+00:00",
            )
            again = store.get_review_item(by_key["publication:pubmed:P1"]["id"])
            self.assertEqual(again["status"], "retenu")
            self.assertEqual(again["note"], "À lire")
            self.assertEqual(store.review_counts()["retenu"], 1)
            self.assertEqual(store.review_counts()["a_verifier"], 5)
            with self.assertRaises(ValueError):
                store.update_review_item(9999, status="retenu")
            with self.assertRaises(ValueError):
                store.update_review_item(again["id"], status="statut_bidon")

    def test_sync_review_items_flags_duplicate_titles_in_same_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "review_titles.sqlite")
            run_id = store.start_run("Cycle doublons")
            for source_id in ("P1", "P2"):
                store.upsert_publication({
                    "source": "pubmed", "source_id": source_id,
                    "title": "Menstrual migraine treatment with triptans in women",
                    "year": 2026, "journal": "Headache",
                    "url": f"https://example.org/{source_id}",
                })
            count = sync_review_items(
                store, run_id, pubs=store.list_publications(), trials=[], french_items=[],
                verifications=[], actions=[],
                run_started_at="2000-01-01T00:00:00+00:00",
                now="2026-12-17T10:00:00+00:00",
            )
            self.assertEqual(count, 2)
            by_key = {item["item_key"]: item for item in store.list_review_items(limit=None)}
            classes = {
                by_key["publication:pubmed:P1"]["classe"],
                by_key["publication:pubmed:P2"]["classe"],
            }
            self.assertEqual(classes, {"pertinent", "doublon_probable"})
            duplicate = next(
                item for item in by_key.values() if item["classe"] == "doublon_probable"
            )
            original = next(
                key for key, item in by_key.items() if item["classe"] == "pertinent"
            )
            self.assertIn(original, duplicate["motif"])

    def test_cli_revue_lists_filters_and_updates(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli_review.sqlite")
            store.save_review_item(
                "publication:pubmed:P1", "publication", "Menstrual migraine study",
                "Headache 2026", "pubmed", "https://example.org/p1", 1, 1,
                classe="pertinent", motif="", now="2026-12-17T09:00:00+00:00",
            )
            store.save_review_item(
                "action:1", "action", "Action à valider", "à faire", "neon", "", 1, 1,
                classe="a_verifier", motif="action proposée par l'IA à valider",
                now="2026-12-17T09:30:00+00:00",
            )
            with patch("swarm.Store", lambda: store):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["revue"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(len(payload["elements"]), 2)
                self.assertEqual(payload["compteurs"]["a_verifier"], 2)
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "revue", "--id", "1", "--statut", "écarté", "--note", "Doublon",
                    ])
                self.assertEqual(code, 0)
                item = json.loads(out.getvalue())
                self.assertEqual(item["status"], "ecarte")
                self.assertEqual(item["note"], "Doublon")
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["revue", "--tous", "--type", "action"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual([el["item_key"] for el in payload["elements"]], ["action:1"])
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["revue", "--statut", "ecarte"])
                self.assertEqual(code, 0)
                self.assertEqual(len(json.loads(out.getvalue())["elements"]), 1)
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(swarm.main(["revue", "--id", "999", "--statut", "retenu"]), 2)
                    self.assertEqual(swarm.main(["revue", "--statut", "inconnu"]), 2)
                self.assertIn("introuvable", err.getvalue())

    def test_synthesizer_populates_review_pistes_and_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx, store = make_ctx(tmp, out_path=out_path, topic="Migraine", queries=["menstrual migraine"])
            Path(ctx.deadlines_path).write_text(json.dumps({"appels": []}), encoding="utf-8")
            store.upsert_publication({
                "source": "pubmed", "source_id": "P1", "title": "Menstrual migraine study",
                "year": 2026, "url": "https://pubmed.ncbi.nlm.nih.gov/1/",
            })
            store.upsert_trial({
                "source": "ctgov", "source_id": "NCT1", "title": "Essai migraine menstruelle",
                "status": "Recruiting", "year": 2026, "countries": ["France"],
                "url": "https://clinicaltrials.gov/study/NCT1",
            })
            store.save_discoveries(ctx.run_id, [{
                "key": "essai_france", "title": "Essai français sur la migraine menstruelle",
                "detail": "Un essai avec site en France.", "score": 8.5, "evidence": ["NCT1", "P1"],
            }])
            ctx.extra["test"] = {"summary": {"tests": "ok", "message": "10 tests", "problemes_donnees": 0}}
            res = SynthesizerAgent().run(ctx)
            self.assertTrue(res["ok"])
            self.assertGreaterEqual(res["summary"]["relecture_a_verifier"], 2)
            self.assertEqual(res["summary"]["pistes"], 1)
            report = out_path.read_text(encoding="utf-8")
            self.assertIn("## 12. File de relecture humaine", report)
            self.assertIn("## 13. Pistes et preuves", report)
            self.assertIn("## 14. Depuis la dernière visite", report)
            self.assertIn("## 15. Identité et doublons des preuves", report)
            self.assertIn("## 16. Fiches de lecture structurées", report)
            self.assertIn("## 17. Alertes d'événements", report)
            self.assertIn("## 18. Tableau de bord longitudinal", report)
            self.assertIn("Menstrual migraine study", report)
            self.assertIn("essai NCT1", report)
            brief = (Path(tmp) / "briefs" / "brief_cycle_001.md").read_text(encoding="utf-8")
            self.assertIn("Relecture humaine", brief)
            self.assertIn("Pistes", brief)
            self.assertIn("Identité des preuves", brief)
            self.assertIn("Fiches de lecture", brief)
            self.assertIn("Alertes", brief)
            self.assertIn("Tableau de bord", brief)
            summary = json.loads((Path(tmp) / "run_summary.json").read_text(encoding="utf-8"))
            self.assertIn("relecture", summary)
            self.assertEqual(summary["pistes"]["compteurs"]["total"], 1)
            self.assertIn("depuis_derniere_visite", summary)
            self.assertIn("identite", summary)
            self.assertIn("fiches", summary)
            self.assertIn("alertes", summary)
            self.assertIn("tableau_bord", summary)
            ctx.extra["synthesize"] = res
            critic = CriticAgent().run(ctx)
            self.assertTrue(critic["ok"], critic.get("issues"))

    def test_synthesizer_preserves_pistes_when_discover_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx, store = make_ctx(tmp, out_path=out_path)
            Path(ctx.deadlines_path).write_text(json.dumps({"appels": []}), encoding="utf-8")
            piste_id = store.save_piste({
                "piste_key": "care_pathway_gap", "title": "Parcours et diagnostic",
                "detail": "Détail", "score": 8.0, "evidence": [],
                "first_seen_run": 1, "last_seen_run": 1,
            }, now="2026-12-16T09:00:00+00:00")
            ctx.extra["discover"] = {"ok": False, "error": "panne simulée"}
            res = SynthesizerAgent().run(ctx)
            self.assertTrue(res["ok"])
            piste = store.get_piste(piste_id)
            self.assertEqual(piste["statut"], "nouvelle")
            self.assertEqual(piste["seen_count"], 1)
            self.assertEqual(piste["last_seen_run"], 1)
            self.assertEqual(store.piste_counts()["total"], 1)
            self.assertFalse(any(p["piste_key"] == "corpus_vide" for p in store.list_pistes(limit=None)))


class PistesTests(unittest.TestCase):
    def test_piste_evolution_evidence_and_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "pistes.sqlite")
            discovery = {
                "key": "care_pathway_gap",
                "title": "Parcours et diagnostic des patients",
                "detail": "Écart entre recherche et parcours de soins.",
                "score": 8.5,
                "evidence": ["P1", "NCT1"],
            }
            counts = sync_pistes(
                store, store.start_run("cycle 1"), [discovery],
                pubs=[{"id": 1, "source_id": "P1", "title": "Menstrual migraine care pathway"}],
                trials=[{"id": 2, "source_id": "NCT1", "title": "Diagnostic care pathway trial"}],
                actions=[{
                    "id": 1, "title": "Améliorer le parcours diagnostic des patients",
                    "status": "à faire",
                }],
                evaluated_deadlines=[{
                    "id": "appel1", "appel": "Appel parcours diagnostic patients",
                    "jalon": "Note", "date": "2027-01-05", "clos": False,
                }],
                now="2026-12-17T10:00:00+00:00",
            )
            self.assertEqual(counts["total"], 1)
            self.assertEqual(counts["nouvelles"], 1)
            self.assertEqual(counts["a_valider"], 1)
            piste = store.list_pistes()[0]
            self.assertEqual(piste["statut"], "nouvelle")
            self.assertEqual(piste["seen_count"], 1)
            types = {entry.get("type") for entry in piste["evidence"]}
            self.assertTrue({"article", "essai", "action", "echeance"} <= types)
            self.assertIn("essai NCT1", format_evidence_short(piste["evidence"]))

            run2 = store.start_run("cycle 2")
            counts = sync_pistes(store, run2, [discovery], now="2026-12-17T11:00:00+00:00")
            self.assertEqual(counts["suivies"], 1)
            piste = store.get_piste(piste["id"])
            self.assertEqual(piste["statut"], "suivie")
            self.assertEqual(piste["seen_count"], 2)

            run3 = store.start_run("cycle 3")
            counts = sync_pistes(
                store, run3, [{
                    "key": "autre_piste", "title": "Autre piste",
                    "detail": "Nouvelle piste.", "score": 5.0, "evidence": [],
                }],
                now="2026-12-17T12:00:00+00:00",
            )
            self.assertEqual(counts["total"], 2)
            self.assertEqual(counts["nouvelles"], 1)
            self.assertEqual(counts["disparues"], 1)
            self.assertEqual(store.get_piste(piste["id"])["statut"], "disparue")

            updated = store.update_piste_decision(
                piste["id"], "confirmee", note="Piste confirmée par l'équipe",
                now="2026-12-17T12:30:00+00:00",
            )
            self.assertEqual(updated["decision"], "confirmee")
            self.assertEqual(updated["note"], "Piste confirmée par l'équipe")
            self.assertEqual(store.piste_counts()["confirmees"], 1)
            self.assertEqual(canonical_piste_decision("infirmée"), "infirmee")
            with self.assertRaises(ValueError):
                canonical_piste_decision("peut-être")
            with self.assertRaises(ValueError):
                store.update_piste_decision(9999, "confirmee")
            with self.assertRaises(ValueError):
                store.update_piste_decision(piste["id"], "decision_bidon")

            # Un cycle sans découverte exploitable ne marque pas les pistes disparues
            # et n'enregistre pas le faux marqueur corpus_vide.
            counts = sync_pistes(
                store, store.start_run("cycle vide"), [],
                now="2026-12-17T13:00:00+00:00",
            )
            self.assertEqual(counts["total"], 2)
            self.assertEqual(counts["disparues"], 1)
            counts = sync_pistes(
                store, store.start_run("cycle corpus vide"), [{
                    "key": "corpus_vide", "title": "Aucune donnée collectée",
                    "detail": "", "score": 0.0, "evidence": [],
                }],
                now="2026-12-17T14:00:00+00:00",
            )
            self.assertEqual(counts["total"], 2)
            self.assertEqual(store.get_piste(piste["id"])["statut"], "disparue")

    def test_cli_pistes_lists_filters_and_updates(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli_pistes.sqlite")
            piste_id = store.save_piste({
                "piste_key": "care_pathway_gap",
                "title": "Parcours et diagnostic", "detail": "Détail", "score": 8.0,
                "evidence": [{"type": "article", "ref": "P1", "title": "Article"}],
                "first_seen_run": 1, "last_seen_run": 1,
            }, now="2026-12-17T09:00:00+00:00")
            with patch("swarm.Store", lambda: store):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["pistes"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(payload["compteurs"]["total"], 1)
                self.assertEqual(payload["pistes"][0]["id"], piste_id)
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "pistes", "--id", str(piste_id), "--decision", "confirmée",
                        "--note", "Validée",
                    ])
                self.assertEqual(code, 0)
                updated = json.loads(out.getvalue())
                self.assertEqual(updated["decision"], "confirmee")
                self.assertEqual(updated["note"], "Validée")
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["pistes", "--decision", "confirmee"])
                self.assertEqual(code, 0)
                self.assertEqual(len(json.loads(out.getvalue())["pistes"]), 1)
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(swarm.main(["pistes", "--id", "999", "--decision", "confirmee"]), 2)
                    self.assertEqual(swarm.main(["pistes", "--decision", "invalide"]), 2)
                self.assertIn("introuvable", err.getvalue())


class DepuisVisiteTests(unittest.TestCase):
    def test_since_last_visit_marker_decisions_and_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            backup_patch = patch.object(config, "BACKUP_DIR", Path(tmp) / "absent_backups")
            backup_patch.start()
            self.addCleanup(backup_patch.stop)
            store = Store(Path(tmp) / "visite.sqlite")
            absent_health = Path(tmp) / "absent.json"
            store.set_app_state(
                "derniere_visite_le", "2026-12-17T08:00:00+00:00",
                now="2026-12-17T08:00:00+00:00",
            )
            rid = store.save_review_item(
                "publication:pubmed:P1", "publication", "Menstrual migraine study",
                "Headache 2026", "pubmed", "https://example.org/p1", 1, 1,
                classe="pertinent", motif="", now="2026-12-17T09:00:00+00:00",
            )
            store.update_review_item(
                rid, status="retenu", note="Retenu", now="2026-12-17T10:00:00+00:00",
            )
            store.save_piste({
                "piste_key": "care_pathway_gap", "title": "Parcours et diagnostic",
                "detail": "Détail", "score": 8.0, "evidence": [],
                "first_seen_run": 1, "last_seen_run": 1,
            }, now="2026-12-17T09:30:00+00:00")
            run_id = store.start_run("Cycle test")
            store.sync_actions(
                run_id, [{"title": "Action récente", "horizon": "7 jours"}],
                now="2026-12-17T09:40:00+00:00",
            )
            end = datetime(2026, 12, 19, 0, 0, tzinfo=timezone.utc)
            payload = build_since_last_visit(
                store, now=end, limit=5, health_path=absent_health,
            )
            self.assertFalse(payload["premiere_visite"])
            self.assertEqual(payload["depuis"], "2026-12-17T08:00:00+00:00")
            self.assertEqual(len(payload["nouvelles_relectures"]), 1)
            self.assertEqual(len(payload["decisions_recentes"]), 1)
            self.assertEqual(len(payload["pistes_nouvelles"]), 1)
            self.assertEqual(len(payload["actions_evenements"]), 1)
            event = payload["actions_evenements"][0]
            self.assertEqual(event["title"], "Action récente")
            self.assertEqual(event["event"], "apparue")
            self.assertEqual(event["created_at"], "2026-12-17T09:40:00+00:00")
            self.assertIn("Depuis le 17/12/2026 08:00 UTC", payload["texte"])
            self.assertIn("**Relecture**", payload["texte"])
            self.assertIn("**Pistes**", payload["texte"])
            self.assertIn("**Actions**", payload["texte"])
            self.assertTrue(payload["texte"])

            # Un élément créé dans la même seconde que la borne n'est pas nouveau.
            boundary = build_since_last_visit(
                store, since="2026-12-17T09:00:00+00:00", limit=5,
                health_path=absent_health,
            )
            self.assertEqual(boundary["nouvelles_relectures"], [])
            self.assertEqual(len(boundary["decisions_recentes"]), 1)

            marked = mark_visit(store, when="2026-12-18T00:00:00+00:00")
            self.assertEqual(marked, "2026-12-18T00:00:00+00:00")
            self.assertEqual(store.get_app_state("derniere_visite_le"), marked)
            after = build_since_last_visit(
                store, now=datetime(2026, 12, 19, 1, 0, tzinfo=timezone.utc), limit=5,
                health_path=absent_health,
            )
            self.assertEqual(after["depuis"], marked)
            self.assertEqual(after["nouvelles_relectures"], [])
            self.assertEqual(after["decisions_recentes"], [])
            self.assertEqual(after["pistes_nouvelles"], [])
            self.assertEqual(after["actions_evenements"], [])
            self.assertIn("Aucun changement enregistré", after["texte"])

            other = Store(Path(tmp) / "visite_vide.sqlite")
            first = build_since_last_visit(
                other, now=datetime(2026, 12, 19, 0, 0, tzinfo=timezone.utc), limit=5,
                health_path=absent_health,
            )
            self.assertTrue(first["premiere_visite"])
            self.assertEqual(first["depuis"], "2026-12-12T00:00:00+00:00")
            self.assertIn("première visite", first["texte"])

    def test_cli_depuis_and_marquer(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli_visite.sqlite")
            store.save_review_item(
                "publication:pubmed:P1", "publication", "Menstrual migraine study",
                "Headache 2026", "pubmed", "https://example.org/p1", 1, 1,
                classe="pertinent", motif="",
            )
            with patch("swarm.Store", lambda: store):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["depuis", "--date", "2020-01-01", "--limite", "5"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertGreaterEqual(len(payload["nouvelles_relectures"]), 1)
                self.assertIn("texte", payload)
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["depuis", "--marquer"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertIn("marquee_le", payload)
                self.assertEqual(
                    store.get_app_state("derniere_visite_le"), payload["marquee_le"]
                )
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(swarm.main(["depuis", "--date", "pas-une-date"]), 2)
                self.assertIn("invalide", err.getvalue())


class SupervisionTests(unittest.TestCase):
    def test_supervision_snapshot_ok_then_alerts(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Recherche_Migraines"
            db = root / "research_swarm" / "data" / "swarm.sqlite"
            db.parent.mkdir(parents=True)
            store = Store(db)
            report_path = root / "RAPPORT_ESSAIM.md"
            report_path.write_text("# Rapport\n", encoding="utf-8")
            cycle_id = store.start_run("Cycle planifié")
            store.finish_run(cycle_id, "ok", {"scout": {}})
            backups = Path(tmp) / "backups"
            moment = datetime.now(timezone.utc)
            creer_sauvegarde(racine=root, out_dir=backups, keep=3, maintenant=moment)
            lock_path = Path(tmp) / "watch.lock"
            absent_health = Path(tmp) / "absent.json"
            now = moment + timedelta(minutes=5)
            snap = supervision_snapshot(
                store, now=now, report_path=report_path, lock_path=lock_path,
                backup_dir=backups, health_path=absent_health,
            )
            self.assertTrue(snap["ok"], snap["alertes"])
            self.assertEqual(snap["alertes"], [])
            self.assertEqual(snap["dernier_cycle"]["run_id"], cycle_id)
            self.assertFalse(snap["verrou"]["present"])
            self.assertIsNone(snap["point_reprise"])
            self.assertEqual(snap["derniere_sauvegarde"]["nom"], "sauvegarde_" + moment.strftime("%Y%m%d-%H%M%S") + ".zip")
            self.assertEqual(format_supervision_log(snap), "Supervision veille : OK")

            health_file = Path(tmp) / "etat_veille.json"
            health_file.write_text(json.dumps({"alertes": ["Source test en panne."]}), encoding="utf-8")
            with_health = supervision_snapshot(
                store, now=now, report_path=report_path, lock_path=lock_path,
                backup_dir=backups, health_path=health_file,
            )
            self.assertFalse(with_health["ok"])
            self.assertIn("Source test en panne.", " ".join(with_health["alertes"]))
            self.assertEqual(with_health["alertes_sante"], ["Source test en panne."])
            self.assertTrue(format_supervision_log(with_health).startswith("ALERTE SUPERVISION"))

            lock_path.write_text("999999\n", encoding="utf-8")
            pending = store.start_run("Cycle interrompu")
            store.save_cycle_checkpoint(
                pending, {"prochaine_etape": "reader"}, status="interrompu",
                now="2020-01-01T00:00:00+00:00",
            )
            os.utime(report_path, (0, 0))
            empty_backups = Path(tmp) / "backups_vides"
            failed = supervision_snapshot(
                store, now=now + timedelta(hours=1), report_path=report_path,
                lock_path=lock_path, backup_dir=empty_backups, health_path=absent_health,
            )
            alerts = " ".join(failed["alertes"])
            self.assertFalse(failed["ok"])
            self.assertIn("Verrou watch orphelin", alerts)
            self.assertIn("Point de reprise ancien", alerts)
            self.assertIn("Rapport ancien", alerts)
            self.assertIn("Aucune sauvegarde trouvée", alerts)
            self.assertTrue(format_supervision_log(failed).startswith("ALERTE SUPERVISION"))
            logs = []
            with patch("swarm.Store", lambda: store), \
                    patch("swarm.make_logger", lambda path=None: logs.append):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "controle", "--rapport", str(report_path),
                        "--verrou", str(lock_path), "--sauvegardes", str(empty_backups),
                        "--sante", str(absent_health),
                    ])
                self.assertEqual(code, 2)
                payload = json.loads(out.getvalue())
                self.assertFalse(payload["ok"])
                self.assertIn("Verrou watch orphelin", " ".join(payload["alertes"]))
                self.assertTrue(logs and logs[-1].startswith("ALERTE SUPERVISION"))

    def test_auto_backup_due_throttled_and_retention(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Recherche_Migraines"
            db = root / "research_swarm" / "data" / "swarm.sqlite"
            db.parent.mkdir(parents=True)
            store = Store(db)
            out = Path(tmp) / "backups"
            t0 = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
            first = sauvegarde_auto_si_due(
                store, every=2, racine=root, out_dir=out, keep=3, maintenant=t0,
            )
            self.assertIsNotNone(first)
            self.assertTrue(first["declenchee"])
            self.assertEqual(first["nom"], "sauvegarde_20261217-100000.zip")
            self.assertIn("première", first["motif"])
            self.assertIsNone(sauvegarde_auto_si_due(
                store, every=2, racine=root, out_dir=out, keep=3,
                maintenant=t0 + timedelta(minutes=5),
            ))

            def finish_cycle(label, stamp):
                rid = store.start_run(label)
                store.finish_run(rid, "ok", {"scout": {}})
                with store._conn() as conn:
                    conn.execute("UPDATE runs SET finished_at=? WHERE id=?", (stamp, rid))

            finish_cycle("cycle 1", "2026-12-17T10:30:00+00:00")
            self.assertIsNone(sauvegarde_auto_si_due(
                store, every=2, racine=root, out_dir=out, keep=3,
                maintenant=t0 + timedelta(minutes=45),
            ))
            finish_cycle("cycle 2", "2026-12-17T11:30:00+00:00")
            second = sauvegarde_auto_si_due(
                store, every=2, racine=root, out_dir=out, keep=3,
                maintenant=datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc),
            )
            self.assertIsNotNone(second)
            self.assertEqual(second["nom"], "sauvegarde_20261217-120000.zip")
            self.assertIn("2 cycle(s)", second["motif"])
            self.assertEqual(derniere_sauvegarde(out, now=t0)["nom"], "sauvegarde_20261217-120000.zip")
            self.assertIsNone(sauvegarde_auto_si_due(
                store, every=2, racine=root, out_dir=out, keep=3,
                maintenant=datetime(2026, 12, 17, 12, 30, tzinfo=timezone.utc),
            ))
            self.assertIsNone(sauvegarde_auto_si_due(
                store, every=0, racine=root, out_dir=out, keep=3,
                maintenant=datetime(2026, 12, 17, 13, 0, tzinfo=timezone.utc),
            ))
            self.assertEqual(len(list(out.glob("sauvegarde_*.zip"))), 2)

    def test_schema_three_database_lists_new_tables_and_migrates(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "schema3.sqlite"
            Store(db)
            conn = sqlite3.connect(str(db))
            conn.executescript(
                "DROP TABLE review_items;"
                "DROP TABLE pistes;"
                "DROP TABLE app_state;"
                "PRAGMA user_version = 3;"
            )
            conn.close()
            report = inspecter_base(db)
            self.assertTrue(report["ok"])
            self.assertEqual(report["schema_version"], 3)
            self.assertTrue(report["migration_requise"])
            self.assertEqual(
                report["elements_a_migrer"], ["review_items", "pistes", "app_state"]
            )
            Store(db)
            after = inspecter_base(db)
            self.assertTrue(after["ok"])
            self.assertTrue(after["schema_a_jour"])
            self.assertEqual(after["schema_version"], SCHEMA_VERSION)
            self.assertEqual(after["elements_a_migrer"], [])
