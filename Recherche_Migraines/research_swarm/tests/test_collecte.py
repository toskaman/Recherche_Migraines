"""Tests internes : Collecte, sources et vérifications."""
from __future__ import annotations

from tests.base import *  # noqa: F401,F403
from tests.base import _relative_path  # noqa: F401

class ParserTests(unittest.TestCase):
    def test_parse_pubmed_xml(self):
        records = parse_pubmed_xml(PUBMED_XML)
        self.assertEqual(len(records), 1)
        rec = records[0]
        self.assertEqual(rec["source_id"], "12345")
        self.assertEqual(rec["title"], "Menstrual migraine & triptans")
        self.assertEqual(rec["abstract"], "BACKGROUND: First part. Second part.")
        self.assertEqual(rec["journal"], "Headache")
        self.assertEqual(rec["year"], 2024)
        self.assertEqual(rec["doi"], "10.1000/abc")
        self.assertEqual(rec["pmcid"], "PMC999")
        self.assertEqual(rec["authors"], ["Doe J"])
        self.assertTrue(rec["url"].endswith("/12345/"))

    def test_parse_ctgov_studies(self):
        payload = {"studies": [{"protocolSection": {
            "identificationModule": {"nctId": "NCT001", "briefTitle": "Trial A"},
            "statusModule": {"overallStatus": "Recruiting", "startDateStruct": {"date": "2023-05-01"}},
            "designModule": {"studyType": "INTERVENTIONAL"},
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": "CHU X"}},
            "conditionsModule": {"conditions": ["Migraine"]},
            "armsInterventionsModule": {"interventions": [{"name": "Sumatriptan"}, {"name": "Sumatriptan"}]},
            "contactsLocationsModule": {"locations": [{"country": "France"}, {"country": "France"}, {"country": "Belgium"}]},
        }}]}
        trials = parse_ctgov_studies(payload)
        self.assertEqual(len(trials), 1)
        trial = trials[0]
        self.assertEqual(trial["source_id"], "NCT001")
        self.assertEqual(trial["status"], "Recruiting")
        self.assertEqual(trial["year"], 2023)
        self.assertEqual(trial["countries"], ["France", "Belgium"])
        self.assertEqual(trial["interventions"], ["Sumatriptan"])
        self.assertEqual(trial["sponsor"], "CHU X")
        self.assertTrue(trial["url"].endswith("/NCT001"))

    def test_parse_openalex_and_abstract(self):
        self.assertEqual(abstract_from_inverted_index({"Hello": [0], "world": [1], "again": [2]}), "Hello world again")
        payload = {"results": [{
            "id": "https://openalex.org/W123", "title": "A study", "publication_year": 2022,
            "cited_by_count": 42, "doi": "https://doi.org/10.1/test",
            "primary_location": {"source": {"display_name": "Cephalalgia"}},
            "abstract_inverted_index": {"Word": [0], "two": [1]},
        }]}
        records = parse_openalex_works(payload)
        self.assertEqual(len(records), 1)
        rec = records[0]
        self.assertEqual(rec["source_id"], "W123")
        self.assertEqual(rec["doi"], "10.1/test")
        self.assertEqual(rec["journal"], "Cephalalgia")
        self.assertEqual(rec["cited_by"], 42)
        self.assertEqual(rec["abstract"], "Word two")

    def test_extract_links_and_strip_markup(self):
        md = "Voir (https://a.org/x), https://a.org/x et https://b.org/y?z=1. Fin"
        self.assertEqual(extract_links(md), ["https://a.org/x", "https://b.org/y?z=1"])
        self.assertEqual(strip_markup("<p>L&#39;essai &amp; r&eacute;sultat</p>"), "L'essai & résultat")

    def test_link_status_mapping(self):
        self.assertEqual(map_link_status(200), "ok")
        self.assertEqual(map_link_status(301), "ok")
        self.assertEqual(map_link_status(403), "protege")
        self.assertEqual(map_link_status(520), "protege")
        self.assertEqual(map_link_status(404), "casse")
        self.assertEqual(map_link_status(0), "erreur reseau")

class ClassificationTests(unittest.TestCase):
    def test_study_types(self):
        self.assertEqual(classify_study_type("A randomized controlled trial of triptans"), "essai randomisé")
        self.assertEqual(classify_study_type("Systematic review and meta-analysis"), "revue systématique / méta-analyse")
        self.assertEqual(classify_study_type("A qualitative study with focus groups"), "étude qualitative")
        self.assertEqual(classify_study_type("Titre sans indication"), "autre / non classé")

    def test_detect_tags(self):
        tags = detect_tags("Sumatriptan versus acupuncture for menstrual migraine in France")
        self.assertIn("triptan", tags)
        self.assertIn("non médicamenteux", tags)
        self.assertIn("France", tags)

    def test_relevance_filter(self):
        self.assertTrue(is_relevant_publication({"title": "Menstrual migraine: a review", "abstract": ""}))
        self.assertFalse(is_relevant_publication({"title": "The Sources of Normativity", "abstract": "philosophy of action"}))
        self.assertTrue(is_relevant_trial({"title": "Frovatriptan for menstrual migraine", "conditions": [], "interventions": []}))
        self.assertFalse(is_relevant_trial({"title": "Chronic pelvic pain", "conditions": ["Endometriosis"], "interventions": []}))
        self.assertTrue(is_relevant_publication({"title": "Estrogen withdrawal and migraine", "abstract": ""}))
        self.assertTrue(is_relevant_publication({"title": "Migraine in the menopause transition", "abstract": ""}))
        self.assertIn("animal", detect_tags("Ovariectomized mice in a menstrual migraine model"))

class StoreTests(unittest.TestCase):
    def test_upsert_publication_dedupe_and_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            first = {"source": "pubmed", "source_id": "1", "title": "T", "abstract": "hello", "year": 2020, "cited_by": 0}
            self.assertTrue(store.upsert_publication(first))
            second = {"source": "pubmed", "source_id": "1", "title": "T2", "abstract": "", "year": None, "cited_by": 9, "doi": "10/x"}
            self.assertFalse(store.upsert_publication(second))
            pubs = store.list_publications()
            self.assertEqual(len(pubs), 1)
            self.assertEqual(pubs[0]["abstract"], "hello")
            self.assertEqual(pubs[0]["cited_by"], 9)
            self.assertEqual(pubs[0]["doi"], "10/x")
            self.assertEqual(pubs[0]["title"], "T")
            self.assertEqual(pubs[0]["year"], 2020)

    def test_upsert_trial(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "s.sqlite")
            trial = {"source": "ctgov", "source_id": "NCT1", "title": "A", "countries": ["France"], "interventions": ["X"]}
            self.assertTrue(store.upsert_trial(trial))
            self.assertFalse(store.upsert_trial({**trial, "status": "Completed"}))
            trials = store.list_trials()
            self.assertEqual(len(trials), 1)
            self.assertEqual(trials[0]["status"], "Completed")
            self.assertEqual(store.counts()["france_trials"], 1)

