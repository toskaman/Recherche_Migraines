"""Tests de l'import des décisions humaines Rayyan et ASReview."""
from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import swarm
from tests.base import Store
from swarm_app.review_exports import build_prisma_counts
from swarm_app.review_import import ReviewImportError, import_review_decisions


def _add_publication(store: Store, source: str, source_id: str, title: str, **extra) -> str:
    pub = {
        "source": source,
        "source_id": source_id,
        "title": title,
        "year": 2026,
        **extra,
    }
    store.upsert_publication(pub)
    return f"publication:{source}:{source_id}"


def _add_review(
    store: Store,
    key: str,
    title: str,
    status: str = "a_verifier",
    *,
    now: str = "2026-12-18T10:00:00+00:00",
) -> int:
    item_id = store.save_review_item(
        key, "publication", title, "", "pubmed", "", 1, 1,
        classe="pertinent", motif="", now=now,
    )
    if status != "a_verifier":
        store.update_review_item(item_id, status=status, now=now)
    return item_id


def _review_items(store: Store) -> dict[str, dict]:
    return {item["item_key"]: item for item in store.list_review_items(limit=None)}


def _write_asreview_csv(path: Path, rows: list[dict]) -> Path:
    headers = [
        "id", "title", "abstract", "authors", "year", "journal", "doi", "url",
        "record_id", "asreview_label", "asreview_time", "asreview_note",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        for index, row in enumerate(rows):
            payload = {name: "" for name in headers}
            payload.update(row)
            payload.setdefault("record_id", index)
            writer.writerow(payload)
    return path


def _rayyan_csv(rows: list[dict], delimiter: str = ",") -> str:
    headers = [
        "id", "key", "title", "year", "journal", "authors", "url", "abstract",
        "notes", "doi", "pubmed_id", "pmc_id",
    ]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=headers, delimiter=delimiter)
    writer.writeheader()
    for index, row in enumerate(rows):
        payload = {name: "" for name in headers}
        payload.update(row)
        if not payload["key"]:
            payload["key"] = f"rayyan-{index}"
        writer.writerow(payload)
    return buffer.getvalue()


