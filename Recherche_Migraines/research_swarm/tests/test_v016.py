"""Tests internes de la version 0.16.0 : identité, fiches, alertes, couverture,
tableau de bord et relecture traçable."""
from __future__ import annotations

import sqlite3
from urllib.parse import unquote

from tests.base import *  # noqa: F401,F403

from swarm_app.alertes import (  # noqa: E402
    collect_alerts,
    detect_retractions,
    format_alert_line,
    sync_alerts,
)
from swarm_app.backup import SCHEMA_5_NEW_TABLES  # noqa: E402
from swarm_app.dashboard import (  # noqa: E402
    build_dashboard,
    format_dashboard_short,
    render_dashboard_html,
)
from swarm_app.fiches import (  # noqa: E402
    build_reading_sheet,
    canonical_fiche_status,
    sync_reading_sheets,
)
from swarm_app.french_watch import fetch_sfetd  # noqa: E402
from swarm_app.identity import (  # noqa: E402
    apply_merge_decision,
    canonical_merge_status,
    compute_identity,
    sync_identity,
)
from swarm_app.parsers import (  # noqa: E402
    parse_ctis_trials,
    parse_ictrp_html,
    parse_ictrp_trials,
)
from swarm_app.review import (  # noqa: E402
    canonical_review_classe,
    rule_key_for,
    sync_review_items,
)
from swarm_app.sources import search_ctis, search_ictrp  # noqa: E402


class IdentityTests(unittest.TestCase):
    def test_compute_identity_links_preprint_and_trial_numbers(self):
        pubs = [
            {
                "source": "pubmed", "source_id": "12345",
                "title": "Menstrual migraine and CGRP", "doi": "10.1000/abc",
                "year": 2026, "url": "https://pubmed.ncbi.nlm.nih.gov/12345/",
            },
            {
                "source": "europepmc", "source_id": "PPR123",
                "title": "Menstrual migraine and CGRP", "journal": "medRxiv",
                "doi": "10.1101/2026.01.01.1", "year": 2026,
                "url": "https://doi.org/10.1101/2026.01.01.1",
            },
        ]
        trials = [
            {
                "source": "ctgov", "source_id": "NCT01234567",
                "title": "Triptans for menstrual migraine",
                "url": "https://clinicaltrials.gov/study/NCT01234567",
            },
            {
                "source": "ictrp", "source_id": "NCT01234567",
                "title": "Triptans for menstrual migraine",
                "url": "https://trialsearch.who.int/Trial2.aspx?TrialID=NCT01234567",
            },
        ]
        payload = compute_identity(pubs, trials)
        by_key = {link["entity_key"]: link for link in payload["links"]}
        self.assertEqual(
            by_key["publication:pubmed:12345"]["canonical_key"], "doi:10.1000/abc"
        )
        self.assertEqual(
            by_key["publication:europepmc:PPR123"]["canonical_key"], "doi:10.1000/abc"
        )
        self.assertEqual(
            by_key["publication:europepmc:PPR123"]["link_type"], "version"
        )
        self.assertEqual(
            by_key["essai:ctgov:NCT01234567"]["canonical_key"], "nct:NCT01234567"
        )
        self.assertEqual(
            by_key["essai:ictrp:NCT01234567"]["canonical_key"], "nct:NCT01234567"
        )
        self.assertEqual(payload["candidates"], [])

    def test_published_doi_wins_over_preprint_doi_in_both_orders(self):
        published = {
            "source": "pubmed", "source_id": "999",
            "title": "Menstrual migraine and CGRP", "doi": "10.9999/abc",
            "year": 2026, "url": "https://pubmed.ncbi.nlm.nih.gov/999/",
        }
        preprint = {
            "source": "europepmc", "source_id": "PPR999",
            "title": "Menstrual migraine and CGRP", "journal": "medRxiv",
            "doi": "10.1101/2026.01.01.9", "year": 2026,
        }
        for pubs in ([published, preprint], [preprint, published]):
            payload = compute_identity(pubs, [])
            by_key = {link["entity_key"]: link for link in payload["links"]}
            self.assertEqual(
                by_key["publication:pubmed:999"]["canonical_key"], "doi:10.9999/abc"
            )
            self.assertEqual(
                by_key["publication:europepmc:PPR999"]["canonical_key"],
                "doi:10.9999/abc",
            )
            self.assertEqual(
                by_key["publication:europepmc:PPR999"]["link_type"], "version"
            )

    def test_near_titles_become_candidates_and_human_merge_is_traced(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "identity.sqlite")
            pubs = [
                {
                    "source": "pubmed", "source_id": "P1",
                    "title": "Sumatriptan prophylaxis catamenial migraine attacks",
                    "year": 2026,
                },
                {
                    "source": "pubmed", "source_id": "P2",
                    "title": "Sumatriptan prophylaxis catamenial migraine attacks adults",
                    "year": 2026,
                },
            ]
            counts = sync_identity(store, pubs=pubs, now="2026-12-17T10:00:00+00:00")
            self.assertEqual(counts["liens"], 2)
            self.assertEqual(counts["candidats"], 1)
            self.assertEqual(counts["a_valider"], 1)
            candidate = store.list_merge_candidates()[0]
            self.assertIn("titres proches", candidate["reason"])
            updated = apply_merge_decision(
                store, candidate["id"], "fusionnee", note="Même étude",
                now="2026-12-17T11:00:00+00:00",
            )
            self.assertEqual(updated["status"], "fusionnee")
            self.assertEqual(updated["note"], "Même étude")
            links = store.list_evidence_links()
            self.assertTrue(any(link["link_type"] == "fusion_humaine" for link in links))
            self.assertEqual(store.identity_counts()["fusionnees"], 1)
            self.assertEqual(store.identity_counts()["grappes"], 2)
            reversed_decision = apply_merge_decision(
                store, candidate["id"], "ecartee", note="Finalement non",
                now="2026-12-17T12:00:00+00:00",
            )
            self.assertEqual(reversed_decision["status"], "ecartee")
            self.assertFalse(any(
                link["link_type"] == "fusion_humaine"
                for link in store.list_evidence_links()
            ))
            self.assertEqual(store.identity_counts()["grappes"], 2)
            self.assertEqual(store.identity_counts()["ecartees"], 1)
            self.assertEqual(canonical_merge_status("Écartée"), "ecartee")
            with self.assertRaises(ValueError):
                canonical_merge_status("inconnu")

    def test_cli_doublons_lists_and_updates_candidate(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli_doublons.sqlite")
            sync_identity(
                store,
                pubs=[
                    {"source": "pubmed", "source_id": "P1",
                     "title": "Sumatriptan prophylaxis catamenial migraine attacks",
                     "year": 2026},
                    {"source": "pubmed", "source_id": "P2",
                     "title": "Sumatriptan prophylaxis catamenial migraine attacks adults",
                     "year": 2026},
                ],
            )
            with patch("swarm.Store", lambda: store):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["doublons", "--liens"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(len(payload["candidats"]), 1)
                self.assertEqual(len(payload["liens"]), 2)
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "doublons", "--id", "1", "--statut", "ecartee", "--note", "Non",
                    ])
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out.getvalue())["status"], "ecartee")
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(swarm.main(["doublons", "--id", "999", "--statut", "fusionnee"]), 2)
                self.assertIn("introuvable", err.getvalue())