class VerifierTests(unittest.TestCase):
    def test_missing_patterns(self):
        text = "En France, 34.5 %\ndes femmes"
        self.assertEqual(VerifierAgent.missing_patterns(text, ["34\\.5\\s*%", "France"]), [])
        self.assertEqual(len(VerifierAgent.missing_patterns(text, ["48\\.5"])), 1)

    def test_verify_claims_with_fake_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            claims_path = Path(tmp) / "claims.json"
            claims_path.write_text(json.dumps({"claims": [
                {"id": "ok", "claim": "A", "source": {"type": "epmc", "locator": "PMC1"}, "patterns": ["34\\.5\\s*%", "France"]},
                {"id": "missing", "claim": "B", "source": {"type": "epmc", "locator": "PMC1"}, "patterns": ["99\\.9"]},
            ]}), encoding="utf-8")
            fake_xml = "<p>Résultat : 34.5 % des femmes en France. " + ("donnée " * 40) + "</p>"
            ctx, _ = make_ctx(tmp, client=FakeClient(fake_xml), claims_path=claims_path)
            res = VerifierAgent().run(ctx)
            statuses = {c["target"]: c["status"] for c in res["claims"]}
            self.assertEqual(statuses, {"ok": "confirme", "missing": "introuvable"})
            self.assertFalse(res["ok"])
            stored = ctx.store.get_verifications(ctx.run_id)
            self.assertEqual(len([v for v in stored if v.get("kind") == "claim"]), 2)
            self.assertTrue(any(v.get("kind") == "benchmark" for v in stored))
            self.assertTrue(res["benchmark_checks"])

    def test_benchmark_checks_real_files_align_edol_and_reconfirm(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "bench.sqlite")
            run_id = store.start_run("test")
            store.upsert_french_item({
                "source": "open_medic", "source_id": "om-2025",
                "title": "Open Medic : base complète — Open Medic 2025",
                "summary": "Ressource 2025.", "url": "https://data.gouv.fr/om-2025",
                "published_at": "2026-12-16", "kind": "donnees",
            }, run_id=run_id)
            store.upsert_french_item({
                "source": "edol_cephamig", "source_id": "edol-page",
                "title": "eDOL-CephaMig — page mise à jour",
                "summary": "En 2027, lancement d'une cohorte nichée céphalées / migraine de 5 000 patients.",
                "url": "https://example.org/edol", "published_at": "2026-12-17", "kind": "projet",
            }, run_id=run_id)
            store.upsert_french_item({
                "source": "mig_esnd", "source_id": "mig-page",
                "title": "MIG-ESND — page mise à jour", "summary": "Calendrier du projet.",
                "url": "https://example.org/mig-esnd", "published_at": "2026-12-17", "kind": "projet",
            }, run_id=run_id)
            data = load_benchmark_checks()
            benchmark_text = config.BENCHMARK_REFERENCE_PATH.read_text(encoding="utf-8")
            source_text = config.DEEP_RESEARCH_REPORT_PATH.read_text(encoding="utf-8")
            results = run_benchmark_checks(store, benchmark_text, source_text, data, reviews_path=Path(tmp) / "reviews.json")
            by_id = {item["target"]: item for item in results}
            self.assertEqual(len(results), len(data["checks"]))
            self.assertEqual(by_id["edol"]["status"], "a_reconfirmer")
            self.assertIn("2027", by_id["edol"]["detail"])
            self.assertIn("cohérent avec le benchmark aligné sur 2027", by_id["edol"]["detail"])
            self.assertIn("Vérifier la page Analgesia", by_id["edol"]["detail"])
            self.assertIn("CephaMig", by_id["edol"]["figure"])
            self.assertEqual(by_id["edol"]["reference_date"], "2026-12-16")
            self.assertEqual(by_id["open_medic"]["status"], "a_reconfirmer")
            self.assertIn("millésime 2025 présent", by_id["open_medic"]["detail"])
            self.assertEqual(by_id["compare"]["status"], "a_reconfirmer")
            self.assertEqual(by_id["verhagen"]["status"], "a_reconfirmer")
            summary = summarize_benchmark_checks(results)
            self.assertEqual(summary["ecarts"], 0)
            self.assertEqual(summary["a_reconfirmer"], len(results))

    def test_benchmark_check_detects_modified_figure_and_missing_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "bench.sqlite")
            data = {
                "reference_date": "2026-12-16",
                "checks": [{"id": "x", "label": "Test", "patterns": ["949 639 patients"]}],
            }
            altered = run_benchmark_checks(store, "benchmark sans le chiffre", "source", data)
            self.assertEqual(altered[0]["status"], "ecart")
            self.assertIn("absent ou modifié", altered[0]["detail"])
            missing_source = run_benchmark_checks(store, "949 639 patients", "", data)
            self.assertEqual(missing_source[0]["status"], "a_reconfirmer")
            drifted_source = run_benchmark_checks(store, "949 639 patients", "source sans chiffre", data)
            self.assertEqual(drifted_source[0]["status"], "ecart")
            self.assertIn("introuvable dans le rapport source", drifted_source[0]["detail"])
            custom = {
                "reference_date": "2025-01-01",
                "checks": [{"id": "x", "label": "Test", "figure": "F", "patterns": ["949 639 patients"]}],
            }
            dated = run_benchmark_checks(store, "949 639 patients", "949 639 patients", custom, today=date(2026, 12, 17))
            self.assertIn("1 janvier 2025", dated[0]["detail"])
            self.assertNotIn("16 décembre 2026", dated[0]["detail"])
            self.assertIn("Repère daté de", dated[0]["detail"])

    def test_edol_live_check_ignores_registry_2027_without_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "edol.sqlite")
            run_id = store.start_run("test")
            store.upsert_french_item({
                "source": "edol_cephamig", "source_id": "edol-page",
                "title": "eDOL-CephaMig — page mise à jour",
                "summary": "Cohorte eDOL ; CephaMig ; registre national annoncé en 2027.",
                "url": "https://example.org/edol", "published_at": "2026-12-17", "kind": "projet",
            }, run_id=run_id)
            data = {
                "reference_date": "2026-12-16",
                "checks": [{
                    "id": "edol", "label": "eDOL-CephaMig", "figure": "CephaMig 2026",
                    "patterns": ["CephaMig"], "live": "edol_cephamig",
                    "reconfirm": "Vérifier la page Analgesia et le calendrier d'inclusion.",
                }],
            }
            item = run_benchmark_checks(store, "CephaMig", "CephaMig", data, reviews_path=Path(tmp) / "reviews.json")[0]
            self.assertEqual(item["status"], "a_reconfirmer")
            self.assertIn("Vérifier la page Analgesia", item["detail"])

    def test_edol_live_check_flags_benchmark_2026_despite_2027_elsewhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "edol.sqlite")
            run_id = store.start_run("test")
            store.upsert_french_item({
                "source": "edol_cephamig", "source_id": "edol-page",
                "title": "eDOL-CephaMig — page mise à jour",
                "summary": "En 2027, lancement d'une cohorte nichée céphalées / migraine de 5 000 patients.",
                "url": "https://example.org/edol", "published_at": "2026-12-17", "kind": "projet",
            }, run_id=run_id)
            data = {
                "reference_date": "2026-12-16",
                "checks": [{
                    "id": "edol", "label": "eDOL-CephaMig", "figure": "CephaMig 2026",
                    "patterns": ["CephaMig"], "live": "edol_cephamig",
                    "reconfirm": "Vérifier la page Analgesia et le calendrier d'inclusion.",
                }],
            }
            item = run_benchmark_checks(
                store, "CephaMig 2026 ; une autre base sera lancée en 2027", "CephaMig", data, reviews_path=Path(tmp) / "reviews.json"
            )[0]
            self.assertEqual(item["status"], "ecart")
            self.assertIn("contradiction à trancher", item["detail"])

    def test_report_brief_and_digest_surface_benchmark_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "bench.sqlite")
            run_id = store.start_run("test")
            checks = [
                {"target": "compare", "kind": "benchmark", "status": "a_reconfirmer",
                 "figure": "10 532 adultes", "reference_date": "2026-12-16",
                 "detail": "ComPaRe (AP-HP) — chiffre daté à reconfirmer.", "source": "benchmark_checks.json"},
                {"target": "edol", "kind": "benchmark", "status": "ecart",
                 "detail": "eDOL-CephaMig — la page annonce 2027, le benchmark annonce 2026.",
                 "source": "benchmark_checks.json"},
            ]
            store.save_verifications(run_id, checks)
            report = build_report(
                "Migraine", ["q"], [], [], [], checks, {},
            )
            self.assertIn("### 6.3 Chiffres clés du benchmark", report)
            self.assertIn("10 532 adultes", report)
            self.assertIn("16 décembre 2026", report)
            self.assertIn("eDOL-CephaMig", report)
            brief = build_cycle_brief(
                run_id=run_id, run_started_at="", pubs=[], trials=[], discoveries=[],
                verifications=checks, test_result={}, neon_result={}, neon_queries=[],
                evaluated_deadlines=[], priority_actions=[], actions_registry=[],
            )
            self.assertTrue(any("Benchmark (repère daté du 16 déc. 2026)" in line for line in brief["changed"]))
            self.assertTrue(any("Benchmark : 1 écart" in line and line.endswith("(voir annexe, section 6.3).") for line in brief["checks"]))
            duplicate_answer = (
                "## 3. Requêtes et vérifications à lancer\n"
                "- **Contradiction benchmark** : vérifier eDOL-CephaMig.\n"
                "- **Chiffres à reconfirmer** : 13 indicateurs.\n"
                "- **Registres et veille** : vérifier les sites français.\n\n"
                "## 6. Limites\n"
                "- **Angles morts** : extraits tronqués.\n"
            )
            short_brief = build_cycle_brief(
                run_id=run_id, run_started_at="", pubs=[], trials=[], discoveries=[],
                verifications=checks, test_result={},
                neon_result={"ok": True, "status": "ok", "answer": duplicate_answer},
                neon_queries=[], evaluated_deadlines=[], priority_actions=[], actions_registry=[],
            )
            joined = " | ".join(short_brief["checks"])
            self.assertNotIn("Contradiction benchmark", joined)
            self.assertNotIn("Chiffres à reconfirmer", joined)
            self.assertIn("Registres et veille", joined)
            self.assertIn("Angles morts", joined)
            reconfirm_brief = build_cycle_brief(
                run_id=run_id, run_started_at="", pubs=[], trials=[], discoveries=[],
                verifications=[checks[0]], test_result={}, neon_result={}, neon_queries=[],
                evaluated_deadlines=[], priority_actions=[], actions_registry=[],
            )
            self.assertEqual(len(reconfirm_brief["checks"]), 1)
            self.assertIn("Benchmark : 1 chiffre clé à reconfirmer", reconfirm_brief["checks"][0])
            digest = build_digest(store, run_id=run_id)
            self.assertIn("### Contrôle des chiffres clés du benchmark", digest)
            self.assertIn("repère daté du 16 déc. 2026", digest)
            self.assertIn("ÉCART — eDOL-CephaMig", digest)
            self.assertIn("À reconfirmer : ComPaRe", digest)

    def test_fetch_epmc_fulltext_rejects_empty(self):
        with self.assertRaises(Exception):
            fetch_epmc_fulltext(FakeClient(""), "PMC1")

