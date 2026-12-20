"""Tests internes de l'essaim (sans réseau)."""

from __future__ import annotations

import hashlib

import io

import json

import os

import re

import shutil

import sqlite3

import sys

import tempfile

import time

import unittest

import zipfile

from contextlib import ExitStack, redirect_stderr, redirect_stdout

from datetime import date, datetime, timedelta, timezone

from pathlib import Path

from unittest.mock import patch

TOOL_DIR = Path(__file__).resolve().parent.parent

if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

from swarm_app import config  # noqa: E402

from swarm_app.backup import (  # noqa: E402
    DB_ARCHIVE_PATH,
    comparer_copies,
    creer_sauvegarde,
    empreinte_installation,
    inspecter_base,
    restaurer_sauvegarde,
    verifier_archive,
)

from swarm_app.actions import (  # noqa: E402
    ACTION_DUPLICATE_REVIEW_THRESHOLD,
    action_impact_high,
    action_priority_key,
    action_progress_short,
    action_similarity,
    canonical_action_status,
    fallback_action_items,
    parse_action_deadline,
    review_actions,
    select_priority_actions,
)

from swarm_app.brief import (  # noqa: E402
    build_cycle_brief,
    extract_actions_from_answer,
    extract_checks_from_answer,
    extract_implications_from_answer,
)

from swarm_app.deadlines import (  # noqa: E402
    evaluate_deadlines,
    is_closed_status,
    load_deadlines,
    resolve_today,
)

from swarm_app.benchmark import (  # noqa: E402
    apply_benchmark_review,
    canonical_review_status,
    load_benchmark_checks,
    load_benchmark_reviews,
    run_benchmark_checks,
    summarize_benchmark_checks,
    update_benchmark_review,
)

from swarm_app.exports import build_short_html, build_short_pdf, export_data  # noqa: E402

from swarm_app.health import (  # noqa: E402
    build_health_snapshot,
    format_health_log,
    load_health_snapshot,
    write_health_snapshot,
)

from swarm_app.history import (  # noqa: E402
    backfill_cycle_history,
    backfill_french_source_health,
    build_history_record,
    format_trends_line,
    summarize_trends,
)

from swarm_app.agents import (  # noqa: E402
    AgentContext,
    CriticAgent,
    DiscoveryAgent,
    ReaderAgent,
    ScoutAgent,
    SynthesizerAgent,
    VerifierAgent,
    classify_study_type,
    detect_tags,
    is_relevant_publication,
    is_relevant_trial,
    map_link_status,
)

from swarm_app.french_watch import (  # noqa: E402
    SOURCE_LABELS,
    canonical_url,
    collect_french_watch,
    dedupe_and_store,
    diagnose_source,
    diagnose_sources,
    evaluer_fraicheur,
    fetch_ansm,
    fetch_endofrance,
    fetch_hal,
    fetch_has,
    fetch_open_medic,
    fetch_sfetd,
    fetch_theses,
    fetch_theses_fr,
    find_duplicate,
    parse_theses_fr,
    is_relevant_text,
    is_title_match,
    normalize_doi,
    parse_html_links,
    parse_page_snapshot,
    parse_rss,
    title_similarity,
)

from swarm_app.http import HttpClient, OfflineCacheMiss  # noqa: E402

from swarm_app.neon import (  # noqa: E402
    BridgeNeonClient,
    NeonAgent,
    NeonError,
    _relative_path,
    build_current_mega_prompt,
    build_digest,
    build_mega_prompt,
    extract_proposed_queries,
    load_benchmark_reference,
    load_prompt_template,
    validate_proposed_query,
)

from swarm_app.orchestrator import (  # noqa: E402
    Orchestrator,
    acquire_watch_lock,
    release_watch_lock,
    run_watch_cycles,
    select_neon_queries,
)

from swarm_app.parsers import (  # noqa: E402
    abstract_from_inverted_index,
    extract_links,
    parse_ctgov_studies,
    parse_epmc_preprints,
    parse_openalex_works,
    parse_pubmed_xml,
    strip_markup,
)