class FichesTests(unittest.TestCase):
    def test_reading_sheet_extracts_fields_and_verifies_citation(self):
        item = {
            "source": "pubmed", "source_id": "P1",
            "title": "Triptans for menstrual migraine: randomized trial",
            "abstract": (
                "Randomized trial in women with menstrual migraine. "
                "Sumatriptan versus placebo reduced pain by 45% (p<0.01). "
                "Limitations: small sample, open-label."
            ),
        }
        sheet = build_reading_sheet(item, "publication", "publication:pubmed:P1")
        self.assertEqual(sheet["design"], "essai randomisé")
        self.assertEqual(sheet["population"], "femmes")
        self.assertEqual(sheet["hormonal_link"], "menstruel")
        self.assertEqual(sheet["intervention"], "triptan")
        self.assertEqual(sheet["comparison"], "placebo")
        self.assertIn("45%", sheet["result"])
        self.assertIn("small sample", sheet["limits"])
        self.assertTrue(sheet["verifie"])
        self.assertTrue(sheet["citation"])
        self.assertEqual(sheet["status"], "a_relire")

        empty = build_reading_sheet({}, "publication", "publication:pubmed:P2")
        self.assertFalse(empty["verifie"])
        self.assertEqual(empty["citation"], "")
        self.assertEqual(empty["design"], "à vérifier")
        title_only = build_reading_sheet(
            {"title": "Menstrual migraine study"}, "publication", "publication:pubmed:P3"
        )
        self.assertFalse(title_only["verifie"])
        self.assertEqual(title_only["citation"], "Menstrual migraine study")

    def test_sync_reading_sheets_keeps_human_status_and_cli_updates(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fiches.sqlite")
            item = {
                "source": "pubmed", "source_id": "P1",
                "title": "Menstrual migraine cohort study",
                "abstract": "Cohort of women with menstrual migraine. Acupuncture reduced attacks by 30%.",
            }
            counts = sync_reading_sheets(
                store, pubs=[item], now="2026-12-17T10:00:00+00:00"
            )
            self.assertEqual(counts["total"], 1)
            self.assertEqual(counts["verifiees"], 1)
            sheet = store.list_reading_sheets()[0]
            store.update_reading_sheet_status(
                sheet["id"], "validee", note="Relu", now="2026-12-17T11:00:00+00:00"
            )
            sync_reading_sheets(
                store, pubs=[item], now="2026-12-17T12:00:00+00:00"
            )
            again = store.get_reading_sheet(sheet["id"])
            self.assertEqual(again["status"], "validee")
            self.assertEqual(again["note"], "Relu")
            self.assertEqual(canonical_fiche_status("Rejetée"), "rejetee")
            with self.assertRaises(ValueError):
                canonical_fiche_status("inconnu")

            with patch("swarm.Store", lambda: store):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["fiches", "--statut", "validee"])
                self.assertEqual(code, 0)
                self.assertEqual(len(json.loads(out.getvalue())["fiches"]), 1)
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["fiches", "--non-verifiees"])
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out.getvalue())["fiches"], [])
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "fiches", "--id", str(sheet["id"]), "--statut", "rejetee",
                        "--note", "Hors périmètre",
                    ])
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out.getvalue())["status"], "rejetee")
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "fiches", "--id", str(sheet["id"]), "--note", "Note seule",
                    ])
                self.assertEqual(code, 0)
                note_only = json.loads(out.getvalue())
                self.assertEqual(note_only["status"], "rejetee")
                self.assertEqual(note_only["note"], "Note seule")

    def test_sync_reading_sheets_preserves_curated_sheet_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fiches.sqlite")
            item = {
                "source": "pubmed", "source_id": "C1",
                "title": "Menstrual migraine cohort study",
                "abstract": "Cohort of women with menstrual migraine. Acupuncture reduced attacks by 30%.",
            }
            sync_reading_sheets(store, pubs=[item], now="2026-12-17T10:00:00+00:00")
            sheet = store.list_reading_sheets()[0]
            store.update_reading_sheet_status(
                sheet["id"], "a_relire",
                note="Réf. : fiche enrichie. Contenu enrichi manuellement ; ne pas écraser automatiquement.",
                now="2026-12-17T11:00:00+00:00",
            )
            with store._conn() as conn:
                conn.execute(
                    "UPDATE reading_sheets SET result=?, limits=? WHERE id=?",
                    ("Résultat vérifié manuellement", "Limites vérifiées manuellement", sheet["id"]),
                )
            changed = dict(item, title="Titre différent", abstract="Résumé différent sans chiffre.")
            sync_reading_sheets(store, pubs=[changed], now="2026-12-17T12:00:00+00:00")
            again = store.get_reading_sheet(sheet["id"])
            self.assertEqual(again["status"], "a_relire")
            self.assertEqual(again["result"], "Résultat vérifié manuellement")
            self.assertEqual(again["limits"], "Limites vérifiées manuellement")
            self.assertEqual(again["title"], "Menstrual migraine cohort study")
            self.assertTrue(again["note"].endswith("ne pas écraser automatiquement."))


