"""Tests du périmètre de recherche : règles (défaut) et migraine tous sujets."""
from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from swarm_app import config
from swarm_app.agents import ScoutAgent, is_relevant_publication, is_relevant_trial
from swarm_app.orchestrator import Orchestrator
from swarm_app.store import Store

from tests.base import *  # noqa: F401,F403

PUBMED_GENERAL_XML = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>333</PMID><Article>
<ArticleTitle>Migraine treatment in adults: a review</ArticleTitle>
<Abstract><AbstractText>General review of migraine treatment.</AbstractText></Abstract>
<Journal><Title>Headache</Title></Journal></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"""


class SearchScopeConfigTests(unittest.TestCase):
    def test_default_scope_is_menstrual(self):
        self.assertEqual(config.DEFAULT_SCOPE, "regles")
        self.assertEqual(config.queries_for_scope("regles"), config.DEFAULT_QUERIES)
        self.assertEqual(config.scope_topic("regles"), config.DEFAULT_TOPIC)

    def test_migraine_scope_searches_all_topics(self):
        queries = config.queries_for_scope("migraine")
        self.assertIn("migraine", queries)
        self.assertIn("migraine treatment", queries)
        self.assertFalse(any("menstrual" in q or "catamenial" in q for q in queries))
        self.assertIn("tous sujets", config.scope_topic("migraine"))
        queries.append("mutation")
        self.assertNotIn("mutation", config.queries_for_scope("migraine"))

    def test_scope_relevance(self):
        general = {"title": "Migraine treatment: a review", "abstract": ""}
        self.assertFalse(is_relevant_publication(general))
        self.assertTrue(is_relevant_publication(general, scope="migraine"))
        self.assertFalse(
            is_relevant_publication(
                {"title": "The Sources of Normativity", "abstract": "philosophy of action"},
                scope="migraine",
            )
        )
        trial = {"title": "CGRP trial in migraine", "conditions": ["Migraine"], "interventions": []}
        self.assertFalse(is_relevant_trial(trial))
        self.assertTrue(is_relevant_trial(trial, scope="migraine"))
        self.assertTrue(is_relevant_publication({"title": "Menstrual migraine: a review", "abstract": ""}))


class OrchestratorScopeTests(unittest.TestCase):
    def test_run_passes_scope_to_agents(self):
        seen = {}

        class DummyAgent:
            def __init__(self, name):
                self.name = name

            def run(self, ctx):
                if self.name == "scout":
                    seen["scope"] = ctx.scope
                    seen["queries"] = list(ctx.queries)
                    seen["topic"] = ctx.topic
                return {"ok": True, "summary": {"agent": self.name}}

        classes = [
            ("ScoutAgent", "scout"),
            ("ReaderAgent", "reader"),
            ("DiscoveryAgent", "discover"),
            ("VerifierAgent", "verify"),
            ("TesterAgent", "test"),
            ("NeonAgent", "neon"),
            ("SynthesizerAgent", "synthesize"),
            ("CriticAgent", "critic"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            with ExitStack() as stack:
                for cls_name, agent_name in classes:
                    stack.enter_context(
                        patch(
                            f"swarm_app.orchestrator.{cls_name}",
                            side_effect=lambda n=agent_name: DummyAgent(n),
                        )
                    )
                orch = Orchestrator(store=store, client=FakeClient(), log=lambda *_: None)
                result = orch.run(
                    scope="migraine", run_tests=False, link_check=False,
                    run_neon=False, use_neon_queries=False,
                )
            self.assertEqual(result["status"], "ok")
        self.assertEqual(seen["scope"], "migraine")
        self.assertEqual(seen["queries"], config.queries_for_scope("migraine"))
        self.assertEqual(seen["topic"], config.scope_topic("migraine"))

    def test_unknown_scope_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            orch = Orchestrator(
                store=Store(Path(tmp) / "s.sqlite"), client=FakeClient(), log=lambda *_: None
            )
            with self.assertRaises(ValueError):
                orch.run(scope="inconnu", run_tests=False, link_check=False, run_neon=False)


class ScoutScopeTests(unittest.TestCase):
    def test_scout_keeps_general_migraine_when_scope_is_migraine(self):
        responses = {
            "esearch.fcgi": json.dumps({"esearchresult": {"idlist": ["333"]}}),
            "efetch.fcgi": PUBMED_GENERAL_XML,
            "clinicaltrials.gov": json.dumps({"studies": []}),
            "api.openalex.org": json.dumps({"results": []}),
            "europepmc/webservices/rest/search": json.dumps(
                {"hitCount": 0, "resultList": {"result": []}}
            ),
            "euclinicaltrials.eu": json.dumps({"trials": []}),
            "trialsearch.who.int": json.dumps({"trials": []}),
            **FRENCH_RESPONSES,
        }
        with tempfile.TemporaryDirectory() as tmp:
            ctx, store = make_ctx(
                tmp, client=RouterClient(responses, france_payload={"studies": []})
            )
            ctx.queries = ["migraine treatment"]
            ctx.scope = "migraine"
            res = ScoutAgent().run(ctx)
            self.assertTrue(res["ok"])
            self.assertEqual(res["summary"]["nouveaux_articles"], 1)
            self.assertEqual(
                [p["title"] for p in store.list_publications()],
                ["Migraine treatment in adults: a review"],
            )
