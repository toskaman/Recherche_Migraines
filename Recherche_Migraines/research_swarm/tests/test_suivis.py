"""Tests du suivi des dates précises (LUNA, MOSAIC, EMA, HAS, eDOL, MIG-ESND)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests.base import Store, SynthesizerAgent, config, make_ctx
from swarm_app.alertes import collect_alerts, format_alert_line, sync_alerts
from swarm_app.backup import FICHIERS_A_INCLURE
from swarm_app.suivis import check_followups, extract_precise_dates, load_followups


class FollowupClient:
    """Client factice pour Europe PMC et la page EMA Aquipta."""

    def __init__(self, *, vague=False, fail=False):
        self.vague = vague
        self.fail = fail
        self.calls = []

    def get_json(self, url, params=None, **kwargs):
        self.calls.append((url, dict(params or {})))
        if self.fail:
            raise RuntimeError("Europe PMC panne")
        if "/search" not in url:
            return {}
        query = str((params or {}).get("query") or "")
        if "LUNA" in query:
            return {"resultList": {"result": [{
                "id": "MED1", "source": "MED",
                "title": "LUNA phase 3 atogepant for menstrual migraine",
                "firstPublicationDate": "2027" if self.vague else "2027-03-15",
                "abstractText": "Randomised trial in menstrual migraine.",
                "doi": "10.1000/luna",
            }]}}
        if "MOSAIC" in query:
            return {"resultList": {"result": [{
                "id": "MED2", "source": "MED",
                "title": "MOSAIC ubrogepant for menstrual migraine",
                "firstPublicationDate": "2027" if self.vague else "2027-04-02",
                "abstractText": "Randomised trial in menstrual migraine.",
                "doi": "10.1000/mosaic",
            }]}}
        return {"resultList": {"result": []}}

    def get_text(self, url, **kwargs):
        self.calls.append((url, {}))
        if self.fail:
            raise RuntimeError("EMA panne")
        if "ema.europa.eu" not in url:
            return ""
        if self.vague:
            return (
                "<html><body><h1>Aquipta atogepant</h1>"
                "<p>Opinion adopted 22/06/2023.</p>"
                "<p>CHMP opinion expected in 2027 for menstrual migraine.</p>"
                "</body></html>"
            )
        return (
            "<html><body><h1>Aquipta atogepant</h1>"
            "<p>Opinion adopted 22/06/2023 ; marketing authorisation issued 11/08/2023.</p>"
            "<p>On 15 May 2027, the CHMP adopted a positive opinion for Aquipta "
            "(atogepant) in menstrual migraine.</p></body></html>"
        )


FRENCH_DATED = [
    {
        "source": "has", "source_id": "h1",
        "title": "Décision HAS anti-CGRP du 20 juin 2027",
        "summary": "Avis de la Commission de la transparence sur les anti-CGRP et le remboursement.",
        "url": "https://has.example/1",
    },
    {
        "source": "edol_cephamig", "source_id": "e1",
        "title": "eDOL-CephaMig — mise à jour",
        "summary": "Lancement de la cohorte CephaMig prévu le 5 janvier 2027 avec la SFEMC.",
        "url": "https://edol.example/1",
    },
    {
        "source": "mig_esnd", "source_id": "m1",
        "title": "MIG-ESND — page projet",
        "summary": "Fin de projet annoncée au 04/09/2028 ; résultats attendus le 15 novembre 2028.",
        "url": "https://mig.example/1",
    },
    {
        "source": "has", "source_id": "h2",
        "title": "Anti-CGRP : point d'information en 2027",
        "summary": "Aucune date précise annoncée pour l'instant.",
        "url": "https://has.example/2",
    },
]

FRENCH_VAGUE = [
    {
        "source": "has", "source_id": "h1",
        "title": "Décision HAS anti-CGRP en 2027",
        "summary": "Avis attendu en mars 2027, aucune date précise.",
        "url": "https://has.example/1",
    },
    {
        "source": "edol_cephamig", "source_id": "e1",
        "title": "eDOL-CephaMig",
        "summary": "Lancement de la cohorte CephaMig prévu en 2027.",
        "url": "https://edol.example/1",
    },
    {
        "source": "mig_esnd", "source_id": "m1",
        "title": "MIG-ESND",
        "summary": "Fin de projet annoncée au 04/09/2028 ; résultats en 2028.",
        "url": "https://mig.example/1",
    },
]


class SuiviDatesTests(unittest.TestCase):
    def test_followup_registry_is_strict_and_has_six_topics(self):
        self.assertIn(
            ("research_swarm/suivis.json", "pilotage"), FICHIERS_A_INCLURE
        )
        topics = load_followups()
        self.assertEqual(
            [topic["id"] for topic in topics],
            ["luna", "mosaic", "ema_atogepant", "has_anti_cgrp",
             "edol_cephamig_2027", "mig_esnd_2028"],
        )
        by_id = {topic["id"]: topic for topic in topics}
        self.assertEqual(by_id["mig_esnd_2028"]["dates_connues"], ["2028-09-04"])
        self.assertEqual(
            by_id["ema_atogepant"]["page_url"],
            ["https://www.ema.europa.eu/en/medicines/human/EPAR/aquipta"],
        )
        self.assertEqual(by_id["has_anti_cgrp"]["sources"], ["has"])
        self.assertIn("commission de la transparence", by_id["has_anti_cgrp"]["source_markers"])
        self.assertIn("LUNA", by_id["luna"]["requete_epmc"])
        self.assertIn("MOSAIC", by_id["mosaic"]["requete_epmc"])
        for topic in topics:
            self.assertTrue(topic["label"] and topic["constat"] and topic["motifs"])
            self.assertTrue(topic["contexte_date"])
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "mauvais.json"
            base = json.loads(config.SUIVIS_PATH.read_text(encoding="utf-8"))
            bad.write_text(json.dumps({
                "sujets": [base["sujets"][0], base["sujets"][0]],
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_followups(bad)
            bad_regex = dict(base["sujets"][0])
            bad_regex["motifs"] = [["("]]
            bad.write_text(json.dumps({"sujets": [bad_regex]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_followups(bad)
            no_marker = dict(base["sujets"][3])
            no_marker.pop("source_markers", None)
            bad.write_text(json.dumps({"sujets": [no_marker]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_followups(bad)

    def test_extract_precise_dates_ignores_vague_and_invalid(self):
        found = [
            item["date"] for item in extract_precise_dates(
                "Publication le 15 mars 2027 ; mise à jour 2027-04-02 ; "
                "1er juin 2028 ; March 3, 2027 ; 25 Aug 2026 ; 9 décembre 2026."
            )
        ]
        self.assertEqual(
            set(found),
            {"2027-03-15", "2027-04-02", "2028-06-01", "2027-03-03",
             "2026-08-25", "2026-12-09"},
        )
        vague = (
            "2027, mars 2027, 15/13/2027, 31/02/2027, 2027-03, 2027-03-15"
        )
        self.assertEqual(
            [item["date"] for item in extract_precise_dates(vague)],
            ["2027-03-15"],
        )

    def test_all_six_topics_alert_on_precise_dates_and_filter_known(self):
        result = check_followups(FollowupClient(), french_items=FRENCH_DATED)
        self.assertEqual(result["erreurs"], [])
        self.assertEqual(len(result["sujets"]), 6)
        signals = result["signaux"]
        by_topic = {signal["topic_id"]: signal for signal in signals}
        self.assertEqual(by_topic["luna"]["date"], "2027-03-15")
        self.assertEqual(by_topic["luna"]["event_key"], "suivi:luna:2027-03-15")
        self.assertEqual(by_topic["mosaic"]["date"], "2027-04-02")
        self.assertEqual(by_topic["ema_atogepant"]["date"], "2027-05-15")
        self.assertEqual(by_topic["has_anti_cgrp"]["date"], "2027-06-20")
        self.assertEqual(by_topic["edol_cephamig_2027"]["date"], "2027-01-05")
        self.assertEqual(by_topic["mig_esnd_2028"]["date"], "2028-11-15")
        self.assertEqual(len(signals), 6)
        # La date connue 04/09/2028 de MIG-ESND ne déclenche pas d'alerte.
        mig_dates = [s["date"] for s in signals if s["topic_id"] == "mig_esnd_2028"]
        self.assertEqual(mig_dates, ["2028-11-15"])
        # La date EMA ancienne (22/06/2023) est antérieure à date_min.
        ema_dates = [s["date"] for s in signals if s["topic_id"] == "ema_atogepant"]
        self.assertEqual(ema_dates, ["2027-05-15"])
        self.assertNotIn("2027", [s["date"] for s in signals])
        for signal in signals:
            self.assertIn("Date précise publiée :", signal["detail"])
            self.assertIn(signal["date"], signal["detail"])
        status = {item["id"]: item for item in result["sujets"]}
        self.assertEqual(status["luna"]["date_publiee"], "2027-03-15")
        self.assertEqual(status["mig_esnd_2028"]["dates_connues"], ["2028-09-04"])
        self.assertEqual(status["mig_esnd_2028"]["date_publiee"], "2028-11-15")

    def test_vague_dates_and_known_baseline_do_not_alert(self):
        result = check_followups(
            FollowupClient(vague=True), french_items=FRENCH_VAGUE
        )
        self.assertEqual(result["signaux"], [])
        self.assertEqual(result["erreurs"], [])
        for item in result["sujets"]:
            self.assertEqual(item["date_publiee"], "")
        mig = next(item for item in result["sujets"] if item["id"] == "mig_esnd_2028")
        self.assertEqual(mig["dates_connues"], ["2028-09-04"])

    def test_non_has_source_with_avis_does_not_trigger_has_topic(self):
        item = {
            "source": "lavoix", "source_id": "l1",
            "title": "Anti-CGRP : un avis de patient le 15 janvier 2027",
            "summary": "Témoignage sur un traitement anti-CGRP.",
            "url": "https://lavoix.example/1",
        }
        result = check_followups(FollowupClient(vague=True), french_items=[item])
        self.assertEqual(result["signaux"], [])

    def test_has_rss_published_at_alerts_and_page_snapshot_date_is_ignored(self):
        has_item = {
            "source": "has", "source_id": "rss:1",
            "title": "AQUIPTA (atogépant) - Migraine - Haute Autorité de Santé",
            "summary": "Avis de la Commission de la transparence.",
            "published_at": "2027-02-20", "kind": "medicament",
            "url": "https://has.example/1",
        }
        snapshot = {
            "source": "edol_cephamig", "source_id": "page:abc",
            "title": "eDOL-CephaMig — page mise à jour",
            "summary": "Lancement de la cohorte CephaMig prévu en 2027.",
            "published_at": "2027-03-01", "kind": "projet",
            "url": "https://edol.example/1",
        }
        result = check_followups(
            FollowupClient(vague=True), french_items=[has_item, snapshot]
        )
        self.assertEqual(result["erreurs"], [])
        self.assertEqual(
            [(s["topic_id"], s["date"], s["source"]) for s in result["signaux"]],
            [("has_anti_cgrp", "2027-02-20", "has")],
        )

    def test_press_published_at_does_not_impersonate_luna_publication(self):
        item = {
            "source": "lavoix", "source_id": "luna-news",
            "title": "LUNA : atogépant efficace dans la migraine menstruelle",
            "summary": "Résultats prometteurs selon un communiqué.",
            "published_at": "2027-03-15", "kind": "article",
            "url": "https://lavoix.example/luna",
        }
        result = check_followups(FollowupClient(vague=True), french_items=[item])
        self.assertEqual(result["signaux"], [])

    def test_ema_incidental_update_date_does_not_alert(self):
        class PageClient:
            def get_json(self, url, params=None, **kwargs):
                return {}

            def get_text(self, url, **kwargs):
                return (
                    "<html><body><h1>Aquipta atogepant</h1>"
                    "<p>Opinion adopted 22/06/2023 ; marketing authorisation issued 11/08/2023. "
                    "Last updated 15/01/2027.</p></body></html>"
                )

        result = check_followups(PageClient())
        self.assertEqual(result["signaux"], [])
        self.assertEqual(result["erreurs"], [])

    def test_publication_date_field_is_used_but_year_alone_is_ignored(self):
        class EmptyClient:
            def get_json(self, url, params=None, **kwargs):
                return {}

            def get_text(self, url, **kwargs):
                return ""

        pubs = [
            {
                "source": "pubmed", "source_id": "P1",
                "title": "LUNA atogepant menstrual migraine publication",
                "published_at": "2027-03-15", "doi": "10.1000/luna",
            },
            {
                "source": "pubmed", "source_id": "P2",
                "title": "LUNA atogepant menstrual migraine update",
                "published_at": "2027",
            },
        ]
        result = check_followups(EmptyClient(), pubs=pubs)
        self.assertEqual(result["erreurs"], [])
        self.assertEqual(
            [(s["topic_id"], s["date"]) for s in result["signaux"]],
            [("luna", "2027-03-15")],
        )

    def test_followup_alerts_dedupe_and_new_date_creates_new_alert(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "suivis.sqlite")
            run1 = store.start_run("cycle 1")
            signals = [{
                "topic_id": "luna", "date": "2027-03-15",
                "event_key": "suivi:luna:2027-03-15",
                "title": "LUNA — publication évaluée par les pairs",
                "detail": "Date précise publiée : 15/03/2027 (2027-03-15) — LUNA (Europe PMC)",
                "source": "europepmc", "url": "https://doi.org/10.1000/luna",
                "severity": "haute",
            }]
            preview = collect_alerts(store, run1, followup_signals=signals)
            self.assertEqual(len(preview), 1)
            self.assertEqual(preview[0]["kind"], "suivi_date")
            counts = sync_alerts(
                store, run1, followup_signals=signals,
                now="2027-03-16T10:00:00+00:00",
            )
            self.assertEqual(counts["par_type"].get("suivi_date"), 1)
            self.assertEqual(counts["nouvelles_ce_cycle"], 1)
            alerts = store.list_alerts(kind="suivi_date")
            self.assertEqual(len(alerts), 1)
            alert = alerts[0]
            self.assertEqual(alert["event_key"], "suivi:luna:2027-03-15")
            self.assertEqual(alert["severity"], "haute")
            self.assertIn("15/03/2027", alert["detail"])
            self.assertIn("Date publiée (suivi)", format_alert_line(alert))
            again = sync_alerts(
                store, run1, followup_signals=signals,
                now="2027-03-16T11:00:00+00:00",
            )
            self.assertEqual(again["nouvelles_ce_cycle"], 0)
            self.assertEqual(again["par_type"].get("suivi_date"), 1)
            new_signal = dict(
                signals[0], date="2027-04-01", event_key="suivi:luna:2027-04-01",
                detail="Date précise publiée : 01/04/2027 (2027-04-01) — correction",
            )
            after = sync_alerts(
                store, run1, followup_signals=[new_signal],
                now="2027-04-02T10:00:00+00:00",
            )
            self.assertEqual(after["par_type"].get("suivi_date"), 2)
            self.assertEqual(after["nouvelles_ce_cycle"], 1)

    def test_synthesizer_adds_followups_to_report_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx, _store = make_ctx(
                tmp, out_path=out_path, topic="Migraine",
                queries=["menstrual migraine"],
            )
            ctx.client = FollowupClient()
            Path(ctx.deadlines_path).write_text(
                json.dumps({"appels": []}), encoding="utf-8"
            )
            ctx.extra["test"] = {"summary": {
                "tests": "ok", "message": "3 tests", "problemes_donnees": 0,
            }}
            result = SynthesizerAgent().run(ctx)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["summary"]["suivis_dates_publiees"], 3)
            report = out_path.read_text(encoding="utf-8")
            self.assertIn("### Suivi des publications, avis et cohortes", report)
            self.assertIn("LUNA — publication évaluée par les pairs", report)
            self.assertIn("MIG-ESND — résultats et fin de cohorte 2028", report)
            self.assertIn("15/03/2027", report)
            self.assertIn("15/05/2027", report)
            self.assertIn("**Date publiée (suivi)**", report)
            self.assertNotIn("None", report)
            summary = json.loads(
                (Path(tmp) / "run_summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(len(summary["suivis"]["sujets"]), 6)
            self.assertEqual(len(summary["suivis"]["signaux"]), 3)
            self.assertEqual(summary["alertes"]["compteurs"]["par_type"]["suivi_date"], 3)

    def test_source_failures_are_reported_without_blocking_other_signals(self):
        result = check_followups(
            FollowupClient(fail=True),
            french_items=[FRENCH_DATED[0]],
        )
        self.assertEqual(len(result["signaux"]), 1)
        self.assertEqual(result["signaux"][0]["topic_id"], "has_anti_cgrp")
        sources = {error["source"] for error in result["erreurs"]}
        self.assertIn("page", sources)
        self.assertIn("europepmc", sources)
        self.assertEqual(len(result["sujets"]), 6)


if __name__ == "__main__":
    unittest.main()