class AlertesTests(unittest.TestCase):
    def test_collect_alerts_dedup_and_status_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "alertes.sqlite")
            run1 = store.start_run("cycle 1")
            trial = {
                "source": "ctgov", "source_id": "NCT01234567",
                "title": "Menstrual migraine trial", "status": "Recruiting",
                "countries": ["France"],
                "url": "https://clinicaltrials.gov/study/NCT01234567",
                "fetched_at": "2026-12-17T09:00:00+00:00",
            }
            pubs = [
                {
                    "source": "pubmed", "source_id": "P9",
                    "title": "Results of menstrual migraine trial NCT01234567",
                    "abstract": "Randomized trial results: 40% reduction (p=0.01).",
                    "url": "https://example.org/p9",
                    "fetched_at": "2026-12-17T09:00:00+00:00",
                },
                {
                    "source": "pubmed", "source_id": "P10",
                    "title": "Retracted: Menstrual migraine study",
                    "abstract": "This article has been retracted.",
                    "url": "https://example.org/p10",
                    "fetched_at": "2026-12-17T09:00:00+00:00",
                },
            ]
            french = [
                {
                    "source": "has", "source_id": "h1",
                    "title": "Recommandation migraine menstruelle",
                    "summary": "Mise à jour des recommandations.",
                    "url": "https://example.org/h1",
                    "first_seen_at": "2026-12-17T09:00:00+00:00",
                },
                {
                    "source": "ansm", "source_id": "a1",
                    "title": "Information de sécurité migraine",
                    "summary": "Sécurité des traitements.",
                    "url": "https://example.org/a1",
                    "first_seen_at": "2026-12-17T09:00:00+00:00",
                },
            ]
            deadlines = [{
                "id": "d1", "appel": "Appel X", "jalon": "Lettre",
                "date": "2026-12-20", "clos": False, "jours_restants": 3,
                "source": "https://example.org/appel",
            }]
            counts = sync_alerts(
                store, run1, pubs=pubs, trials=[trial], french_items=french,
                evaluated_deadlines=deadlines,
                run_started_at="2000-01-01T00:00:00+00:00",
                now="2026-12-17T10:00:00+00:00",
            )
            self.assertEqual(counts["total"], 6)
            self.assertEqual(counts["nouvelles_ce_cycle"], 6)
            kinds = {alert["kind"] for alert in store.list_alerts()}
            self.assertEqual(kinds, {
                "essai_france", "resultat_essai", "retractation",
                "recommandation", "securite", "echeance",
            })
            # collect_alerts ne modifie pas l'état persistant ; sync_alerts l'écrit.
            self.assertEqual(
                store.get_app_state("trial_status:ctgov:NCT01234567"), "recruiting"
            )
            self.assertEqual(
                collect_alerts(
                    store, run1, trials=[dict(trial, status="Completed")],
                    run_started_at="2026-12-17T10:00:00+00:00",
                ),
                [],
            )
            again = sync_alerts(
                store, run1, pubs=pubs, trials=[trial], french_items=french,
                evaluated_deadlines=deadlines,
                run_started_at="2000-01-01T00:00:00+00:00",
                now="2026-12-17T10:30:00+00:00",
            )
            self.assertEqual(again["total"], 6)
            self.assertEqual(again["nouvelles_ce_cycle"], 0)

            run2 = store.start_run("cycle 2")
            trial_done = dict(trial, status="Completed")
            counts2 = sync_alerts(
                store, run2, trials=[trial_done],
                run_started_at="2026-12-17T11:00:00+00:00",
                now="2026-12-17T11:00:00+00:00",
            )
            self.assertEqual(counts2["total"], 7)
            self.assertEqual(counts2["par_type"].get("essai_statut"), 1)
            self.assertFalse(counts2["par_type"].get("publication_resultat"))
            pub_only = {
                "source": "pubmed", "source_id": "P11",
                "title": "Menstrual migraine treatment results",
                "abstract": "Randomized trial: 35% reduction (p=0.02).",
                "url": "https://example.org/p11",
                "fetched_at": "2026-12-17T11:00:00+00:00",
            }
            counts3 = sync_alerts(
                store, store.start_run("cycle 3"), pubs=[pub_only],
                run_started_at="2026-12-17T11:00:00+00:00",
                now="2026-12-17T11:30:00+00:00",
            )
            self.assertEqual(counts3["par_type"].get("publication_resultat"), 1)
            status_alert = next(
                alert for alert in store.list_alerts() if alert["kind"] == "essai_statut"
            )
            self.assertIn("recruiting", status_alert["detail"])
            self.assertIn("completed", status_alert["detail"])
            self.assertIn("Changement de statut", format_alert_line(status_alert))

    def test_detect_retractions_openalex_and_crossref_structured(self):
        openalex_payload = {"meta": {"count": 4, "per_page": 50}, "results": [
            {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1000/retract",
             "title": "RETRACTED: Menstrual migraine study", "is_retracted": True, "is_pulled": True,
             "pull_notice_works": [{"id": "https://openalex.org/W11",
                                    "display_name": "Retraction: menstrual migraine study",
                                    "link_type": "retraction"}]},
            {"id": "https://openalex.org/W2", "doi": "https://doi.org/10.1000/pulled",
             "title": "Pulled study", "is_retracted": False, "is_pulled": True,
             "pull_notice_works": []},
            {"id": "https://openalex.org/W3", "doi": "https://doi.org/10.1000/normal",
             "title": "Normal study", "is_retracted": False, "is_pulled": False,
             "pull_notice_works": []},
            {"id": "https://openalex.org/W4", "doi": "https://doi.org/10.1000/crossref-only",
             "title": "Crossref only", "is_retracted": False, "is_pulled": False,
             "pull_notice_works": []},
        ]}
        crossref_retracted = {"status": "ok", "message": {
            "title": ["Retracted article"],
            "updated-by": [
                {"DOI": "10.1000/retract-notice", "type": "retraction", "label": "Retraction",
                 "source": "publisher", "updated": {"date-time": "2026-01-02T00:00:00Z"}},
                {"DOI": "10.1000/correction", "type": "correction", "label": "Correction",
                 "updated": {}},
            ],
        }}
        crossref_pulled = {"status": "ok", "message": {
            "title": ["Pulled study"],
            "updated-by": [{"DOI": "10.1000/eoc", "type": "expression_of_concern",
                            "label": "Expression of concern", "updated": {}}],
        }}
        crossref_normal = {"status": "ok", "message": {"title": ["Normal study"], "updated-by": []}}
        crossref_only = {"status": "ok", "message": {
            "title": ["Crossref only"],
            "updated-by": [{"DOI": "10.1000/withdraw-notice", "type": "withdrawal",
                            "label": "Withdrawal", "source": "publisher",
                            "updated": {"date-time": "2026-02-03T00:00:00Z"}}],
        }}
        calls = []

        class RetractionClient:
            def get_json(self, url, params=None, **kwargs):
                calls.append((url, dict(params or {})))
                if url.startswith(config.OPENALEX_URL):
                    return openalex_payload
                if url.startswith(config.CROSSREF_WORKS_URL):
                    doi = unquote(url[len(config.CROSSREF_WORKS_URL):])
                    return {
                        "10.1000/retract": crossref_retracted,
                        "10.1000/pulled": crossref_pulled,
                        "10.1000/normal": crossref_normal,
                        "10.1000/crossref-only": crossref_only,
                    }.get(doi, {"status": "ok", "message": {"title": [], "updated-by": []}})
                raise AssertionError(url)

        pubs = [
            {"source": "pubmed", "source_id": "P1",
             "title": "RETRACTED: Menstrual migraine study", "doi": "10.1000/RETRACT",
             "url": "https://pubmed.ncbi.nlm.nih.gov/1/"},
            {"source": "pubmed", "source_id": "P2", "title": "Pulled study",
             "doi": "10.1000/pulled", "url": "https://pubmed.ncbi.nlm.nih.gov/2/"},
            {"source": "pubmed", "source_id": "P3", "title": "Normal study",
             "doi": "10.1000/normal", "url": "https://pubmed.ncbi.nlm.nih.gov/3/"},
            {"source": "pubmed", "source_id": "P4", "title": "Crossref only",
             "doi": "10.1000/crossref-only", "url": "https://pubmed.ncbi.nlm.nih.gov/4/"},
            {"source": "pubmed", "source_id": "P5", "title": "Sans DOI"},
            {"source": "europepmc", "source_id": "PPR1",
             "title": "Preprint of the retracted study", "doi": "10.1000/retract"},
        ]
        with patch.object(config, "CONTACT_EMAIL", "veille@example.test"):
            result = detect_retractions(RetractionClient(), pubs)
        self.assertEqual(result["erreurs"], [])
        self.assertTrue(result["openalex_ok"])
        self.assertTrue(result["crossref_ok"])
        self.assertEqual(result["dois_verifies"], 4)
        openalex_calls = [(u, p) for u, p in calls if u.startswith(config.OPENALEX_URL)]
        crossref_calls = [(u, p) for u, p in calls if u.startswith(config.CROSSREF_WORKS_URL)]
        self.assertEqual(len(openalex_calls), 1)
        self.assertEqual(len(crossref_calls), 4)
        _url, params = openalex_calls[0]
        self.assertEqual(params["include_pulled"], "true")
        self.assertTrue(params["filter"].startswith("doi:"))
        self.assertIn("|", params["filter"])
        self.assertIn("is_retracted", params["select"])
        self.assertIn("is_pulled", params["select"])
        self.assertIn("pull_notice_works", params["select"])
        self.assertEqual(params["mailto"], "veille@example.test")
        self.assertTrue(all(p.get("mailto") == "veille@example.test" for _, p in crossref_calls))
        by_doi = {signal["doi"]: signal for signal in result["signaux"]}
        self.assertEqual(set(by_doi), {"10.1000/retract", "10.1000/pulled", "10.1000/crossref-only"})
        self.assertNotIn("10.1000/normal", by_doi)
        retracted = by_doi["10.1000/retract"]
        self.assertEqual(retracted["publication_key"], "publication:pubmed:P1")
        self.assertEqual(retracted["event_key"], "retractation:doi:10.1000/retract")
        self.assertEqual(retracted["publications"], [
            {"publication_key": "publication:pubmed:P1", "source": "pubmed", "source_id": "P1"},
            {"publication_key": "publication:europepmc:PPR1", "source": "europepmc", "source_id": "PPR1"},
        ])
        self.assertEqual(retracted["source"], "pubmed, europepmc")
        self.assertEqual(retracted["openalex_flags"], ["is_retracted", "is_pulled"])
        self.assertEqual([u["type"] for u in retracted["crossref_updates"]], ["retraction"])
        self.assertEqual(retracted["crossref_updates"][0]["date"], "2026-01-02")
        self.assertEqual(retracted["detected_by"], ["openalex", "crossref"])
        self.assertIn("Détection structurée (2 publications)", retracted["detail"])
        self.assertIn("OpenAlex : is_retracted, is_pulled", retracted["detail"])
        self.assertIn("Retraction du 2026-01-02 (DOI 10.1000/retract-notice)", retracted["detail"])
        self.assertIn("Retraction: menstrual migraine study", retracted["detail"])
        self.assertNotIn("…", retracted["detail"])
        pulled = by_doi["10.1000/pulled"]
        self.assertEqual(pulled["openalex_flags"], ["is_pulled"])
        self.assertEqual(pulled["crossref_updates"], [])
        self.assertEqual(pulled["detected_by"], ["openalex"])
        only = by_doi["10.1000/crossref-only"]
        self.assertEqual(only["openalex_flags"], [])
        self.assertEqual(only["crossref_updates"][0]["type"], "withdrawal")
        self.assertEqual(only["detected_by"], ["crossref"])

    def test_structured_retraction_alert_replaces_textual_and_dedupes(self):
        class MultiDoiClient:
            def get_json(self, url, params=None, **kwargs):
                if url.startswith(config.OPENALEX_URL):
                    return {"results": [
                        {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1000/retract",
                         "title": "RETRACTED: Menstrual migraine study",
                         "is_retracted": True, "is_pulled": True,
                         "pull_notice_works": [{"id": "https://openalex.org/W11",
                                                 "display_name": "Retraction notice",
                                                 "link_type": "retraction"}]},
                        {"id": "https://openalex.org/W2", "doi": "https://doi.org/10.1000/silent",
                         "title": "Menstrual migraine cohort",
                         "is_retracted": True, "is_pulled": False,
                         "pull_notice_works": []},
                    ]}
                if url.endswith("/10.1000/silent"):
                    return {"status": "ok", "message": {"title": ["Silent retraction"], "updated-by": [
                        {"DOI": "10.1000/silent-notice", "type": "retraction",
                         "label": "Retraction", "source": "publisher",
                         "updated": {"date-time": "2026-03-04T00:00:00Z"}},
                    ]}}
                return {"status": "ok", "message": {"title": ["Retracted article"], "updated-by": [
                    {"DOI": "10.1000/retract-notice", "type": "retraction",
                     "label": "Retraction", "source": "publisher",
                     "updated": {"date-time": "2026-01-02T00:00:00Z"}},
                ]}}

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "retract.sqlite")
            run1 = store.start_run("cycle 1")
            pub = {
                "source": "pubmed", "source_id": "P1",
                "title": "Retracted: Menstrual migraine study",
                "abstract": "This article has been retracted.",
                "doi": "10.1000/retract", "url": "https://pubmed.ncbi.nlm.nih.gov/1/",
                "fetched_at": "2026-12-17T09:00:00+00:00",
            }
            pub_same_doi = {
                "source": "europepmc", "source_id": "PPR1",
                "title": "Menstrual migraine study",
                "doi": "10.1000/retract", "url": "https://europepmc.org/article/PPR/PPR1",
                "fetched_at": "2026-12-17T09:00:00+00:00",
            }
            pub_silent = {
                "source": "pubmed", "source_id": "P3",
                "title": "Menstrual migraine cohort",
                "doi": "10.1000/silent", "url": "https://pubmed.ncbi.nlm.nih.gov/3/",
                "fetched_at": "2026-12-17T09:00:00+00:00",
            }
            pubs = [pub, pub_same_doi, pub_silent]
            check = detect_retractions(MultiDoiClient(), pubs)
            self.assertEqual(len(check["signaux"]), 2)
            by_doi = {signal["doi"]: signal for signal in check["signaux"]}
            self.assertEqual(len(by_doi["10.1000/retract"]["publications"]), 2)
            counts = sync_alerts(
                store, run1, pubs=pubs,
                run_started_at="2026-12-17T10:00:00+00:00",
                now="2026-12-17T10:00:00+00:00",
                retraction_signals=check["signaux"],
            )
            self.assertEqual(counts["par_type"].get("retractation"), 2)
            alerts = store.list_alerts(kind="retractation")
            self.assertEqual(len(alerts), 2)
            by_key = {alert["event_key"]: alert for alert in alerts}
            self.assertEqual(set(by_key), {
                "retractation:doi:10.1000/retract",
                "retractation:doi:10.1000/silent",
            })
            alert = by_key["retractation:doi:10.1000/retract"]
            self.assertEqual(alert["severity"], "haute")
            self.assertIn("Détection structurée (2 publications)", alert["detail"])
            self.assertIn("OpenAlex : is_retracted, is_pulled", alert["detail"])
            self.assertIn("Crossref : Retraction du 2026-01-02 (DOI 10.1000/retract-notice)", alert["detail"])
            silent = by_key["retractation:doi:10.1000/silent"]
            self.assertEqual(silent["severity"], "haute")
            self.assertIn("Détection structurée", silent["detail"])
            self.assertIn("Crossref : Retraction du 2026-03-04 (DOI 10.1000/silent-notice)", silent["detail"])
            again = sync_alerts(
                store, run1, pubs=pubs,
                run_started_at="2026-12-17T10:30:00+00:00",
                now="2026-12-17T10:30:00+00:00",
                retraction_signals=check["signaux"],
            )
            self.assertEqual(again["nouvelles_ce_cycle"], 0)
            self.assertEqual(again["par_type"].get("retractation"), 2)

    def test_detect_retractions_caps_dois_and_summarizes_crossref_errors(self):
        class FailingCrossrefClient:
            def get_json(self, url, params=None, **kwargs):
                if url.startswith(config.OPENALEX_URL):
                    return {"results": []}
                raise RuntimeError("Crossref panne")

        pubs = [
            {"source": "pubmed", "source_id": f"P{index}", "title": f"Study {index}",
             "doi": f"10.1000/{index}"}
            for index in range(7)
        ]
        result = detect_retractions(FailingCrossrefClient(), pubs)
        self.assertEqual(result["dois_verifies"], 7)
        self.assertEqual(result["dois_total"], 7)
        self.assertEqual(result["signaux"], [])
        crossref_errors = [err for err in result["erreurs"] if err["source"] == "crossref"]
        self.assertEqual(len(crossref_errors), 6)
        self.assertTrue(any("2 autre(s) erreur(s) Crossref" in err["error"] for err in crossref_errors))
        limited = detect_retractions(FailingCrossrefClient(), pubs, max_dois=3)
        self.assertEqual(limited["dois_verifies"], 3)
        self.assertEqual(limited["dois_total"], 7)

    def test_detect_retractions_degrades_and_handles_missing_crossref(self):
        class HttpNotFound(Exception):
            status = 404

        class PartialClient:
            def get_json(self, url, params=None, **kwargs):
                if url.startswith(config.OPENALEX_URL):
                    raise RuntimeError("OpenAlex panne")
                if url.endswith("/10.1000/absent"):
                    raise HttpNotFound("HTTP 404")
                return {"status": "ok", "message": {"title": ["Crossref only"], "updated-by": [
                    {"DOI": "10.1000/withdraw-notice", "type": "withdrawal",
                     "label": "Withdrawal", "source": "publisher",
                     "updated": {"date-time": "2026-02-03T00:00:00Z"}},
                ]}}

        pubs = [
            {"source": "pubmed", "source_id": "A", "title": "Absent",
             "doi": "10.1000/absent"},
            {"source": "pubmed", "source_id": "B", "title": "Crossref only",
             "doi": "10.1000/crossref-only"},
        ]
        result = detect_retractions(PartialClient(), pubs)
        self.assertFalse(result["openalex_ok"])
        self.assertTrue(result["crossref_ok"])
        self.assertEqual(len(result["signaux"]), 1)
        self.assertEqual(result["signaux"][0]["doi"], "10.1000/crossref-only")
        self.assertEqual(result["signaux"][0]["detected_by"], ["crossref"])
        self.assertEqual({err["source"] for err in result["erreurs"]}, {"openalex"})
        self.assertTrue(any("OpenAlex panne" in err["error"] for err in result["erreurs"]))
        self.assertFalse(any("404" in str(err.get("error")) for err in result["erreurs"]))

    def test_openalex_doi_batches_use_include_pulled_and_mailto(self):
        from swarm_app.sources import fetch_openalex_works_by_dois

        calls = []

        class BatchClient:
            def get_json(self, url, params=None, **kwargs):
                calls.append((url, dict(params or {})))
                return {"results": []}

        with patch.object(config, "CONTACT_EMAIL", ""):
            records = fetch_openalex_works_by_dois(BatchClient(), ["10.1000/a", "10.1000/b"])
        self.assertEqual(records, [])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1]["filter"], "doi:10.1000/a|10.1000/b")
        self.assertEqual(calls[0][1]["include_pulled"], "true")
        self.assertNotIn("mailto", calls[0][1])
        calls.clear()
        many = [f"10.1000/{index}" for index in range(55)]
        fetch_openalex_works_by_dois(BatchClient(), many, batch_size=50)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(calls[0][1]["filter"].split("|")), 50)
        self.assertEqual(len(calls[1][1]["filter"].split("|")), 5)

    def test_cli_alertes_lists_and_marks_seen(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli_alertes.sqlite")
            store.save_alert({
                "event_key": "essai_france:essai:ctgov:NCT1", "kind": "essai_france",
                "title": "Essai France", "detail": "Statut : Recruiting",
                "source": "ctgov", "url": "https://example.org/n1",
                "severity": "moyenne", "first_seen_run": 1, "last_seen_run": 1,
            })
            with patch("swarm.Store", lambda: store):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["alertes", "--nouvelles"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(len(payload["alertes"]), 1)
                self.assertEqual(payload["compteurs"]["nouvelles"], 1)
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["alertes", "--id", "1", "--vue"])
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out.getvalue())["status"], "vue")
                self.assertEqual(store.alert_counts()["vues"], 1)
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(swarm.main(["alertes", "--id", "999", "--vue"]), 2)
                self.assertIn("introuvable", err.getvalue())


