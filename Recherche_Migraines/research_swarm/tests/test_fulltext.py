"""Tests de l'étape texte intégral, des motifs d'exclusion et de PRISMA."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import swarm
from tests.base import DB_ARCHIVE_PATH, FakeClient, Store, export_data
from swarm_app.backup import (
    SCHEMA_7_NEW_TABLES,
    creer_sauvegarde,
    inspecter_base,
    restaurer_sauvegarde,
    verifier_archive,
)
from swarm_app.fulltext import (
    EXCLUSION_REASON_LABELS,
    FULLTEXT_CSV_HEADERS,
    FULLTEXT_STATUSES,
    FulltextError,
    build_fulltext_worklist,
    canonical_exclusion_reason,
    canonical_fulltext_status,
    decide_fulltext,
    fulltext_status_label,
    publication_pmcid,
    retrieve_open_fulltexts,
    summarize_fulltext_stage,
)
from swarm_app.review_exports import build_prisma_counts, format_prisma_lines
from swarm_app.sources import SourceError, fetch_epmc_open_text
from swarm_app.store import SCHEMA_VERSION

OPEN_TEXT = (
    "Menstrual migraine open full text. "
    + "Randomized trial methods and results are described in detail. " * 8
)
OPEN_XML = (
    "<article><front><license>"
    "<ali:license_ref xmlns:ali=\"http://www.niso.org/schemas/ali/1.0/\">"
    "https://creativecommons.org/licenses/by/4.0/</ali:license_ref>"
    "<license-p>Open Access article under a Creative Commons Attribution 4.0 "
    "International License.</license-p></license></front>"
    f"<body><p>{OPEN_TEXT}</p></body></article>"
)
RESTRICTED_XML = (
    "<article><front><license><license-p>All rights reserved. "
    "No reuse without permission.</license-p></license></front>"
    f"<body><p>{OPEN_TEXT}</p></body></article>"
)
NO_LICENSE_XML = f"<article><body><p>{OPEN_TEXT}</p></body></article>"
CONFLICTING_LICENSE_XML = (
    "<article><front><license><ali:license_ref>"
    "https://creativecommons.org/licenses/by/4.0/</ali:license_ref></license>"
    "<license><license-p>All rights reserved.</license-p></license></front>"
    f"<body><p>{OPEN_TEXT}</p></body></article>"
)
GENERIC_CC_XML = (
    "<article><front><license><ali:license_ref>"
    "https://creativecommons.org/</ali:license_ref></license></front>"
    f"<body><p>{OPEN_TEXT}</p></body></article>"
)


class RecordingClient(FakeClient):
    def __init__(self, responses):
        super().__init__("")
        self.responses = dict(responses)

    def get_text(self, url, params=None, **kwargs):
        self.calls.append(url)
        for part, response in self.responses.items():
            if part in url:
                if isinstance(response, Exception):
                    raise response
                return response
        raise RuntimeError(f"404 pour {url}")


def _add_publication(store: Store, source_id: str, title: str = "", **extra) -> str:
    payload = {
        "source": "pubmed",
        "source_id": source_id,
        "title": title or f"Menstrual migraine study number {source_id}",
        "year": 2026,
        "doi": f"10.1000/{source_id}",
        **extra,
    }
    store.upsert_publication(payload)
    return f"publication:pubmed:{source_id}"


def _screen(store: Store, key: str, status: str = "retenu", now: str = "2026-12-18T09:00:00+00:00") -> None:
    item_id = store.save_review_item(
        key, "publication", key, "", "pubmed", "", 1, 1,
        classe="pertinent", motif="", now=now,
    )
    if status != "a_verifier":
        store.update_review_item(item_id, status=status, now=now)


class FulltextVocabularyTests(unittest.TestCase):
    def test_statuses_and_exclusion_reasons_are_normalized(self):
        self.assertEqual(FULLTEXT_STATUSES, ("a_recuperer", "non_recupere", "a_evaluer", "inclus", "exclu"))
        self.assertEqual(canonical_fulltext_status("À évaluer"), "a_evaluer")
        self.assertEqual(canonical_fulltext_status("non récupéré"), "non_recupere")
        self.assertEqual(canonical_fulltext_status("Exclu"), "exclu")
        self.assertEqual(canonical_fulltext_status("included"), "inclus")
        self.assertEqual(fulltext_status_label("a_evaluer"), "à évaluer")
        self.assertIn("Population inadaptée", EXCLUSION_REASON_LABELS.values())
        self.assertEqual(canonical_exclusion_reason("Population inadaptée"), "population_inadaptee")
        self.assertEqual(
            canonical_exclusion_reason("critère de jugement inadapté"),
            "critere_jugement_inadapte",
        )
        self.assertEqual(canonical_exclusion_reason("type d'étude inadapté"), "devis_inadapte")
        with self.assertRaises(FulltextError):
            canonical_exclusion_reason("", required=True)
        with self.assertRaises(FulltextError):
            canonical_exclusion_reason("motif fantaisiste")
        with self.assertRaises(FulltextError):
            canonical_fulltext_status("statut inconnu")

    def test_pmcid_extraction(self):
        self.assertEqual(publication_pmcid({"pmcid": "pmc123"}), "PMC123")
        self.assertEqual(
            publication_pmcid({"url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC456/"}),
            "PMC456",
        )
        self.assertEqual(publication_pmcid({"source": "europepmc", "source_id": "PMC789"}), "PMC789")
        self.assertEqual(publication_pmcid({"source_id": "PPR1"}), "")

    def test_open_text_fetcher_requires_explicit_open_license(self):
        client = RecordingClient({"PMC111": OPEN_XML})
        doc = fetch_epmc_open_text(client, "pmc111")
        self.assertEqual(doc["pmcid"], "PMC111")
        self.assertEqual(doc["license"], "CC BY 4.0")
        self.assertEqual(doc["source"], "europepmc_pmc_oa")
        self.assertEqual(doc["chars"], len(doc["text"]))
        self.assertEqual(len(doc["sha256"]), 64)
        self.assertTrue(doc["source_url"].endswith("/PMC111/fullTextXML"))
        self.assertIn("Menstrual migraine open full text", doc["text"])
        for xml in (
            RESTRICTED_XML, NO_LICENSE_XML, CONFLICTING_LICENSE_XML, GENERIC_CC_XML,
        ):
            with self.assertRaises(SourceError):
                fetch_epmc_open_text(RecordingClient({"PMC": xml}), "PMC222")
        with self.assertRaises(SourceError):
            fetch_epmc_open_text(RecordingClient({"PMC": OPEN_XML}), "pas-un-pmcid")


class FulltextRetrievalTests(unittest.TestCase):
    def _store(self, tmp: str):
        store = Store(Path(tmp) / "fulltext.sqlite")
        keys = {}
        keys["p1"] = _add_publication(store, "1", pmcid="PMC111")
        keys["p2"] = _add_publication(store, "2", pmcid="PMC222")
        keys["p3"] = _add_publication(store, "3")
        keys["p4"] = _add_publication(store, "4", pmcid="PMC444")
        keys["p5"] = _add_publication(store, "5", pmcid="PMC555")
        keys["p6"] = _add_publication(store, "6", pmcid="PMC666")
        _screen(store, keys["p1"], "retenu")
        _screen(store, keys["p2"], "retenu")
        _screen(store, keys["p3"], "retenu")
        _screen(store, keys["p4"], "ecarte")
        _screen(store, keys["p5"], "a_verifier")
        _screen(store, keys["p6"], "retenu")
        decide_fulltext(
            store, keys["p6"], "inclus", note="décision humaine initiale",
            now="2026-12-18T10:00:00+00:00",
        )
        return store, keys

    def test_retrieval_only_for_retained_publications_and_preserves_human_decisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, keys = self._store(tmp)
            out_dir = Path(tmp) / "textes"
            client = RecordingClient({"PMC111": OPEN_XML, "PMC222": RESTRICTED_XML})
            stamp = "2026-12-18T12:00:00+00:00"
            result = retrieve_open_fulltexts(
                store, client, out_dir=out_dir, now=stamp
            )
            self.assertTrue(result["ok"])
            self.assertFalse(result["simulation"])
            self.assertEqual(result["recherches"], 4)
            self.assertEqual(result["recuperes"], 1)
            self.assertEqual(result["non_recuperes"], 2)
            self.assertEqual(result["decisions_humaines_preservees"], 1)
            self.assertEqual(result["deja_traites"], 0)
            self.assertEqual(len(client.calls), 2)
            self.assertTrue(any("PMC111" in url for url in client.calls))
            self.assertTrue(any("PMC222" in url for url in client.calls))
            self.assertFalse(any("PMC666" in url for url in client.calls))

            p1 = store.get_fulltext_review("doi:10.1000/1")
            self.assertEqual(p1["status"], "a_evaluer")
            self.assertEqual(p1["retrieval_source"], "europepmc_pmc_oa")
            self.assertEqual(p1["license"], "CC BY 4.0")
            self.assertEqual(p1["retrieval_detail"], "")
            self.assertEqual(p1["exclusion_reason"], "")
            self.assertEqual(p1["decided_at"], "")
            self.assertEqual(p1["retrieved_at"], stamp)
            self.assertGreater(p1["text_chars"], 200)
            self.assertEqual(len(p1["text_sha256"]), 64)
            text_path = out_dir / p1["text_file"]
            self.assertTrue(text_path.is_file())
            self.assertIn("Menstrual migraine open full text", text_path.read_text(encoding="utf-8"))
            # La récupération ne touche jamais le statut de screening humain.
            review_p1 = [i for i in store.list_review_items(limit=None) if i["item_key"] == keys["p1"]]
            self.assertEqual(review_p1[0]["status"], "retenu")

            p2 = store.get_fulltext_review("doi:10.1000/2")
            self.assertEqual(p2["status"], "non_recupere")
            self.assertIn("licence ouverte non explicite", p2["retrieval_detail"])
            self.assertEqual(p2["text_file"], "")
            p3 = store.get_fulltext_review("doi:10.1000/3")
            self.assertEqual(p3["status"], "non_recupere")
            self.assertIn("aucun PMCID", p3["retrieval_detail"])
            self.assertIsNone(store.get_fulltext_review("doi:10.1000/4"))
            self.assertIsNone(store.get_fulltext_review("doi:10.1000/5"))

            p6 = store.get_fulltext_review("doi:10.1000/6")
            self.assertEqual(p6["status"], "inclus")
            self.assertEqual(p6["note"], "décision humaine initiale")
            self.assertEqual(p6["decided_at"], "2026-12-18T10:00:00+00:00")
            self.assertEqual(p6["retrieval_source"], "")
            # Appel direct : le stockage refuse de rétrograder une décision humaine.
            protected = store.save_fulltext_retrieval(
                "doi:10.1000/6", status="non_recupere", retrieval_detail="test"
            )
            self.assertEqual(protected["status"], "inclus")
            self.assertEqual(store.get_fulltext_review("doi:10.1000/6")["status"], "inclus")

            prisma = build_prisma_counts(store)
            flow = prisma["flux"]
            self.assertEqual(flow["screenes"], 6)
            self.assertEqual(flow["retenus_humain"], 4)
            self.assertEqual(flow["rapports_recherches"], 4)
            self.assertEqual(flow["rapports_non_recuperes"], 2)
            self.assertEqual(flow["rapports_a_evaluer"], 1)
            self.assertEqual(flow["rapports_en_attente_recuperation"], 0)
            self.assertEqual(flow["rapports_exclus_plein_texte"], 0)
            self.assertEqual(flow["etudes_incluses_humain"], 1)
            self.assertEqual(prisma["prisma_2020"]["screening"]["reports_sought_for_retrieval"], 4)
            self.assertEqual(prisma["prisma_2020"]["screening"]["reports_not_retrieved"], 2)
            self.assertEqual(prisma["prisma_2020"]["screening"]["reports_assessed_for_eligibility"], 1)
            self.assertEqual(prisma["prisma_2020"]["included"]["studies_included_by_human_decision"], 1)
            self.assertEqual(prisma["prisma_2020"]["etapes_non_suivies"], [])
            report = prisma["texte_integral"]
            self.assertEqual(report["statuts"]["a_evaluer"], 1)
            self.assertEqual(report["statuts"]["non_recupere"], 2)
            self.assertEqual(report["statuts"]["inclus"], 1)
            self.assertEqual(report["recuperation"]["textes_stockes"], 1)
            self.assertEqual(report["recuperation"]["sources"], {"europepmc_pmc_oa": 1})
            self.assertEqual(report["recuperation"]["licences"], {"CC BY 4.0": 1})

            # Deuxième passage sans --refresh : aucun nouvel appel réseau.
            client.calls.clear()
            second = retrieve_open_fulltexts(store, client, out_dir=out_dir, now=stamp)
            self.assertEqual(second["deja_traites"], 3)
            self.assertEqual(second["decisions_humaines_preservees"], 1)
            self.assertEqual(second["recuperes"], 0)
            self.assertEqual(client.calls, [])
            self.assertEqual(len(store.list_fulltext_reviews()), 4)

            # --refresh retente les textes non décidés, jamais les décisions humaines.
            refreshed = retrieve_open_fulltexts(
                store, client, out_dir=out_dir, refresh=True, now="2026-12-18T12:05:00+00:00"
            )
            self.assertEqual(refreshed["recuperes"], 1)
            self.assertEqual(refreshed["non_recuperes"], 2)
            self.assertEqual(refreshed["decisions_humaines_preservees"], 1)
            self.assertEqual(len(client.calls), 2)
            self.assertEqual(store.get_fulltext_review("doi:10.1000/6")["status"], "inclus")

    def test_limit_applies_to_eligible_candidates_and_advances(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "limit_ft.sqlite")
            for letter, pmc in (("a", "PMC11"), ("b", "PMC12"), ("c", "PMC13")):
                key = _add_publication(store, letter, pmcid=pmc)
                _screen(store, key, "retenu")
            out_dir = Path(tmp) / "textes"
            client = RecordingClient({"PMC1": OPEN_XML})
            first = retrieve_open_fulltexts(store, client, out_dir=out_dir, limit=1)
            self.assertEqual(first["tentatives"], 1)
            self.assertEqual(first["recuperes"], 1)
            second = retrieve_open_fulltexts(store, client, out_dir=out_dir, limit=1)
            self.assertEqual(second["deja_traites"], 1)
            self.assertEqual(second["recuperes"], 1)
            self.assertEqual(second["tentatives"], 1)
            third = retrieve_open_fulltexts(store, client, out_dir=out_dir, limit=1)
            self.assertEqual(third["deja_traites"], 2)
            self.assertEqual(third["recuperes"], 1)
            self.assertEqual(len(client.calls), 3)
            counts = {row["status"] for row in store.list_fulltext_reviews()}
            self.assertEqual(counts, {"a_evaluer"})
            self.assertEqual(len(store.list_fulltext_reviews()), 3)

    def test_simulation_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, keys = self._store(tmp)
            # Retire la décision finale pour tester une récupération simulée.
            store.decide_fulltext_review("doi:10.1000/6", "a_evaluer", now="2026-12-18T10:10:00+00:00")
            out_dir = Path(tmp) / "simu"
            client = RecordingClient({"PMC666": OPEN_XML})
            result = retrieve_open_fulltexts(
                store, client, keys=[keys["p6"]], apply=False, out_dir=out_dir,
                now="2026-12-18T12:00:00+00:00",
            )
            self.assertTrue(result["simulation"])
            self.assertEqual(result["recherches"], 1)
            self.assertEqual(result["recuperes"], 1)
            self.assertFalse(out_dir.exists())
            self.assertEqual(store.get_fulltext_review("doi:10.1000/6")["status"], "a_evaluer")
            self.assertEqual(store.get_fulltext_review("doi:10.1000/6")["text_file"], "")


class FulltextPrismaTests(unittest.TestCase):
    def test_human_decisions_reasons_and_completed_prisma(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "prisma_ft.sqlite")
            keys = {
                "p1": _add_publication(store, "1"),
                "p2": _add_publication(store, "2"),
                "p3": _add_publication(store, "3"),
                "p4": _add_publication(store, "4"),
                "p5": _add_publication(store, "5"),
            }
            for key in ("p1", "p2", "p3"):
                _screen(store, keys[key], "retenu")
            _screen(store, keys["p4"], "ecarte")
            _screen(store, keys["p5"], "a_verifier")
            stamp = "2026-12-18T13:00:00+00:00"
            excluded = decide_fulltext(
                store, keys["p1"], "exclu", motif="Population inadaptée",
                detail="hommes uniquement", note="population masculine", now=stamp,
            )
            self.assertEqual(excluded["exclusion_reason"], "population_inadaptee")
            self.assertEqual(excluded["exclusion_detail"], "hommes uniquement")
            self.assertEqual(excluded["decided_at"], stamp)
            included = decide_fulltext(
                store, keys["p2"], "inclus", note="essai randomisé", now=stamp
            )
            self.assertEqual(included["status"], "inclus")
            self.assertEqual(included["note"], "essai randomisé")

            with self.assertRaises(FulltextError):
                decide_fulltext(store, keys["p3"], "exclu")
            with self.assertRaises(FulltextError):
                decide_fulltext(store, keys["p3"], "exclu", motif="n'importe quoi")
            with self.assertRaises(FulltextError):
                decide_fulltext(store, keys["p3"], "inclus", motif="hors_sujet")
            with self.assertRaises(FulltextError):
                decide_fulltext(store, keys["p4"], "inclus")
            self.assertIsNone(store.get_fulltext_review("doi:10.1000/3"))
            self.assertIsNone(store.get_fulltext_review("doi:10.1000/4"))

            counts = build_prisma_counts(store, generated_at="2026-12-18 13:05 UTC")
            flow = counts["flux"]
            self.assertEqual(flow["identifies"], 5)
            self.assertEqual(flow["screenes"], 5)
            self.assertEqual(flow["exclus_screening_humain"], 1)
            self.assertEqual(flow["retenus_humain"], 3)
            self.assertEqual(flow["en_attente_screening_humain"], 1)
            self.assertEqual(flow["rapports_recherches"], 3)
            self.assertEqual(flow["rapports_en_attente_recuperation"], 1)
            self.assertEqual(flow["rapports_non_recuperes"], 0)
            self.assertEqual(flow["rapports_a_evaluer"], 0)
            self.assertEqual(flow["rapports_evalues"], 2)
            self.assertEqual(flow["rapports_exclus_plein_texte"], 1)
            self.assertEqual(flow["etudes_incluses_humain"], 1)
            self.assertEqual(flow["conflits_plein_texte"], 0)
            self.assertEqual(flow["motifs_exclusion_plein_texte"], {"population_inadaptee": 1})
            self.assertEqual(
                flow["rapports_en_attente_recuperation"]
                + flow["rapports_non_recuperes"]
                + flow["rapports_a_evaluer"]
                + flow["rapports_evalues"]
                + flow["conflits_plein_texte"],
                flow["rapports_recherches"],
            )
            prisma = counts["prisma_2020"]
            screening = prisma["screening"]
            self.assertEqual(screening["reports_sought_for_retrieval"], 3)
            self.assertEqual(screening["reports_not_retrieved"], 0)
            self.assertEqual(screening["reports_assessed_for_eligibility"], 2)
            self.assertEqual(screening["reports_excluded"], 1)
            self.assertEqual(screening["reports_retrieval_pending"], 1)
            self.assertEqual(screening["reports_assessment_pending"], 0)
            self.assertEqual(
                screening["reports_excluded_with_reasons"],
                [{"motif": "population_inadaptee", "libelle": "Population inadaptée", "nombre": 1}],
            )
            self.assertEqual(screening["records_retained_by_human"], 3)
            self.assertEqual(prisma["included"]["records_retained_by_human"], 1)
            self.assertEqual(prisma["included"]["studies_included_by_human_decision"], 1)
            self.assertEqual(prisma["included"]["reports_of_included_studies"], 1)
            self.assertEqual(prisma["etapes_non_suivies"], [])
            ft = counts["texte_integral"]
            self.assertEqual(
                ft["statuts"],
                {
                    "a_recuperer": 1, "non_recupere": 0, "a_evaluer": 0,
                    "inclus": 1, "exclu": 1, "conflit": 0,
                },
            )
            self.assertEqual(ft["motifs_exclusion"], [
                {"motif": "population_inadaptee", "libelle": "Population inadaptée", "nombre": 1}
            ])
            lines = "\n".join(format_prisma_lines(counts))
            self.assertIn("| Retenus au screening (décision humaine) | 3 |", lines)
            self.assertIn("| Rapports recherchés pour récupération | 3 |", lines)
            self.assertIn("| Rapports en attente de récupération | 1 |", lines)
            self.assertIn("| Rapports évalués pour éligibilité (décision humaine) | 2 |", lines)
            self.assertIn("| Rapports exclus après texte intégral (décision humaine) | 1 |", lines)
            self.assertIn("| Inclus après texte intégral (décision humaine) | 1 |", lines)
            self.assertIn("| Population inadaptée | 1 |", lines)
            self.assertIn("Statuts texte intégral", lines)
            self.assertNotIn("ne sont pas suivies", lines)
            self.assertNotIn("None", lines)
            warnings = "\n".join(counts["avertissements"])
            self.assertIn("jamais automatisées", warnings)
            self.assertIn("ne modifie jamais un statut humain", warnings)

            # Revenir en arrière efface le motif et la date de décision, sans perdre la note.
            reset = decide_fulltext(store, keys["p1"], "a_evaluer")
            self.assertEqual(reset["status"], "a_evaluer")
            self.assertEqual(reset["exclusion_reason"], "")
            self.assertEqual(reset["exclusion_detail"], "")
            self.assertEqual(reset["decided_at"], "")
            self.assertEqual(reset["note"], "population masculine")
            restored = decide_fulltext(
                store, keys["p1"], "exclu", motif="population_inadaptee",
                detail="hommes uniquement", now=stamp,
            )
            self.assertEqual(restored["exclusion_reason"], "population_inadaptee")
            self.assertEqual(restored["decided_at"], stamp)

    def test_cluster_dedup_and_records_outside_retained_are_not_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cluster_ft.sqlite")
            first = _add_publication(
                store, "11", title="Menstrual migraine duplicate cluster",
                doi="10.1000/cluster",
            )
            store.upsert_publication({
                "source": "openalex", "source_id": "W11",
                "title": "Menstrual migraine duplicate cluster",
                "year": 2026, "doi": "10.1000/cluster",
            })
            _screen(store, first, "retenu")
            excluded = _add_publication(store, "12", doi="10.1000/excluded")
            _screen(store, excluded, "ecarte")
            record = decide_fulltext(store, "publication:openalex:W11", "inclus")
            self.assertEqual(record["item_key"], "doi:10.1000/cluster")
            # Enregistrement direct hors parcours (grappe écartée au screening).
            store.decide_fulltext_review("doi:10.1000/excluded", "inclus")
            counts = build_prisma_counts(store)
            self.assertEqual(counts["flux"]["screenes"], 2)
            self.assertEqual(counts["flux"]["retenus_humain"], 1)
            self.assertEqual(counts["flux"]["rapports_recherches"], 1)
            self.assertEqual(counts["flux"]["etudes_incluses_humain"], 1)
            ft = counts["texte_integral"]
            self.assertEqual(ft["statuts"]["inclus"], 1)
            self.assertEqual(ft["enregistrements"], 2)
            self.assertEqual(ft["enregistrements_hors_parcours"], 1)
            self.assertTrue(
                any("non retenue au screening" in warning for warning in ft["avertissements"])
            )
            duplicate_view = build_fulltext_worklist(
                store.list_publications(), store.list_review_items(limit=None),
                store.list_fulltext_reviews(),
            )
            self.assertEqual(len(duplicate_view), 1)
            self.assertEqual(duplicate_view[0]["item_key"], "doi:10.1000/cluster")
            self.assertEqual(duplicate_view[0]["screening_statut"], "retenu")
            self.assertEqual(duplicate_view[0]["status"], "inclus")


class FulltextCliExportTests(unittest.TestCase):
    def _store(self, tmp: str):
        store = Store(Path(tmp) / "cli_ft.sqlite")
        keys = {
            "p1": _add_publication(store, "1", pmcid=""),
            "p2": _add_publication(store, "2", pmcid=""),
            "p3": _add_publication(store, "3", pmcid="PMC333"),
        }
        for key in keys.values():
            _screen(store, key, "retenu")
        return store, keys

    def test_cli_decisions_filters_and_retrieval_simulation(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, keys = self._store(tmp)
            with patch.object(swarm, "Store", lambda: store):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["texte-integral", "--limite", "0"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(len(payload["elements"]), 3)
                self.assertTrue(all(row["status"] == "a_recuperer" for row in payload["elements"]))
                self.assertEqual(payload["compteurs"]["total"], 0)
                self.assertEqual(
                    payload["prisma_texte_integral"]["rapports_recherches"], 3
                )

                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "texte-integral", "--cle", keys["p1"], "--statut", "exclu",
                        "--motif", "devis_inadapte", "--detail", "étude animale",
                        "--note", "hors critère",
                    ])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(payload["status"], "exclu")
                self.assertEqual(payload["exclusion_reason"], "devis_inadapte")
                self.assertEqual(payload["exclusion_reason_label"], "Devis d'étude inadapté")
                self.assertEqual(payload["exclusion_detail"], "étude animale")
                self.assertEqual(payload["note"], "hors critère")

                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main([
                        "plein-texte", "--cle", "doi:10.1000/2", "--statut", "inclus",
                        "--note", "inclusion humaine",
                    ])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(payload["status"], "inclus")
                self.assertEqual(payload["item_key"], "doi:10.1000/2")

                err = io.StringIO()
                with redirect_stderr(err):
                    code = swarm.main([
                        "texte-integral", "--cle", keys["p2"], "--statut", "exclu",
                    ])
                self.assertEqual(code, 2)
                self.assertIn("motif d'exclusion obligatoire", err.getvalue())
                self.assertEqual(store.get_fulltext_review("doi:10.1000/2")["status"], "inclus")

                out = io.StringIO()
                with redirect_stdout(out):
                    code = swarm.main(["texte-integral", "--statut", "exclu", "--limite", "0"])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(len(payload["elements"]), 1)
                self.assertEqual(payload["elements"][0]["item_key"], "doi:10.1000/1")
                self.assertEqual(payload["compteurs"]["exclu"], 1)
                self.assertEqual(payload["compteurs"]["par_motif"], {"devis_inadapte": 1})

                client = RecordingClient({"PMC333": OPEN_XML})
                original_client = swarm.HttpClient
                out = io.StringIO()
                with patch.object(swarm, "HttpClient", lambda *a, **k: client):
                    with redirect_stdout(out):
                        code = swarm.main([
                            "texte-integral", "--recuperer", "--simulation",
                            "--cle", keys["p3"],
                        ])
                self.assertEqual(code, 0)
                payload = json.loads(out.getvalue())
                self.assertTrue(payload["simulation"])
                self.assertEqual(payload["recuperes"], 1)
                self.assertEqual(len(client.calls), 1)
                self.assertIsNone(store.get_fulltext_review("doi:10.1000/3"))
                self.assertFalse((Path(tmp) / "fulltext").exists())
                self.assertIs(swarm.HttpClient, original_client)

                err = io.StringIO()
                with redirect_stderr(err):
                    code = swarm.main([
                        "texte-integral", "--recuperer", "--motif", "hors_sujet",
                    ])
                self.assertEqual(code, 2)
                self.assertIn("--recuperer ne s'utilise pas", err.getvalue())

    def test_export_files_statuses_reasons_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, keys = self._store(tmp)
            decide_fulltext(
                store, keys["p1"], "exclu", motif="critere_jugement_inadapte",
                detail="critère principal absent", now="2026-12-18T14:00:00+00:00",
            )
            decide_fulltext(
                store, keys["p2"], "inclus", note="décision humaine",
                now="2026-12-18T14:01:00+00:00",
            )
            store.save_fulltext_retrieval(
                "doi:10.1000/3", status="a_evaluer", retrieval_source="europepmc_pmc_oa",
                retrieval_url="https://www.ebi.ac.uk/europepmc/webservices/rest/PMC333/fullTextXML",
                license="CC BY 4.0", text_file="doi_10_1000_3_abc.txt",
                text_sha256="a" * 64, text_chars=2400,
                retrieved_at="2026-12-18T14:02:00+00:00",
            )
            out = Path(tmp) / "exports"
            manifest = export_data(
                store, out, brief_markdown="# Brief\n", topic="Migraine",
                generated_at="2026-12-18 14:05 UTC",
            )
            self.assertEqual(len(manifest["fichiers"]), 26)
            self.assertEqual(manifest["compteurs"]["texte_integral"], 3)
            for key in ("texte_integral_csv", "texte_integral_json"):
                self.assertIn(key, manifest["fichiers"])
                self.assertTrue(Path(manifest["fichiers"][key]).is_file())
            with (out / "texte_integral.csv").open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle, delimiter=";")
                self.assertEqual(tuple(reader.fieldnames or ()), FULLTEXT_CSV_HEADERS)
                rows = list(reader)
            by_key = {row["cle"]: row for row in rows}
            self.assertEqual(len(rows), 3)
            self.assertEqual(by_key["doi:10.1000/1"]["statut"], "exclu")
            self.assertEqual(by_key["doi:10.1000/1"]["motif_exclusion"], "critere_jugement_inadapte")
            self.assertEqual(by_key["doi:10.1000/1"]["libelle_motif"], "Critère de jugement inadapté")
            self.assertEqual(by_key["doi:10.1000/1"]["detail_exclusion"], "critère principal absent")
            self.assertEqual(by_key["doi:10.1000/2"]["statut"], "inclus")
            self.assertEqual(by_key["doi:10.1000/3"]["statut"], "a_evaluer")
            self.assertEqual(by_key["doi:10.1000/3"]["licence"], "CC BY 4.0")
            saved = json.loads((out / "texte_integral.json").read_text(encoding="utf-8"))
            self.assertEqual(len(saved), 3)
            self.assertTrue(all(row["status_label"] for row in saved))
            prisma = json.loads((out / "prisma.json").read_text(encoding="utf-8"))
            self.assertEqual(prisma["flux"]["etudes_incluses_humain"], 1)
            self.assertEqual(prisma["flux"]["rapports_exclus_plein_texte"], 1)
            self.assertEqual(prisma["flux"]["rapports_evalues"], 2)
            self.assertEqual(prisma["flux"]["motifs_exclusion_plein_texte"], {
                "critere_jugement_inadapte": 1,
            })
            self.assertEqual(
                prisma["prisma_2020"]["screening"]["reports_excluded_with_reasons"],
                [{
                    "motif": "critere_jugement_inadapte",
                    "libelle": "Critère de jugement inadapté",
                    "nombre": 1,
                }],
            )
            # Les exports bibliographiques en aveugle restent sans décision de texte intégral.
            self.assertNotIn("critere_jugement_inadapte", (out / "articles.ris").read_text(encoding="utf-8"))
            self.assertNotIn("inclus", (out / "articles.bib").read_text(encoding="utf-8"))

    def test_schema_six_database_and_backup_migrate_fulltext(self):
        self.assertEqual(SCHEMA_VERSION, 7)
        self.assertEqual(set(SCHEMA_7_NEW_TABLES), {"fulltext_reviews"})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Recherche_Migraines"
            (root / "research_swarm" / "data").mkdir(parents=True)
            db = root / DB_ARCHIVE_PATH
            Store(db)
            conn = sqlite3.connect(str(db))
            try:
                conn.execute("DROP TABLE fulltext_reviews")
                conn.execute("PRAGMA user_version = 6")
                conn.commit()
            finally:
                conn.close()
            before = inspecter_base(db)
            self.assertTrue(before["ok"])
            self.assertEqual(before["schema_version"], 6)
            self.assertFalse(before["schema_a_jour"])
            self.assertTrue(before["migration_requise"])
            self.assertEqual(before["elements_a_migrer"], ["fulltext_reviews"])
            out = Path(tmp) / "backups"
            moment = datetime(2026, 12, 18, 14, 0, tzinfo=timezone.utc)
            result = creer_sauvegarde(racine=root, out_dir=out, keep=2, maintenant=moment)
            self.assertTrue(result["ok"])
            self.assertEqual(result["schema_version"], 6)
            verification = verifier_archive(Path(result["archive"]))
            self.assertTrue(verification["ok"])
            self.assertEqual(verification["base"]["elements_a_migrer"], ["fulltext_reviews"])
            dest = Path(tmp) / "restauration"
            restored = restaurer_sauvegarde(Path(result["archive"]), dest)
            self.assertTrue(restored["ok"])
            restored_store = Store(dest / DB_ARCHIVE_PATH)
            self.assertEqual(restored_store.list_fulltext_reviews(), [])
            after = inspecter_base(dest / DB_ARCHIVE_PATH)
            self.assertTrue(after["ok"])
            self.assertTrue(after["schema_a_jour"])
            self.assertEqual(after["schema_version"], 7)
            self.assertEqual(after["elements_a_migrer"], [])
            self.assertEqual(after["compteurs"]["fulltext_reviews"], 0)

    def test_summarize_fulltext_stage_standalone(self):
        summary = summarize_fulltext_stage(
            [{"source": "pubmed", "source_id": "1", "title": "Menstrual migraine", "doi": "10.1000/a"}],
            [{"item_key": "publication:pubmed:1", "kind": "publication", "status": "retenu"}],
            [],
        )
        self.assertEqual(summary["rapports_recherches"], 1)
        self.assertEqual(summary["statuts"]["a_recuperer"], 1)
        self.assertEqual(summary["en_attente_recuperation"], 1)
        self.assertEqual(summary["motifs_exclusion"], [])


if __name__ == "__main__":
    unittest.main()