from swarm_app.reports import build_report  # noqa: E402

from swarm_app.sources import fetch_epmc_fulltext  # noqa: E402

from swarm_app.store import SCHEMA_VERSION, Store  # noqa: E402

PUBMED_XML = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>12345</PMID><Article>
<ArticleTitle>Menstrual <i>migraine</i> &amp; triptans</ArticleTitle>
<Abstract><AbstractText Label="BACKGROUND">First part.</AbstractText><AbstractText>Second part.</AbstractText></Abstract>
<Journal><Title>Headache</Title><JournalIssue><PubDate><Year>2024</Year></PubDate></JournalIssue></Journal>
<AuthorList><Author><LastName>Doe</LastName><Initials>J</Initials></Author></AuthorList>
</Article></MedlineCitation><PubmedData><ArticleIdList>
<ArticleId IdType="pubmed">12345</ArticleId><ArticleId IdType="doi">10.1000/abc</ArticleId>
<ArticleId IdType="pmc">PMC999</ArticleId></ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>"""

class FakeClient:
    """Client factice pour les tests hors ligne."""

    def __init__(self, text="", status=200):
        self.text = text
        self.status = status
        self.calls = []

    def get_text(self, url, params=None, **kwargs):
        self.calls.append(url)
        return self.text

    def get_json(self, url, params=None, **kwargs):
        self.calls.append(url)
        return json.loads(self.text or "{}")

    def post_json(self, url, payload=None, **kwargs):
        self.calls.append(url)
        return json.loads(self.text or "{}")

    def probe(self, url, timeout=None):
        return self.status, ""

def make_ctx(tmpdir: str, **overrides) -> tuple[AgentContext, Store]:
    store = Store(Path(tmpdir) / "test.sqlite")
    run_id = store.start_run("test")
    ctx = AgentContext(
        store=store, client=FakeClient(), run_id=run_id, link_check=False, run_tests=False,
        deadlines_path=Path(tmpdir) / "appels.json",
        summary_path=Path(tmpdir) / "run_summary.json", log=lambda *_: None,
    )
    for key, value in overrides.items():
        setattr(ctx, key, value)
    return ctx, store

PUBMED_XML_TWO = """<PubmedArticleSet>
<PubmedArticle><MedlineCitation><PMID>111</PMID><Article><ArticleTitle>Menstrual migraine and triptans</ArticleTitle>
<Abstract><AbstractText>Triptan trial in menstrual migraine.</AbstractText></Abstract>
<Journal><Title>Headache</Title></Journal></Article></MedlineCitation></PubmedArticle>
<PubmedArticle><MedlineCitation><PMID>222</PMID><Article><ArticleTitle>The Sources of Normativity</ArticleTitle>
<Abstract><AbstractText>Philosophy of action.</AbstractText></Abstract>
<Journal><Title>Books</Title></Journal></Article></MedlineCitation></PubmedArticle>
</PubmedArticleSet>"""

CTGOV_PAYLOAD = {"studies": [
    {"protocolSection": {
        "identificationModule": {"nctId": "NCT900", "briefTitle": "Acupuncture for menstrual migraine"},
        "statusModule": {"overallStatus": "RECRUITING", "startDateStruct": {"date": "2025-01-01"}},
        "conditionsModule": {"conditions": ["Menstrual migraine"]},
        "armsInterventionsModule": {"interventions": [{"name": "Acupuncture"}]},
        "contactsLocationsModule": {"locations": [{"country": "France"}]},
    }},
    {"protocolSection": {
        "identificationModule": {"nctId": "NCT901", "briefTitle": "Autism study"},
        "statusModule": {"overallStatus": "COMPLETED"},
        "conditionsModule": {"conditions": ["Autistic Disorder"]},
        "contactsLocationsModule": {"locations": [{"country": "France"}]},
    }},
]}

EPMC_PAYLOAD = {"hitCount": 2, "resultList": {"result": [
    {"id": "PPR111", "source": "PPR", "title": "Preprint: menstrual migraine and CGRP", "authorString": "Doe J, Roe A.",
     "pubYear": "2026", "doi": "10.21203/rs.1", "abstractText": "<title>Abstract</title> <p>Menstrual migraine and CGRP in women.</p>", "citedByCount": 3},
    {"id": "PPR222", "source": "PPR", "title": "Poetry collection", "authorString": "Poet P.",
     "pubYear": "2025", "doi": "", "abstractText": "Verses.", "citedByCount": 0},
]}}

FRANCE_PAYLOAD = {"studies": [
    {"protocolSection": {
        "identificationModule": {"nctId": "NCT950", "briefTitle": "Sleep and migraine in France"},
        "statusModule": {"overallStatus": "RECRUITING", "startDateStruct": {"date": "2025-02-01"}},
        "conditionsModule": {"conditions": ["Migraine"]},
        "armsInterventionsModule": {"interventions": [{"name": "Behavioral therapy"}]},
        "contactsLocationsModule": {"locations": [{"country": "France"}]},
    }},
]}

FRENCH_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Flux test</title>
<item><title>Migraine menstruelle : nouvelle enquête</title>
<link>https://example.org/actu/migraine-menstruelle</link>
<guid>https://example.org/actu/migraine-menstruelle</guid>
<pubDate>Wed, 16 Dec 2026 10:00:00 +0100</pubDate>
<description><![CDATA[<p>Une enquête sur la migraine liée aux règles et le cycle hormonal.</p>]]></description></item>
<item><title>Actualité sans rapport</title>
<link>https://example.org/actu/autre</link><guid>https://example.org/actu/autre</guid>
<pubDate>Wed, 16 Dec 2026 09:00:00 +0100</pubDate><description>Sport et nutrition.</description></item>
</channel></rss>"""