class CoverageTests(unittest.TestCase):
    def test_parse_ctis_and_ictrp_payloads(self):
        ctis = parse_ctis_trials({"data": [{
            "ctNumber": "2024-500001-12-00",
            "ctTitle": "Triptans for menstrual migraine",
            "conditions": "Menstrual Migraine",
            "trialCountries": ["France:5", "Belgium:5"],
            "products": ["Sumatriptan"],
            "ctStatus": 5,
            "startDateEU": "17/10/2025",
            "sponsor": "CHU X",
            "trialPhase": "Phase III",
        }]})
        self.assertEqual(len(ctis), 1)
        self.assertEqual(ctis[0]["source"], "ctis")
        self.assertEqual(ctis[0]["source_id"], "2024-500001-12-00")
        self.assertEqual(ctis[0]["countries"], ["France", "Belgium"])
        self.assertEqual(ctis[0]["interventions"], ["Sumatriptan"])
        self.assertEqual(ctis[0]["status"], "Authorised")
        self.assertEqual(ctis[0]["year"], 2025)
        self.assertIn("ctis-public", ctis[0]["url"])

        ictrp = parse_ictrp_trials({"trials": [{
            "trial_id": "NCT01234567",
            "title": "Acupuncture for menstrual migraine",
            "recruitment_status": "Recruiting",
            "registration_date": "2023-01-02",
            "countries": ["France"],
            "interventions": ["Acupuncture"],
            "conditions": ["Migraine"],
        }]})
        self.assertEqual(len(ictrp), 1)
        self.assertEqual(ictrp[0]["source"], "ictrp")
        self.assertEqual(ictrp[0]["source_id"], "NCT01234567")
        self.assertEqual(ictrp[0]["year"], 2023)
        self.assertIn("Trial2.aspx", ictrp[0]["url"])
        self.assertEqual(len(parse_ctis_trials([{"ctNumber": "2024-1", "title": "T"}])), 1)
        self.assertEqual(len(parse_ictrp_trials([{"trial_id": "NCT1", "title": "T"}])), 1)
        self.assertEqual(parse_ctis_trials("pas une liste"), [])
        self.assertEqual(parse_ictrp_trials({"trials": ["pas un objet"]}), [])
        ictrp_html = (
            "<table><tr><td>Recruiting</td><td><span>NCT07634146</span></td>"
            "<td><a href='Trial2.aspx?TrialID=NCT07634146'>Menstrual migraine study</a></td>"
            "<td>2026-05-26</td></tr></table>"
        )
        parsed_html = parse_ictrp_html(ictrp_html)
        self.assertEqual(len(parsed_html), 1)
        self.assertEqual(parsed_html[0]["source_id"], "NCT07634146")
        self.assertEqual(parsed_html[0]["title"], "Menstrual migraine study")
        self.assertEqual(parsed_html[0]["status"], "Recruiting")
        self.assertEqual(parsed_html[0]["year"], 2026)
        self.assertIn("Trial2.aspx", parsed_html[0]["url"])

    def test_search_ctis_and_ictrp_use_clients(self):
        ctis_client = FakeClient(json.dumps({"trials": [{
            "ctNumber": "2024-500001-12-00", "title": "Essai CTIS",
        }]}))
        trials = search_ctis(ctis_client, "menstrual migraine")
        self.assertEqual(len(trials), 1)
        self.assertEqual(trials[0]["source"], "ctis")
        self.assertIn("euclinicaltrials.eu", ctis_client.calls[0])

        ictrp_client = FakeClient(json.dumps({"trials": [{
            "trial_id": "NCT01234567", "title": "Essai ICTRP",
        }]}))
        trials = search_ictrp(ictrp_client, "menstrual migraine")
        self.assertEqual(len(trials), 1)
        self.assertEqual(trials[0]["source"], "ictrp")
        self.assertIn("trialsearch.who.int", ictrp_client.calls[0])

        class HtmlIctrpClient:
            def ictrp_search(self, query):
                return (
                    "<tr><td>Recruiting</td><td><span>NCT1</span></td>"
                    "<td><a href='Trial2.aspx?TrialID=NCT1'>Essai HTML</a></td>"
                    "<td>2026-01-02</td></tr>"
                )

        trials = search_ictrp(HtmlIctrpClient(), "menstrual migraine")
        self.assertEqual(len(trials), 1)
        self.assertEqual(trials[0]["title"], "Essai HTML")

    def test_sfetd_falls_back_to_official_page_before_google_news(self):
        page = (
            "<html><body>"
            "<a href='/actualites/migraine-menstruelle-recommandation'>"
            "Migraine menstruelle : nouvelle recommandation</a>"
            "</body></html>"
        )
        client = RouterClient({
            "sfetd-douleur.org/feed/": "",
            "sfetd-douleur.org/actualites/": page,
            "news.google.com": "<rss></rss>",
        })
        items, errors = fetch_sfetd(client)
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 1)
        self.assertIn("secours:page officielle SFETD", items[0]["tags"])
        self.assertIn("Migraine menstruelle", items[0]["title"])

        # Flux principal joignable mais vide, page officielle en panne : pas d'erreur source.
        empty_rss = "<rss><channel><title>Vide</title></channel></rss>"
        broken_page_client = RouterClient({
            "sfetd-douleur.org/feed/": empty_rss,
            "sfetd-douleur.org/actualites/": "",
            "ansm.sante.fr/rss/": empty_rss,
            "ansm.sante.fr/actualites/": "",
            "ansm.sante.fr/informations-de-securite/": "",
            "news.google.com": empty_rss,
        })
        items, errors = fetch_sfetd(broken_page_client)
        self.assertEqual(items, [])
        self.assertEqual(errors, [])
        from swarm_app.french_watch import fetch_ansm
        items, errors = fetch_ansm(broken_page_client)
        self.assertEqual(items, [])
        self.assertEqual(errors, [])


