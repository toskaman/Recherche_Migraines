"""Tests du journal des recherches internet et de la commande `recherches`."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import swarm
from tools import campagne_recherches as campagne
from swarm_app.research_web import (
    already_searched,
    effective_research_rows,
    format_report_lines,
    normalize_query,
    summarize_research_log,
)


def _rows():
    return [
        {"num": 1, "batch": 1, "source": "pubmed", "query": "menstrual migraine treatment",
         "ok": True, "hit_count": 12, "theme": "Physiopathologie"},
        {"num": 2, "batch": 1, "source": "crossref", "query": "menstrual  migraine estrogen",
         "ok": False, "hit_count": None, "error": "HTTP 429", "theme": "Physiopathologie"},
        {"num": 3, "batch": 2, "source": "hal", "query": "migraine AND cycle",
         "ok": True, "hit_count": 4, "theme": "Fluctuations"},
    ]


class ResearchJournalTests(unittest.TestCase):
    def test_normalize_and_deduplicate(self):
        self.assertEqual(normalize_query("  Menstrual   Migraine "), "menstrual migraine")
        rows = _rows()
        self.assertTrue(already_searched("menstrual migraine treatment", "PUBMED", rows=rows))
        self.assertFalse(already_searched("menstrual migraine treatment", "hal", rows=rows))
        self.assertTrue(already_searched("menstrual migraine estrogen", rows=rows))
        self.assertFalse(already_searched("nouvelle requête", rows=rows))
        self.assertFalse(already_searched("", rows=rows))

    def test_retry_success_replaces_error_in_effective_rows(self):
        rows = _rows() + [{
            "num": 2, "batch": 1, "source": "crossref", "query": "menstrual  migraine estrogen",
            "ok": True, "hit_count": 9, "retry_of": "2026-12-18T21:00:00+00:00",
        }]
        effective = effective_research_rows(rows=rows)
        self.assertEqual(len(effective), 3)
        self.assertTrue(effective[1]["ok"])
        summary = summarize_research_log(rows=rows, checkpoints=[])
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["tentatives_journalisees"], 4)
        self.assertEqual(summary["ok"], 3)
        self.assertEqual(summary["erreurs"], 0)

    def test_summary_counts_and_report_lines(self):
        summary = summarize_research_log(rows=_rows(), checkpoints=[])
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["ok"], 2)
        self.assertEqual(summary["erreurs"], 1)
        self.assertEqual(summary["resultats_cumules"], 16)
        self.assertEqual(summary["par_source"], {"crossref": 1, "hal": 1, "pubmed": 1})
        lines = "\n".join(format_report_lines(summary))
        self.assertIn("Recherches journalisées", lines)
        self.assertIn("`pubmed` 1", lines)
        self.assertIn("Physiopathologie", lines)
        self.assertIn("| 2 |", lines)

    def test_cli_recherches_reads_journal_and_checks_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            path.write_text(
                "\n".join(json.dumps(row, ensure_ascii=False) for row in _rows()) + "\n",
                encoding="utf-8",
            )
            out = io.StringIO()
            with redirect_stdout(out):
                code = swarm.main(["recherches", "--journal", str(path), "--synthese"])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["total"], 3)
            self.assertEqual(payload["erreurs"], 1)
            out = io.StringIO()
            with redirect_stdout(out):
                code = swarm.main([
                    "recherches", "--journal", str(path), "--chercher",
                    "menstrual migraine treatment", "--source", "pubmed",
                ])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(out.getvalue())["deja_faite"])
            out = io.StringIO()
            with redirect_stdout(out):
                code = swarm.main(["recherches", "--journal", str(path), "--erreurs"])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["total_filtre"], 1)
            self.assertEqual(payload["recherches"][0]["source"], "crossref")
            out = io.StringIO()
            with redirect_stdout(out):
                code = swarm.main([
                    "recherches", "--journal", str(path), "--synthese", "--markdown",
                ])
            self.assertEqual(code, 0)
            self.assertIn("## Synthèse du journal", out.getvalue())

    def test_verification_lot_is_separated_from_campaign_lots(self):
        rows = _rows() + [{
            "num": 4, "batch": "verif", "source": "web_search", "query": "vérification ciblée",
            "ok": True, "hit_count": 1, "theme": "Vérifications web ciblées", "verification": True,
        }]
        summary = summarize_research_log(rows=rows, checkpoints=[])
        self.assertEqual(len(summary["lots"]), 2)
        self.assertEqual(len(summary["lots_verification"]), 1)
        self.assertEqual(summary["lots"][0]["lot"], "1")
        self.assertEqual(summary["resultats_cumules"], 16)
        lines = "\n".join(format_report_lines(summary))
        self.assertIn("| verif |", lines)
        self.assertLess(lines.index("| 2 |"), lines.index("| verif |"))

    def test_cli_recherches_filters_verif_lot(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            rows = _rows() + [{
                "num": 4, "batch": "verif", "source": "web_search",
                "query": "vérification ciblée", "ok": True, "hit_count": 0,
                "theme": "Vérifications web ciblées", "verification": True,
            }]
            path.write_text(
                "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
                encoding="utf-8",
            )
            out = io.StringIO()
            with redirect_stdout(out):
                code = swarm.main(["recherches", "--journal", str(path), "--lot", "verif"])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["total_filtre"], 1)
            self.assertEqual(payload["recherches"][0]["batch"], "verif")

    def test_campaign_plan_has_40_unique_batches_of_50(self):
        plan = campagne.build_plan()
        self.assertEqual(len(plan), 2000)
        batches = sorted({item["batch"] for item in plan})
        self.assertEqual(batches, list(range(1, 41)))
        for batch in batches:
            self.assertEqual(sum(1 for item in plan if item["batch"] == batch), 50)
        keys = {(item["source"].lower(), normalize_query(item["query"])) for item in plan}
        self.assertEqual(len(keys), 2000)

    def test_campaign_status_counts_only_successful_effective_planned_queries(self):
        plan = campagne.build_plan()
        first, second = plan[0], plan[1]
        old_path = campagne.LOG_PATH
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            rows = [
                {**first, "ok": True, "num": 1},
                {**second, "ok": True, "num": 2},
                {**second, "ok": False, "num": 3, "error": "HTTP 429"},
                {"source": "web_search", "query": "vérification", "batch": "verif",
                 "ok": True, "num": 4},
            ]
            path.write_text(
                "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
                encoding="utf-8",
            )
            campagne.LOG_PATH = path
            try:
                status = campagne.status()
            finally:
                campagne.LOG_PATH = old_path
        self.assertEqual(status["unique_done"], 1)
        self.assertEqual(status["unique_attempted"], 2)
        self.assertEqual(status["effective_total"], 3)
        self.assertEqual(status["effective_ok"], 2)
        self.assertEqual(status["effective_errors"], 1)
        self.assertEqual(status["errors_raw_retries"], 1)
        self.assertEqual(status["verification_searches"], 1)


if __name__ == "__main__":
    unittest.main()
