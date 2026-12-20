"""Tests des exports RIS/BibTeX/ASReview et du comptage PRISMA."""
from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from tests.base import Store, SynthesizerAgent, make_ctx
from swarm_app.exports import export_data
from swarm_app.fulltext import decide_fulltext
from swarm_app.review import sync_review_items
from swarm_app.review_exports import (
    ASREVIEW_HEADERS,
    build_asreview_csv,
    build_bibtex,
    build_prisma_counts,
    build_ris,
    format_prisma_lines,
    select_unique_publications,
)


class BibliographicExportTests(unittest.TestCase):
    def test_ris_bibtex_and_asreview_are_blind_bibliographic_exports(self):
        publications = [
            {
                "source": "pubmed", "source_id": "123",
                "title": "Menstrual migraine & CGRP_étude 100%",
                "abstract": "Efficacy of triptan in {menstrual} migraine: 50% & more.",
                "authors": ["Doe J", "Roe A"],
                "journal": "Céphalées & Migraine", "year": 2026,
                "doi": "10.1000/abc_def",
                "url": "https://example.org/a?x=1&y=2",
                "tags": ["animal", "preprint"], "study_type": "essai clinique",
            },
            {
                "source": "openalex", "source_id": "W9",
                "title": "Second study", "abstract": "", "authors": [],
                "journal": "Headache", "year": 2025, "doi": "",
                "url": "https://openalex.org/W9",
            },
        ]
        ris = build_ris(publications)
        self.assertEqual(ris.count("TY  - JOUR"), 2)
        self.assertIn("TI  - Menstrual migraine & CGRP_étude 100%", ris)
        self.assertIn("AU  - Doe, J", ris)
        self.assertIn("AU  - Roe, A", ris)
        self.assertIn("PY  - 2026", ris)
        self.assertIn("JO  - Céphalées & Migraine", ris)
        self.assertIn("JF  - Céphalées & Migraine", ris)
        self.assertIn("DO  - 10.1000/abc_def", ris)
        self.assertIn("UR  - https://example.org/a?x=1&y=2", ris)
        self.assertIn("ID  - publication:pubmed:123", ris)
        self.assertIn("AB  - Efficacy of triptan in {menstrual} migraine: 50% & more.", ris)
        self.assertEqual(ris.count("ER  - "), 2)
        self.assertNotIn("animal", ris)
        self.assertNotIn("preprint", ris)
        self.assertNotIn("essai clinique", ris)
        self.assertNotIn("qualification", ris)
        self.assertNotIn("statut", ris)
        self.assertEqual(build_ris([]), "")

        bib = build_bibtex(publications)
        self.assertIn("@article{pub_pubmed_123,", bib)
        self.assertIn(r"title = {Menstrual migraine \& CGRP\_étude 100\%}", bib)
        self.assertIn(r"author = {Doe, J and Roe, A}", bib)
        self.assertIn(r"journal = {Céphalées \& Migraine}", bib)
        self.assertIn("year = {2026}", bib)
        self.assertIn("doi = {10.1000/abc_def}", bib)
        self.assertIn("url = {https://example.org/a?x=1&y=2}", bib)
        percent_bib = build_bibtex([{
            "source": "pubmed", "source_id": "pct", "title": "Pct",
            "url": "https://example.org/a%20b", "doi": "10.1000/a%b",
        }])
        self.assertIn("url = {https://example.org/a%20b}", percent_bib)
        self.assertIn("doi = {10.1000/a%b}", percent_bib)
        self.assertIn(r"abstract = {Efficacy of triptan in \{menstrual\} migraine: 50\% \& more.}", bib)
        self.assertIn("@article{pub_openalex_W9,", bib)
        self.assertNotIn("animal", bib)
        self.assertNotIn("preprint", bib)
        self.assertNotIn("essai clinique", bib)
        self.assertNotIn("statut", bib)
        self.assertEqual(build_bibtex([]), "")
        duplicate_keys = build_bibtex([publications[0], dict(publications[0])])
        self.assertIn("@article{pub_pubmed_123_2,", duplicate_keys)
        special_names = [{
            "source": "pubmed", "source_id": "corp", "title": "Corp",
            "authors": ["Güvener YÖ", "START Study", "American Headache Society"],
        }]
        special_ris = build_ris(special_names)
        self.assertIn("AU  - Güvener, YÖ", special_ris)
        self.assertIn("AU  - START Study", special_ris)
        self.assertIn("AU  - American Headache Society", special_ris)
        special_bib = build_bibtex(special_names)
        self.assertIn(
            "author = {Güvener, YÖ and {START Study} and {American Headache Society}}",
            special_bib,
        )

        asreview = build_asreview_csv(publications)
        rows = list(csv.reader(io.StringIO(asreview)))
        self.assertEqual(tuple(rows[0]), ASREVIEW_HEADERS)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1][0], "publication:pubmed:123")
        self.assertEqual(rows[1][1], "Menstrual migraine & CGRP_étude 100%")
        self.assertEqual(rows[1][3], "Doe J;Roe A")
        self.assertEqual(rows[1][6], "10.1000/abc_def")
        self.assertNotIn("inclusion", asreview.lower())
        self.assertNotIn("label", asreview.lower())
        self.assertNotIn("animal", asreview)
        self.assertNotIn("essai clinique", asreview)
        empty_rows = list(csv.reader(io.StringIO(build_asreview_csv([]))))
        self.assertEqual(tuple(empty_rows[0]), ASREVIEW_HEADERS)

    def test_select_unique_publications_keeps_one_richer_record_per_cluster(self):
        preprint = {
            "source": "europepmc", "source_id": "PPR1", "title": "Migraine preprint",
            "doi": "10.1000/dup", "year": 2025,
        }
        published = {
            "source": "pubmed", "source_id": "42", "title": "Migraine article",
            "doi": "10.1000/dup", "year": 2026, "journal": "Headache",
            "abstract": "Résumé complet.", "authors": ["Doe J"],
            "url": "https://pubmed.ncbi.nlm.nih.gov/42/",
        }
        unique = select_unique_publications([preprint, published])
        self.assertEqual(len(unique), 1)
        self.assertEqual(unique[0]["source_id"], "42")
        self.assertEqual(select_unique_publications([]), [])