class DashboardTests(unittest.TestCase):
    def test_dashboard_windows_comparison_series_and_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "dashboard.sqlite"
            store = Store(db)
            store.upsert_publication({
                "source": "pubmed", "source_id": "P1",
                "title": "Menstrual migraine recent", "year": 2026,
            })
            store.upsert_publication({
                "source": "pubmed", "source_id": "P2",
                "title": "Menstrual migraine previous", "year": 2026,
            })
            conn = sqlite3.connect(str(db))
            try:
                conn.execute(
                    "UPDATE publications SET fetched_at=? WHERE source_id='P1'",
                    ("2026-12-10T10:00:00+00:00",),
                )
                conn.execute(
                    "UPDATE publications SET fetched_at=? WHERE source_id='P2'",
                    ("2026-11-10T10:00:00+00:00",),
                )
                conn.commit()
            finally:
                conn.close()
            payload = build_dashboard(
                store, days=30, now="2026-12-17T12:00:00+00:00"
            )
            self.assertEqual(payload["jours"], 30)
            self.assertEqual(len(payload["serie_jours"]), 30)
            articles = payload["metriques"]["articles"]
            self.assertEqual(articles["courant"], 1)
            self.assertEqual(articles["precedent"], 1)
            self.assertEqual(articles["variation_pct"], 0.0)
            store.upsert_publication({
                "source": "pubmed", "source_id": "P3",
                "title": "Menstrual migraine extra", "year": 2026,
            })
            conn = sqlite3.connect(str(db))
            try:
                conn.execute(
                    "UPDATE publications SET fetched_at=? WHERE source_id='P3'",
                    ("2026-12-12T10:00:00+00:00",),
                )
                conn.commit()
            finally:
                conn.close()
            payload = build_dashboard(
                store, days=30, now="2026-12-17T12:00:00+00:00"
            )
            articles = payload["metriques"]["articles"]
            self.assertEqual(articles["courant"], 2)
            self.assertEqual(articles["variation_pct"], 100.0)
            self.assertIn("Tableau de bord", payload["texte"])
            self.assertIn("Tableau de bord 30 j", format_dashboard_short(payload))
            html_text = render_dashboard_html(payload)
            self.assertTrue(html_text.startswith("<!doctype html>"))
            self.assertNotIn("<script", html_text)
            self.assertIn("Nouveaux articles", html_text)

    def test_cli_tableau_writes_html(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli_tableau.sqlite")
            target = Path(tmp) / "sortie" / "tableau.html"
            with patch("swarm.Store", lambda: store):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "tableau", "--jours", "14", "--html", str(target),
                    ])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(payload["jours"], 14)
                self.assertEqual(payload["html_ecrit"], str(target.resolve()))
                self.assertNotIn("html", payload)
            self.assertTrue(target.exists())
            self.assertIn("Tableau de bord", target.read_text(encoding="utf-8"))