FRENCH_EMPTY_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Vide</title></channel></rss>"""

FRENCH_OLD_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Flux ancien</title>
<item><title>Migraine menstruelle : ancien guide pratique</title>
<link>https://example.org/actu/ancien-guide</link><guid>https://example.org/actu/ancien-guide</guid>
<pubDate>Fri, 10 Dec 2021 10:00:00 +0100</pubDate>
<description><![CDATA[<p>Guide sur la migraine liée aux règles et le cycle hormonal.</p>]]></description></item>
</channel></rss>"""

FRENCH_UNDATED_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Flux sans date</title>
<item><title>Migraine menstruelle : actualité sans date</title>
<link>https://example.org/actu/sans-date</link><guid>https://example.org/actu/sans-date</guid>
<description><![CDATA[<p>Une enquête sur la migraine liée aux règles et le cycle hormonal.</p>]]></description></item>
</channel></rss>"""

FRENCH_OPEN_MEDIC_PAYLOAD = {
    "title": "Open Medic : base complète sur les dépenses de médicaments interrégimes",
    "page": "https://www.data.gouv.fr/datasets/open-medic-base-complete-sur-les-depenses-de-medicaments-interregimes",
    "resources": [
        {"id": "res-2025-atc5", "title": "2025 ATC5", "format": "csv",
         "last_modified": "2026-12-16T20:19:23+00:00", "url": "https://example.org/atc5-2025.csv"},
        {"id": "res-2024-atc5", "title": "2024 ATC5", "format": "csv",
         "last_modified": "2026-12-15T19:00:00+00:00", "url": "https://example.org/atc5-2024.csv"},
        {"id": "res-2025-main", "title": "Open Medic 2025", "format": "csv",
         "last_modified": "2026-12-16T17:20:10+00:00", "url": "https://example.org/open-medic-2025.csv"},
        {"id": "res-cip", "title": "2025 CIP13", "format": "csv",
         "last_modified": "2026-12-16T15:00:00+00:00", "url": "https://example.org/cip13.csv"},
    ],
}

FRENCH_HAL_PAYLOAD = {"response": {"numFound": 3, "docs": [
    {"title_s": ["Migraine menstruelle et contraception"], "uri_s": "https://hal.science/hal-123",
     "producedDateY_i": 2026, "docType_s": "ART", "halId_s": "hal-123", "doiId_s": "10.1000/hal123",
     "abstract_s": ["Revue sur la migraine cataméniale."], "journalTitle_s": "Revue de test"},
    {"title_s": ["Un sujet sans rapport"], "uri_s": "https://hal.science/hal-999",
     "producedDateY_i": 2025, "docType_s": "ART", "halId_s": "hal-999", "doiId_s": "",
     "abstract_s": ["Autre chose."]},
    {"title_s": ["Migraine et cycle hormonal chez la femme"], "uri_s": "https://hal.science/tel-456",
     "producedDateY_i": 2024, "docType_s": "THESE", "halId_s": "tel-456", "doiId_s": "",
     "abstract_s": ["Thèse sur la migraine hormonale."]},
]}}

FRENCH_THESES_FR_PAYLOAD = {"totalHits": 4, "took": 5, "theses": [
    {"id": "2023UCFA0142", "titrePrincipal": "Delta-opioid receptor : a potential new target for migraine and headache therapies",
     "titreEN": "Delta-opioid receptor : a potential new target for migraine",
     "etabSoutenanceN": "Université Clermont Auvergne (2021-...)", "dateSoutenance": "22/12/2023",
     "datePremiereInscriptionDoctorat": None,
     "auteurs": [{"ppn": "259407402", "nom": "Dussol", "prenom": "Manon"}],
     "directeurs": [{"ppn": "1", "nom": "Dallel", "prenom": "Radhouane"}],
     "nnt": "2023UCFA0142", "doi": "10.70675/ABC", "discipline": "Neurosciences", "status": "soutenue",
     "sujets": [{"langue": "fr", "libelle": "Migraine"}]},
    {"id": "s426229", "titrePrincipal": "Prophylaxie de la migraine : données de vie réelle",
     "titreEN": "Migraine Prophylaxis: Real-World Data", "etabSoutenanceN": "Université Côte d'Azur",
     "dateSoutenance": None, "datePremiereInscriptionDoctorat": "01/10/2025",
     "auteurs": [{"ppn": None, "nom": "Malheiro", "prenom": "Sofia"}],
     "directeurs": [{"ppn": None, "nom": "Lanteri-minet", "prenom": "Michel"}],
     "nnt": None, "doi": None, "discipline": "Recherche Clinique et Thérapeutique", "status": "enCours",
     "sujets": [{"langue": "fr", "libelle": "Migraine"}]},
    {"id": "s442020", "titrePrincipal": "Contribution de la signalisation PACAP-38 dans la genèse de céphalées",
     "titreEN": None, "etabSoutenanceN": "Université de test",
     "dateSoutenance": None, "datePremiereInscriptionDoctorat": "15/11/2026",
     "auteurs": [{"ppn": None, "nom": "Test", "prenom": "Alice"}],
     "directeurs": [], "nnt": None, "doi": None, "discipline": "Neurosciences", "status": "enCours",
     "sujets": [{"langue": "fr", "libelle": "Migraine"}]},
    {"id": "2020TEST0001", "titrePrincipal": "Sport et nutrition chez l'adolescent",
     "titreEN": "Sport and nutrition", "etabSoutenanceN": "Université de test",
     "dateSoutenance": "01/06/2020", "datePremiereInscriptionDoctorat": None,
     "auteurs": [], "directeurs": [], "nnt": "2020TEST0001", "doi": None, "discipline": "STAPS",
     "status": "soutenue", "sujets": [{"libelle": "Sport"}]},
]}

FRENCH_ENDO_HTML = """<html><head><title>Actualités EndoFrance</title></head><body>
<a href="/blog/endometriose-et-migraine-menstruelle">Endométriose et migraine menstruelle : nouvelle enquête</a>
<a href="/blog/parlons-endometriose">Parlons endométriose : un jeu en ligne</a>
<a href="/contact">Contact</a></body></html>"""

FRENCH_EDOL_HTML = """<html><head><title>Votre suivi de la douleur chronique | Application eDOL</title></head><body>
<p>En 2027, lancement d'une cohorte nichée céphalées / migraine au sein de la cohorte eDOL en partenariat avec la SFEMC.</p>
<p>Le projet CephaMig est une cohorte nichée.</p></body></html>"""

FRENCH_MIG_ESND_HTML = """<html><head><title>Etude MIG-ESND : Parcours de soin des patients migraineux en France | Health Data Hub</title></head><body>
<p>MIG-ESND décrit le parcours de soins des patients migraineux traités par triptan à partir de l'ESND.</p>
<p>Calendrier du projet.</p></body></html>"""

FRENCH_RESPONSES = {
    "data.gouv.fr/api/1/datasets/open-medic": json.dumps(FRENCH_OPEN_MEDIC_PAYLOAD),
    "api.archives-ouvertes.fr/search": json.dumps(FRENCH_HAL_PAYLOAD),
    "theses.fr/api/v1/theses/recherche": json.dumps(FRENCH_THESES_FR_PAYLOAD),
    "sfemc.fr/feed": FRENCH_RSS,
    "sfetd-douleur.org/feed": FRENCH_RSS,
    "has-sante.fr/feed": FRENCH_RSS,
    "ansm.sante.fr/rss": FRENCH_EMPTY_RSS,
    "ansm.sante.fr/actualites": "<html><body></body></html>",
    "ansm.sante.fr/informations-de-securite": "<html><body></body></html>",
    "lavoixdesmigraineux.fr/feed": FRENCH_RSS,
    "endofrance.org": FRENCH_ENDO_HTML,
    "associationfrancaisedescephalees.fr/feed": FRENCH_RSS,
    "fondation-analgesia.org": FRENCH_EDOL_HTML,
    "health-data-hub.fr": FRENCH_MIG_ESND_HTML,
}

class RouterClient:
    """Client factice qui répond selon un fragment de l'URL (et une charge France dédiée)."""

    def __init__(self, responses=None, fail=False, france_payload=None):
        self.responses = responses or {}
        self.fail = fail
        self.france_payload = france_payload

    def get_text(self, url, params=None, **kwargs):
        if self.fail:
            raise RuntimeError("panne simulée")
        if isinstance(params, dict) and params.get("query.locn") == "France" and self.france_payload is not None:
            return json.dumps(self.france_payload)
        for key, value in self.responses.items():
            if key in url:
                return value
        return ""

    def get_json(self, url, params=None, **kwargs):
        return json.loads(self.get_text(url, params))

    def post_json(self, url, payload=None, **kwargs):
        return json.loads(self.get_text(url))

NEON_BRIEF_ANSWER = """## 1. Ce qui est nouveau
Un article marquant.

## 2. Ce que cela change pour le dossier (notes /10)
- **Note 9.2/10 — Consensus EHF 2026** : socle scientifique de la fiche.
- **Note 8.0/10 — Écart de suivi** : le lien perçu au cycle diffère de l'agenda.
- **Note 6.0/10 — Troisième piste** : à ne pas afficher dans le brief.

## 3. Requêtes et vérifications à lancer
- Vérifier la date de l'appel APICIL.
- Contrôler le statut des essais cliniques.
```json
{"requetes_collecte": ["menstrual migraine education"]}
```

## 4. Opportunités
Texte libre.

## 5. Actions prioritaires
**À 7 jours**
1. Rédiger la note d'intention APICIL (échéance 15 janvier).
2. Contacter La Voix des Migraineux et les sociétés savantes.
- **Arbitrer le GO/NO-GO** avec un CHU partenaire.

**À 30 jours**
- Déposer la note d'intention APICIL.
- Produire le cahier des charges V1 de la fiche.

## 6. Points à vérifier
- Reconfirmer les montants 2027.
- Vérifier les sites français des essais.
"""

if __name__ == "__main__":
    unittest.main()