class DiscoveryReportTests(unittest.TestCase):
    def _populate(self, ctx):
        ctx.store.upsert_publication({"source": "openalex", "source_id": "W1", "title": "Diagnosis delay in migraine: a survey",
                                      "year": 2024, "cited_by": 50, "doi": "10.1/x", "url": "https://example.org/w1"})
        ctx.store.upsert_publication({"source": "pubmed", "source_id": "P2", "title": "Menstrual migraine review",
                                      "year": 2021, "cited_by": 5, "url": "https://pubmed.ncbi.nlm.nih.gov/2/"})
        ctx.store.upsert_publication({"source": "pubmed", "source_id": "P3", "title": "Acupuncture for menstrual migraine",
                                      "year": 2025, "cited_by": 0, "url": "https://pubmed.ncbi.nlm.nih.gov/3/"})
        ctx.store.upsert_trial({"source": "ctgov", "source_id": "NCT1", "title": "Acupuncture for menstrual migraine",
                                "status": "Recruiting", "year": 2024, "countries": ["France", "Belgium"],
                                "interventions": ["Acupuncture"], "conditions": ["Menstrual migraine"],
                                "url": "https://clinicaltrials.gov/study/NCT1"})
        ctx.store.upsert_trial({"source": "ctgov", "source_id": "NCT2", "title": "Sumatriptan trial",
                                "status": "Completed", "year": 2019, "countries": ["United States"],
                                "interventions": ["Sumatriptan"], "conditions": ["Migraine"],
                                "url": "https://clinicaltrials.gov/study/NCT2"})

    def test_discovery_and_report_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, store = make_ctx(tmp)
            self._populate(ctx)
            self.assertTrue(ReaderAgent().run(ctx)["ok"])
            disc = DiscoveryAgent().run(ctx)
            self.assertTrue(disc["ok"])
            keys = {d["key"] for d in disc["discoveries"]}
            for expected in ("france_trials", "non_drug_gap", "care_pathway_gap", "recruiting_watch", "top_cited_paper", "publication_trend"):
                self.assertIn(expected, keys)
            france = next(d for d in disc["discoveries"] if d["key"] == "france_trials")
            self.assertIn("1 sur 2", france["title"])
            self.assertEqual(len(store.get_discoveries(ctx.run_id)), len(disc["discoveries"]))

            out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx.out_path = out_path
            ctx.topic = "Test"
            ctx.queries = ["menstrual migraine"]
            ctx.extra["test"] = {"summary": {"tests": "ok", "message": "3 tests", "problemes_donnees": 0}}
            synth = SynthesizerAgent().run(ctx)
            self.assertTrue(synth["ok"])
            self.assertTrue(out_path.exists())
            summary_file = Path(tmp) / "run_summary.json"
            self.assertTrue(summary_file.exists())
            self.assertEqual(json.loads(summary_file.read_text(encoding="utf-8"))["topic"], "Test")
            ctx.extra["synthesize"] = synth
            critic = CriticAgent().run(ctx)
            self.assertTrue(critic["ok"], critic.get("issues"))
            text = out_path.read_text(encoding="utf-8")
            self.assertIn("## 2. Suivi des échéances et des appels", text)
            self.assertIn("## 5. Découvertes", text)
            self.assertIn("NCT1", text)
            self.assertIn("Aucune affirmation vérifiée", text)

    def test_report_handles_empty_data(self):
        report = build_report("Sujet", ["q"], [], [], [], [], {})
        for section in (
            "## 1. Résumé", "## 2. Suivi des échéances et des appels", "## 3. Articles",
            "## 4. Essais cliniques", "## 5. Découvertes", "## 6. Vérifications",
            "## 7. Tests", "## 8. Analyse Neon (mega prompt)", "## 9. Méthode et limites",
        ):
            self.assertIn(section, report)
        self.assertIn("Aucun article collecté", report)
        self.assertIn("Aucun essai clinique collecté", report)
        self.assertIn("Aucun appel suivi", report)
        self.assertNotIn("None", report)

    def test_empty_corpus_discovery_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, _ = make_ctx(tmp)
            res = DiscoveryAgent().run(ctx)
            self.assertFalse(res["ok"])
            self.assertEqual(res["discoveries"][0]["key"], "corpus_vide")

class EpmcPreprintTests(unittest.TestCase):
    def test_parse_epmc_preprints(self):
        records = parse_epmc_preprints(EPMC_PAYLOAD)
        self.assertEqual(len(records), 2)
        rec = records[0]
        self.assertEqual(rec["source"], "europepmc")
        self.assertEqual(rec["source_id"], "PPR111")
        self.assertEqual(rec["title"], "Preprint: menstrual migraine and CGRP")
        self.assertIn("Menstrual migraine", rec["abstract"])
        self.assertEqual(rec["year"], 2026)
        self.assertEqual(rec["cited_by"], 3)
        self.assertEqual(rec["authors"], ["Doe J", "Roe A."])
        self.assertEqual(rec["url"], "https://europepmc.org/article/PPR/PPR111")

class ScoutTests(unittest.TestCase):
    def test_scout_filters_and_keeps_relevant(self):
        responses = {
            "esearch.fcgi": json.dumps({"esearchresult": {"idlist": ["111", "222"]}}),
            "efetch.fcgi": PUBMED_XML_TWO,
            "clinicaltrials.gov": json.dumps(CTGOV_PAYLOAD),
            "api.openalex.org": json.dumps({"results": []}),
            "europepmc/webservices/rest/search": json.dumps(EPMC_PAYLOAD),
            "euclinicaltrials.eu": json.dumps({"trials": []}),
            "trialsearch.who.int": json.dumps({"trials": []}),
            **FRENCH_RESPONSES,
        }
        with tempfile.TemporaryDirectory() as tmp:
            ctx, store = make_ctx(tmp, client=RouterClient(responses, france_payload=FRANCE_PAYLOAD))
            ctx.client.stats = {"by_source": {"pubmed": {"requetes": 9, "erreurs": 0, "429": 0, "403": 0, "autres": 0}}}
            res = ScoutAgent().run(ctx)
            self.assertEqual(res["summary"]["compteurs_erreurs_sources"]["pubmed"]["requetes"], 9)
            self.assertTrue(res["ok"])
            self.assertEqual(res["summary"]["erreurs"], [])
            self.assertEqual(res["summary"]["filtrés_hors_sujet"], 3 * len(config.DEFAULT_QUERIES))
            self.assertEqual(res["summary"]["nouveaux_articles"], 2)
            self.assertEqual(res["summary"]["nouveaux_essais"], 1)
            counts = store.counts()
            self.assertEqual(counts["papers"], 2)
            self.assertEqual(counts["trials"], 1)
            self.assertEqual(counts["france_trials"], 1)
            self.assertEqual(counts["recruiting_trials"], 1)
            titles = {p["title"] for p in store.list_publications()}
            self.assertEqual(titles, {"Menstrual migraine and triptans", "Preprint: menstrual migraine and CGRP"})
            names = [t["title"] for t in store.list_trials()]
            self.assertEqual(names, ["Acupuncture for menstrual migraine"])
            self.assertEqual(res["summary"]["essais_france_tous_sujets"], 1)
            self.assertEqual(res["summary"]["veille_fr_sources_ok"], 13)
            self.assertEqual(res["summary"]["veille_fr_sources_erreur"], 0)
            self.assertGreater(res["summary"]["veille_fr_recus"], 0)
            self.assertGreater(res["summary"]["veille_fr_nouveaux"], 0)
            self.assertGreater(len(store.list_french_items()), 0)
            watch = store.list_france_trials()
            self.assertEqual(len(watch), 1)
            self.assertEqual(watch[0]["source_id"], "NCT950")
            self.assertEqual(watch[0]["countries"], ["France"])

    def test_scout_fails_when_nothing_fresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, store = make_ctx(tmp, client=RouterClient(fail=True))
            res = ScoutAgent().run(ctx)
            self.assertFalse(res["ok"])
            self.assertTrue(res["summary"]["erreurs"])
            self.assertEqual(store.counts()["papers"], 0)
            self.assertEqual(store.counts()["trials"], 0)