class AsReviewImportTests(unittest.TestCase):
    def test_imports_labels_updates_review_items_and_prisma(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "asreview.sqlite")
            titles = {
                "1": "Menstrual migraine triptan trial alpha",
                "2": "Menstrual migraine prevention cohort beta",
                "3": "Menstrual migraine neuroimaging study gamma",
                "4": "Menstrual migraine CGRP trial delta",
            }
            for number, title in titles.items():
                _add_publication(
                    store, "pubmed", number, title,
                    doi=f"10.1000/{number}", journal="Headache",
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{number}/",
                )
            for number in ("1", "2"):
                _add_review(store, f"publication:pubmed:{number}", titles[number])
            _add_review(
                store, "publication:pubmed:3", titles["3"], "ecarte",
                now="2026-12-18T09:00:00+00:00",
            )
            export = _write_asreview_csv(Path(tmp) / "asreview_export.csv", [
                {
                    "id": "publication:pubmed:1", "title": titles["1"],
                    "doi": "10.1000/1", "url": "https://pubmed.ncbi.nlm.nih.gov/1/",
                    "asreview_label": "1",
                },
                {
                    "id": "publication:pubmed:2", "title": titles["2"],
                    "doi": "10.1000/2", "url": "https://pubmed.ncbi.nlm.nih.gov/2/",
                    "asreview_label": "0",
                },
                {
                    "id": "publication:pubmed:3", "title": titles["3"],
                    "doi": "10.1000/3", "url": "https://pubmed.ncbi.nlm.nih.gov/3/",
                    "asreview_label": "",
                },
                {
                    "id": "publication:pubmed:4", "title": titles["4"],
                    "doi": "10.1000/4", "url": "https://pubmed.ncbi.nlm.nih.gov/4/",
                    "asreview_label": "1.0",
                },
                {
                    "id": "publication:pubmed:99", "title": "Unknown menstrual migraine record",
                    "doi": "10.1000/unknown", "url": "https://example.org/unknown",
                    "asreview_label": "1",
                },
            ])
            summary = import_review_decisions(
                store, export, now="2026-12-18T12:00:00+00:00"
            )
            self.assertTrue(summary["ok"])
            self.assertEqual(summary["source"], "asreview")
            self.assertEqual(summary["lignes_lues"], 5)
            self.assertEqual(summary["decisions_fichier"]["retenu"], 3)
            self.assertEqual(summary["decisions_fichier"]["ecarte"], 1)
            self.assertEqual(summary["decisions_fichier"]["sans_decision"], 1)
            publications = summary["publications"]
            self.assertEqual(publications["rapprochees"], 3)
            self.assertEqual(publications["decisions_traitees"], 3)
            self.assertEqual(publications["creees"], 1)
            self.assertEqual(publications["mises_a_jour"], 2)
            self.assertEqual(publications["non_rapprochees"], 1)
            self.assertEqual(summary["prisma_avant"]["retenus_humain"], 0)
            self.assertEqual(summary["prisma_avant"]["en_attente_screening_humain"], 3)
            flow = summary["prisma"]["flux"]
            self.assertEqual(flow["screenes"], 4)
            self.assertEqual(flow["retenus_humain"], 2)
            self.assertEqual(flow["exclus_screening_humain"], 2)
            self.assertEqual(flow["en_attente_screening_humain"], 0)
            self.assertEqual(flow["conflits_humains"], 0)
            items = _review_items(store)
            self.assertEqual(items["publication:pubmed:1"]["status"], "retenu")
            self.assertEqual(items["publication:pubmed:2"]["status"], "ecarte")
            self.assertEqual(items["publication:pubmed:3"]["status"], "ecarte")
            self.assertEqual(
                items["publication:pubmed:3"]["reviewed_at"], "2026-12-18T09:00:00+00:00"
            )
            created = items["publication:pubmed:4"]
            self.assertEqual(created["status"], "retenu")
            self.assertEqual(created["title"], titles["4"])
            self.assertEqual(created["kind"], "publication")
            self.assertEqual(created["classe"], "pertinent")
            self.assertIsNone(created["first_seen_run"])
            self.assertNotIn("publication:pubmed:99", items)
            self.assertEqual(len(items), 4)
            history = store.list_review_decisions(item_id=items["publication:pubmed:1"]["id"])
            self.assertEqual(history[0]["new_status"], "retenu")
            self.assertEqual(history[0]["old_status"], "a_verifier")
            created_history = store.list_review_decisions(item_id=created["id"])
            self.assertEqual(created_history[0]["new_status"], "retenu")
            self.assertIn("Aucune inclusion ou exclusion automatique", summary["avertissements"][0])

    def test_doi_url_uppercase_matches_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "doi_case.sqlite")
            title = "Menstrual migraine DOI case normalization study"
            key = _add_publication(store, "pubmed", "9", title, doi="10.1000/case")
            _add_review(store, key, title)
            export = _write_asreview_csv(Path(tmp) / "doi_case.csv", [{
                "id": "publication:inconnue:9",
                "title": "Titre importé différent",
                "doi": "https://doi.org/10.1000/CASE",
                "asreview_label": "1",
            }])
            summary = import_review_decisions(store, export)
            self.assertEqual(summary["publications"]["decisions_traitees"], 1)
            self.assertEqual(summary["publications"]["mises_a_jour"], 1)
            self.assertEqual(summary["publications"]["non_rapprochees"], 0)
            self.assertEqual(_review_items(store)[key]["status"], "retenu")

    def test_cluster_update_counter_counts_publication_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cluster.sqlite")
            title = "Menstrual migraine cluster counter study"
            first = _add_publication(
                store, "pubmed", "11", title, doi="10.1000/cluster",
                url="https://pubmed.ncbi.nlm.nih.gov/11/",
            )
            second = _add_publication(
                store, "openalex", "W11", title, doi="10.1000/cluster",
                url="https://openalex.org/W11",
            )
            _add_review(store, first, title)
            _add_review(store, second, title)
            export = _write_asreview_csv(Path(tmp) / "cluster.csv", [{
                "id": first, "title": title, "doi": "10.1000/cluster",
                "asreview_label": "1",
            }])
            first_summary = import_review_decisions(store, export)
            self.assertEqual(first_summary["publications"]["decisions_traitees"], 1)
            self.assertEqual(first_summary["publications"]["mises_a_jour"], 1)
            self.assertEqual(first_summary["publications"]["inchangees"], 0)
            items = _review_items(store)
            self.assertEqual(items[first]["status"], "retenu")
            self.assertEqual(items[second]["status"], "retenu")
            second_summary = import_review_decisions(store, export)
            self.assertEqual(second_summary["publications"]["decisions_traitees"], 1)
            self.assertEqual(second_summary["publications"]["mises_a_jour"], 0)
            self.assertEqual(second_summary["publications"]["inchangees"], 1)

    def test_blank_label_keeps_existing_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "unseen.sqlite")
            title = "Menstrual migraine excluded study"
            key = _add_publication(store, "pubmed", "5", title, doi="10.1000/5")
            _add_review(store, key, title, "ecarte")
            export = _write_asreview_csv(Path(tmp) / "unseen.csv", [{
                "id": key, "title": title, "doi": "10.1000/5",
                "asreview_label": "",
            }])
            summary = import_review_decisions(store, export)
            self.assertEqual(summary["decisions_fichier"]["sans_decision"], 1)
            self.assertEqual(summary["publications"]["decisions_traitees"], 0)
            self.assertEqual(summary["publications"]["mises_a_jour"], 0)
            self.assertEqual(summary["publications"]["creees"], 0)
            self.assertEqual(_review_items(store)[key]["status"], "ecarte")
            self.assertEqual(summary["prisma"]["flux"]["exclus_screening_humain"], 1)

    def test_new_human_decision_replaces_existing_one_with_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "change.sqlite")
            title = "Menstrual migraine decision change study"
            key = _add_publication(store, "pubmed", "6", title, doi="10.1000/6")
            _add_review(store, key, title, "retenu")
            export = _write_asreview_csv(Path(tmp) / "change.csv", [{
                "id": key, "title": title, "doi": "10.1000/6",
                "asreview_label": "0",
            }])
            summary = import_review_decisions(store, export)
            item = _review_items(store)[key]
            self.assertEqual(item["status"], "ecarte")
            self.assertEqual(summary["publications"]["mises_a_jour"], 1)
            history = store.list_review_decisions(item_id=item["id"])
            self.assertEqual(history[0]["old_status"], "retenu")
            self.assertEqual(history[0]["new_status"], "ecarte")
            flow = build_prisma_counts(store)["flux"]
            self.assertEqual(flow["exclus_screening_humain"], 1)
            self.assertEqual(flow["retenus_humain"], 0)


