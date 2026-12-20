"""Actions suivies et gouvernance."""
from __future__ import annotations

from tests.base import *  # noqa: F401,F403

class ActionParsingTests(unittest.TestCase):
    def test_extract_actions_implications_and_checks(self):
        actions = extract_actions_from_answer(NEON_BRIEF_ANSWER)
        self.assertEqual(len(actions), 5)
        self.assertEqual([a["horizon"] for a in actions], ["7 jours"] * 3 + ["30 jours"] * 2)
        self.assertEqual(actions[2]["text"], "Arbitrer le GO/NO-GO avec un CHU partenaire.")
        self.assertEqual(actions[0]["source"], "neon")

        implications = extract_implications_from_answer(NEON_BRIEF_ANSWER)
        self.assertEqual(len(implications), 2)
        self.assertEqual(implications[0]["score"], "9.2")
        self.assertEqual(implications[0]["title"], "Consensus EHF 2026")
        self.assertIn("socle scientifique", implications[0]["text"])

        checks = extract_checks_from_answer(NEON_BRIEF_ANSWER)
        self.assertEqual(len(checks), 4)
        self.assertIn("Vérifier la date de l'appel APICIL", checks[0])
        self.assertIn("Reconfirmer les montants 2027", checks[2])
        self.assertNotIn("requetes_collecte", " ".join(checks))

    def test_extract_without_section5_and_statuses(self):
        self.assertEqual(extract_actions_from_answer("## 1. Ce qui est nouveau\nRien."), [])
        self.assertEqual(extract_actions_from_answer(""), [])
        self.assertEqual(canonical_action_status("Terminée"), "faite")
        self.assertEqual(canonical_action_status("en cours"), "en cours")
        with self.assertRaises(ValueError):
            canonical_action_status("peut-être")
        self.assertGreater(action_similarity("Rédiger la note APICIL", "Déposer la note APICIL"), 0.55)
        self.assertLess(action_similarity("Rédiger la note APICIL", "Créer un site web"), 0.48)
        self.assertLess(
            action_similarity(
                "Identifier un partenaire CHU.",
                "Arbitrer le GO/NO-GO avec un CHU partenaire.",
            ),
            0.55,
        )
        self.assertEqual(
            action_progress_short(
                {"id": 1, "status": "à faire", "first_seen_run": 2, "last_seen_run": 4, "seen_count": 3},
                current_run=5,
            ),
            "**à faire**, vue au cycle 4",
        )
        self.assertEqual(
            action_progress_short(
                {"id": 1, "status": "à faire", "first_seen_run": 5, "last_seen_run": 5, "seen_count": 1},
                current_run=5,
            ),
            "**à faire**, **nouvelle**",
        )

    def test_similarity_regressions_on_real_actions(self):
        verrouiller = (
            "Verrouiller le cahier des charges 1 page de « Ma fiche Migraine & Cycle » "
            "(grille J−2/J+3 sur 3 cycles, synthèse lisible en moins de 60 secondes, "
            "questions consultation, zéro score interprété, sans HIT-6 sous licence) "
            "sous forme de maquette PDF v0."
        )
        finaliser = (
            "Finaliser le cahier des charges fonctionnel et réglementaire de « Ma fiche Migraine & Cycle » "
            "(grille 3 cycles J−2/J+3, synthèse lisible en moins de 60 secondes, questions consultation, "
            "zéro score interprété, exclusion de HIT-6 sous licence, mode local sans serveur) — livrable : "
            "spécifications v1 + grille de conformité hors MDR (MDCG 2019-11), article 82 et Loi Jardé "
            "(RNIPH → CER + MR-004 ; RIPH 3 → CPP + MR-003)."
        )
        self.assertGreaterEqual(action_similarity(verrouiller, finaliser), 0.55)
        parrain = (
            "Identifier un parrain Ramsay Santé et décider du dépôt Fondation Ramsay Santé "
            "(ouverture 25 janv., clôture 19 mars)."
        )
        verifier = (
            "Vérifier l'accès à un parrain collaborateur ou médecin Ramsay Santé avant le 25 janvier 2027 — "
            "livrable : accord écrit de parrainage ou classement No-Go."
        )
        self.assertGreaterEqual(action_similarity(parrain, verifier), 0.55)