class FrenchWatchTests(unittest.TestCase):
    def test_parse_rss_filters_and_extracts_doi(self):
        rss = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><title>Test</title>
        <item><title>Migraine menstruelle : essai</title><link>https://example.org/a</link>
        <guid>g1</guid><pubDate>Wed, 16 Dec 2026 10:00:00 +0100</pubDate>
        <description>DOI 10.1000/XYZ. <b>Résumé</b></description></item>
        </channel></rss>"""
        items = parse_rss(rss, "hal", kind="article")
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["source"], "hal")
        self.assertEqual(item["source_id"], "g1")
        self.assertEqual(item["title"], "Migraine menstruelle : essai")
        self.assertEqual(item["published_at"], "2026-12-16")
        self.assertEqual(item["doi"], "10.1000/xyz")
        self.assertIn("Résumé", item["summary"])
        self.assertEqual(item["kind"], "article")

    def test_parse_html_links_same_site_and_relevance(self):
        items = parse_html_links(
            FRENCH_ENDO_HTML, "https://www.endofrance.org/les-actualites", "endofrance"
        )
        # EndoFrance n'est retenu que pour l'intersection avec la migraine.
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://www.endofrance.org/blog/endometriose-et-migraine-menstruelle")
        self.assertIn("Endométriose", items[0]["title"])
        self.assertTrue(all("contact" not in item["url"] for item in items))

    def test_parse_page_snapshot_stable_and_changes(self):
        first = parse_page_snapshot(
            FRENCH_EDOL_HTML, "https://example.org/edol", "edol_cephamig", "eDOL-CephaMig",
            ["cephamig"], ["migraine", "2027"],
        )
        second = parse_page_snapshot(
            FRENCH_EDOL_HTML, "https://example.org/edol", "edol_cephamig", "eDOL-CephaMig",
            ["cephamig"], ["migraine", "2027"],
        )
        changed = parse_page_snapshot(
            FRENCH_EDOL_HTML.replace("2027", "2028"), "https://example.org/edol", "edol_cephamig",
            "eDOL-CephaMig", ["cephamig"], ["migraine", "2027"],
        )
        self.assertEqual(first[0]["source_id"], second[0]["source_id"])
        self.assertNotEqual(first[0]["source_id"], changed[0]["source_id"])
        self.assertIn("CephaMig", first[0]["summary"])

    def test_open_medic_selects_atc5_and_main(self):
        items, errors = fetch_open_medic(RouterClient(FRENCH_RESPONSES))
        self.assertEqual(errors, [])
        # Une seule ressource par millésime : l'ATC5 est préférée au fichier principal.
        self.assertEqual(len(items), 2)
        titles = [item["title"] for item in items]
        self.assertTrue(any("2025 ATC5" in title for title in titles))
        self.assertTrue(any("2024 ATC5" in title for title in titles))
        self.assertFalse(any("Open Medic 2025" in title for title in titles))
        self.assertFalse(any("CIP13" in title for title in titles))
        self.assertTrue(all("N02CC" in item["summary"] for item in items))
        self.assertEqual([item["source_id"] for item in items], ["res-2025-atc5", "res-2024-atc5"])
        self.assertNotIn(":", items[0]["source_id"])
        self.assertIn("2025 ATC5", items[0]["title"])

    def test_hal_and_theses_filter_relevance(self):
        client = RouterClient(FRENCH_RESPONSES)
        hal_items, hal_errors = fetch_hal(client)
        self.assertEqual(hal_errors, [])
        self.assertEqual(len(hal_items), 2)
        self.assertTrue(all("sans rapport" not in item["title"] for item in hal_items))
        self.assertEqual(hal_items[0]["doi"], "10.1000/hal123")
        theses_items, theses_errors = fetch_theses(client)
        self.assertEqual(theses_errors, [])
        self.assertEqual(len(theses_items), 2)
        self.assertEqual(theses_items[0]["source"], "theses")
        self.assertTrue(any(item["kind"] == "these" for item in theses_items))

    def test_theses_fr_connector_params_and_fields(self):
        class RecordingClient:
            def __init__(self, payload):
                self.payload = payload
                self.calls = []

            def get_json(self, url, params=None, **kwargs):
                self.calls.append((url, dict(params or {})))
                return self.payload

        client = RecordingClient(FRENCH_THESES_FR_PAYLOAD)
        items, errors = fetch_theses_fr(client)
        self.assertEqual(errors, [])
        self.assertEqual(len(client.calls), 1)
        url, params = client.calls[0]
        self.assertEqual(url, config.THESES_FR_SEARCH_URL)
        self.assertIn("titrePrincipal:(migraine)", params["q"])
        self.assertEqual(params["debut"], 0)
        self.assertEqual(params["nombre"], config.FRENCH_WATCH_THESES_ROWS)
        self.assertEqual(params["tri"], "dateDesc")
        by_id = {item["source_id"]: item for item in items}
        self.assertEqual(set(by_id), {"2023UCFA0142", "s426229", "s442020"})
        self.assertNotIn("2020TEST0001", by_id)
        soutenue = by_id["2023UCFA0142"]
        self.assertEqual(soutenue["source"], "theses_fr")
        self.assertEqual(soutenue["url"], "https://theses.fr/2023UCFA0142")
        self.assertEqual(soutenue["published_at"], "2023-12-22")
        self.assertEqual(soutenue["kind"], "these")
        self.assertEqual(soutenue["doi"], "10.70675/abc")
        self.assertIn("Thèse soutenue", soutenue["summary"])
        self.assertIn("Université Clermont Auvergne", soutenue["summary"])
        self.assertIn("Dussol Manon", soutenue["summary"])
        self.assertIn("Dallel Radhouane", soutenue["summary"])
        en_cours = by_id["s426229"]
        self.assertEqual(en_cours["url"], "https://theses.fr/s426229")
        self.assertEqual(en_cours["published_at"], "2025-10-01")
        self.assertIn("Thèse en cours", en_cours["summary"])
        self.assertIn("Lanteri-minet Michel", en_cours["summary"])
        self.assertEqual(by_id["s442020"]["published_at"], "2026-11-15")
        self.assertEqual(len(parse_theses_fr(FRENCH_THESES_FR_PAYLOAD, max_items=2)), 2)

    def test_theses_fr_bad_payload_and_collect_degrades(self):
        with self.assertRaises(ValueError) as ctx:
            parse_theses_fr({"status": "BAD_REQUEST", "message": "all shards failed"})
        self.assertIn("all shards failed", str(ctx.exception))
        with self.assertRaises(ValueError):
            parse_theses_fr({"totalHits": 0})
        incomplete = {"theses": [
            {"titrePrincipal": "Migraine sans identifiant", "status": "soutenue",
             "dateSoutenance": "22/12/2023"},
            {"id": "2024TEST0001", "titrePrincipal": "Migraine avec date invalide",
             "status": "soutenue", "dateSoutenance": "31/02/2026",
             "datePremiereInscriptionDoctorat": None},
        ]}
        parsed = parse_theses_fr(incomplete)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["source_id"], "2024TEST0001")
        self.assertEqual(parsed[0]["url"], "https://theses.fr/2024TEST0001")
        self.assertEqual(parsed[0]["published_at"], "")

        class BadThesesClient(RouterClient):
            def get_text(self, url, params=None, **kwargs):
                if "theses.fr" in url:
                    return json.dumps({"status": "BAD_REQUEST", "message": "erreur simulée"})
                return super().get_text(url, params, **kwargs)

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fr.sqlite")
            run_id = store.start_run("test")
            res = collect_french_watch(BadThesesClient(FRENCH_RESPONSES), store, run_id=run_id)
            summary = res["summary"]
            self.assertEqual(summary["sources_erreur"], 1)
            self.assertEqual(summary["sources_ok"], 12)
            status = next(item for item in summary["sources"] if item["source"] == "theses_fr")
            self.assertFalse(status["ok"])
            self.assertTrue(any("erreur simulée" in str(err.get("error", "")) for err in res["errors"]))

    def test_theses_fr_uses_http_cache_and_dedicated_rate(self):
        self.assertEqual(config.HOST_MIN_INTERVAL.get("theses.fr"), 1.0)
        with tempfile.TemporaryDirectory() as tmp:
            client = HttpClient(cache_dir=Path(tmp), offline=True)
            params = {
                "q": config.THESES_FR_QUERY,
                "debut": 0,
                "nombre": config.FRENCH_WATCH_THESES_ROWS,
                "tri": "dateDesc",
            }
            cache_file = client._cache_file(config.THESES_FR_SEARCH_URL, params)
            cache_file.write_text(json.dumps(FRENCH_THESES_FR_PAYLOAD), encoding="utf-8")
            items, errors = fetch_theses_fr(client)
            self.assertEqual(errors, [])
            self.assertEqual(len(items), 3)
            self.assertEqual(client.stats["requests"], 0)

    def test_hal_filter_rejects_generic_headache_noise(self):
        payload = {"response": {"numFound": 3, "docs": [
            {"title_s": ["Market Trend of Antidiabetic Herbal Drug"],
             "uri_s": "https://hal.science/hal-noise1", "producedDateY_i": 2026,
             "docType_s": "ART", "halId_s": "hal-noise1", "doiId_s": "",
             "abstract_s": ["Headache and hormonal cycle in women."]},
            {"title_s": ["Meniere Disease-diagnosis and Management"],
             "uri_s": "https://hal.science/hal-noise2", "producedDateY_i": 2026,
             "docType_s": "ART", "halId_s": "hal-noise2", "doiId_s": "",
             "abstract_s": ["Headache during menopause and cycle."]},
            {"title_s": ["Association of Migraine With Incident Hypertension After Menopause"],
             "uri_s": "https://hal.science/hal-ok", "producedDateY_i": 2026,
             "docType_s": "ART", "halId_s": "hal-ok", "doiId_s": "",
             "abstract_s": ["Migraine and menopause in a cohort."]},
        ]}}
        client = RouterClient({"api.archives-ouvertes.fr/search": json.dumps(payload)})
        items, errors = fetch_hal(client)
        self.assertEqual(errors, [])
        self.assertEqual(
            [item["title"] for item in items],
            ["Association of Migraine With Incident Hypertension After Menopause"],
        )

    def test_dedup_helpers(self):
        self.assertEqual(normalize_doi("https://doi.org/10.1000/ABC."), "10.1000/abc")
        self.assertEqual(
            canonical_url("https://www.Example.org/a/?utm_source=x&b=2&a=1#frag"),
            "example.org/a?a=1&b=2",
        )
        self.assertTrue(is_title_match("Pénurie de Nocertone", "Penurie de Nocertone"))
        self.assertGreater(title_similarity("Migraine et contraception", "Migraine et contraception"), 0.9)
        self.assertTrue(is_relevant_text("Migraine et contraception", "hal"))
        self.assertFalse(is_relevant_text("Sport et nutrition", "hal"))

    def test_dedup_against_publications_and_between_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fr.sqlite")
            run_id = store.start_run("test")
            store.upsert_publication({
                "source": "pubmed", "source_id": "PMID1", "title": "Menstrual migraine and triptans",
                "doi": "10.1000/abc", "url": "https://pubmed.ncbi.nlm.nih.gov/1/",
            })
            items = [
                {"source": "hal", "source_id": "hal-1", "title": "Menstrual migraine and triptans",
                 "doi": "10.1000/abc", "url": "https://hal.science/hal-1"},
                {"source": "hal", "source_id": "hal-2", "title": "Migraine menstruelle et contraception",
                 "doi": "10.1000/def", "url": "https://hal.science/hal-2"},
                {"source": "theses", "source_id": "tel-2", "title": "Migraine menstruelle et contraception",
                 "doi": "", "url": "https://tel.archives-ouvertes.fr/tel-2"},
                {"source": "open_medic", "source_id": "res-2025", "title": "Open Medic — 2025 ATC5",
                 "url": "https://data.gouv.fr/res-2025"},
                {"source": "open_medic", "source_id": "res-2024", "title": "Open Medic — 2024 ATC5",
                 "url": "https://data.gouv.fr/res-2024"},
            ]
            stats = dedupe_and_store(items, store, run_id=run_id)
            self.assertEqual(stats["nouveaux"], 3)
            self.assertEqual(stats["doublons"], 2)
            self.assertEqual(stats["total"], 5)
            by_key = {f"{item['source']}:{item['source_id']}": item for item in store.list_french_items()}
            self.assertTrue(by_key["hal:hal-1"]["duplicate_of"].startswith("publication:"))
            self.assertTrue(by_key["theses:tel-2"]["duplicate_of"].startswith("french_watch:"))
            self.assertEqual(by_key["open_medic:res-2025"]["duplicate_of"], "")
            self.assertEqual(by_key["open_medic:res-2024"]["duplicate_of"], "")

    def test_collect_french_watch_with_fake_client_and_idempotence(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fr.sqlite")
            run1 = store.start_run("test 1")
            client = RouterClient(FRENCH_RESPONSES)
            res1 = collect_french_watch(client, store, run_id=run1)
            summary1 = res1["summary"]
            self.assertEqual(summary1["sources_ok"], 13)
            self.assertEqual(summary1["sources_erreur"], 0)
            self.assertGreater(summary1["recus"], 0)
            self.assertGreater(summary1["nouveaux"], 0)
            self.assertEqual(summary1["total"], summary1["recus"])
            self.assertEqual(store.counts()["french_watch"], summary1["total"])
            run2 = store.start_run("test 2")
            res2 = collect_french_watch(client, store, run_id=run2)
            self.assertEqual(res2["summary"]["nouveaux"], 0)
            self.assertEqual(res2["summary"]["doublons"], 0)
            self.assertEqual(res2["summary"]["total"], summary1["total"])
            self.assertEqual(res2["summary"]["doublons_total"], summary1["doublons_total"])
            self.assertEqual(
                sum(1 for item in store.list_french_items() if not item.get("duplicate_of")),
                summary1["nouveaux"],
            )

    def test_collect_tolerates_source_failure(self):
        class PartialFailClient(RouterClient):
            def get_text(self, url, params=None, **kwargs):
                if "sfemc.fr" in url:
                    raise RuntimeError("panne SFEMC")
                return super().get_text(url, params, **kwargs)

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fr.sqlite")
            run_id = store.start_run("test")
            res = collect_french_watch(PartialFailClient(FRENCH_RESPONSES), store, run_id=run_id)
            summary = res["summary"]
            self.assertEqual(summary["sources_erreur"], 1)
            self.assertEqual(summary["sources_ok"], 12)
            self.assertEqual(
                summary["sources_vides"],
                sum(1 for status in summary["sources"] if status.get("state") == "vide"),
            )
            sfemc = next(status for status in summary["sources"] if status["source"] == "sfemc")
            self.assertFalse(sfemc["ok"])
            self.assertTrue(any("SFEMC" in err.get("error", "") for err in res["errors"]))
            self.assertGreater(summary["total"], 0)

    def test_endofrance_fallback_google_news(self):
        class EndoFallbackClient:
            def get_text(self, url, params=None, **kwargs):
                if url.startswith("https://www.endofrance.org") or url.startswith("https://endofrance.org"):
                    raise RuntimeError("timeout simulé")
                if "news.google.com" in url:
                    return ("<rss version=\"2.0\"><channel><title>Google News</title>"
                            "<item><title>Endométriose et migraine menstruelle - EndoFrance</title>"
                            "<link>https://news.google.com/rss/articles/abc</link><guid>g1</guid>"
                            "<pubDate>Wed, 16 Dec 2026 10:00:00 +0100</pubDate>"
                            "<description>Enquête sur l'endométriose et la migraine.</description></item>"
                            "</channel></rss>")
                return ""

        items, errors = fetch_endofrance(EndoFallbackClient())
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 1)
        self.assertIn("secours:Google News RSS", items[0]["tags"])
        self.assertIn("EndoFrance", items[0]["title"])

    def test_store_french_item_upsert_preserves_first_seen_and_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fr.sqlite")
            run1 = store.start_run("test 1")
            item = {
                "source": "open_medic", "source_id": "res-1", "title": "Open Medic — 2025 ATC5",
                "summary": "v1", "url": "https://data.gouv.fr/res-1", "published_at": "2026-12-16",
                "kind": "donnees", "doi": "", "tags": ["Open Medic"],
            }
            is_new, item_id = store.upsert_french_item(item, run_id=run1)
            self.assertTrue(is_new)
            first = store.list_french_items()[0]
            self.assertEqual(first["first_seen_run"], run1)
            self.assertEqual(first["published_at"], "2026-12-16")
            run2 = store.start_run("test 2")
            updated = dict(item, summary="v2", published_at="2026-12-17")
            is_new2, item_id2 = store.upsert_french_item(updated, run_id=run2)
            self.assertFalse(is_new2)
            self.assertEqual(item_id, item_id2)
            row = store.list_french_items()[0]
            self.assertEqual(row["summary"], "v2")
            self.assertEqual(row["published_at"], "2026-12-16")
            self.assertEqual(row["first_seen_run"], run1)
            self.assertEqual(store.counts()["french_watch"], 1)

    def test_report_brief_and_digest_include_french_watch(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fr.sqlite")
            run_id = store.start_run("test")
            items = [
                {"source": "open_medic", "source_id": "res-1", "title": "Open Medic — 2025 ATC5",
                 "summary": "Ressource ATC5 mise à jour.", "url": "https://data.gouv.fr/res-1",
                 "published_at": "2026-12-16", "kind": "donnees", "doi": "", "tags": []},
                {"source": "hal", "source_id": "hal-1", "title": "Migraine menstruelle et contraception",
                 "summary": "Revue sur la migraine cataméniale.", "url": "https://hal.science/hal-1",
                 "published_at": "2026-12-15", "kind": "article", "doi": "10.1000/hal", "tags": []},
            ]
            dedupe_and_store(items, store, run_id=run_id)
            french_items = store.list_french_items()
            status = [
                {"source": "open_medic", "label": SOURCE_LABELS["open_medic"], "ok": True, "items": 1, "errors": []},
                {"source": "hal", "label": SOURCE_LABELS["hal"], "ok": False, "items": 1,
                 "errors": [{"error": "HTTP 500 simulé"}]},
            ]
            report = build_report(
                "Migraine", ["q"], [], [], [], [], {},
                french_items=french_items, french_status=status,
            )
            self.assertIn("## 11. Veille ciblée des sources françaises", report)
            self.assertIn("Open Medic — 2025 ATC5", report)
            self.assertIn("Migraine menstruelle et contraception", report)
            self.assertIn("HTTP 500 simulé", report)
            self.assertNotIn("None", report)
            digest = build_digest(store, run_id=run_id)
            self.assertIn("Veille ciblée des sources françaises", digest)
            self.assertIn("Open Medic — 2025 ATC5", digest)
            self.assertIn("Migraine menstruelle et contraception", digest)
            brief = build_cycle_brief(
                run_id=run_id, run_started_at="", pubs=[], trials=[], discoveries=[],
                verifications=[], test_result={}, neon_result={}, neon_queries=[],
                evaluated_deadlines=[], priority_actions=[], actions_registry=[],
                french_items=french_items, french_status=status,
            )
            self.assertTrue(any("Veille française" in line for line in brief["changed"]))
            self.assertTrue(any("sources en erreur" in line for line in brief["changed"]))

    def test_digest_round_robin_covers_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "fr.sqlite")
            run_id = store.start_run("test")
            for index in range(5):
                store.upsert_french_item({
                    "source": "open_medic", "source_id": f"om-{index}",
                    "title": f"Open Medic — 202{index} ATC5", "url": f"https://data.gouv.fr/om-{index}",
                    "published_at": f"2026-12-1{index}", "kind": "donnees",
                }, run_id=run_id)
            for index in range(3):
                store.upsert_french_item({
                    "source": "hal", "source_id": f"hal-{index}",
                    "title": f"Migraine menstruelle HAL {index}", "url": f"https://hal.science/hal-{index}",
                    "published_at": f"2026-12-1{index}", "kind": "article",
                }, run_id=run_id)
            for source in ("sfemc", "endofrance"):
                store.upsert_french_item({
                    "source": source, "source_id": f"{source}-1",
                    "title": f"Migraine menstruelle {source}", "url": f"https://example.org/{source}",
                    "published_at": "2026-12-16", "kind": "actualite",
                }, run_id=run_id)
            digest = build_digest(store, run_id=run_id, max_french_items=4)
            for label in ("Open Medic", "HAL", "SFEMC", "EndoFrance"):
                self.assertIn(label, digest)
            self.assertIn("autre(s) élément(s) unique(s)", digest)

class HttpCacheTests(unittest.TestCase):
    def test_cache_ttl_and_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = HttpClient(cache_dir=Path(tmp), offline=True, cache_ttl=3600)
            url = "https://example.org/donnees"
            cache_file = client._cache_file(url)
            cache_file.write_text("bonjour", encoding="utf-8")
            self.assertEqual(client.get_text(url), "bonjour")
            old = time.time() - 7200
            os.utime(cache_file, (old, old))
            with self.assertRaises(OfflineCacheMiss):
                client.get_text(url)
            fresh = HttpClient(cache_dir=Path(tmp), offline=True, cache_ttl=100000, force_refresh=True)
            with self.assertRaises(OfflineCacheMiss):
                fresh.get_text(url)
            with self.assertRaises(OfflineCacheMiss):
                client.get_text("https://example.org/absent")

class HttpIdentityRetryTests(unittest.TestCase):
    class _Response:
        def __init__(self, body="ok"):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return self.body.encode("utf-8")

    @staticmethod
    def _http_error(url, code, retry_after=None):
        import urllib.error
        from email.message import Message
        headers = Message()
        if retry_after is not None:
            headers["Retry-After"] = str(retry_after)
        return urllib.error.HTTPError(url, code, f"HTTP {code}", headers, io.BytesIO(b""))

    @staticmethod
    def _urlopen_sequence(responses):
        items = list(responses)

        def fake_urlopen(req, timeout=None):
            item = items.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        return fake_urlopen

    def test_identity_configurable_and_pubmed_params(self):
        from swarm_app.sources import search_openalex, search_pubmed

        with patch.object(config, "CONTACT_EMAIL", "veille@mondomaine.fr"):
            user_agent = config.build_user_agent()
        self.assertIn("MigraineResearchSwarm/0.17.0", user_agent)
        self.assertIn("migraine-research-swarm", user_agent)
        self.assertIn("contact: veille@mondomaine.fr", user_agent)
        with patch.object(config, "CONTACT_EMAIL", ""):
            fallback = config.build_user_agent()
        self.assertNotIn("example.org", fallback)
        self.assertIn("contact non renseigne", fallback)

        calls = []

        class PubmedClient:
            def get_json(self, url, params=None, **kwargs):
                calls.append((url, dict(params or {})))
                return {"esearchresult": {"idlist": ["111", "222"]}}

            def get_text(self, url, params=None, **kwargs):
                calls.append((url, dict(params or {})))
                return PUBMED_XML_TWO

        with patch.object(config, "CONTACT_EMAIL", "veille@mondomaine.fr"), \
                patch.object(config, "NCBI_API_KEY", "cle-ncbi-test"):
            records = search_pubmed(PubmedClient(), "menstrual migraine", retmax=5)
        self.assertTrue(records)
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0][0].endswith("esearch.fcgi"))
        self.assertTrue(calls[1][0].endswith("efetch.fcgi"))
        for _url, params in calls:
            self.assertEqual(params["tool"], "migraine-research-swarm")
            self.assertEqual(params["email"], "veille@mondomaine.fr")
            self.assertEqual(params["api_key"], "cle-ncbi-test")

        calls.clear()
        with patch.object(config, "CONTACT_EMAIL", ""), patch.object(config, "NCBI_API_KEY", ""):
            search_pubmed(PubmedClient(), "menstrual migraine", retmax=5)
        for _url, params in calls:
            self.assertEqual(params["tool"], "migraine-research-swarm")
            self.assertNotIn("email", params)
            self.assertNotIn("api_key", params)

        openalex_calls = []

        class OpenAlexClient:
            def get_json(self, url, params=None, **kwargs):
                openalex_calls.append(dict(params or {}))
                return {"results": []}

        with patch.object(config, "CONTACT_EMAIL", "veille@mondomaine.fr"):
            search_openalex(OpenAlexClient(), "menstrual migraine")
        self.assertEqual(openalex_calls[-1]["mailto"], "veille@mondomaine.fr")
        with patch.object(config, "CONTACT_EMAIL", ""):
            search_openalex(OpenAlexClient(), "menstrual migraine")
        self.assertNotIn("mailto", openalex_calls[-1])
        self.assertNotIn("example.org", json.dumps(openalex_calls))

    def test_parse_retry_after_seconds_date_and_cap(self):
        from email.utils import format_datetime
        from datetime import timedelta
        from swarm_app.http import parse_retry_after

        now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        future = format_datetime(now + timedelta(seconds=7), usegmt=True)
        self.assertAlmostEqual(parse_retry_after(future, now=now), 7.0, places=2)
        self.assertEqual(parse_retry_after("15", now=now), 15.0)
        self.assertEqual(parse_retry_after("999", now=now), config.RETRY_AFTER_MAX_SECONDS)
        self.assertEqual(parse_retry_after("-5", now=now), 0.0)
        self.assertIsNone(parse_retry_after("date invalide", now=now))
        self.assertIsNone(parse_retry_after("", now=now))

    def test_retry_after_header_and_progressive_429_backoff(self):
        from swarm_app.http import HttpError

        url = config.PUBMED_BASE + "/esearch.fcgi"
        with tempfile.TemporaryDirectory() as tmp:
            client = HttpClient(cache_dir=Path(tmp), offline=False, max_retries=3)
            client._throttle = lambda host: None
            sleeps = []
            responses = [
                self._http_error(url, 429, "2"),
                self._http_error(url, 429, None),
                self._Response("ok"),
            ]
            with patch("swarm_app.http.urllib.request.urlopen", side_effect=self._urlopen_sequence(responses)), \
                    patch("swarm_app.http.time.sleep", side_effect=sleeps.append):
                body = client.get_text(url, cache=False)
            self.assertEqual(body, "ok")
            self.assertEqual(len(sleeps), 2)
            self.assertGreaterEqual(sleeps[0], 2.0)
            self.assertGreaterEqual(sleeps[1], 3.0)
            self.assertGreater(sleeps[1], sleeps[0])
            self.assertEqual(client.stats["requests"], 1)
            self.assertEqual(client.stats["errors"], 0)
            self.assertEqual(client.stats["http_429"], 2)
            self.assertEqual(
                client.stats["by_source"]["pubmed"],
                {"requetes": 3, "erreurs": 0, "429": 2, "403": 0, "autres": 0},
            )

    def test_429_exhausted_and_403_counted_per_source(self):
        from swarm_app.http import HttpError

        url = config.PUBMED_BASE + "/esearch.fcgi"
        with tempfile.TemporaryDirectory() as tmp:
            client = HttpClient(cache_dir=Path(tmp), offline=False, max_retries=3)
            client._throttle = lambda host: None
            sleeps = []
            responses = [self._http_error(url, 429, "1") for _ in range(3)]
            with patch("swarm_app.http.urllib.request.urlopen", side_effect=self._urlopen_sequence(responses)), \
                    patch("swarm_app.http.time.sleep", side_effect=sleeps.append):
                with self.assertRaises(HttpError) as ctx:
                    client.get_text(url, cache=False)
            self.assertEqual(ctx.exception.status, 429)
            self.assertEqual(ctx.exception.retry_after, "1")
            self.assertEqual(len(sleeps), 2)
            self.assertEqual(client.stats["http_429"], 3)
            self.assertEqual(client.stats["errors"], 1)
            self.assertEqual(
                client.stats["by_source"]["pubmed"],
                {"requetes": 3, "erreurs": 1, "429": 3, "403": 0, "autres": 0},
            )

            other = HttpClient(cache_dir=Path(tmp), offline=False, max_retries=3)
            other._throttle = lambda host: None
            theses_url = config.THESES_FR_SEARCH_URL
            with patch("swarm_app.http.urllib.request.urlopen", side_effect=self._urlopen_sequence([
                self._http_error(theses_url, 403),
            ])), patch("swarm_app.http.time.sleep", side_effect=sleeps.append):
                with self.assertRaises(HttpError) as ctx:
                    other.get_text(theses_url, cache=False)
            self.assertEqual(ctx.exception.status, 403)
            self.assertEqual(len(sleeps), 2)
            self.assertEqual(other.stats["http_403"], 1)
            self.assertEqual(other.stats["errors"], 1)
            self.assertEqual(
                other.stats["by_source"]["theses_fr"],
                {"requetes": 1, "erreurs": 1, "429": 0, "403": 1, "autres": 0},
            )

    def test_http_errors_redact_ncbi_api_key(self):
        from swarm_app.http import HttpError, redact_url
        from swarm_app.sources import search_pubmed

        self.assertEqual(
            redact_url("https://e.example/x?db=pubmed&api_key=SECRET&email=a%40b.fr"),
            "https://e.example/x?db=pubmed&api_key=***&email=a%40b.fr",
        )
        self.assertEqual(
            redact_url("https://e.example/x?token=abc&key=xyz"),
            "https://e.example/x?token=***&key=***",
        )
        with tempfile.TemporaryDirectory() as tmp:
            client = HttpClient(cache_dir=Path(tmp), offline=False, max_retries=1)
            client._throttle = lambda host: None
            url = config.PUBMED_BASE + "/esearch.fcgi"
            with patch.object(config, "NCBI_API_KEY", "SECRETKEY123"), \
                    patch.object(config, "CONTACT_EMAIL", "veille@mondomaine.fr"), \
                    patch("swarm_app.http.urllib.request.urlopen", side_effect=self._urlopen_sequence([
                        self._http_error(url, 500),
                    ])), patch("swarm_app.http.time.sleep"):
                with self.assertRaises(HttpError) as ctx:
                    search_pubmed(client, "menstrual migraine")
            self.assertNotIn("SECRETKEY123", str(ctx.exception))
            self.assertNotIn("SECRETKEY123", ctx.exception.url or "")
            self.assertIn("api_key=***", ctx.exception.url or "")
            self.assertNotIn("SECRETKEY123", json.dumps(client.stats))
            self.assertEqual(
                client.stats["by_source"]["pubmed"],
                {"requetes": 1, "erreurs": 1, "429": 0, "403": 0, "autres": 1},
            )

    def test_transient_5xx_and_invalid_json_are_counted(self):
        from swarm_app.http import HttpError

        with tempfile.TemporaryDirectory() as tmp:
            client = HttpClient(cache_dir=Path(tmp), offline=False, max_retries=2)
            client._throttle = lambda host: None
            url = config.OPENALEX_URL
            sleeps = []
            with patch("swarm_app.http.urllib.request.urlopen", side_effect=self._urlopen_sequence([
                self._http_error(url, 503), self._Response('{"results": []}'),
            ])), patch("swarm_app.http.time.sleep", side_effect=sleeps.append):
                data = client.get_json(url, params={"search": "x"}, cache=False)
            self.assertEqual(data, {"results": []})
            self.assertEqual(len(sleeps), 1)
            self.assertEqual(
                client.stats["by_source"]["openalex"],
                {"requetes": 2, "erreurs": 0, "429": 0, "403": 0, "autres": 1},
            )
            bad = HttpClient(cache_dir=Path(tmp), offline=False, max_retries=1)
            bad._throttle = lambda host: None
            with patch("swarm_app.http.urllib.request.urlopen", side_effect=self._urlopen_sequence([
                self._Response("pas du json"),
            ])), patch("swarm_app.http.time.sleep"):
                with self.assertRaises(HttpError) as ctx:
                    bad.get_json(config.CROSSREF_WORKS_URL + "10.1/test", cache=False)
            self.assertIn("JSON invalide", str(ctx.exception))
            self.assertEqual(
                bad.stats["by_source"]["crossref"],
                {"requetes": 1, "erreurs": 1, "429": 0, "403": 0, "autres": 1},
            )

    def test_post_json_honors_retry_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = HttpClient(cache_dir=Path(tmp), offline=False, max_retries=2)
            client._throttle = lambda host: None
            url = config.CTIS_SEARCH_URL
            sleeps = []
            with patch("swarm_app.http.urllib.request.urlopen", side_effect=self._urlopen_sequence([
                self._http_error(url, 429, "4"), self._Response('{"data": []}'),
            ])), patch("swarm_app.http.time.sleep", side_effect=sleeps.append):
                payload = client.post_json(url, {"searchCriteria": {"containAll": ["migraine"]}})
            self.assertEqual(payload, {"data": []})
            self.assertEqual(len(sleeps), 1)
            self.assertGreaterEqual(sleeps[0], 4.0)
            self.assertEqual(
                client.stats["by_source"]["ctis"],
                {"requetes": 2, "erreurs": 0, "429": 1, "403": 0, "autres": 0},
            )

    def test_ictrp_retries_429_with_retry_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = HttpClient(cache_dir=Path(tmp), offline=False, max_retries=2)
            client._throttle = lambda host: None
            url = config.ICTRP_SEARCH_URL
            sleeps = []

            class Session:
                def __init__(self, responses):
                    self.responses = list(responses)

                def open(self, req, timeout=None):
                    item = self.responses.pop(0)
                    if isinstance(item, Exception):
                        raise item
                    return item

            sessions = [
                Session([self._http_error(url, 429, "1")]),
                Session([
                    self._Response('<input name="__VIEWSTATE" value="abc" />'),
                    self._Response("resultats ictrp"),
                ]),
            ]
            with patch("swarm_app.http.urllib.request.build_opener", side_effect=sessions), \
                    patch("swarm_app.http.time.sleep", side_effect=sleeps.append):
                html = client.ictrp_search("migraine")
            self.assertEqual(html, "resultats ictrp")
            self.assertEqual(len(sleeps), 1)
            self.assertGreaterEqual(sleeps[0], 1.0)
            self.assertEqual(
                client.stats["by_source"]["ictrp"],
                {"requetes": 3, "erreurs": 0, "429": 1, "403": 0, "autres": 0},
            )
            self.assertEqual(client.stats["requests"], 2)

class DiscoveryTests(unittest.TestCase):
    def test_top_cited_uses_all_papers_not_only_recent(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, store = make_ctx(tmp)
            store.upsert_publication({"source": "pubmed", "source_id": "OLD", "title": "ICHD-3", "year": 2013, "cited_by": 8000, "url": "https://example.org/old"})
            store.upsert_publication({"source": "europepmc", "source_id": "NEW", "title": "Recent preprint", "year": 2026, "cited_by": 1, "url": "https://example.org/new"})
            res = DiscoveryAgent().run(ctx)
            top = [d for d in res["discoveries"] if d["key"] == "top_cited_paper"][0]
            self.assertEqual(top["evidence"], ["OLD"])
            self.assertIn("8000", top["detail"])

    def test_animal_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, store = make_ctx(tmp)
            store.upsert_publication({"source": "pubmed", "source_id": "A1", "title": "Ovariectomized mice and menstrual migraine",
                                      "abstract": "Estrous cycle and trigeminal sensitization.", "year": 2024, "url": "https://example.org/a1"})
            ReaderAgent().run(ctx)
            res = DiscoveryAgent().run(ctx)
            self.assertEqual(res["summary"]["etudes_animales"], 1)
            animal = [d for d in res["discoveries"] if d["key"] == "animal_studies"][0]
            self.assertIn("1", animal["title"])
            self.assertEqual(animal["evidence"], ["A1"])

    def test_france_watch_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, store = make_ctx(tmp)
            store.upsert_publication({"source": "pubmed", "source_id": "P1", "title": "Menstrual migraine", "year": 2024})
            store.upsert_france_trial({"source_id": "NCT950", "title": "Migraine in France", "status": "RECRUITING", "year": 2025,
                                       "countries": ["France"], "url": "https://clinicaltrials.gov/study/NCT950"})
            res = DiscoveryAgent().run(ctx)
            watch = [d for d in res["discoveries"] if d["key"] == "france_watch"][0]
            self.assertIn("1", watch["title"])
            self.assertEqual(watch["evidence"], ["NCT950"])
            self.assertEqual(res["summary"]["essais_france_tous_sujets"], 1)

class DeadlineTests(unittest.TestCase):
    def test_appels_file_is_valid_and_loaded(self):
        data = json.loads((TOOL_DIR / "appels.json").read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 1)
        self.assertTrue(data["description"])
        items, warnings = load_deadlines()
        self.assertEqual(warnings, [])
        self.assertEqual(len(items), 7)
        names = " | ".join(item["appel"] for item in items)
        for expected in ("Fondation de l'Avenir", "PHRC", "PREPS", "APICIL"):
            self.assertIn(expected, names)
        self.assertEqual(len({item["appel"] for item in items}), 3)
        self.assertEqual(
            [item["date"] for item in items],
            ["2027-01-05", "2027-01-12", "2027-01-15", "2027-03-15", "2027-03-31", "2027-06-15", "2027-10-15"],
        )
        for item in items:
            self.assertTrue(item["source"].startswith("https://"))
            self.assertTrue(item["statut"])
            self.assertTrue(item["responsable"])
        by_id = {item["id"]: item for item in items}
        extra = {
            "apicil-douleur-vague-2027-03": ("2027-03-15", "Vague du 15 mars"),
            "fondation-avenir-dossier-2027": ("2027-03-31", "Dossier complet"),
            "apicil-douleur-vague-2027-06": ("2027-06-15", "Vague du 15 juin"),
            "apicil-douleur-vague-2027-10": ("2027-10-15", "Vague du 15 octobre"),
        }
        evaluated = {item["id"]: item for item in evaluate_deadlines(items, today=date(2026, 12, 17))}
        offsets = {"J−30": 30, "J−7": 7, "J−1": 1}
        for item_id, (expected_date, expected_mark) in extra.items():
            self.assertEqual(by_id[item_id]["date"], expected_date)
            self.assertEqual(by_id[item_id]["jalon"], expected_mark)
            self.assertEqual(evaluated[item_id]["rappels_actifs"], [])
            self.assertEqual([r["label"] for r in evaluated[item_id]["rappels"]], ["J−30", "J−7", "J−1"])
            for reminder in evaluated[item_id]["rappels"]:
                self.assertEqual(
                    (date.fromisoformat(expected_date) - date.fromisoformat(reminder["date"])).days,
                    offsets[reminder["label"]],
                )
            for offset_days, expected_active in ((30, ["J−30"]), (7, ["J−30", "J−7"]), (1, ["J−30", "J−7", "J−1"])):
                ref = date.fromisoformat(expected_date) - timedelta(days=offset_days)
                day_item = evaluate_deadlines([by_id[item_id]], today=ref)[0]
                self.assertEqual(day_item["rappels_actifs"], expected_active)
        self.assertEqual(resolve_today("2026-12-16"), date(2026, 12, 16))

    def test_load_deadlines_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "appels.json"
            items, warnings = load_deadlines(path)
            self.assertEqual(items, [])
            self.assertIn("introuvable", warnings[0])
            path.write_text("{ pas du json", encoding="utf-8")
            items, warnings = load_deadlines(path)
            self.assertEqual(items, [])
            self.assertIn("illisible", warnings[0])
            path.write_bytes("{\"appels\": []}".encode("utf-16"))
            items, warnings = load_deadlines(path)
            self.assertEqual(items, [])
            self.assertIn("illisible", warnings[0])
            path.write_text(json.dumps({"appels": [
                {"id": "ok", "appel": "Appel valide", "date": "2027-02-01", "heure": "99:00",
                 "source": "https://example.org", "statut": "", "responsable": "Moi"},
                {"id": "bad", "appel": "Date invalide", "date": "2027-13-40",
                 "source": "https://example.org", "statut": "à faire", "responsable": "Moi"},
                {"id": "ok", "appel": "Doublon", "date": "2027-03-01",
                 "source": "https://example.org", "statut": "à faire", "responsable": "Moi"},
                "pas un objet",
            ]}), encoding="utf-8")
            items, warnings = load_deadlines(path)
            self.assertEqual([item["appel"] for item in items], ["Appel valide"])
            self.assertEqual(items[0]["heure"], "")
            self.assertEqual(items[0]["statut"], "à faire")
            self.assertEqual(items[0]["responsable"], "Moi")
            joined = " ".join(warnings)
            self.assertIn("heure invalide", joined)
            self.assertIn("statut » manquant", joined)
            self.assertIn("Date invalide", joined)
            self.assertIn("identifiant en double", joined)
            self.assertIn("Entrée #4", joined)

    def test_reminder_states_j30_j7_j1(self):
        item = {"id": "a", "appel": "Appel test", "date": "2027-01-15",
                "source": "https://example.org", "statut": "à faire", "responsable": "Moi"}

        def states(day, status=None):
            current = dict(item)
            if status is not None:
                current["statut"] = status
            evaluated = evaluate_deadlines([current], today=date.fromisoformat(day))[0]
            return evaluated, [(r["label"], r["date"], r["state"]) for r in evaluated["rappels"]]

        ev, rem = states("2026-12-16")
        self.assertEqual(ev["jours_restants"], 30)
        self.assertEqual(ev["etat"], "ouvert")
        self.assertEqual(rem, [
            ("J−30", "2026-12-16", "aujourdhui"),
            ("J−7", "2027-01-08", "a_venir"),
            ("J−1", "2027-01-14", "a_venir"),
        ])
        self.assertEqual(ev["rappels_actifs"], ["J−30"])

        ev, rem = states("2026-12-20")
        self.assertEqual([r[2] for r in rem], ["actif", "a_venir", "a_venir"])
        ev, rem = states("2027-01-08")
        self.assertEqual([r[2] for r in rem], ["actif", "aujourdhui", "a_venir"])
        self.assertEqual(ev["rappels_actifs"], ["J−30", "J−7"])
        ev, rem = states("2027-01-14")
        self.assertEqual(rem[2][2], "aujourdhui")
        self.assertEqual(ev["rappels_actifs"], ["J−30", "J−7", "J−1"])
        ev, rem = states("2027-01-15")
        self.assertEqual(ev["jours_restants"], 0)
        self.assertEqual(ev["etat"], "aujourdhui")
        self.assertTrue(all(r[2] == "actif" for r in rem))
        ev, rem = states("2027-01-16")
        self.assertEqual(ev["etat"], "depasse")
        self.assertEqual(ev["jours_restants"], -1)
        self.assertTrue(all(r[2] == "depasse" for r in rem))
        self.assertEqual(ev["rappels_actifs"], [])

        ev, rem = states("2027-01-10", status="déposé")
        self.assertTrue(ev["clos"])
        self.assertEqual(ev["etat"], "clos")
        self.assertTrue(all(r[2] == "clos" for r in rem))
        self.assertEqual(ev["rappels_actifs"], [])
        for closed in ("déposé le 4 janv.", "abandonné", "clos", "No-go"):
            self.assertTrue(is_closed_status(closed))
        self.assertFalse(is_closed_status("à faire"))

    def test_report_renders_deadlines_sources_status_owner_and_reminders(self):
        items = [
            {"id": "avenir", "appel": "Fondation de l'Avenir", "jalon": "Lettre d'intention",
             "date": "2027-01-05", "heure": "17:00",
             "source": "https://www.fondationdelavenir.org/appel-projet/appel-a-projets-recherche-medicale-appliquee-2",
             "statut": "à faire", "responsable": "À attribuer", "note": "Dossier complet le 31 mars 2027."},
            {"id": "apicil", "appel": "Fondation APICIL", "jalon": "Note d'intention",
             "date": "2027-01-15", "heure": "",
             "source": "https://fondation-apicil.org/soumettre-un-projet/",
             "statut": "à faire", "responsable": "Association", "note": ""},
            {"id": "clos", "appel": "Appel clos", "jalon": "",
             "date": "2027-01-10", "heure": "",
             "source": "https://example.org/appel",
             "statut": "déposé", "responsable": "Équipe", "note": ""},
        ]
        report = build_report("Sujet", ["q"], [], [], [], [], {}, deadlines=items, today=date(2026, 12, 16))
        self.assertIn("## 2. Suivi des échéances et des appels", report)
        self.assertIn("Date de référence des rappels : 16/12/2026", report)
        self.assertIn("| Appel | Échéance | Source | Statut | Responsable | J−30 | J−7 | J−1 |", report)
        self.assertIn("05/01/2027 17:00 — dans 20 j", report)
        self.assertIn("15/01/2027 — dans 30 j", report)
        self.assertIn("<https://www.fondationdelavenir.org/appel-projet/appel-a-projets-recherche-medicale-appliquee-2>", report)
        self.assertIn("état calculé à la journée", report)
        self.assertIn("06/12/2026 (actif)", report)
        self.assertIn("16/12/2026 (aujourd'hui)", report)
        self.assertIn("29/12/2026 (à venir)", report)
        self.assertIn("déposé", report)
        self.assertIn("clos", report)
        self.assertIn("À attribuer", report)
        self.assertIn("Dossier complet le 31 mars 2027.", report)
        self.assertIn("aucun e-mail n'est envoyé", report.lower())
        self.assertIn("aucune tâche planifiée n'est créée", report.lower())
        self.assertIn("3 appel(s) suivi(s) pour 3 échéance(s) ; prochaine : Fondation de l'Avenir — Lettre d'intention le 05/01/2027 (dans 20 j)", report)
        self.assertIn("2 avec rappel actif", report)
        self.assertNotIn("None", report)

    def test_report_shows_missing_file_warning(self):
        report = build_report(
            "Sujet", ["q"], [], [], [], [], {},
            deadlines=[], deadline_warnings=["Fichier des échéances introuvable : appels.json"],
            today=date(2026, 12, 16),
        )
        self.assertIn("Aucun appel suivi", report)
        self.assertIn("Avertissements sur `appels.json`", report)
        self.assertIn("introuvable", report)
        self.assertNotIn("None", report)

    def test_synthesizer_writes_deadlines_in_report_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, _ = make_ctx(tmp)
            ctx.out_path = Path(tmp) / "RAPPORT_ESSAIM.md"
            ctx.topic = "Test échéances"
            ctx.queries = ["menstrual migraine"]
            Path(ctx.deadlines_path).write_text(json.dumps({"appels": [{
                "id": "avenir", "appel": "Fondation de l'Avenir", "jalon": "Lettre d'intention",
                "date": "2027-01-05", "heure": "17:00",
                "source": "https://www.fondationdelavenir.org/appel-projet/appel-a-projets-recherche-medicale-appliquee-2",
                "statut": "à faire", "responsable": "À attribuer", "note": "À confirmer.",
            }]}), encoding="utf-8")
            ctx.extra["test"] = {"summary": {"tests": "ok", "message": "3 tests", "problemes_donnees": 0}}
            res = SynthesizerAgent().run(ctx)
            self.assertTrue(res["ok"])
            text = Path(ctx.out_path).read_text(encoding="utf-8")
            self.assertIn("## 2. Suivi des échéances et des appels", text)
            self.assertIn("Fondation de l'Avenir", text)
            self.assertIn("J−30", text)
            summary = json.loads((Path(tmp) / "run_summary.json").read_text(encoding="utf-8"))
            echeances = summary["echeances"]
            self.assertEqual(echeances["avertissements"], [])
            self.assertEqual(echeances["appels"][0]["appel"], "Fondation de l'Avenir")
            self.assertEqual(
                [r["label"] for r in echeances["appels"][0]["rappels"]], ["J−30", "J−7", "J−1"]
            )

class ClaimsFileTests(unittest.TestCase):
    def test_claims_file_is_strict(self):
        data = json.loads((TOOL_DIR / "claims.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["claims"]), 5)
        for claim in data["claims"]:
            self.assertTrue(claim["id"] and claim["claim"])
            self.assertIn(claim["source"]["type"], ("epmc", "url"))
            self.assertTrue(claim["source"]["locator"])
            self.assertTrue(claim["patterns"])
            for pattern in claim["patterns"]:
                re.compile(pattern)
