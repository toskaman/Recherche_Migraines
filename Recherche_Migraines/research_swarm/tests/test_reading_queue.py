"""Tests hors ligne : déclencheurs de veille resserrés et file de lecture priorisée."""
from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import patch

from tests.base import (
    FRENCH_EDOL_HTML,
    FRENCH_EMPTY_RSS,
    FRENCH_ENDO_HTML,
    FRENCH_OPEN_MEDIC_PAYLOAD,
    FRENCH_RESPONSES,
    RouterClient,
)
from swarm_app import config
from swarm_app.french_watch import (
    FETCHERS,
    SOURCE_TRIGGERS,
    collect_french_watch,
    diagnose_source,
    fetch_ansm,
    fetch_endofrance,
    fetch_open_medic,
    fetch_sfetd,
    is_relevant_text,
    parse_ansm_page,
    parse_page_snapshot,
)
from swarm_app.fulltext import decide_fulltext
from swarm_app.reading_queue import (
    build_reading_queue,
    reading_queue_from_db,
)
from swarm_app.store import Store


class FrenchWatchTriggerTests(unittest.TestCase):
    def test_open_medic_one_atc5_per_year_and_stable_ids(self):
        created = {
            "res-2025-atc5": "2026-07-11T20:26:25+00:00",
            "res-2024-atc5": "2025-03-12T15:46:45+00:00",
            "res-2025-main": "2026-07-11T20:34:33+00:00",
        }
        payload = {
            **FRENCH_OPEN_MEDIC_PAYLOAD,
            "resources": [
                {**resource, "created_at": created.get(
                    resource["id"], "2024-03-25T12:32:15+00:00"
                )}
                for resource in list(FRENCH_OPEN_MEDIC_PAYLOAD["resources"]) + [
                    {"id": "res-2023-atc5", "title": "2023 ATC5", "format": "csv",
                     "last_modified": "2026-12-14T10:00:00+00:00"},
                    {"id": "res-2023-main", "title": "Open Medic 2023", "format": "csv",
                     "last_modified": "2026-12-14T12:00:00+00:00"},
                    {"id": "res-2022-atc5", "title": "2022 ATC5", "format": "csv",
                     "last_modified": "2026-12-13T10:00:00+00:00"},
                ]
            ],
        }
        client = RouterClient({"data.gouv.fr/api/1/datasets/open-medic": json.dumps(payload)})
        items, errors = fetch_open_medic(client)
        self.assertEqual(errors, [])
        self.assertEqual(len(items), config.FRENCH_WATCH_OPEN_MEDIC_YEARS)
        self.assertEqual(
            [item["source_id"] for item in items],
            ["res-2025-atc5", "res-2024-atc5", "res-2023-atc5"],
        )
        self.assertTrue(all("last_modified" not in item["source_id"] for item in items))
        self.assertTrue(all("ATC5" in item["title"] for item in items))
        self.assertTrue(all("Déclencheur" in item["summary"] for item in items))
        by_id = {item["source_id"]: item for item in items}
        # La date vient de created_at, jamais du last_modified mutable.
        self.assertEqual(by_id["res-2025-atc5"]["published_at"], "2026-07-11")
        self.assertEqual(by_id["res-2024-atc5"]["published_at"], "2025-03-12")
        self.assertEqual(by_id["res-2023-atc5"]["published_at"], "2024-03-25")

        # Un last_modified qui bouge ne change ni identifiant ni date publiée.
        changed = json.loads(json.dumps(payload))
        for resource in changed["resources"]:
            resource["last_modified"] = "2026-12-19T08:00:00+00:00"
        client2 = RouterClient({"data.gouv.fr/api/1/datasets/open-medic": json.dumps(changed)})
        items2, _ = fetch_open_medic(client2)
        self.assertEqual([item["source_id"] for item in items2], [item["source_id"] for item in items])
        self.assertEqual(
            [item["published_at"] for item in items2],
            [item["published_at"] for item in items],
        )

    def test_noise_filters_reject_womens_health_without_migraine(self):
        self.assertFalse(is_relevant_text(
            "Mounjaro (tirzépatide) : nouvelles mesures contraceptives pour les femmes", "ansm"
        ))
        self.assertFalse(is_relevant_text(
            "Curettes pour biopsie endométriale Aesculap – B.Braun Medical", "ansm"
        ))
        self.assertFalse(is_relevant_text("Endométriose - SFETD", "sfetd"))
        self.assertFalse(is_relevant_text(
            "Endométriose et cancer de l’ovaire : de nouvelles recommandations", "endofrance"
        ))
        self.assertFalse(is_relevant_text(
            "ZOLMITRIPTAN SANDOZ 2,5 mg, comprimé orodispersible - ANSM - Santé.fr", "ansm"
        ))
        self.assertFalse(is_relevant_text(
            "ZOLMITRIPTAN SANDOZ 2,5 mg, comprimé orodispersible", "ansm"
        ))
        self.assertTrue(is_relevant_text("AJOVY (frémanezumab) - Migraine", "has"))
        self.assertTrue(is_relevant_text("Sumatriptan : nouvelles précautions", "ansm"))
        self.assertTrue(is_relevant_text("Zolmitriptan : rappel de lots", "ansm"))
        self.assertTrue(is_relevant_text("Endométriose et migraine menstruelle", "endofrance"))
        items, errors = fetch_endofrance(RouterClient(FRENCH_RESPONSES))
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 1)
        self.assertIn("migraine", items[0]["title"].lower())

    def test_endofrance_failed_fallback_calls_google_news_once(self):
        calls = []

        class FailingClient:
            def get_text(self, url, params=None, **kwargs):
                calls.append(url)
                raise RuntimeError(f"échec {url}")

        items, errors = fetch_endofrance(FailingClient())
        self.assertEqual(items, [])
        google_calls = [url for url in calls if "news.google.com" in url]
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(google_calls), 1)
        self.assertEqual(len(errors), 2)
        self.assertEqual({error["url"] for error in errors}, {
            config.ENDOFRANCE_ACTUS_URL, config.ENDOFRANCE_FALLBACK_RSS,
        })

    def test_ansm_page_cards_clean_title_date_and_filter(self):
        page = """
        <html><body>
        <article class="article-item article-security"><a href="/informations-de-securite/curettes-pour-biopsie-endometriale" title="Curettes pour biopsie endométriale Aesculap – B.Braun Medical"><span class="article-category">INFORMATION AUX UTILISATEURS</span><span class="article-health-product">Dispositifs médicaux</span><span class="article-date">PUBLIÉ LE 17/12/2026</span><span class="article-title h5">Curettes pour biopsie endométriale Aesculap – B.Braun Medical</span></a></article>
        <article class="article-item article-security"><a href="/informations-de-securite/mounjaro-tirzepatide-nouvelles-mesures-contraceptives" title="Mounjaro (tirzépatide) : nouvelles mesures contraceptives"><span class="article-date">PUBLIÉ LE 17/12/2026</span><span class="article-title h5">Mounjaro (tirzépatide) : nouvelles mesures contraceptives</span></a></article>
        <article class="article-item article-security"><a href="/informations-de-securite/sumatriptan-contre-indication" title="Sumatriptan : nouvelles précautions chez la femme enceinte"><span class="article-category">RISQUES MEDICAMENTEUX</span><span class="article-date">PUBLIÉ LE 16/12/2026</span><span class="article-title h5">Sumatriptan : nouvelles précautions chez la femme enceinte</span><span class="article-content">Information n° R2639001 destinée aux professionnels de santé.</span></a></article>
        <article class="article-item article-security"><a href="/informations-de-securite/migraine-sans-date" title="Migraine : carte sans date"><span class="article-title h5">Migraine : carte sans date</span></a></article>
        </body></html>
        """
        parsed = parse_ansm_page(page, "https://ansm.sante.fr/informations-de-securite/")
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["title"], "Sumatriptan : nouvelles précautions chez la femme enceinte")
        self.assertEqual(parsed[0]["published_at"], "2026-12-16")
        self.assertIn("R2639001", parsed[0]["summary"])

        class AnsmpageClient:
            def get_text(self, url, params=None, **kwargs):
                if "rss" in url:
                    return FRENCH_EMPTY_RSS
                if "informations-de-securite" in url:
                    return page
                if "actualites" in url:
                    return "<html><body></body></html>"
                if "news.google.com" in url:
                    raise RuntimeError("repli indisponible")
                return ""

        items, errors = fetch_ansm(AnsmpageClient())
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], parsed[0]["title"])
        self.assertEqual(items[0]["published_at"], "2026-12-16")
        self.assertIn("secours:page officielle ANSM", items[0]["tags"])

    def test_google_news_fallback_requires_dated_fresh_target_title(self):
        now = datetime.now(timezone.utc)
        fresh = format_datetime(now - timedelta(days=2))
        old = format_datetime(datetime(2020, 1, 15, tzinfo=timezone.utc))
        rss = f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><title>Google News</title>
        <item><title>Migraine menstruelle : ancien guide</title><link>https://news.google.com/rss/articles/old</link><guid>old</guid><pubDate>{old}</pubDate><description>Guide.</description></item>
        <item><title>Endométriose - SFETD</title><link>https://news.google.com/rss/articles/endo</link><guid>endo</guid><pubDate>{fresh}</pubDate><description>Douleur.</description></item>
        <item><title>Migraine : actualité sans date</title><link>https://news.google.com/rss/articles/undated</link><guid>undated</guid><description>Sans date.</description></item>
        <item><title>Migraine menstruelle : la SFETD publie un guide</title><link>https://news.google.com/rss/articles/fresh</link><guid>fresh</guid><pubDate>{fresh}</pubDate><description>Prise en charge de la migraine.</description></item>
        </channel></rss>"""

        class FallbackClient:
            def get_text(self, url, params=None, **kwargs):
                if "news.google.com" in url:
                    return rss
                return FRENCH_EMPTY_RSS if ("rss" in url or "feed" in url) else "<html><body></body></html>"

        items, errors = fetch_sfetd(FallbackClient())
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 1)
        self.assertIn("Migraine menstruelle", items[0]["title"])
        self.assertEqual(items[0]["tags"], ["secours:Google News RSS"])

    def test_page_snapshot_only_triggers_on_useful_content_and_real_date(self):
        first = parse_page_snapshot(
            FRENCH_EDOL_HTML, "https://example.org/edol", "edol_cephamig",
            "eDOL-CephaMig", ["cephamig"], ["migraine", "2027", "cohorte"],
        )[0]
        self.assertEqual(first["published_at"], "")
        unrelated = parse_page_snapshot(
            FRENCH_EDOL_HTML.replace("</body>", "<footer>Cookies</footer></body>"),
            "https://example.org/edol", "edol_cephamig",
            "eDOL-CephaMig", ["cephamig"], ["migraine", "2027", "cohorte"],
        )[0]
        self.assertEqual(first["source_id"], unrelated["source_id"])
        changed = parse_page_snapshot(
            FRENCH_EDOL_HTML.replace("2027", "2028"), "https://example.org/edol",
            "edol_cephamig", "eDOL-CephaMig", ["cephamig"], ["migraine", "2027", "cohorte"],
        )[0]
        self.assertNotEqual(first["source_id"], changed["source_id"])
        undated = parse_page_snapshot(
            "<html><body><p>Sport et nutrition.</p></body></html>",
            "https://example.org/edol", "edol_cephamig", "eDOL-CephaMig",
            ["cephamig"], ["migraine"],
        )
        self.assertEqual(undated, [])
        dated = parse_page_snapshot(
            '<html><head><meta property="article:modified_time" content="2026-12-16T08:00:00+00:00"></head>'
            + FRENCH_EDOL_HTML.split("<html>", 1)[-1],
            "https://example.org/edol", "edol_cephamig", "eDOL-CephaMig",
            ["cephamig"], ["migraine"],
        )[0]
        self.assertEqual(dated["published_at"], "2026-12-16")

    def test_every_source_has_trigger_metadata(self):
        self.assertEqual(set(SOURCE_TRIGGERS), {source for source, _ in FETCHERS})
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "veille.sqlite")
            run_id = store.start_run("test")
            res = collect_french_watch(RouterClient(FRENCH_RESPONSES), store, run_id=run_id)
            self.assertEqual(len(res["sources"]), len(FETCHERS))
            for status in res["sources"]:
                self.assertTrue(status.get("declencheur"), status["source"])
            diag = diagnose_source("sfetd", RouterClient(FRENCH_RESPONSES))
            self.assertTrue(diag.get("declencheur"))


class ReadingQueueTests(unittest.TestCase):
    def _make_db(self, tmp: str) -> Path:
        db = Path(tmp) / "queue.sqlite"
        store = Store(db)
        store.upsert_publication({
            "source": "pubmed", "source_id": "1", "title": "Essai enriched",
            "year": 2026, "doi": "10.1000/a", "pmcid": "PMC123", "cited_by": 120,
            "url": "https://pubmed.ncbi.nlm.nih.gov/1/", "journal": "Cephalalgia",
        })
        store.upsert_publication({
            "source": "pubmed", "source_id": "2", "title": "Ancienne revue lue",
            "year": 1990, "doi": "10.1000/old", "url": "https://pubmed.ncbi.nlm.nih.gov/2/",
        })
        store.upsert_publication({
            "source": "pubmed", "source_id": "4", "title": "Publication ancienne sans lien",
            "year": 1995, "url": "https://pubmed.ncbi.nlm.nih.gov/4/",
        })
        store.upsert_trial({
            "source": "ctgov", "source_id": "NCT1", "title": "Essai France actif",
            "status": "Recruiting", "year": 2026, "countries": ["France"],
            "study_type": "INTERVENTIONAL", "url": "https://clinicaltrials.gov/study/NCT1",
        })
        store.save_reading_sheet({
            "entity_key": "publication:pubmed:1", "entity_type": "publication",
            "title": "Essai enriched", "design": "essai randomisé", "verifie": 1,
            "status": "a_relire", "note": "Réf. : DOI 10.1000/a",
        }, now="2026-12-18T10:00:00+00:00")
        whole = store.save_reading_sheet({
            "entity_key": "publication:pubmed:2", "entity_type": "publication",
            "title": "Ancienne revue lue", "design": "revue", "verifie": 1,
            "status": "a_relire",
        }, now="2026-12-18T10:00:00+00:00")
        store.update_reading_sheet_status(whole, "validee", note="Relu")
        store.save_reading_sheet({
            "entity_key": "publication:pubmed:3", "entity_type": "publication",
            "title": "Note sans publication liée", "design": "à vérifier", "verifie": 1,
            "status": "a_relire", "note": "Réf. DOI 10.1186/s12883-026-05238-0",
        }, now="2026-12-18T10:00:00+00:00")
        store.save_reading_sheet({
            "entity_key": "publication:pubmed:4", "entity_type": "publication",
            "title": "Publication ancienne sans lien", "design": "à vérifier", "verifie": 1,
            "status": "a_relire",
        }, now="2026-12-18T10:00:00+00:00")
        store.save_reading_sheet({
            "entity_key": "essai:ctgov:NCT1", "entity_type": "essai",
            "title": "Essai France actif", "design": "essai clinique", "verifie": 0,
            "status": "a_relire",
        }, now="2026-12-18T10:00:00+00:00")
        store.save_review_item(
            "publication:pubmed:1", "publication", "Essai enriched", "détail",
            "pubmed", "https://pubmed.ncbi.nlm.nih.gov/1/", 1, 1, classe="pertinent",
            now="2026-12-18T10:00:00+00:00",
        )
        return db

    def test_queue_priority_links_and_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self._make_db(tmp)
            payload = reading_queue_from_db(db, limit=0, now="2026-12-18T12:00:00+00:00")
            counts = payload["compteurs"]
            self.assertEqual(counts["total"], 4)
            self.assertEqual(counts["publications"], 3)
            self.assertEqual(counts["essais"], 1)
            self.assertEqual(counts["exclus_statut_humain"], 1)
            self.assertEqual(counts["fiches_enrichies"], 2)
            self.assertEqual(counts["screening_pertinent_a_confirmer"], 1)
            rows = payload["file"]
            self.assertEqual(rows[0]["cle"], "publication:pubmed:1")
            self.assertEqual(rows[0]["priorite"], "P1")
            self.assertEqual(rows[0]["pmcid"], "PMC123")
            self.assertIn("pmc.ncbi.nlm.nih.gov/articles/PMC123", rows[0]["url_texte_integral"])
            self.assertEqual(rows[1]["cle"], "publication:pubmed:3")
            self.assertEqual(rows[1]["doi"], "10.1186/s12883-026-05238-0")
            self.assertIn("doi.org/10.1186/s12883-026-05238-0", rows[1]["url_texte_integral"])
            trial = next(row for row in rows if row["type"] == "essai")
            self.assertEqual(trial["priorite"], "P2")
            self.assertIn("essai actif", trial["raisons"])
            self.assertIn("essai avec site en France", trial["raisons"])
            self.assertIn("notice d'essai", trial["acces_texte"])
            self.assertEqual(rows[-1]["priorite"], "P3")
            self.assertTrue(all(row["texte_integral_reste"] for row in rows))
            self.assertEqual([row["rang"] for row in rows], [1, 2, 3, 4])
            for internal in ("doi_dans_note", "study_type", "citations", "statut_essai", "pays"):
                self.assertNotIn(internal, rows[0])

    def test_queue_excludes_human_fulltext_decisions(self):
        rows = build_reading_queue(
            [{"entity_key": "publication:x:1", "entity_type": "publication",
              "title": "A", "status": "a_relire", "verifie": 1}],
            review_items=[],
            publications=[{"source": "x", "source_id": "1", "title": "A"}],
            trials=[],
            fulltext_records=[{"item_key": "publication:x:1", "status": "inclus"}],
        )
        self.assertEqual(rows, [])

    def test_queue_resolves_canonical_doi_fulltext_decision_from_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "canonical.sqlite"
            store = Store(db)
            store.upsert_publication({
                "source": "pubmed", "source_id": "9", "title": "Essai canonique",
                "year": 2026, "doi": "10.1000/abc",
                "url": "https://pubmed.ncbi.nlm.nih.gov/9/",
            })
            store.save_reading_sheet({
                "entity_key": "publication:pubmed:9", "entity_type": "publication",
                "title": "Essai canonique", "design": "essai randomisé",
                "verifie": 1, "status": "a_relire",
            }, now="2026-12-18T10:00:00+00:00")
            item_id = store.save_review_item(
                "publication:pubmed:9", "publication", "Essai canonique", "",
                "pubmed", "", 1, 1, classe="pertinent", now="2026-12-18T10:00:00+00:00",
            )
            store.update_review_item(item_id, status="retenu", now="2026-12-18T10:00:00+00:00")
            decide_fulltext(
                store, "publication:pubmed:9", "inclus",
                now="2026-12-18T11:00:00+00:00",
            )
            self.assertEqual(
                store.get_fulltext_review("doi:10.1000/abc")["status"], "inclus"
            )
            payload = reading_queue_from_db(db, limit=0, now="2026-12-18T12:00:00+00:00")
            self.assertEqual(payload["file"], [])
            self.assertEqual(payload["compteurs"]["total"], 0)
            self.assertEqual(payload["compteurs"]["exclus_statut_humain"], 1)

    def test_cli_reading_queue_read_only_outputs(self):
        import swarm  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            db = self._make_db(tmp)
            before = db.read_bytes()
            md_path = Path(tmp) / "file.md"
            csv_path = Path(tmp) / "file.csv"
            out = io.StringIO()
            with patch("sys.stdout", out):
                code = swarm.main([
                    "file-lecture", "--base", str(db), "--limite", "2",
                    "--markdown", str(md_path), "--csv", str(csv_path),
                ])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(len(payload["file"]), 2)
            self.assertTrue(payload["lecture_seule"])
            self.assertEqual(payload["compteurs"]["total"], 4)
            self.assertEqual(md_path.read_text(encoding="utf-8").count("| 1 |"), 1)
            self.assertNotIn(b"\r\n", md_path.read_bytes())
            self.assertNotIn(b"\r\n", csv_path.read_bytes())
            with csv_path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.reader(handle, delimiter=";"))
            self.assertEqual(rows[0][0], "rang")
            self.assertEqual(len(rows), 3)
            self.assertEqual(db.read_bytes(), before)

    def test_cli_invalid_base_returns_error(self):
        import swarm  # noqa: PLC0415

        err = io.StringIO()
        with patch("sys.stderr", err), patch("sys.stdout", io.StringIO()):
            code = swarm.main(["file-lecture", "--base", "/chemin/absent.sqlite"])
        self.assertEqual(code, 2)
        self.assertIn("introuvable", err.getvalue())