class ActionStoreTests(unittest.TestCase):
    def test_sync_actions_rephrase_new_action_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "a.sqlite")
            r1 = store.start_run("cycle 1")
            first = store.sync_actions(r1, [
                {"text": "Rédiger la note d'intention APICIL", "horizon": "7 jours"},
                {"text": "Produire le cahier des charges V0", "horizon": "30 jours"},
            ])
            self.assertEqual(len(first), 2)
            ids = [item["id"] for item in first]
            self.assertTrue(all(item["status"] == "à faire" for item in first))
            self.assertEqual([e["event"] for e in first[0]["events"]], ["apparue"])

            r2 = store.start_run("cycle 2")
            second = store.sync_actions(r2, [
                {"text": "Rédiger la note d'intention APICIL pour la fondation", "horizon": "7 jours"},
                {"text": "Produire le cahier des charges V1", "horizon": "30 jours"},
                {"text": "Nouvelle action terrain", "horizon": "30 jours"},
            ])
            self.assertEqual(len(second), 3)
            self.assertEqual([item["id"] for item in second[:2]], ids)
            self.assertEqual(second[0]["seen_count"], 2)
            self.assertEqual([e["event"] for e in second[0]["events"]], ["apparue", "revue"])
            self.assertEqual(second[2]["title"], "Nouvelle action terrain")

            again = store.sync_actions(r2, [{"text": "Rédiger la note d'intention APICIL pour la fondation", "horizon": "7 jours"}])
            self.assertEqual(again[0]["seen_count"], 2)
            self.assertEqual([e["event"] for e in again[0]["events"]], ["apparue", "revue"])

            updated = store.update_action_status(ids[0], "en cours", note="Relecture en cours")
            self.assertEqual(updated["status"], "en cours")
            self.assertEqual(updated["events"][-1]["event"], "statut")
            self.assertIn("à faire → en cours", updated["events"][-1]["detail"])
            note_only = store.update_action_status(ids[0], None, note="Point d'étape")
            self.assertEqual(note_only["events"][-1]["event"], "note")
            with self.assertRaises(ValueError):
                store.update_action_status(ids[0], "statut inconnu")
            with self.assertRaises(ValueError):
                store.update_action_status(999, "faite")
            self.assertEqual(len(store.list_actions()), 3)

    def test_merge_actions_moves_history_and_updates_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "m.sqlite")
            r1 = store.start_run("cycle 1")
            target = store.sync_actions(r1, [{"text": "Action principale", "horizon": "7 jours"}])[0]
            r2 = store.start_run("cycle 2")
            source = store.sync_actions(r2, [{"text": "Action en double", "horizon": "30 jours"}])[0]
            merged = store.merge_actions(source["id"], target["id"], note="doublon")
            self.assertEqual(merged["id"], target["id"])
            self.assertEqual(merged["title"], "Action principale")
            self.assertEqual(merged["first_seen_run"], r1)
            self.assertEqual(merged["last_seen_run"], r2)
            self.assertEqual(merged["seen_count"], 2)
            self.assertEqual(merged["horizon"], "30 jours")
            self.assertEqual(len(store.list_actions()), 1)
            revue = merged["events"][-1]
            self.assertEqual(revue["event"], "revue")
            self.assertIn(f"fusion de l'action #{source['id']}", revue["detail"])
            self.assertIn("doublon", revue["detail"])
            with self.assertRaises(ValueError):
                store.merge_actions(target["id"], target["id"])
            with self.assertRaises(ValueError):
                store.merge_actions(999, target["id"])

    def test_select_priority_actions_excludes_closed_and_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "a.sqlite")
            r1 = store.start_run("cycle 1")
            tracked = store.sync_actions(r1, [
                {"text": "Action trente jours", "horizon": "30 jours"},
                {"text": "Action sept jours", "horizon": "7 jours"},
                {"text": "Action close", "horizon": "7 jours"},
                {"text": "Action abandonnée", "horizon": "7 jours"},
            ])
            store.update_action_status(tracked[0]["id"], "en cours")
            store.update_action_status(tracked[2]["id"], "faite")
            store.update_action_status(tracked[3]["id"], "abandonnée")
            all_actions = store.list_actions()
            selected = select_priority_actions(tracked, all_actions, current_run=r1, max_actions=3)
            titles = [item["title"] for item in selected]
            self.assertEqual(titles[0], "Action sept jours")
            self.assertEqual(titles[1], "Action trente jours")
            self.assertNotIn("Action close", titles)
            self.assertNotIn("Action abandonnée", titles)
            for action in all_actions:
                if action["title"] in ("Action close", "Action abandonnée"):
                    pass
            self.assertLessEqual(len(selected), 3)

            deadline = {"id": "a", "appel": "Fondation test", "jalon": "Note", "date": "2027-01-15", "heure": "",
                        "source": "https://example.org", "statut": "à faire", "responsable": "Moi", "note": ""}
            evaluated = evaluate_deadlines([deadline], today=date(2026, 12, 16))
            items = fallback_action_items(evaluated)
            self.assertEqual(len(items), 3)
            self.assertEqual(items[0]["source"], "echeance")
            self.assertIn("Fondation test", items[0]["text"])
            generic = fallback_action_items([])
            self.assertEqual(len(generic), 3)
            self.assertTrue(all(item["source"] == "veille" for item in generic))