class ReviewTraceTests(unittest.TestCase):
    def test_batch_filter_history_rule_and_related(self):
        import swarm

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "review_trace.sqlite")
            store.save_review_item(
                "publication:pubmed:P1", "publication", "Menstrual migraine study",
                "Headache 2026", "pubmed", "https://example.org/p1", 1, 1,
                classe="pertinent", motif="", now="2026-12-17T09:00:00+00:00",
            )
            store.save_review_item(
                "action:7", "action", "Action à valider", "à faire", "neon", "", 1, 1,
                classe="a_verifier", motif="action proposée par l'IA à valider",
                now="2026-12-17T09:10:00+00:00",
            )
            store.save_review_item(
                "essai:ctgov:NCT01234567", "essai", "Essai migraine",
                "Recruiting", "ctgov", "https://example.org/n1", 1, 1,
                classe="pertinent", motif="", now="2026-12-17T09:20:00+00:00",
            )
            store.save_review_item(
                "benchmark:edol", "benchmark", "Repère eDOL", "écart",
                "benchmark", "https://example.org/edol", 1, 1,
                classe="a_verifier", motif="écart de chiffre à trancher",
                now="2026-12-17T09:30:00+00:00",
            )
            with patch("swarm.Store", lambda: store):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "revue", "--ids", "1,3", "--statut", "retenu",
                        "--classe", "pertinent", "--motif", "Lot revu",
                    ])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(len(payload["elements"]), 2)
                self.assertTrue(all(el["status"] == "retenu" for el in payload["elements"]))
                self.assertTrue(all(el["classe"] == "pertinent" for el in payload["elements"]))

                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["revue", "--historique", "--id", "1"])
                self.assertEqual(code, 0)
                decisions = json.loads(out.getvalue())["decisions"]
                self.assertEqual(len(decisions), 1)
                self.assertEqual(decisions[0]["old_status"], "a_verifier")
                self.assertEqual(decisions[0]["new_status"], "retenu")

                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "revue", "--type", "publication", "--statut", "retenu",
                        "--enregistrer-filtre", "publications_retenues",
                    ])
                self.assertEqual(code, 0)
                self.assertEqual(
                    json.loads(out.getvalue())["filtre"], "publications_retenues"
                )
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["revue", "--filtre", "publications_retenues"])
                self.assertEqual(code, 0)
                elements = json.loads(out.getvalue())["elements"]
                self.assertEqual([el["item_key"] for el in elements], ["publication:pubmed:P1"])

                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "revue", "--id", "2", "--classe", "a_verifier",
                        "--regle", "triptan", "--motif", "à revoir",
                    ])
                self.assertEqual(code, 0)
                rule = json.loads(out.getvalue())["regle"]
                self.assertEqual(rule["classe"], "a_verifier")
                self.assertEqual(rule["pattern"], "triptan")

                run_id = store.start_run("cycle règle")
                sync_review_items(
                    store, run_id,
                    pubs=[{
                        "source": "pubmed", "source_id": "P9",
                        "title": "Menstrual migraine treatment with triptans",
                        "abstract": "Randomized trial in menstrual migraine.",
                        "fetched_at": "2026-12-17T09:00:00+00:00",
                    }],
                    trials=[], french_items=[], verifications=[], actions=[],
                    run_started_at="2000-01-01T00:00:00+00:00",
                    now="2026-12-17T10:00:00+00:00",
                )
                by_key = {item["item_key"]: item for item in store.list_review_items(limit=None)}
                ruled = by_key["publication:pubmed:P9"]
                self.assertEqual(ruled["classe"], "a_verifier")
                self.assertTrue(ruled["motif"].startswith("règle humaine : à revoir"))
                # Une correction humaine de classe/motif survit au cycle suivant.
                store.update_review_item(
                    ruled["id"], classe="hors_sujet", motif="Correction humaine",
                    now="2026-12-17T10:15:00+00:00",
                )
                sync_review_items(
                    store, run_id,
                    pubs=[{
                        "source": "pubmed", "source_id": "P9",
                        "title": "Menstrual migraine treatment with triptans",
                        "abstract": "Randomized trial in menstrual migraine.",
                        "fetched_at": "2026-12-17T09:00:00+00:00",
                    }],
                    trials=[], french_items=[], verifications=[], actions=[],
                    run_started_at="2000-01-01T00:00:00+00:00",
                    now="2026-12-17T10:20:00+00:00",
                )
                kept = store.get_review_item(ruled["id"])
                self.assertEqual(kept["classe"], "hors_sujet")
                self.assertEqual(kept["motif"], "Correction humaine")
                # Atomicité CLI : un identifiant inconnu n'écrit rien.
                with patch("swarm.Store", lambda: store):
                    err = io.StringIO()
                    with redirect_stderr(err):
                        self.assertEqual(swarm.main([
                            "revue", "--ids", "1,999", "--statut", "ecarte",
                        ]), 2)
                    self.assertEqual(
                        store.get_review_item(1)["status"], "retenu"
                    )
                    err = io.StringIO()
                    with redirect_stderr(err):
                        self.assertEqual(swarm.main([
                            "revue", "--ids", "1", "--statut", "ecarte",
                            "--regle", "triptan",
                        ]), 2)
                    self.assertEqual(
                        store.get_review_item(1)["status"], "retenu"
                    )

                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["revue", "--regles"])
                self.assertEqual(code, 0)
                self.assertEqual(len(json.loads(out.getvalue())["regles"]), 1)
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["revue", "--desactiver-regle", str(rule["id"])])
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out.getvalue())["active"], 0)
                sync_review_items(
                    store, run_id,
                    pubs=[{
                        "source": "pubmed", "source_id": "P10",
                        "title": "Menstrual migraine treatment with triptans",
                        "abstract": "Randomized trial in menstrual migraine.",
                        "fetched_at": "2026-12-17T09:00:00+00:00",
                    }],
                    trials=[], french_items=[], verifications=[], actions=[],
                    run_started_at="2000-01-01T00:00:00+00:00",
                    now="2026-12-17T10:30:00+00:00",
                )
                by_key = {item["item_key"]: item for item in store.list_review_items(limit=None)}
                self.assertEqual(by_key["publication:pubmed:P10"]["classe"], "pertinent")
                self.assertEqual(by_key["publication:pubmed:P9"]["classe"], "hors_sujet")

            items = {item["item_key"]: item for item in store.list_review_items(limit=None)}
            self.assertEqual(items["action:7"]["related"], {"type": "action", "id": "7"})
            self.assertEqual(
                items["essai:ctgov:NCT01234567"]["related"],
                {"type": "essai", "source": "ctgov", "source_id": "NCT01234567"},
            )
            self.assertEqual(
                items["benchmark:edol"]["related"], {"type": "benchmark", "target": "edol"}
            )
            self.assertEqual(canonical_review_classe("Doublon"), "doublon_probable")
            self.assertEqual(rule_key_for("Triptan", "publication"), "publication:triptan")

    def test_report_sections_and_backup_schema_four_compatibility(self):
        report = build_report(
            "Migraine", ["menstrual migraine"], [], [], [], [], {"tests": "ok"},
            version="0.16.0",
            identity_counts={"liens": 2, "grappes": 1, "candidats": 1, "a_valider": 1},
            merge_candidates=[{
                "id": 1, "entity_type": "publication",
                "left_key": "publication:pubmed:P1", "right_key": "publication:pubmed:P2",
                "reason": "titres proches (90 %, mots communs 80 %)",
                "confidence": 0.85, "status": "a_valider", "note": "",
            }],
            fiche_items=[{
                "id": 1, "title": "Triptans et migraine menstruelle",
                "design": "essai randomisé", "population": "femmes",
                "hormonal_link": "menstruel", "intervention": "triptan",
                "result": "réduction de 45 %", "verifie": 1, "status": "a_relire",
            }],
            fiche_counts={"total": 1, "verifiees": 1, "a_verifier": 0,
                          "validees": 0, "rejetees": 0},
            alert_items=[{
                "kind": "essai_france", "title": "Essai France",
                "detail": "Statut : Recruiting", "status": "nouvelle",
            }],
            alert_counts={"total": 1, "nouvelles": 1, "vues": 0, "nouvelles_ce_cycle": 1},
            dashboard_summary="**Tableau de bord 30 j** : 1 cycle, 2 articles.",
        )
        self.assertIn("## 15. Identité et doublons des preuves", report)
        self.assertIn("## 16. Fiches de lecture structurées", report)
        self.assertIn("## 17. Alertes d'événements", report)
        self.assertIn("## 18. Tableau de bord longitudinal", report)
        self.assertIn("titres proches", report)
        self.assertIn("Triptans et migraine menstruelle", report)
        self.assertIn("Essai France", report)
        self.assertIn("Tableau de bord 30 j", report)

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "schema4.sqlite"
            Store(db)
            conn = sqlite3.connect(str(db))
            try:
                for table in SCHEMA_5_NEW_TABLES:
                    conn.execute(f"DROP TABLE {table}")
                conn.execute("PRAGMA user_version = 4")
                conn.commit()
            finally:
                conn.close()
            before = inspecter_base(db)
            self.assertEqual(before["schema_version"], 4)
            for table in SCHEMA_5_NEW_TABLES:
                self.assertIn(table, before["elements_a_migrer"])
            Store(db)
            after = inspecter_base(db)
            self.assertEqual(after["schema_version"], SCHEMA_VERSION)
            self.assertEqual(after["elements_a_migrer"], [])

    def test_schema_four_backup_restores_and_migrates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Recherche_Migraines"
            (root / "research_swarm" / "data").mkdir(parents=True)
            db = root / DB_ARCHIVE_PATH
            store = Store(db)
            store.upsert_publication({
                "source": "pubmed", "source_id": "1",
                "title": "Menstrual migraine", "year": 2026,
            })
            conn = sqlite3.connect(str(db))
            try:
                for table in SCHEMA_5_NEW_TABLES:
                    conn.execute(f"DROP TABLE {table}")
                conn.execute("PRAGMA user_version = 4")
                conn.commit()
            finally:
                conn.close()
            for rel in (
                "research_swarm/appels.json",
                "research_swarm/benchmark_reviews.json",
                "research_swarm/claims.json",
            ):
                (root / rel).write_text("{}", encoding="utf-8")
            (root / "RAPPORT_ESSAIM.md").write_text("# Rapport\n", encoding="utf-8")
            (root / "etat_veille.json").write_text('{"statut": "ok"}\n', encoding="utf-8")
            out = Path(tmp) / "backups"
            moment = datetime(2026, 12, 17, 13, 0, 0, tzinfo=timezone.utc)
            result = creer_sauvegarde(racine=root, out_dir=out, keep=2, maintenant=moment)
            self.assertTrue(result["ok"])
            self.assertEqual(result["schema_version"], 4)
            archive = Path(result["archive"])
            verification = verifier_archive(archive)
            self.assertTrue(verification["ok"])
            self.assertTrue(verification["base"]["migration_requise"])
            self.assertEqual(
                sorted(verification["base"]["elements_a_migrer"]),
                sorted(SCHEMA_5_NEW_TABLES),
            )
            dest = Path(tmp) / "restauration"
            restored = restaurer_sauvegarde(archive, dest)
            self.assertTrue(restored["ok"])
            restored_store = Store(dest / DB_ARCHIVE_PATH)
            self.assertEqual(len(restored_store.list_publications()), 1)
            after = inspecter_base(dest / DB_ARCHIVE_PATH)
            self.assertEqual(after["schema_version"], SCHEMA_VERSION)
            self.assertEqual(after["elements_a_migrer"], [])