class PrismaCountTests(unittest.TestCase):
    def _store_with_records(self, tmp: str) -> Store:
        store = Store(Path(tmp) / "prisma.sqlite")
        store.upsert_publication({
            "source": "pubmed", "source_id": "1", "title": "P1",
            "doi": "10.1000/a", "year": 2026,
        })
        store.upsert_publication({
            "source": "europepmc", "source_id": "PPR1", "title": "P1 version",
            "doi": "10.1000/a", "year": 2026,
        })
        store.upsert_publication({
            "source": "pubmed", "source_id": "3", "title": "P3",
            "doi": "10.1000/c", "year": 2026,
        })
        store.upsert_publication({
            "source": "pubmed", "source_id": "4", "title": "P4",
            "doi": "10.1000/d", "year": 2026,
        })
        store.upsert_publication({
            "source": "pubmed", "source_id": "5", "title": "P5",
            "doi": "10.1000/e", "year": 2026,
        })
        store.upsert_publication({
            "source": "pubmed", "source_id": "6", "title": "P6",
            "doi": "10.1000/f", "year": 2026,
        })
        store.upsert_publication({
            "source": "openalex", "source_id": "W7", "title": "P6 version",
            "doi": "10.1000/f", "year": 2026,
        })
        statuses = {
            "publication:pubmed:1": ("retenu", "pertinent"),
            "publication:europepmc:PPR1": ("a_verifier", "preprint"),
            "publication:pubmed:3": ("ecarte", "pertinent"),
            "publication:pubmed:4": ("a_verifier", "pertinent"),
            "publication:pubmed:6": ("retenu", "pertinent"),
            "publication:openalex:W7": ("ecarte", "pertinent"),
        }
        for key, (status, classe) in statuses.items():
            item_id = store.save_review_item(
                key, "publication", key, "", "pubmed", "", 1, 1, classe=classe
            )
            if status:
                store.update_review_item(item_id, status=status)
        return store

    def test_prisma_uses_human_statuses_and_identity_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store_with_records(tmp)
            counts = build_prisma_counts(store, generated_at="2026-12-18 12:00 UTC")
            flow = counts["flux"]
            self.assertEqual(flow["identifies"], 7)
            self.assertEqual(flow["doublons_exclus"], 2)
            self.assertEqual(flow["exclus_par_automatisation"], 0)
            self.assertEqual(flow["screenes"], 5)
            self.assertEqual(flow["exclus_screening_humain"], 1)
            self.assertEqual(flow["retenus_humain"], 1)
            self.assertEqual(flow["en_attente_screening_humain"], 2)
            self.assertEqual(flow["conflits_humains"], 1)
            self.assertEqual(
                flow["exclus_screening_humain"] + flow["retenus_humain"]
                + flow["en_attente_screening_humain"] + flow["conflits_humains"],
                flow["screenes"],
            )
            prisma = counts["prisma_2020"]
            self.assertEqual(prisma["screening"]["records_screened"], 5)
            self.assertEqual(prisma["identification"]["duplicate_records_removed"], 2)
            self.assertEqual(
                prisma["identification"]["records_marked_ineligible_by_automation_tools"], 0
            )
            self.assertEqual(prisma["included"]["studies_included_by_human_decision"], 0)
            self.assertEqual(prisma["screening"]["human_decision_conflicts"], 1)
            self.assertEqual(prisma["screening"]["reports_sought_for_retrieval"], 1)
            self.assertEqual(prisma["screening"]["reports_not_retrieved"], 0)
            self.assertEqual(prisma["screening"]["reports_assessed_for_eligibility"], 0)
            self.assertEqual(prisma["screening"]["reports_excluded"], 0)
            self.assertEqual(prisma["screening"]["reports_retrieval_pending"], 1)
            self.assertEqual(counts["texte_integral"]["statuts"]["a_recuperer"], 1)
            details = counts["decisions_humaines"]
            self.assertEqual(details["statuts_par_fiche"]["retenu"], 2)
            self.assertEqual(details["statuts_par_fiche"]["ecarte"], 2)
            self.assertEqual(details["statuts_par_fiche"]["a_verifier"], 2)
            # P5 n'a aucune fiche de relecture et reste en attente.
            self.assertEqual(details["publications_avec_fiche_relecture"], 4)
            self.assertEqual(details["publications_sans_fiche_relecture"], 1)
            lines = "\n".join(format_prisma_lines(counts))
            self.assertIn("### Comptage PRISMA (tri humain)", lines)
            self.assertIn("| Retenus au screening (décision humaine) | 1 |", lines)
            self.assertIn("| Inclus après texte intégral (décision humaine) | 0 |", lines)
            self.assertIn("Aucun motif d'exclusion au texte intégral enregistré.", lines)
            self.assertIn("Aucune", counts["principe"])
            self.assertIn("jamais", lines)
            self.assertNotIn("None", lines)

    def test_prisma_empty_store_has_zero_flow_and_exports_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "empty.sqlite")
            counts = build_prisma_counts(store)
            self.assertEqual(counts["flux"]["identifies"], 0)
            self.assertEqual(counts["flux"]["screenes"], 0)
            self.assertEqual(counts["flux"]["retenus_humain"], 0)
            out = Path(tmp) / "exports"
            manifest = export_data(store, out, brief_markdown="# Brief\n", topic="Migraine")
            self.assertTrue((out / "articles.ris").exists())
            self.assertTrue((out / "articles.bib").exists())
            self.assertTrue((out / "asreview.csv").exists())
            self.assertTrue((out / "prisma.json").exists())
            self.assertEqual(len(manifest["fichiers"]), 26)
            self.assertEqual(manifest["prisma"]["flux"]["screenes"], 0)
            self.assertTrue((out / "journal_recherche.csv").exists())
            self.assertTrue((out / "journal_recherche.json").exists())
            self.assertTrue((out / "texte_integral.csv").exists())
            self.assertTrue((out / "texte_integral.json").exists())
            self.assertEqual(manifest["compteurs"]["texte_integral"], 0)

    def test_export_data_writes_blind_exports_and_prisma_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store_with_records(tmp)
            out = Path(tmp) / "exports"
            manifest = export_data(
                store, out, brief_markdown="# Brief\n", topic="Migraine",
                generated_at="2026-12-18 12:00 UTC",
            )
            for key in (
                "articles_ris", "articles_bib", "asreview_csv", "prisma_json",
                "texte_integral_csv", "texte_integral_json",
            ):
                self.assertIn(key, manifest["fichiers"])
                self.assertTrue(Path(manifest["fichiers"][key]).exists())
            self.assertEqual(len(manifest["fichiers"]), 26)
            self.assertEqual(manifest["compteurs"]["texte_integral"], 1)
            self.assertEqual(manifest["prisma"]["flux"]["screenes"], 5)
            self.assertEqual(manifest["prisma"]["flux"]["conflits_humains"], 1)
            self.assertIn("Aucune décision d'inclusion", manifest["avertissement_revue"])
            ris_text = (out / "articles.ris").read_text(encoding="utf-8")
            bib_text = (out / "articles.bib").read_text(encoding="utf-8")
            asreview_lines = (out / "asreview.csv").read_text(encoding="utf-8").splitlines()
            # Une fiche par grappe canonique : 5 screenés PRISMA = 5 exports.
            self.assertEqual(ris_text.count("TY  - JOUR"), 5)
            self.assertEqual(ris_text.count("ER  - "), 5)
            self.assertEqual(bib_text.count("@article{"), 5)
            self.assertEqual(len(asreview_lines) - 1, 5)
            self.assertEqual(len(asreview_lines) - 1, manifest["prisma"]["flux"]["screenes"])
            self.assertIn("@article{pub_pubmed_1,", bib_text)
            # Aucune qualification ni décision humaine dans les exports aveugles.
            for text in (ris_text, bib_text):
                self.assertNotIn("pertinent", text)
                self.assertNotIn("preprint", text)
                self.assertNotIn("retenu", text)
                self.assertNotIn("ecarte", text)
            asreview_text = (out / "asreview.csv").read_text(encoding="utf-8")
            self.assertTrue(asreview_text.startswith(",".join(ASREVIEW_HEADERS) + "\n"))
            self.assertNotIn("pertinent", asreview_text)
            self.assertNotIn("ecarte", asreview_text)
            saved_prisma = json.loads((out / "prisma.json").read_text(encoding="utf-8"))
            self.assertEqual(saved_prisma["flux"], manifest["prisma"]["flux"])

    def test_synthesizer_report_and_summary_include_prisma_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx, store = make_ctx(
                tmp, out_path=out_path, topic="Migraine",
                queries=["menstrual migraine"],
            )
            Path(ctx.deadlines_path).write_text(json.dumps({"appels": []}), encoding="utf-8")
            store.upsert_publication({
                "source": "pubmed", "source_id": "P1",
                "title": "Menstrual migraine study", "doi": "10.1000/p1",
                "year": 2026, "url": "https://pubmed.ncbi.nlm.nih.gov/1/",
            })
            pubs = store.list_publications()
            sync_review_items(
                store, ctx.run_id, pubs=pubs, run_started_at="2000-01-01T00:00:00+00:00"
            )
            review = store.list_review_items(kind="publication", limit=None)
            self.assertEqual(len(review), 1)
            store.update_review_item(review[0]["id"], status="retenu")
            decide_fulltext(store, "publication:pubmed:P1", "inclus", now="2026-12-18T12:05:00+00:00")
            ctx.extra["test"] = {"summary": {
                "tests": "ok", "message": "4 tests", "problemes_donnees": 0,
            }}
            result = SynthesizerAgent().run(ctx)
            self.assertTrue(result["ok"], result)
            report = out_path.read_text(encoding="utf-8")
            self.assertIn("### Comptage PRISMA (tri humain)", report)
            self.assertIn("| Enregistrements screenés | 1 |", report)
            self.assertIn("| Retenus au screening (décision humaine) | 1 |", report)
            self.assertIn("| Inclus après texte intégral (décision humaine) | 1 |", report)
            self.assertNotIn("None", report)
            summary = json.loads(
                (Path(tmp) / "run_summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["prisma"]["flux"]["screenes"], 1)
            self.assertEqual(summary["prisma"]["flux"]["retenus_humain"], 1)
            self.assertEqual(summary["prisma"]["flux"]["etudes_incluses_humain"], 1)
            self.assertEqual(
                summary["prisma"]["prisma_2020"]["included"]["studies_included_by_human_decision"],
                1,
            )
            self.assertEqual(summary["exports"]["prisma"], summary["prisma"])
            self.assertEqual((Path(tmp) / "articles.ris").read_text(encoding="utf-8").count("TY  - JOUR"), 1)
            self.assertEqual(len(summary["exports"]["fichiers"]), 26)
            self.assertTrue((Path(tmp) / "articles.ris").exists())
            self.assertTrue((Path(tmp) / "articles.bib").exists())
            self.assertTrue((Path(tmp) / "asreview.csv").exists())
            self.assertTrue((Path(tmp) / "prisma.json").exists())


if __name__ == "__main__":
    unittest.main()
