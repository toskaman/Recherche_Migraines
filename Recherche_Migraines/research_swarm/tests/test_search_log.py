"""Tests du journal de recherche reproductible et de son rapprochement PRISMA."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from tests.base import *  # noqa: F401,F403

from swarm_app.backup import SCHEMA_6_NEW_TABLES  # noqa: E402
from swarm_app.exports import export_data  # noqa: E402
from swarm_app.review_exports import build_prisma_counts, format_prisma_lines  # noqa: E402
from swarm_app.search_log import (  # noqa: E402
    SCOPE_FRANCE_TRIAL,
    SCOPE_PUBLICATION,
    SCOPE_TRIAL,
    SOURCE_ORDER,
    build_search_log_entries,
    normalize_search_entry,
    summarize_search_log,
)


class SearchLogTests(unittest.TestCase):
    def _scout_responses(self):
        openalex = {"results": [{
            "id": "https://openalex.org/W1",
            "doi": "https://doi.org/10.1000/abc",
            "title": "Menstrual migraine and triptans",
            "publication_year": 2024,
            "cited_by_count": 7,
        }]}
        return {
            "esearch.fcgi": json.dumps({"esearchresult": {"idlist": ["111", "222"]}}),
            "efetch.fcgi": PUBMED_XML_TWO,
            "clinicaltrials.gov": json.dumps(CTGOV_PAYLOAD),
            "api.openalex.org": json.dumps(openalex),
            "europepmc/webservices/rest/search": json.dumps(EPMC_PAYLOAD),
            "euclinicaltrials.eu": json.dumps({"trials": []}),
            "trialsearch.who.int": json.dumps({"trials": []}),
            **FRENCH_RESPONSES,
        }

    def _scout_context(self, tmp):
        return make_ctx(
            tmp,
            client=RouterClient(self._scout_responses(), france_payload=FRANCE_PAYLOAD),
            queries=["menstrual migraine", "menstrual migraine treatment"],
        )

    def test_entry_normalization_and_store_roundtrip(self):
        entry = normalize_search_entry(
            {
                "source": "CTIS", "query": "q", "results_count": 5,
                "filtered_count": 1, "duplicate_count": 2,
            },
            run_id=3, default_time="2026-12-18T10:00:00+00:00",
        )
        self.assertEqual(entry["source"], "ctis")
        self.assertEqual(entry["scope"], SCOPE_TRIAL)
        self.assertEqual(entry["retained_count"], 4)
        self.assertEqual(entry["duplicate_count"], 2)
        self.assertEqual(entry["new_count"], 2)
        self.assertEqual(entry["run_id"], 3)
        self.assertIsNone(normalize_search_entry({"source": "pubmed", "query": " "}))
        self.assertIsNone(normalize_search_entry("pas un dict"))

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "journal.sqlite")
            self.assertEqual(SCHEMA_VERSION, 7)
            count = store.save_search_log([
                {
                    "source": "pubmed", "query": "q1", "scope": SCOPE_PUBLICATION,
                    "searched_at": "2026-12-18T10:00:00+00:00",
                    "results_count": 5, "filtered_count": 2, "retained_count": 3,
                    "new_count": 2, "duplicate_count": 1,
                    "details": {"doublons_cycle": 1},
                },
                {
                    "source": "ctgov", "query": "q2",
                    "searched_at": "2026-12-18T10:00:01+00:00",
                    "results_count": 4, "filtered_count": 1,
                    "retained_count": 3, "new_count": 3, "duplicate_count": 0,
                },
                {
                    "source": "pubmed", "query": "q3",
                    "searched_at": "2026-12-18T10:00:02+00:00",
                    "results_count": 0, "filtered_count": 0,
                    "retained_count": 0, "new_count": 0, "duplicate_count": 0,
                    "error": "panne",
                },
                {"source": "pubmed", "query": ""},
            ], run_id=1, now="2026-12-18T09:00:00+00:00")
            self.assertEqual(count, 3)
            entries = store.list_search_log(chronological=True)
            self.assertEqual([e["query"] for e in entries], ["q1", "q2", "q3"])
            self.assertEqual([e["scope"] for e in entries], ["publication", "essai", "publication"])
            self.assertTrue(all(e["run_id"] == 1 for e in entries))
            self.assertEqual(entries[0]["searched_at"], "2026-12-18T10:00:00+00:00")
            self.assertEqual(entries[0]["details"], {"doublons_cycle": 1})
            self.assertEqual(entries[2]["error"], "panne")
            self.assertEqual(
                [e["query"] for e in store.list_search_log(source="pubmed", chronological=True)],
                ["q1", "q3"],
            )
            self.assertEqual(
                [e["query"] for e in store.list_search_log(scope="essai", chronological=True)],
                ["q2"],
            )
            self.assertEqual([e["query"] for e in store.list_search_log(limit=2)], ["q3", "q2"])
            counts = store.search_log_counts()
            self.assertEqual(counts["total"], 3)
            self.assertEqual(counts["resultats"], 9)
            self.assertEqual(counts["filtres"], 3)
            self.assertEqual(counts["retenus"], 6)
            self.assertEqual(counts["nouveaux"], 5)
            self.assertEqual(counts["doublons"], 1)
            self.assertEqual(counts["erreurs"], 1)
            self.assertEqual(counts["par_source"], {"pubmed": 2, "ctgov": 1})
            self.assertEqual(counts["par_perimetre"], {"publication": 2, "essai": 1})

            replaced = store.save_search_log([
                {
                    "source": "pubmed", "query": "q4", "searched_at": "2026-12-18T10:05:00+00:00",
                    "results_count": 1, "filtered_count": 0, "retained_count": 1,
                    "new_count": 1, "duplicate_count": 0,
                }
            ], run_id=1, replace_run=True, now="2026-12-18T10:05:00+00:00")
            self.assertEqual(replaced, 1)
            rows = store.list_search_log(run_id=1)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["query"], "q4")

            self.assertEqual(store.save_search_log([
                {"source": "openalex", "query": "q5", "searched_at": "2026-12-18T10:06:00+00:00"},
            ], replace_run=True, now="2026-12-18T10:06:00+00:00"), 1)
            self.assertEqual(store.save_search_log([
                {"source": "openalex", "query": "q6", "searched_at": "2026-12-18T10:07:00+00:00"},
            ], replace_run=True, now="2026-12-18T10:07:00+00:00"), 1)
            null_rows = [e for e in store.list_search_log() if e["run_id"] is None]
            self.assertEqual(len(null_rows), 1)
            self.assertEqual(null_rows[0]["query"], "q6")
            self.assertEqual(len(store.list_search_log(run_id=1)), 1)

    def test_schema_five_database_and_backup_migrate_search_log(self):
        self.assertEqual(set(SCHEMA_6_NEW_TABLES), {"search_log"})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Recherche_Migraines"
            (root / "research_swarm" / "data").mkdir(parents=True)
            db = root / DB_ARCHIVE_PATH
            Store(db)
            conn = sqlite3.connect(str(db))
            try:
                conn.execute("DROP TABLE search_log")
                conn.execute("PRAGMA user_version = 5")
                conn.commit()
            finally:
                conn.close()
            before = inspecter_base(db)
            self.assertTrue(before["ok"])
            self.assertEqual(before["schema_version"], 5)
            self.assertFalse(before["schema_a_jour"])
            self.assertTrue(before["migration_requise"])
            self.assertEqual(before["elements_a_migrer"], ["search_log"])

            out = Path(tmp) / "backups"
            moment = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
            result = creer_sauvegarde(racine=root, out_dir=out, keep=2, maintenant=moment)
            self.assertTrue(result["ok"])
            self.assertEqual(result["schema_version"], 5)
            verification = verifier_archive(Path(result["archive"]))
            self.assertTrue(verification["ok"])
            self.assertEqual(verification["base"]["schema_version"], 5)
            self.assertEqual(verification["base"]["elements_a_migrer"], ["search_log"])

            dest = Path(tmp) / "restauration"
            restored = restaurer_sauvegarde(Path(result["archive"]), dest)
            self.assertTrue(restored["ok"])
            restored_store = Store(dest / DB_ARCHIVE_PATH)
            self.assertEqual(restored_store.list_search_log(), [])
            after = inspecter_base(dest / DB_ARCHIVE_PATH)
            self.assertTrue(after["ok"])
            self.assertTrue(after["schema_a_jour"])
            self.assertEqual(after["schema_version"], SCHEMA_VERSION)
            self.assertEqual(after["elements_a_migrer"], [])
            self.assertEqual(after["compteurs"]["search_log"], 0)

    def test_scout_journal_counts_duplicates_and_prisma_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, store = self._scout_context(tmp)
            first_run = ctx.run_id
            result = ScoutAgent().run(ctx)
            self.assertTrue(result["ok"], result["errors"])
            self.assertEqual(result["errors"], [])
            entries = store.list_search_log(run_id=ctx.run_id, chronological=True)
            expected_sources = []
            for source in SOURCE_ORDER:
                expected_sources.extend([source] * (1 if source == "ctgov_france" else 2))
            self.assertEqual([e["source"] for e in entries], expected_sources)

            pubmed = [e for e in entries if e["source"] == "pubmed"]
            self.assertEqual(
                [e["query"] for e in pubmed],
                ["menstrual migraine", "menstrual migraine treatment"],
            )
            self.assertEqual(
                [
                    (e["results_count"], e["filtered_count"], e["retained_count"],
                     e["new_count"], e["duplicate_count"])
                    for e in pubmed
                ],
                [(2, 1, 1, 1, 0), (2, 1, 1, 0, 1)],
            )
            self.assertEqual(pubmed[1]["details"].get("doublons_cycle"), 1)
            self.assertEqual(pubmed[0]["details"].get("tri"), "relevance")
            self.assertEqual(pubmed[0]["details"].get("limite"), int(ctx.max_papers))
            openalex = [e for e in entries if e["source"] == "openalex"]
            self.assertEqual(len(openalex), 2)
            for item in openalex:
                self.assertEqual(item["results_count"], 1)
                self.assertEqual(item["new_count"], 0)
                self.assertEqual(item["duplicate_count"], 1)
                self.assertEqual(item["details"].get("doublons_cycle"), 1)
            epmc = [e for e in entries if e["source"] == "europepmc"]
            self.assertEqual([(e["new_count"], e["duplicate_count"]) for e in epmc], [(1, 0), (0, 1)])
            self.assertEqual(epmc[0]["details"].get("filtre"), "SRC:PPR")
            self.assertEqual(epmc[0]["details"].get("limite"), int(ctx.max_preprints))
            self.assertIn("{query}", epmc[0]["details"].get("gabarit_requete", ""))
            ctgov = [e for e in entries if e["source"] == "ctgov"]
            self.assertEqual([(e["new_count"], e["duplicate_count"]) for e in ctgov], [(1, 0), (0, 1)])
            for source in ("ctis", "ictrp"):
                rows = [e for e in entries if e["source"] == source]
                self.assertEqual(len(rows), 2)
                self.assertTrue(all(e["results_count"] == 0 and e["error"] == "" for e in rows))
            france = entries[-1]
            self.assertEqual(france["source"], "ctgov_france")
            self.assertEqual(france["query"], "migraine")
            self.assertEqual(france["scope"], SCOPE_FRANCE_TRIAL)
            self.assertEqual(france["results_count"], 1)
            self.assertEqual(france["filtered_count"], 0)
            self.assertEqual(france["new_count"], 1)
            self.assertEqual(france["duplicate_count"], 0)
            self.assertIn("France", france["details"].get("filtre", ""))
            self.assertEqual(france["details"].get("condition"), "migraine")
            self.assertIn("RECRUITING", str(france["details"].get("statuts") or ""))
            self.assertEqual(france["details"].get("limite"), int(config.FRANCE_WATCH_MAX))

            summary = summarize_search_log(entries)
            self.assertEqual(summary["total"], 13)
            totals = summary["totaux"]
            self.assertEqual(totals["resultats"], 15)
            self.assertEqual(totals["filtres"], 6)
            self.assertEqual(totals["retenus"], 9)
            self.assertEqual(totals["nouveaux"], 4)
            self.assertEqual(totals["doublons"], 5)
            self.assertEqual(totals["doublons_cycle"], 5)
            self.assertEqual(totals["doublons_corpus"], 0)
            self.assertEqual(totals["erreurs"], 0)
            self.assertEqual(summary["par_perimetre"]["publication"]["requetes"], 6)
            self.assertEqual(summary["par_perimetre"]["essai"]["requetes"], 6)
            self.assertEqual(summary["par_perimetre"]["essai_france"]["requetes"], 1)
            self.assertEqual(
                result["summary"]["journal_recherche"],
                {
                    "requetes": 13, "resultats": 15, "filtres": 6, "retenus": 9,
                    "nouveaux": 4, "doublons": 5, "erreurs_requetes": 0,
                },
            )

            prisma = build_prisma_counts(store)
            self.assertEqual(prisma["flux"]["identifies"], 3)
            self.assertEqual(prisma["flux"]["screenes"], 2)
            self.assertEqual(prisma["flux"]["doublons_exclus"], 1)
            journal = prisma["journal_recherche"]
            self.assertEqual(journal["entrees"], 13)
            self.assertEqual(journal["totaux"]["requetes"], 13)
            self.assertEqual(journal["publications"]["nouveaux"], 2)
            self.assertEqual(journal["publications"]["doublons"], 4)
            self.assertEqual(journal["rapprochement"]["statut"], "coherent")
            self.assertEqual(journal["rapprochement"]["ecart_screenes"], 0)
            self.assertEqual(journal["rapprochement"]["journal_nouveaux"], 2)
            self.assertEqual(journal["cycles"], [ctx.run_id])
            self.assertEqual(len(journal["dernieres_requetes"]), 13)
            self.assertTrue(any("doublons du journal" in w for w in journal["avertissements"]))
            lines = "\n".join(format_prisma_lines(prisma))
            self.assertIn("### Journal de recherche (requêtes API)", lines)
            self.assertIn("Rapprochement PRISMA (publications)", lines)
            self.assertIn("PubMed", lines)
            self.assertNotIn("None", lines)

            out = Path(tmp) / "exports"
            manifest = export_data(
                store, out, brief_markdown="# Brief\n", topic="Migraine",
                generated_at="2026-12-18 12:00 UTC",
            )
            self.assertEqual(len(manifest["fichiers"]), 26)
            for key in ("journal_recherche_csv", "journal_recherche_json"):
                self.assertIn(key, manifest["fichiers"])
                self.assertTrue(Path(manifest["fichiers"][key]).is_file())
            self.assertEqual(manifest["compteurs"]["journal_recherche"], 13)
            saved_json = json.loads((out / "journal_recherche.json").read_text(encoding="utf-8"))
            self.assertEqual(len(saved_json), 13)
            self.assertEqual(saved_json[0]["source"], "pubmed")
            self.assertIsInstance(saved_json[0]["details"], dict)
            self.assertNotIn("_marqueurs_nouveaux", saved_json[0]["details"])
            with (out / "journal_recherche.csv").open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle, delimiter=";"))
            self.assertEqual(len(rows), 13)
            self.assertEqual(rows[0]["source"], "pubmed")
            self.assertEqual(rows[0]["requete"], "menstrual migraine")
            self.assertEqual(rows[0]["nouveaux"], "1")
            csv_details = json.loads(rows[0]["details"])
            self.assertEqual(csv_details.get("tri"), "relevance")
            self.assertNotIn("_marqueurs_nouveaux", csv_details)
            saved_prisma = json.loads((out / "prisma.json").read_text(encoding="utf-8"))
            self.assertEqual(saved_prisma["journal_recherche"]["totaux"]["nouveaux"], 4)
            self.assertEqual(
                saved_prisma["journal_recherche"]["rapprochement"]["statut"], "coherent"
            )

            # Reprise du même cycle : mêmes compteurs, aucune bascule en doublon de corpus.
            same_run = ctx.run_id
            retry = ScoutAgent().run(ctx)
            self.assertTrue(retry["ok"], retry["errors"])
            retry_entries = store.list_search_log(run_id=same_run, chronological=True)
            self.assertEqual(len(retry_entries), 13)
            retry_totals = summarize_search_log(retry_entries)["totaux"]
            self.assertEqual(retry_totals["nouveaux"], 4)
            self.assertEqual(retry_totals["doublons"], 5)
            self.assertEqual(retry_totals["doublons_corpus"], 0)
            self.assertEqual(retry_totals["doublons_cycle"], 5)
            retry_prisma = build_prisma_counts(store)
            self.assertEqual(retry_prisma["journal_recherche"]["entrees"], 13)
            self.assertEqual(retry_prisma["journal_recherche"]["cycles"], [same_run])
            self.assertEqual(
                retry_prisma["journal_recherche"]["rapprochement"]["statut"], "coherent"
            )

            second_run = store.start_run("test 2")
            ctx.run_id = second_run
            result2 = ScoutAgent().run(ctx)
            self.assertTrue(result2["ok"], result2["errors"])
            entries2 = store.list_search_log(run_id=second_run, chronological=True)
            self.assertEqual(len(entries2), 13)
            totals2 = summarize_search_log(entries2)["totaux"]
            self.assertEqual(totals2["nouveaux"], 0)
            self.assertEqual(totals2["doublons"], 9)
            self.assertEqual(totals2["doublons_corpus"], 9)
            self.assertEqual(totals2["doublons_cycle"], 0)
            self.assertEqual(store.counts()["papers"], 3)
            self.assertEqual(store.counts()["trials"], 1)
            prisma2 = build_prisma_counts(store)
            self.assertEqual(prisma2["flux"]["identifies"], 3)
            self.assertEqual(prisma2["flux"]["screenes"], 2)
            self.assertEqual(prisma2["journal_recherche"]["entrees"], 26)
            self.assertEqual(prisma2["journal_recherche"]["publications"]["nouveaux"], 2)
            self.assertEqual(prisma2["journal_recherche"]["rapprochement"]["statut"], "coherent")
            self.assertEqual(prisma2["journal_recherche"]["cycles"], [first_run, second_run])

    def test_error_queries_are_journalized_without_fake_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, store = make_ctx(
                tmp, client=RouterClient(fail=True), queries=["menstrual migraine"],
            )
            result = ScoutAgent().run(ctx)
            self.assertFalse(result["ok"])
            entries = store.list_search_log(run_id=ctx.run_id, chronological=True)
            self.assertEqual([e["source"] for e in entries], list(SOURCE_ORDER))
            for entry in entries:
                self.assertTrue(entry["error"])
                self.assertEqual(entry["results_count"], 0)
                self.assertEqual(entry["filtered_count"], 0)
                self.assertEqual(entry["retained_count"], 0)
                self.assertEqual(entry["new_count"], 0)
                self.assertEqual(entry["duplicate_count"], 0)
            prisma = build_prisma_counts(store)
            journal = prisma["journal_recherche"]
            self.assertEqual(journal["totaux"]["erreurs"], len(SOURCE_ORDER))
            self.assertEqual(journal["publications"]["erreurs"], 3)
            self.assertEqual(journal["rapprochement"]["statut"], "requetes_en_erreur")
            self.assertIn("requête(s) de publication en erreur", journal["rapprochement"]["message"])
            lines = "\n".join(format_prisma_lines(prisma))
            self.assertIn("erreurs 7", lines)
            self.assertIn("statut : `requetes_en_erreur`", lines)

            # Un cycle suivant réussi ne reste pas bloqué sur les erreurs passées.
            ctx.run_id = store.start_run("test ok")
            ctx.queries = ["menstrual migraine", "menstrual migraine treatment"]
            ctx.client = RouterClient(self._scout_responses(), france_payload=FRANCE_PAYLOAD)
            result_ok = ScoutAgent().run(ctx)
            self.assertTrue(result_ok["ok"], result_ok["errors"])
            prisma_ok = build_prisma_counts(store)
            journal_ok = prisma_ok["journal_recherche"]
            self.assertEqual(journal_ok["totaux"]["erreurs"], len(SOURCE_ORDER))
            self.assertEqual(journal_ok["rapprochement"]["statut"], "coherent")
            self.assertEqual(journal_ok["rapprochement"]["ecart_screenes"], 0)
            self.assertIn(
                "requête(s) de publication en erreur",
                "\n".join(journal_ok["avertissements"]),
            )

    def test_journal_identity_matches_prisma_for_short_titles(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "court.sqlite")
            observations = [
                {
                    "source": "pubmed", "query": "q1", "scope": SCOPE_PUBLICATION,
                    "results_count": 1, "filtered_count": 0,
                    "kept": [{
                        "source": "pubmed", "source_id": "P1",
                        "title": "Menstrual migraine", "year": 2026,
                    }],
                },
                {
                    "source": "openalex", "query": "q2", "scope": SCOPE_PUBLICATION,
                    "results_count": 1, "filtered_count": 0,
                    "kept": [{
                        "source": "openalex", "source_id": "W1",
                        "title": "Menstrual migraine", "year": 2026,
                    }],
                },
            ]
            entries = build_search_log_entries(
                observations, store, run_id=1, now="2026-12-18T11:00:00+00:00"
            )
            store.save_search_log(entries, run_id=1)
            for obs in observations:
                store.upsert_publication(obs["kept"][0])
            prisma = build_prisma_counts(store)
            self.assertEqual(prisma["flux"]["identifies"], 2)
            self.assertEqual(prisma["flux"]["screenes"], 1)
            self.assertEqual(prisma["flux"]["doublons_exclus"], 1)
            journal = prisma["journal_recherche"]
            self.assertEqual(journal["publications"]["nouveaux"], 1)
            self.assertEqual(journal["publications"]["doublons"], 1)
            self.assertEqual(journal["publications"]["doublons_cycle"], 1)
            self.assertEqual(journal["rapprochement"]["statut"], "coherent")
            self.assertEqual(journal["rapprochement"]["ecart_screenes"], 0)

    def test_prisma_without_journal_never_invents_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "ancien.sqlite")
            store.upsert_publication({
                "source": "pubmed", "source_id": "P1",
                "title": "Menstrual migraine study", "year": 2026,
            })
            prisma = build_prisma_counts(store)
            self.assertEqual(prisma["flux"]["identifies"], 1)
            self.assertEqual(prisma["flux"]["screenes"], 1)
            journal = prisma["journal_recherche"]
            self.assertEqual(journal["entrees"], 0)
            self.assertEqual(journal["totaux"]["requetes"], 0)
            self.assertEqual(journal["rapprochement"]["statut"], "corpus_anterieur_au_journal")
            self.assertEqual(journal["rapprochement"]["journal_nouveaux"], 0)
            self.assertEqual(journal["rapprochement"]["ecart_screenes"], 1)
            warnings = "\n".join(journal["avertissements"])
            self.assertIn("Corpus antérieur au journal", warnings)
            lines = "\n".join(format_prisma_lines(prisma))
            self.assertIn("aucune requête de publication n'est journalisée", lines)
            self.assertIn("Corpus antérieur au journal", lines)
            self.assertNotIn("None", lines)

            empty = Store(Path(tmp) / "vide.sqlite")
            empty_prisma = build_prisma_counts(empty)
            self.assertEqual(
                empty_prisma["journal_recherche"]["rapprochement"]["statut"], "coherent"
            )
            self.assertIn(
                "corpus vide", empty_prisma["journal_recherche"]["rapprochement"]["message"]
            )

    def test_cli_journal_recherche_filters_and_alias(self):
        # Vérifie aussi que les compteurs et le bloc journal suivent le filtre.
        import swarm  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli.sqlite")
            store.save_search_log([
                {
                    "source": "pubmed", "query": "q1", "scope": SCOPE_PUBLICATION,
                    "searched_at": "2026-12-18T10:00:00+00:00",
                    "results_count": 2, "filtered_count": 0, "retained_count": 2,
                    "new_count": 2, "duplicate_count": 0,
                },
                {
                    "source": "pubmed", "query": "q2", "scope": SCOPE_PUBLICATION,
                    "searched_at": "2026-12-18T10:01:00+00:00",
                    "results_count": 2, "filtered_count": 0, "retained_count": 2,
                    "new_count": 0, "duplicate_count": 2,
                },
                {
                    "source": "ctgov", "query": "essai q", "scope": SCOPE_TRIAL,
                    "searched_at": "2026-12-18T10:02:00+00:00",
                    "results_count": 1, "filtered_count": 0, "retained_count": 1,
                    "new_count": 1, "duplicate_count": 0,
                },
            ], run_id=1)
            out = io.StringIO()
            with patch.object(swarm, "Store", lambda: store), redirect_stdout(out):
                code = swarm.main([
                    "journal-recherche", "--source", "pubmed",
                    "--perimetre", "publication", "--limite", "1",
                ])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["compteurs"]["total"], 2)
            self.assertEqual(payload["compteurs"]["par_source"], {"pubmed": 2})
            self.assertEqual(len(payload["entrees"]), 1)
            self.assertEqual(payload["entrees"][0]["query"], "q2")
            self.assertEqual(payload["journal_recherche"]["totaux"]["requetes"], 2)
            self.assertEqual(payload["journal_recherche"]["par_source"].keys(), {"pubmed"})
            self.assertEqual(
                payload["journal_recherche"]["filtre"],
                {"source": "pubmed", "perimetre": "publication"},
            )
            self.assertIn("journal_recherche", payload)

            out = io.StringIO()
            with patch.object(swarm, "Store", lambda: store), redirect_stdout(out):
                code = swarm.main(["journal", "--limite", "0"])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["compteurs"]["total"], 3)
            self.assertEqual(
                [e["query"] for e in payload["entrees"]],
                ["essai q", "q2", "q1"],
            )
            self.assertIn("rapprochement", payload["journal_recherche"])


if __name__ == "__main__":
    unittest.main()