class ActionGovernanceTests(unittest.TestCase):
    def test_deadline_parsing_priority_sort_and_impact(self):
        today = date(2026, 12, 17)
        self.assertEqual(
            parse_action_deadline({"title": "Déposer le dossier 15 janv. 2027"}, today=today),
            date(2027, 1, 15),
        )
        self.assertEqual(
            parse_action_deadline({"title": "Répondre avant le 05/01/2027"}, today=today),
            date(2027, 1, 5),
        )
        self.assertEqual(
            parse_action_deadline({"title": "Relancer le 20 décembre"}, today=today),
            date(2026, 12, 20),
        )
        self.assertEqual(
            parse_action_deadline({"title": "Relancer le 5 janvier"}, today=today),
            date(2027, 1, 5),
        )
        self.assertEqual(
            parse_action_deadline({"title": "Action sans date", "horizon": "30 jours"}, today=today),
            date(2027, 1, 16),
        )
        self.assertIsNone(parse_action_deadline({"title": "Action sans date", "horizon": "veille"}, today=today))
        self.assertTrue(action_impact_high({"title": "Déposer la note d'intention APICIL"}))
        self.assertFalse(action_impact_high({"title": "Lire les actualités de la semaine"}))

        tracked = [
            {"id": 1, "title": "Lire la veille", "horizon": "30 jours", "status": "à faire",
             "first_seen_run": 5, "last_seen_run": 5, "seen_count": 1},
            {"id": 2, "title": "Déposer le dossier de candidature", "horizon": "30 jours", "status": "à faire",
             "first_seen_run": 5, "last_seen_run": 5, "seen_count": 1},
            {"id": 3, "title": "Répondre au guichet le 20 décembre", "horizon": "30 jours", "status": "à faire",
             "first_seen_run": 5, "last_seen_run": 5, "seen_count": 1},
            {"id": 4, "title": "Action sans date", "horizon": "30 jours", "status": "à faire",
             "first_seen_run": 5, "last_seen_run": 5, "seen_count": 1},
        ]
        self.assertLess(
            action_priority_key(tracked[2], today), action_priority_key(tracked[0], today)
        )
        selected = select_priority_actions(
            tracked, tracked, current_run=5, max_actions=3, today=today
        )
        self.assertEqual([item["title"] for item in selected], [
            "Répondre au guichet le 20 décembre",
            "Déposer le dossier de candidature",
            "Lire la veille",
        ])
        self.assertEqual(selected[0]["deadline_estimee"], "2026-12-20")
        self.assertEqual(selected[1]["deadline_estimee"], "2027-01-16")
        self.assertTrue(selected[1]["impact_eleve"])
        self.assertFalse(selected[2]["impact_eleve"])

    def test_review_actions_proposes_without_mutating(self):
        actions = [
            {"id": 1, "title": "Relancer le partenaire historique", "status": "à faire",
             "last_seen_run": 1, "first_seen_run": 1},
            {"id": 2, "title": "Préparer le budget annuel", "status": "en cours",
             "last_seen_run": 9, "first_seen_run": 9},
            {"id": 3, "title": "Action faite", "status": "faite", "last_seen_run": 1, "first_seen_run": 1},
            {"id": 4, "title": "Préparer Fondation test (échéance)", "status": "abandonnée", "horizon": "échéance",
             "first_seen_run": 1, "last_seen_run": 1},
            {"id": 5, "title": "Rédiger la note d'intention APICIL", "status": "à faire",
             "last_seen_run": 9, "first_seen_run": 9},
            {"id": 6, "title": "Rédiger la note d'intention APICIL pour la fondation", "status": "à faire",
             "last_seen_run": 9, "first_seen_run": 9},
        ]
        before = [dict(action) for action in actions]
        review = review_actions(actions, current_run=10, stale_cycles=6)
        self.assertEqual([item["id"] for item in review["actions_sans_revue"]], [1])
        self.assertEqual(review["actions_sans_revue"][0]["cycles_sans_revue"], 9)
        self.assertEqual(len(review["doublons_probables"]), 1)
        pair = review["doublons_probables"][0]
        self.assertEqual({pair["id_a"], pair["id_b"]}, {5, 6})
        self.assertGreaterEqual(pair["score"], ACTION_DUPLICATE_REVIEW_THRESHOLD)
        self.assertEqual([item["id"] for item in review["repli_abandonnees"]], [4])
        self.assertEqual(review["total_points"], 3)
        self.assertEqual(actions, before)
        self.assertEqual(review_actions(actions, current_run=None)["actions_sans_revue"], [])

    def test_cli_actions_revue(self):
        import swarm  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli.sqlite")
            r1 = store.start_run("cycle 1")
            store.sync_actions(r1, [{"text": "Action CLI", "horizon": "7 jours"}])
            store.finish_run(r1, "ok", {"scout": {"papers": 0}})
            r2 = store.start_run("cycle 2")
            store.finish_run(r2, "ok", {"scout": {"papers": 0}})
            r3 = store.start_run("Vérification seule")
            store.finish_run(r3, "ok", {"verify": {"ok": True}})
            with patch.object(swarm, "Store", lambda: store):
                out = io.StringIO()
                with patch("sys.stdout", out):
                    code = swarm.main(["actions", "--revue"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertIn("revue", payload)
                self.assertEqual(payload["cycle"], r2)
                self.assertIn("aucune clôture", payload["consigne"])
            self.assertEqual(store.list_actions()[0]["status"], "à faire")