class RayyanImportTests(unittest.TestCase):
    def test_rayyan_zip_consensus_maybe_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "rayyan.sqlite")
            titles = {
                "1": "Menstrual migraine included by both reviewers",
                "2": "Menstrual migraine excluded by both reviewers",
                "3": "Menstrual migraine maybe by one reviewer",
                "4": "Menstrual migraine reviewers disagree",
                "5": "Menstrual migraine without decision in export",
                "6": "Menstrual migraine matched by pubmed identifier",
            }
            for number, title in titles.items():
                _add_publication(
                    store, "pubmed", number, title,
                    doi=f"10.1000/r{number}", journal="Cephalalgia",
                )
            for number in ("1", "2", "3", "4"):
                _add_review(store, f"publication:pubmed:{number}", titles[number])
            _add_review(store, "publication:pubmed:5", titles["5"], "retenu")
            rows = [
                {
                    "title": titles["1"], "doi": "10.1000/r1",
                    "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Included", "Bob"=>"Included"} | RAYYAN-LABELS: RCT',
                },
                {
                    "title": titles["2"], "doi": "10.1000/r2",
                    "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Excluded", "Bob"=>"Excluded"} | RAYYAN-EXCLUSION-REASONS: wrong population',
                },
                {
                    "title": titles["3"], "doi": "10.1000/r3",
                    "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Maybe"}',
                },
                {
                    "title": titles["4"], "doi": "10.1000/r4",
                    "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Included", "Bob"=>"Excluded"}',
                },
                {
                    "title": titles["5"], "doi": "10.1000/r5",
                    "notes": 'USER-NOTES: {"Alice"=>["Note libre sans décision"]}',
                },
                {
                    "title": "Titre différent mais identifiant PubMed présent", "pubmed_id": "6",
                    "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Included"}',
                },
            ]
            archive_path = Path(tmp) / "rayyan_export.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("articles.csv", _rayyan_csv(rows))
                archive.writestr(
                    "customizations_log.csv",
                    "created_at,user_id,user_email,article_id,key,value\n"
                    "2026-12-18,1,alice@example.org,1,included,1\n",
                )
            summary = import_review_decisions(
                store, archive_path, now="2026-12-18T12:00:00+00:00"
            )
            self.assertEqual(summary["source"], "rayyan")
            self.assertEqual(summary["fichier_lu"], "articles.csv")
            self.assertEqual(summary["lignes_lues"], 6)
            decisions = summary["decisions_fichier"]
            self.assertEqual(decisions["retenu"], 2)
            self.assertEqual(decisions["ecarte"], 1)
            self.assertEqual(decisions["maybe"], 1)
            self.assertEqual(decisions["conflit"], 1)
            self.assertEqual(decisions["sans_decision"], 1)
            publications = summary["publications"]
            self.assertEqual(publications["rapprochees"], 5)
            self.assertEqual(publications["decisions_traitees"], 3)
            self.assertEqual(publications["creees"], 1)
            self.assertEqual(publications["mises_a_jour"], 2)
            self.assertEqual(publications["en_attente"], 1)
            self.assertEqual(publications["conflits_fichier"], 1)
            self.assertEqual(publications["non_rapprochees"], 0)
            self.assertEqual(summary["prisma_avant"]["retenus_humain"], 1)
            self.assertEqual(summary["prisma_avant"]["en_attente_screening_humain"], 5)
            flow = summary["prisma"]["flux"]
            self.assertEqual(flow["screenes"], 6)
            self.assertEqual(flow["retenus_humain"], 3)
            self.assertEqual(flow["exclus_screening_humain"], 1)
            self.assertEqual(flow["en_attente_screening_humain"], 2)
            self.assertEqual(flow["conflits_humains"], 0)
            items = _review_items(store)
            self.assertEqual(items["publication:pubmed:1"]["status"], "retenu")
            self.assertEqual(items["publication:pubmed:2"]["status"], "ecarte")
            self.assertEqual(items["publication:pubmed:3"]["status"], "a_verifier")
            self.assertEqual(items["publication:pubmed:4"]["status"], "a_verifier")
            self.assertEqual(items["publication:pubmed:5"]["status"], "retenu")
            self.assertEqual(items["publication:pubmed:6"]["status"], "retenu")
            self.assertEqual(items["publication:pubmed:6"]["title"], titles["6"])
            warnings = "\n".join(summary["avertissements"])
            self.assertIn("mode aveugle", warnings)
            self.assertIn("désaccords", warnings)

    def test_rayyan_direct_csv_semicolon_and_matching_methods(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "rayyan_csv.sqlite")
            publications = [
                ("pubmed", "101", "Menstrual migraine matched by DOI record", {"doi": "10.1000/a"}),
                ("pubmed", "102", "Menstrual migraine matched by PMID record", {"doi": "10.1000/b"}),
                (
                    "europepmc", "PMC333", "Menstrual migraine matched by PMCID record",
                    {"pmcid": "PMC333", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC333/"},
                ),
                (
                    "openalex", "W44", "Menstrual migraine matched by URL record",
                    {"url": "https://openalex.org/W44"},
                ),
                (
                    "hal", "hal-55", "Menstrual migraine and hormonal cycle — exact title",
                    {"url": "https://hal.science/hal-55"},
                ),
                ("pubmed", "106", "Menstrual migraine matched by stable key", {"doi": "10.1000/f"}),
            ]
            for source, source_id, title, extra in publications:
                key = _add_publication(store, source, source_id, title, **extra)
                _add_review(store, key, title)
            rows = [
                {
                    "title": "Titre différent DOI",
                    "doi": "https://doi.org/10.1000/a",
                    "notes": 'RAYYAN-INCLUSION: {"Alice": "Included"}',
                },
                {
                    "title": "Titre différent PMID", "pubmed_id": "102",
                    "notes": 'RAYYAN-INCLUSION: {"Alice" => "Included"}',
                },
                {
                    "title": "Titre différent PMCID", "pmc_id": "pmc333",
                    "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Included"}',
                },
                {
                    "title": "Titre différent URL", "url": "HTTPS://OpenAlex.org/W44/",
                    "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Included"}',
                },
                {
                    "title": "Menstrual migraine and hormonal cycle exact title",
                    "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Included"}',
                },
                {
                    "id": "publication:pubmed:106", "title": "Titre différent clé stable",
                    "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Excluded"}',
                },
            ]
            csv_path = Path(tmp) / "articles.csv"
            csv_path.write_bytes(("\ufeff" + _rayyan_csv(rows, delimiter=";")).encode("utf-8"))
            summary = import_review_decisions(store, csv_path)
            self.assertEqual(summary["source"], "rayyan")
            self.assertEqual(summary["publications"]["decisions_traitees"], 6)
            self.assertEqual(summary["publications"]["mises_a_jour"], 6)
            self.assertEqual(summary["publications"]["non_rapprochees"], 0)
            self.assertEqual(summary["publications"]["ambigues"], 0)
            items = _review_items(store)
            for key in (
                "publication:pubmed:101", "publication:pubmed:102",
                "publication:europepmc:PMC333", "publication:openalex:W44",
                "publication:hal:hal-55",
            ):
                self.assertEqual(items[key]["status"], "retenu", key)
            self.assertEqual(items["publication:pubmed:106"]["status"], "ecarte")

    def test_rayyan_maybe_keeps_existing_human_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "rayyan_maybe.sqlite")
            title = "Menstrual migraine maybe keeps exclusion"
            key = _add_publication(store, "pubmed", "301", title, doi="10.1000/maybe")
            _add_review(store, key, title, "ecarte")
            csv_path = Path(tmp) / "articles.csv"
            csv_path.write_bytes(_rayyan_csv([{
                "title": title, "doi": "10.1000/maybe",
                "notes": 'RAYYAN-INCLUSION: {"Alice"=>"Maybe"}',
            }]).encode("utf-8"))
            summary = import_review_decisions(store, csv_path)
            self.assertEqual(summary["source"], "rayyan")
            self.assertEqual(summary["decisions_fichier"]["maybe"], 1)
            self.assertEqual(summary["publications"]["rapprochees"], 1)
            self.assertEqual(summary["publications"]["decisions_traitees"], 0)
            self.assertEqual(summary["publications"]["en_attente"], 1)
            self.assertEqual(_review_items(store)[key]["status"], "ecarte")
            self.assertEqual(summary["prisma"]["flux"]["exclus_screening_humain"], 1)

    def test_ambiguous_record_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "ambiguous.sqlite")
            first = _add_publication(
                store, "pubmed", "201", "Menstrual migraine ambiguity study first",
                doi="10.1000/first",
            )
            second = _add_publication(
                store, "pubmed", "202", "Menstrual migraine ambiguity study second",
                doi="10.1000/second",
            )
            _add_review(store, first, "Menstrual migraine ambiguity study first")
            _add_review(store, second, "Menstrual migraine ambiguity study second")
            export = _write_asreview_csv(Path(tmp) / "ambiguous.csv", [{
                "id": first, "title": "Menstrual migraine ambiguity study first",
                "doi": "10.1000/second", "asreview_label": "1",
            }])
            summary = import_review_decisions(store, export)
            self.assertEqual(summary["publications"]["ambigues"], 1)
            self.assertEqual(summary["publications"]["decisions_traitees"], 0)
            self.assertEqual(_review_items(store)[first]["status"], "a_verifier")
            self.assertEqual(_review_items(store)[second]["status"], "a_verifier")


class ImportSafetyTests(unittest.TestCase):
    def test_existing_and_file_conflicts_are_never_resolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "conflicts.sqlite")
            first = _add_publication(
                store, "pubmed", "1", "Menstrual migraine duplicate study one",
                doi="10.1000/dup",
            )
            second = _add_publication(
                store, "openalex", "W2", "Menstrual migraine duplicate study two",
                doi="10.1000/dup",
            )
            _add_review(store, first, "Menstrual migraine duplicate study one", "retenu")
            _add_review(store, second, "Menstrual migraine duplicate study two", "ecarte")
            third = _add_publication(
                store, "pubmed", "3", "Menstrual migraine file conflict study",
                doi="10.1000/c",
            )
            _add_review(store, third, "Menstrual migraine file conflict study")
            before = build_prisma_counts(store)
            self.assertEqual(before["flux"]["conflits_humains"], 1)
            export = _write_asreview_csv(Path(tmp) / "conflicts.csv", [
                {"id": first, "title": "Menstrual migraine duplicate study one",
                 "doi": "10.1000/dup", "asreview_label": "1"},
                {"id": third, "title": "Menstrual migraine file conflict study",
                 "doi": "10.1000/c", "asreview_label": "1"},
                {"id": third, "title": "Menstrual migraine file conflict study",
                 "doi": "10.1000/c", "asreview_label": "0"},
            ])
            summary = import_review_decisions(store, export)
            publications = summary["publications"]
            self.assertEqual(publications["conflits_existants"], 1)
            self.assertEqual(publications["conflits_fichier"], 1)
            self.assertEqual(publications["decisions_traitees"], 0)
            self.assertEqual(publications["mises_a_jour"], 0)
            items = _review_items(store)
            self.assertEqual(items[first]["status"], "retenu")
            self.assertEqual(items[second]["status"], "ecarte")
            self.assertEqual(items[third]["status"], "a_verifier")
            flow = summary["prisma"]["flux"]
            self.assertEqual(flow["conflits_humains"], 1)
            self.assertEqual(flow["retenus_humain"], 0)
            self.assertEqual(flow["exclus_screening_humain"], 0)
            self.assertEqual(flow["en_attente_screening_humain"], 1)
            warnings = "\n".join(summary["avertissements"])
            self.assertIn("conflits humains existants", warnings)
            self.assertIn("désaccords", warnings)

    def test_cli_simulation_does_not_touch_database_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "cli_simulation.sqlite"
            store = Store(db_path)
            title = "Menstrual migraine cli simulation study"
            key = _add_publication(store, "pubmed", "12", title, doi="10.1000/12")
            _add_review(store, key, title)
            export = _write_asreview_csv(Path(tmp) / "cli_simulation.csv", [{
                "id": key, "title": title, "doi": "10.1000/12",
                "asreview_label": "1",
            }])
            before_bytes = db_path.read_bytes()
            before_mtime = db_path.stat().st_mtime_ns
            before_files = sorted(path.name for path in Path(tmp).iterdir())
            buffer = io.StringIO()
            with patch.object(swarm, "Store", lambda: Store(db_path)), redirect_stdout(buffer):
                code = swarm.main([
                    "revue", "--importer", str(export), "--format", "asreview",
                    "--simulation",
                ])
            self.assertEqual(code, 0)
            payload = json.loads(buffer.getvalue())
            self.assertTrue(payload["simulation"])
            self.assertEqual(payload["prisma"]["flux"]["retenus_humain"], 1)
            self.assertEqual(db_path.read_bytes(), before_bytes)
            self.assertEqual(db_path.stat().st_mtime_ns, before_mtime)
            self.assertEqual(sorted(path.name for path in Path(tmp).iterdir()), before_files)
            self.assertEqual(_review_items(store)[key]["status"], "a_verifier")

    def test_simulation_changes_nothing_and_projects_prisma(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "simulation.sqlite")
            title = "Menstrual migraine simulated decision study"
            key = _add_publication(store, "pubmed", "7", title, doi="10.1000/7")
            _add_review(store, key, title)
            export = _write_asreview_csv(Path(tmp) / "simulation.csv", [{
                "id": key, "title": title, "doi": "10.1000/7",
                "asreview_label": "1",
            }])
            summary = import_review_decisions(store, export, apply=False)
            self.assertTrue(summary["simulation"])
            self.assertEqual(_review_items(store)[key]["status"], "a_verifier")
            self.assertEqual(summary["prisma_avant"]["retenus_humain"], 0)
            self.assertEqual(summary["prisma"]["flux"]["retenus_humain"], 1)
            self.assertEqual(build_prisma_counts(store)["flux"]["retenus_humain"], 0)
            self.assertEqual(summary["publications"]["decisions_traitees"], 1)
            self.assertIn("Simulation", "\n".join(summary["avertissements"]))

    def test_cli_revue_importer_applies_asreview_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "cli.sqlite")
            title = "Menstrual migraine cli import study"
            key = _add_publication(store, "pubmed", "8", title, doi="10.1000/8")
            _add_review(store, key, title)
            export = _write_asreview_csv(Path(tmp) / "cli.csv", [{
                "id": key, "title": title, "doi": "10.1000/8",
                "asreview_label": "1",
            }])
            buffer = io.StringIO()
            with patch.object(swarm, "Store", lambda: store), redirect_stdout(buffer):
                code = swarm.main([
                    "revue", "--importer", str(export), "--format", "asreview",
                ])
            self.assertEqual(code, 0)
            payload = json.loads(buffer.getvalue())
            self.assertTrue(payload["ok"])
            self.assertFalse(payload["simulation"])
            self.assertEqual(payload["source"], "asreview")
            self.assertEqual(_review_items(store)[key]["status"], "retenu")
            self.assertEqual(payload["prisma"]["flux"]["retenus_humain"], 1)

    def test_unsupported_formats_and_zip_errors_are_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "unsupported.sqlite")
            cases = [
                ("project.asreview", b"SQLite format 3\x00", ("ASReview", "non pris en charge")),
                ("export.xlsx", b"PK\x03\x04", ("Excel", "non pris en charge")),
                ("export.ris", b"TY  - JOUR\nTI  - Test\nER  - \n", ("RIS", "non pris en charge")),
                (
                    "customizations_log.csv",
                    b"created_at,user_id,article_id,key,value\n2026-12-18,1,1,included,1\n",
                    ("customizations_log.csv", "Include decisions"),
                ),
            ]
            for name, payload, fragments in cases:
                path = Path(tmp) / name
                path.write_bytes(payload)
                with self.assertRaises(ReviewImportError) as context:
                    import_review_decisions(store, path)
                message = str(context.exception)
                for fragment in fragments:
                    self.assertIn(fragment, message, (name, message))
            locked = Path(tmp) / "locked.zip"
            locked.write_bytes(b"PK\x03\x04")
            with patch(
                "swarm_app.review_import.zipfile.ZipFile",
                side_effect=RuntimeError("File 'articles.csv' is encrypted"),
            ):
                with self.assertRaises(ReviewImportError) as context:
                    import_review_decisions(store, locked)
            self.assertIn("ZIP", str(context.exception))
            self.assertIn("protégée", str(context.exception))
            with patch(
                "swarm_app.review_import.zipfile.ZipFile",
                side_effect=OSError("accès refusé"),
            ):
                with self.assertRaises(ReviewImportError) as context:
                    import_review_decisions(store, locked)
            self.assertIn("archive ZIP", str(context.exception))
            self.assertIn("accès refusé", str(context.exception))
            only_customizations = Path(tmp) / "custom_only.zip"
            with zipfile.ZipFile(only_customizations, "w") as archive:
                archive.writestr(
                    "customizations_log.csv",
                    "created_at,user_id,article_id,key,value\n2026-12-18,1,1,included,1\n",
                )
            with self.assertRaises(ReviewImportError) as context:
                import_review_decisions(store, only_customizations)
            self.assertIn("customizations_log.csv", str(context.exception))
            self.assertIn("Include decisions", str(context.exception))

    def test_invalid_files_and_missing_columns_raise_clear_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "errors.sqlite")
            with self.assertRaises(ReviewImportError):
                import_review_decisions(store, Path(tmp) / "missing.csv")
            with self.assertRaises(ReviewImportError):
                import_review_decisions(store, Path(tmp) / "file.csv", source="zotero")
            no_label = Path(tmp) / "no_label.csv"
            no_label.write_text("id,title\npublication:pubmed:1,Test\n", encoding="utf-8")
            with self.assertRaises(ReviewImportError):
                import_review_decisions(store, no_label, source="asreview")
            no_notes = Path(tmp) / "no_notes.csv"
            no_notes.write_text("id,title\npublication:pubmed:1,Test\n", encoding="utf-8")
            with self.assertRaises(ReviewImportError):
                import_review_decisions(store, no_notes, source="rayyan")
            ris_zip = Path(tmp) / "rayyan_ris.zip"
            with zipfile.ZipFile(ris_zip, "w") as archive:
                archive.writestr("articles.ris", "TY  - JOUR\nTI  - Test\nER  - \n")
            with self.assertRaises(ReviewImportError) as context:
                import_review_decisions(store, ris_zip)
            self.assertIn("CSV", str(context.exception))


if __name__ == "__main__":
    unittest.main()
