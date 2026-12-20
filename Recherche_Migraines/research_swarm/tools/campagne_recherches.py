#!/usr/bin/env python3
"""Campagne de recherches internet par lots de 50, avec journal dédupliqué.

Usage :
    python campagne_recherches.py plan
    python campagne_recherches.py batch 1
    python campagne_recherches.py status

Le journal est append-only (JSONL) : une ligne par recherche (source, requête,
date UTC, URL, nombre de résultats, 3 premiers résultats, erreur éventuelle).
Chaque lot de 50 recherches produit un point de contrôle dans le rapport.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "Recherche_Migraines"
SWARM_DIR = Path(__file__).resolve().parents[1]
if str(SWARM_DIR) not in sys.path:
    sys.path.insert(0, str(SWARM_DIR))

from swarm_app.research_web import effective_research_map, normalize_query  # noqa: E402
LOG_PATH = ROOT / "RECHERCHES_INTERNET.jsonl"
CHECKPOINT_PATH = ROOT / "RECHERCHES_INTERNET_CHECKPOINTS.jsonl"
REPORT_PATH = ROOT / "RECHERCHES_INTERNET_RAPPORT.md"
USER_AGENT = (
    "MigraineResearchSwarm/0.16 (migraine-research-swarm; "
    "outil de recherche autonome; contact: contact non renseigne)"
)
BATCH_SIZE = 50
TOTAL_BATCHES = 40
ALLOCATION = [
    ("pubmed", 12),
    ("europepmc", 14),
    ("crossref", 8),
    ("ctgov", 8),
    ("hal", 5),
    ("theses", 3),
]

THEMES = [
    {"id": 1, "slug": "physiopathologie", "title": "Physiopathologie de la migraine menstruelle",
     "en": ["menstrual migraine estrogen withdrawal", "catamenial migraine pathophysiology",
            "estrogen withdrawal trigeminal activation", "menstrual migraine CGRP",
            "catamenial headache neurovascular", "menstrual migraine progesterone",
            "hormonal migraine trigeminovascular", "estrogen receptor migraine trigeminal"],
     "fr": ["migraine menstruelle physiopathologie", "migraine cataméniale œstrogènes",
            "migraine hormone trigéminal", "migraine cycle menstruel mécanisme", "céphalée hormonale"]},
    {"id": 2, "slug": "fluctuations-hormonales", "title": "Fluctuations hormonales et chronologie des crises",
     "en": ["menstrual migraine luteal phase", "estradiol drop migraine attack",
            "perimenstrual migraine window", "ovulation migraine risk",
            "progesterone withdrawal headache", "menstrual cycle headache daily diary",
            "late luteal migraine", "hormonal fluctuation migraine timing"],
     "fr": ["migraine phase lutéale", "chute œstradiol migraine", "migraine périmenstruelle",
            "cycle menstruel céphalée", "migraine ovulation"]},
    {"id": 3, "slug": "genetique-epigenetique", "title": "Génétique et épigénétique",
     "en": ["menstrual migraine genetics", "migraine GWAS sex hormones",
            "estrogen receptor headache genetic", "epigenetics migraine women",
            "familial hemiplegic migraine menstrual", "circadian genes migraine",
            "methylation migraine menstruation", "polygenic migraine hormonal"],
     "fr": ["génétique migraine menstruelle", "migraine familiale hormonale", "épigénétique migraine",
            "gène migraine femme", "hérédité migraine cataméniale"]},
    {"id": 4, "slug": "neuroimagerie-eeg", "title": "Neuroimagerie, EEG et cortex",
     "en": ["menstrual migraine fMRI", "catamenial migraine neuroimaging",
            "menstrual migraine EEG microstates", "cortical spreading depression menstrual",
            "hypothalamus migraine menstrual cycle", "white matter migraine women",
            "functional connectivity menstrual migraine", "migraine aura imaging hormones"],
     "fr": ["imagerie migraine menstruelle", "IRM migraine cataméniale", "EEG migraine femme",
            "cortex migraine cycle hormonal", "connectivité migraine"]},
    {"id": 5, "slug": "biomarqueurs", "title": "Biomarqueurs et médecine de précision",
     "en": ["salivary CGRP menstrual migraine", "lacrimal CGRP migraine",
            "blood biomarkers menstrual migraine", "neuropeptide migraine women",
            "estradiol biomarker migraine attack", "predicting migraine attack hormones",
            "precision medicine menstrual migraine", "CGRP levels menstrual cycle"],
     "fr": ["biomarqueur migraine menstruelle", "CGRP salivaire migraine", "CGRP lacrymal migraine",
            "dosage hormonal migraine", "médecine de précision migraine"]},
    {"id": 6, "slug": "triptans", "title": "Triptans et traitement aigu",
     "en": ["frovatriptan menstrual migraine", "sumatriptan menstrual migraine",
            "zolmitriptan menstrual migraine", "almotriptan menstrual migraine",
            "rizatriptan menstrual migraine", "eletriptan menstrual migraine",
            "naratriptan menstrual migraine", "triptan mini prophylaxis menstrual"],
     "fr": ["triptan migraine menstruelle", "frovatriptan migraine cataméniale",
            "sumatriptan migraine règles", "zolmitriptan migraine hormonale", "triptan prévention périmenstruelle"]},
    {"id": 7, "slug": "gepants-aigus", "title": "Gepants en traitement aigu",
     "en": ["rimegepant menstrual migraine", "ubrogepant menstrual migraine",
            "zavegepant menstrual migraine", "gepant catamenial headache",
            "rimegepant acute migraine women", "ubrogepant hormonal migraine",
            "zavegepant acute treatment women", "gepant menstruation migraine trial"],
     "fr": ["gépant migraine menstruelle", "rimégépant migraine règles",
            "ubrogépant migraine cataméniale", "zavégépant migraine femme", "gépant migraine hormonale"]},
    {"id": 8, "slug": "gepants-prevention", "title": "Gepants en prévention",
     "en": ["atogepant menstrual migraine", "atogepant prevention women",
            "rimegepant preventive menstrual migraine", "gepant prophylaxis hormonal migraine",
            "atogepant perimenstrual prevention", "CGRP gepant prevention women trial",
            "zavegepant prevention migraine", "gepant long term prevention women"],
     "fr": ["atogépant migraine menstruelle", "atogépant prévention femme",
            "rimégépant prévention migraine", "gépant prophylaxie migraine hormonale", "traitement de fond gépant"]},
    {"id": 9, "slug": "anticgrp", "title": "Anticorps anti-CGRP",
     "en": ["erenumab menstrual migraine", "fremanezumab menstrual migraine",
            "galcanezumab menstrual migraine", "eptinezumab menstrual migraine",
            "anti-CGRP menstrual related migraine", "CGRP monoclonal antibody hormonal migraine",
            "erenumab women hormonal fluctuations", "anti-CGRP pregnancy migraine"],
     "fr": ["anticorps anti-CGRP migraine menstruelle", "erenumab migraine cataméniale",
            "fremanezumab migraine hormone", "galcanezumab migraine femme", "eptinezumab migraine règles"]},
    {"id": 10, "slug": "ditans-ains", "title": "Ditans, AINS et autres traitements aigus",
     "en": ["lasmiditan menstrual migraine", "5-HT1F agonist menstrual migraine",
            "naproxen menstrual migraine prevention", "mefenamic acid menstrual migraine",
            "NSAID catamenial migraine", "acetaminophen menstrual migraine",
            "lasmiditan women migraine trial", "acute migraine treatment menstruation"],
     "fr": ["lasmiditan migraine menstruelle", "AINS migraine cataméniale",
            "naproxène migraine règles", "acide méfénamique migraine", "traitement crise migraine hormonale"]},
    {"id": 11, "slug": "contraception-hormonale", "title": "Contraception et prévention hormonale",
     "en": ["combined oral contraceptive menstrual migraine", "continuous oral contraceptive migraine",
            "estrogen patch menstrual migraine", "progestin migraine prevention",
            "GnRH analogue menstrual migraine", "testosterone migraine women",
            "hormonal prophylaxis menstrual migraine", "contraceptive withdrawal migraine"],
     "fr": ["contraception migraine menstruelle", "pilule continue migraine",
            "patch œstrogène migraine", "progestérone migraine", "analogue GnRH migraine"]},
    {"id": 12, "slug": "perimenopause", "title": "Périménopause et ménopause",
     "en": ["perimenopausal migraine treatment", "menopausal migraine hormone therapy",
            "transdermal estradiol migraine menopause", "progestogen menopause migraine",
            "migraine menopause management", "menopausal hormonal migraine",
            "hormone replacement therapy migraine risk", "perimenopause headache women"],
     "fr": ["migraine périménopause", "migraine ménopause traitement hormonal",
            "estradiol transdermique migraine", "céphalée ménopause", "migraine femme ménopausée"]},
    {"id": 13, "slug": "grossesse-postpartum", "title": "Grossesse, post-partum et allaitement",
     "en": ["migraine pregnancy outcomes", "menstrual migraine pregnancy treatment",
            "migraine lactation safety", "postpartum migraine management",
            "migraine preeclampsia pregnancy", "CGRP antagonist pregnancy safety",
            "gepant pregnancy migraine", "triptan pregnancy migraine safety"],
     "fr": ["migraine grossesse", "migraine post-partum", "migraine allaitement traitement",
            "migraine prééclampsie", "traitement migraine enceinte"]},
    {"id": 14, "slug": "contraception-risques", "title": "Contraception, aura et sécurité vasculaire",
     "en": ["migraine with aura combined contraceptive", "stroke risk migraine oral contraceptive",
            "progestin-only contraception migraine aura", "IUD migraine women",
            "hormonal contraception migraine guideline", "thrombophilia migraine contraception",
            "estrogen contraindication migraine aura", "contraceptive safety menstrual migraine"],
     "fr": ["migraine avec aura contraception", "risque AVC migraine pilule",
            "DIU migraine", "contraception progestative migraine", "sécurité contraception migraine"]},
    {"id": 15, "slug": "comorbidites-gyneco", "title": "Endométriose, SOPK, dysménorrhée et comorbidités",
     "en": ["endometriosis migraine comorbidity", "PCOS migraine women",
            "dysmenorrhea migraine association", "adenomyosis headache",
            "PMDD migraine premenstrual", "fibromyalgia menstrual migraine",
            "chronic pelvic pain migraine", "endometriosis headache treatment"],
     "fr": ["endométriose migraine", "SOPK migraine", "dysménorrhée migraine",
            "adénomyose céphalée", "syndrome prémenstruel migraine"]},
    {"id": 16, "slug": "sante-mentale-sommeil", "title": "Santé mentale, sommeil et stress",
     "en": ["menstrual migraine depression anxiety", "migraine insomnia menstrual cycle",
            "stress migraine attack women", "suicidal ideation migraine women",
            "PTSD migraine women", "sleep quality menstrual migraine",
            "anxiety sensitivity headache menstruation", "perceived stress catamenial migraine"],
     "fr": ["migraine menstruelle dépression", "insomnie migraine femme",
            "stress migraine règles", "sommeil migraine hormonale", "anxiété migraine cataméniale"]},
    {"id": 17, "slug": "comorbidites-generales", "title": "Autres comorbidités et facteurs de risque",
     "en": ["irritable bowel syndrome migraine women", "gut microbiome menstrual migraine",
            "autoimmune disease migraine women", "thyroid migraine menstrual",
            "obesity migraine women", "cardiovascular risk migraine women",
            "asthma migraine comorbidity", "inflammation menstrual migraine"],
     "fr": ["intestin irritable migraine", "microbiote migraine femme", "thyroïde migraine",
            "obésité migraine", "risque cardiovasculaire migraine"]},
    {"id": 18, "slug": "adolescentes", "title": "Adolescentes et jeunes filles",
     "en": ["adolescent menstrual migraine", "pediatric menstrual migraine treatment",
            "menarche migraine girls", "school absenteeism menstrual migraine",
            "adolescent migraine hormonal contraception", "pediatric cyclic migraine prophylaxis",
            "young women migraine disability", "menstrual migraine adolescent guidelines"],
     "fr": ["migraine adolescente menstruelle", "migraine puberté fille",
            "ménarche migraine", "migraine scolaire adolescente", "traitement migraine adolescente"]},
    {"id": 19, "slug": "femmes-agees", "title": "Femmes âgées, polymédication et équité",
     "en": ["older women migraine treatment", "migraine elderly polypharmacy",
            "postmenopausal migraine cardiovascular", "migraine health equity women",
            "older women headache prevalence", "migraine frailty women",
            "sex differences migraine care", "aging migraine treatment safety"],
     "fr": ["migraine femme âgée", "migraine sujet âgé traitement", "polymédication migraine",
            "inégalités migraine femme", "migraine après ménopause"]},
    {"id": 20, "slug": "psycho-comportemental", "title": "Thérapies comportementales et psychologiques",
     "en": ["cognitive behavioral therapy menstrual migraine", "biofeedback menstrual migraine",
            "relaxation training catamenial migraine", "mindfulness migraine women",
            "psychoeducation menstrual migraine", "sleep hygiene migraine women",
            "CBT headache randomized trial", "behavioral treatment hormonal migraine"],
     "fr": ["thérapie cognitivo-comportementale migraine", "biofeedback migraine",
            "relaxation migraine menstruelle", "pleine conscience migraine", "éducation thérapeutique migraine"]},
    {"id": 21, "slug": "neuromodulation", "title": "Neuromodulation et dispositifs",
     "en": ["transcranial magnetic stimulation menstrual migraine", "tDCS migraine women",
            "vagus nerve stimulation menstrual migraine", "occipital nerve stimulation headache",
            "Cefaly migraine menstrual", "gammaCore migraine women",
            "external vagus stimulation migraine trial", "noninvasive neuromodulation hormonal migraine"],
     "fr": ["stimulation magnétique transcranienne migraine", "neurostimulation migraine femme",
            "stimulation vagale migraine", "Cefaly migraine règles", "tDCS migraine"]},
    {"id": 22, "slug": "acupuncture-manuel", "title": "Acupuncture, kinésithérapie et thérapies manuelles",
     "en": ["acupuncture menstrual migraine", "dry needling migraine women",
            "massage therapy migraine women", "physiotherapy headache women",
            "chiropractic migraine evidence", "osteopathy migraine trial",
            "acupuncture catamenial migraine", "manual therapy hormonal headache"],
     "fr": ["acupuncture migraine menstruelle", "kinésithérapie migraine",
            "massage migraine femme", "ostéopathie migraine", "chiropraxie migraine"]},
    {"id": 23, "slug": "exercice-mode-de-vie", "title": "Activité physique et mode de vie",
     "en": ["aerobic exercise menstrual migraine", "yoga migraine women",
            "weight loss migraine women", "hydration migraine prevention",
            "physical activity migraine women", "exercise hormonal migraine prevention",
            "lifestyle intervention menstrual migraine", "walking migraine women trial"],
     "fr": ["activité physique migraine menstruelle", "yoga migraine femme",
            "perte de poids migraine", "hydratation migraine", "exercice migraine hormonale"]},
    {"id": 24, "slug": "alimentation-complements", "title": "Alimentation et compléments",
     "en": ["magnesium menstrual migraine", "riboflavin migraine women",
            "CoQ10 menstrual migraine", "melatonin migraine women",
            "feverfew menstrual migraine", "butterbur migraine safety",
            "ketogenic diet migraine women", "caffeine menstrual migraine"],
     "fr": ["magnésium migraine menstruelle", "riboflavine migraine",
            "coenzyme Q10 migraine", "mélatonine migraine", "régime cétogène migraine"]},
    {"id": 25, "slug": "neurosteroides", "title": "Neurostéroïdes et mécanismes hormonaux",
     "en": ["allopregnanolone migraine", "progesterone neurosteroid headache",
            "oxytocin migraine women", "prolactin migraine attack",
            "endocannabinoid menstrual migraine", "neurosteroid pain modulation women",
            "estrogen neuroinflammation migraine", "sex hormone pain threshold migraine"],
     "fr": ["alloprégnanolone migraine", "neurostéroïde céphalée", "ocytocine migraine",
            "prolactine migraine", "endocannabinoïde migraine"]},
    {"id": 26, "slug": "aura-formes-rares", "title": "Aura et formes rares",
     "en": ["menstrual migraine with aura", "vestibular migraine menstrual cycle",
            "hemiplegic migraine menstruation", "retinal migraine women",
            "status migrainosus hormonal", "menstrual aura stroke risk",
            "migraine aura sex differences", "catamenial epilepsy migraine"],
     "fr": ["migraine avec aura menstruelle", "migraine vestibulaire cycle",
            "migraine hémiplégique règles", "aura migraine risque AVC", "état de mal migraineux hormonal"]},
    {"id": 27, "slug": "recommandations", "title": "Recommandations et classifications",
     "en": ["menstrual migraine guideline", "IHS menstrual migraine classification",
            "AHS menstrual migraine consensus", "EHF migraine women recommendations",
            "NICE migraine menstrual women", "HAS migraine menstruelle recommandations",
            "EMA migraine women guideline", "FDA menstrual migraine drug label"],
     "fr": ["recommandation migraine menstruelle", "HAS migraine femme",
            "classification migraine cataméniale", "guideline migraine hormonale", "consensus migraine menstruelle"]},
    {"id": 28, "slug": "epidemiologie-fardeau", "title": "Épidémiologie et fardeau",
     "en": ["global burden menstrual migraine", "prevalence migraine women France",
            "migraine disability women hormonal", "cost migraine women productivity",
            "DALY migraine menstrual", "sex ratio migraine epidemiology",
            "menstrual migraine workplace", "migraine burden France women"],
     "fr": ["épidémiologie migraine menstruelle", "prévalence migraine France femme",
            "fardeau migraine femme", "coût migraine menstruelle", "handicap migraine règles"]},
    {"id": 29, "slug": "donnees-francaises", "title": "Cohortes et données françaises",
     "en": ["Open Medic migraine France", "SNDS migraine women",
            "eDOL CephaMig migraine", "MIG-ESND migraine cohort",
            "ComPaRe migraine", "E3N migraine women",
            "Constances migraine", "NutriNet migraine women"],
     "fr": ["Open Medic migraine", "SNDS migraine femme", "eDOL CephaMig",
            "MIG-ESND migraine", "cohorte française migraine"]},
    {"id": 30, "slug": "parcours-soins", "title": "Parcours de soins et inégalités",
     "en": ["migraine primary care women France", "emergency department menstrual migraine",
            "neurologist referral migraine women", "telemedicine migraine women",
            "rural migraine care women", "social determinants migraine women",
            "care pathway migraine France", "gender bias migraine diagnosis"],
     "fr": ["parcours de soins migraine", "médecin généraliste migraine femme",
            "urgences migraine", "télémédecine migraine", "inégalités de soins migraine"]},
    {"id": 31, "slug": "essais-pipeline", "title": "Essais cliniques et pipeline thérapeutique",
     "en": ["LUNA atogepant menstrual migraine", "MOSAIC atogepant migraine",
            "PACAP migraine trial", "amylin migraine trial",
            "novel CGRP migraine drug 2026", "menstrual migraine phase 3 trial",
            "gepant pipeline migraine women", "new acute migraine drug"],
     "fr": ["essai clinique migraine menstruelle", "LUNA atogépant migraine",
            "MOSAIC migraine", "nouveau traitement migraine", "pipeline migraineux"]},
    {"id": 32, "slug": "donnees-reelles", "title": "Données réelles, observance et sécurité",
     "en": ["real-world anti-CGRP menstrual migraine", "gepant adherence women",
            "migraine treatment persistence women", "post-marketing migraine women safety",
            "migraine registry hormonal", "anti-CGRP switching menstrual migraine",
            "real-world atogepant women", "long-term safety menstrual migraine treatment"],
     "fr": ["données réelles migraine menstruelle", "observance traitement migraine",
            "persistance anti-CGRP", "registre migraine femme", "pharmacovigilance migraine"]},
    {"id": 33, "slug": "sante-digitale", "title": "Santé numérique, applications et capteurs",
     "en": ["migraine app menstrual cycle", "wearable migraine prediction women",
            "digital headache diary menstrual", "remote monitoring migraine women",
            "digital therapeutics migraine", "smartphone migraine hormonal tracking",
            "sensor menstrual migraine", "patient-reported outcome menstrual migraine"],
     "fr": ["application migraine cycle", "montre connectée migraine", "agenda migraine numérique",
            "télésuivi migraine", "thérapie numérique migraine"]},
    {"id": 34, "slug": "ia-recherche", "title": "IA, apprentissage automatique et recherche",
     "en": ["machine learning menstrual migraine", "artificial intelligence migraine diagnosis",
            "large language model systematic review migraine", "NLP migraine literature",
            "AI agent systematic review automation", "deep learning migraine EEG",
            "prediction model migraine women", "chatbot migraine patient information"],
     "fr": ["intelligence artificielle migraine", "apprentissage automatique migraine",
            "modèle de langage revue systématique", "agent IA recherche", "prédiction migraine IA"]},
    {"id": 35, "slug": "methodes-synthese", "title": "Méthodes de synthèse et qualité des preuves",
     "en": ["PRISMA 2020 systematic review migraine", "PRISMA-S search reporting",
            "GRADE evidence migraine women", "RoB 2 randomized trial migraine",
            "ROBINS-I observational migraine", "living systematic review migraine",
            "network meta-analysis migraine treatments", "reproducible systematic review search"],
     "fr": ["PRISMA revue systématique migraine", "GRADE migraine", "risque de biais migraine",
            "revue systématique vivante migraine", "méta-analyse en réseau migraine"]},
    {"id": 36, "slug": "open-science-api", "title": "Science ouverte, licences et API 2026",
     "en": ["Europe PMC text mining license", "Unpaywall API open access",
            "CORE API full text", "OpenAlex API 2026 changes",
            "Crossref metadata API", "PubMed E-utilities 2026",
            "Semantic Scholar API rate limit", "open access text mining license"],
     "fr": ["Europe PMC texte intégral licence", "Unpaywall accès ouvert", "API CORE texte intégral",
            "OpenAlex API", "science ouverte migraine"]},
    {"id": 37, "slug": "financement-politique", "title": "Financement et politique de recherche en France",
     "en": ["PHRC migraine France", "PREPS migraine France",
            "APICIL migraine research", "Fondation Avenir migraine",
            "SFETD migraine research prize", "ANR migraine women France",
            "Inserm migraine menstrual", "HAS migraine women policy"],
     "fr": ["financement recherche migraine", "PHRC migraine", "APICIL migraine",
            "Fondation Avenir migraine", "prix SFETD migraine"]},
    {"id": 38, "slug": "associations-sante-femmes", "title": "Associations, patientes et santé des femmes",
     "en": ["patient association migraine France", "patient engagement migraine research",
            "health literacy menstrual migraine", "women health policy migraine",
            "menstrual health stigma migraine", "shared decision making migraine women",
            "patient preference migraine treatment", "migraine advocacy women"],
     "fr": ["association patients migraine", "participation patiente migraine",
            "santé des femmes migraine", "décision partagée migraine", "stigmatisation migraine"]},
    {"id": 39, "slug": "sujets-oublies", "title": "Sujets possibly oubliés et déterminants environnementaux",
     "en": ["air pollution migraine headache", "climate change migraine",
            "heat migraine women", "occupational migraine women",
            "night shift migraine women", "military women migraine",
            "transgender hormone migraine", "LGBTQ migraine care"],
     "fr": ["pollution migraine", "chaleur migraine", "travail de nuit migraine",
            "sport migraine femme", "personnes transgenres migraine"]},
    {"id": 40, "slug": "sota-decembre-2026", "title": "SOTA décembre 2026 et horizon 2027",
     "en": ["menstrual migraine 2026", "migraine women 2026 trial",
            "migraine FDA approval 2026", "migraine EMA approval 2026",
            "headache conference 2026 migraine", "migraine guideline update 2026",
            "CGRP 2026 migraine women", "breakthrough migraine treatment 2026"],
     "fr": ["migraine 2026", "actualité migraine décembre 2026", "nouveauté migraine 2026",
            "congrès migraine 2026", "recommandations migraine 2026"]},
]

ASPECTS = [
    "systematic review", "meta-analysis", "randomized controlled trial", "cohort study",
    "case-control study", "clinical guideline", "pathophysiology", "treatment",
    "prevention", "diagnosis", "biomarkers", "real-world evidence", "safety",
    "efficacy", "mechanism", "narrative review", "prospective study", "women",
    "hormonal factors", "2025", "2026", "long-term outcomes", "comparative effectiveness",
    "patient outcomes", "risk factors", "management", "therapeutic target", "burden",
]
TRIAL_ASPECTS = [
    "trial", "randomized", "phase 3", "prevention", "acute treatment",
    "quality of life", "safety", "efficacy",
]
FR_QUALIFIERS = [
    "femme", "cycle menstruel", "traitement", "prévention", "mécanisme",
    "recommandations", "épidémiologie", "cohorte", "efficacité", "sécurité",
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(text: str) -> str:
    return " ".join(str(text or "").split())


def build_plan() -> list[dict]:
    """Construit exactement 2000 recherches uniques (40 lots de 50)."""
    plan: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for theme in THEMES:
        batch = theme["id"]
        en = theme["en"]
        fr = theme["fr"]
        for source, count in ALLOCATION:
            made = 0
            attempt = 0
            while made < count:
                idx = attempt
                attempt += 1
                if source in ("pubmed", "europepmc"):
                    phrase = en[idx % len(en)]
                    aspect = ASPECTS[(idx + batch * 3 + (0 if source == "pubmed" else 7)) % len(ASPECTS)]
                    suffix = ""
                    if idx % 3 == 2:
                        suffix = " AND 2024:2026[dp]" if source == "pubmed" else " AND FIRST_PDATE:[2024-01-01 TO 2026-12-31]"
                    query = f'("{phrase}") AND ({aspect}){suffix}'
                elif source == "crossref":
                    phrase = en[idx % len(en)]
                    aspect = ASPECTS[(idx * 2 + batch + 5) % len(ASPECTS)]
                    query = f"{phrase} {aspect}"
                elif source == "ctgov":
                    phrase = en[idx % len(en)]
                    aspect = TRIAL_ASPECTS[(idx + batch) % len(TRIAL_ASPECTS)]
                    query = f"{phrase} {aspect}"
                elif source == "hal":
                    term = fr[idx % len(fr)]
                    qual = FR_QUALIFIERS[(idx + batch) % len(FR_QUALIFIERS)]
                    query = f"migraine AND ({term}) AND ({qual})"
                else:  # theses.fr
                    term = fr[idx % len(fr)]
                    qual = FR_QUALIFIERS[(idx * 2 + batch + 3) % len(FR_QUALIFIERS)]
                    query = f"migraine AND ({term}) AND ({qual})"
                if attempt > count * 30:
                    # Repli déterministe si collisions : ajoute un qualificatif de thème.
                    query = f"{query} AND {theme['slug'].replace('-', ' ')}"
                key = (source, _clean(query).lower())
                if key in seen:
                    continue
                seen.add(key)
                made += 1
                plan.append({
                    "num": len(plan) + 1,
                    "batch": batch,
                    "theme": theme["title"],
                    "source": source,
                    "query": _clean(query),
                })
    if len(plan) != 2000:
        raise RuntimeError(f"plan incomplet : {len(plan)} recherches")
    return plan


def _request_json(url: str, timeout: float = 25.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _search(item: dict) -> dict:
    source = item["source"]
    query = item["query"]
    url = ""
    if source == "pubmed":
        params = urllib.parse.urlencode({
            "db": "pubmed", "retmode": "json", "retmax": "5", "term": query, "sort": "relevance",
            "tool": "migraine-research-swarm",
        })
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + params
    elif source == "europepmc":
        params = urllib.parse.urlencode({
            "query": query, "format": "json", "pageSize": "3", "resultType": "lite",
            "sort": "P_PDATE_D desc",
        })
        url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + params
    elif source == "crossref":
        params = urllib.parse.urlencode({
            "query": query, "rows": "3", "select": "DOI,title,issued,container-title,URL",
            "filter": "type:journal-article,from-pub-date:2024-01-01", "sort": "relevance",
        })
        url = "https://api.crossref.org/works?" + params
    elif source == "ctgov":
        params = urllib.parse.urlencode({
            "query.term": query, "pageSize": "3", "countTotal": "true",
            "fields": "NCTId,BriefTitle,LastUpdatePostDate,OverallStatus",
        })
        url = "https://clinicaltrials.gov/api/v2/studies?" + params
    elif source == "hal":
        params = urllib.parse.urlencode({
            "q": query, "rows": "3", "fl": "title_s,uri_s,halId_s,producedDateY_i",
            "wt": "json", "sort": "producedDateY_i desc",
        })
        url = "https://api.archives-ouvertes.fr/search/?" + params
    else:
        params = urllib.parse.urlencode({
            "q": query, "nombre": "3", "debut": "0", "tri": "dateDesc",
        })
        url = "https://theses.fr/api/v1/theses/recherche/?" + params
    started = time.time()
    outcome = {
        "source": source, "query": query, "url": url, "searched_at": _utc_now(),
        "ok": False, "hit_count": None, "results": [], "error": "",
    }
    last_error = ""
    for attempt in range(3):
        try:
            data = _request_json(url)
            hits = 0
            results: list[dict] = []
            if source == "pubmed":
                body = data.get("esearchresult") or {}
                hits = int(body.get("count") or 0)
                for pmid in body.get("idlist") or []:
                    results.append({
                        "title": "", "id": str(pmid),
                        "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    })
            elif source == "europepmc":
                hits = int(data.get("hitCount") or 0)
                for row in (data.get("resultList") or {}).get("result") or []:
                    results.append({
                        "title": _clean(row.get("title")),
                        "id": str(row.get("pmid") or row.get("id") or ""),
                        "doi": str(row.get("doi") or ""),
                        "date": str(row.get("firstPublicationDate") or ""),
                        "url": f"https://pubmed.ncbi.nlm.nih.gov/{row.get('pmid')}/" if row.get("pmid") else (f"https://doi.org/{row.get('doi')}" if row.get("doi") else ""),
                    })
            elif source == "crossref":
                msg = data.get("message") or {}
                hits = int(msg.get("total-results") or 0)
                for row in msg.get("items") or []:
                    title = _clean((row.get("title") or [""])[0])
                    doi = str(row.get("DOI") or "")
                    date = ""
                    issued = ((row.get("issued") or {}).get("date-parts") or [[None]])[0]
                    if issued and issued[0]:
                        date = str(issued[0])
                    results.append({
                        "title": title, "id": doi, "doi": doi, "date": date,
                        "url": str(row.get("URL") or (f"https://doi.org/{doi}" if doi else "")),
                    })
            elif source == "ctgov":
                hits = int(data.get("totalCount") or 0)
                for row in data.get("studies") or []:
                    proto = row.get("protocolSection") or {}
                    ident = proto.get("identificationModule") or {}
                    nct = str(ident.get("nctId") or "")
                    results.append({
                        "title": _clean(ident.get("briefTitle")),
                        "id": nct, "date": str(row.get("lastUpdatePostDate") or ""),
                        "url": f"https://clinicaltrials.gov/study/{nct}" if nct else "",
                    })
            elif source == "hal":
                resp = data.get("response") or {}
                hits = int(resp.get("numFound") or 0)
                for row in resp.get("docs") or []:
                    results.append({
                        "title": _clean((row.get("title_s") or [""])[0]),
                        "id": str(row.get("halId_s") or ""),
                        "date": str((row.get("producedDateY_i") or "")),
                        "url": str(row.get("uri_s") or ""),
                    })
            else:
                hits = int(data.get("totalHits") or 0)
                for row in data.get("theses") or []:
                    ident = str(row.get("id") or row.get("nnt") or "")
                    results.append({
                        "title": _clean(row.get("titrePrincipal") or ""),
                        "id": ident, "date": str(row.get("dateSoutenance") or ""),
                        "url": f"https://theses.fr/{ident}" if ident else "",
                    })
            outcome.update({
                "ok": True, "hit_count": hits, "results": results[:3],
                "duration_ms": int((time.time() - started) * 1000),
            })
            return outcome
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < 2:
                is_429 = isinstance(exc, urllib.error.HTTPError) and exc.code == 429
                time.sleep((8.0 + attempt * 10.0) if is_429 else (1.0 + attempt * 1.5))
    outcome.update({"error": last_error[:300], "duration_ms": int((time.time() - started) * 1000)})
    return outcome


def _run_source_batch(items: list[dict], workers: int, min_interval: float) -> list[dict]:
    lock = threading.Lock()
    next_at = [0.0]

    def task(item: dict) -> dict:
        with lock:
            now = time.time()
            wait = max(0.0, next_at[0] - now)
            next_at[0] = max(now, next_at[0]) + min_interval
        if wait:
            time.sleep(wait)
        result = _search(item)
        result.update({k: item[k] for k in ("num", "batch", "theme")})
        return result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(task, items))


def _load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _append_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_batch(batch_number: int) -> dict:
    plan = build_plan()
    existing = _load_jsonl(LOG_PATH)
    done = set(effective_research_map(existing))
    batch_plan = [
        item for item in plan
        if item["batch"] == batch_number
        and (item["source"], normalize_query(item["query"])) not in done
    ]
    by_source: dict[str, list[dict]] = {}
    for item in batch_plan:
        by_source.setdefault(item["source"], []).append(item)
    settings = {
        "pubmed": (3, 0.36),
        "europepmc": (3, 0.25),
        "crossref": (1, 1.2),
        "ctgov": (3, 0.15),
        "hal": (2, 0.12),
        "theses": (2, 0.12),
    }
    results: list[dict] = []
    threads: list[threading.Thread] = []
    source_results: dict[str, list[dict]] = {}
    result_lock = threading.Lock()

    def run_source(source: str, items: list[dict]) -> None:
        workers, interval = settings[source]
        rows = _run_source_batch(items, workers, interval)
        with result_lock:
            source_results[source] = rows

    for source, items in by_source.items():
        thread = threading.Thread(target=run_source, args=(source, items), daemon=True)
        thread.start()
        threads.append(thread)
    for thread in threads:
        thread.join()
    for rows in source_results.values():
        results.extend(rows)
    results.sort(key=lambda row: row.get("num") or 0)
    _append_jsonl(LOG_PATH, results)
    ok = sum(1 for row in results if row.get("ok"))
    errors = len(results) - ok
    total_hits = sum(int(row.get("hit_count") or 0) for row in results if row.get("ok"))
    by_src: dict[str, int] = {}
    for row in results:
        by_src[row["source"]] = by_src.get(row["source"], 0) + 1
    relevant_words = (
        "migraine", "headache", "cephal", "menstru", "hormon", "estrogen", "oestrogen",
        "progester", "cgrp", "gepant", "triptan", "endometri", "dysmen", "contracept",
        "menopaus", "pregnan", "cycle", "douleur", "pain", "femme", "women",
    )
    top = []
    seen_hits: set[str] = set()
    for row in results:
        for hit in row.get("results") or []:
            title = str(hit.get("title") or "")
            lowered = title.lower()
            hit_key = str(hit.get("url") or lowered).strip().lower()
            if not title or lowered.startswith(("reviewer #", "review for")):
                continue
            if hit_key in seen_hits:
                continue
            if not any(word in lowered for word in relevant_words):
                continue
            seen_hits.add(hit_key)
            if hit.get("title"):
                top.append({
                    "title": hit["title"],
                    "date": str(hit.get("date") or ""),
                    "source": row["source"],
                    "url": hit.get("url") or "",
                    "query": row["query"],
                })
    top.sort(key=lambda item: item["date"], reverse=True)
    summary = {
        "batch": batch_number,
        "theme": next((t["title"] for t in THEMES if t["id"] == batch_number), ""),
        "requested": len(batch_plan),
        "done_now": len(results),
        "ok": ok,
        "errors": errors,
        "total_hits": total_hits,
        "by_source": by_src,
        "top_recent": top[:8],
        "error_samples": [
            {"source": r["source"], "query": r["query"], "error": r.get("error")}
            for r in results if not r.get("ok")
        ][:5],
        "total_logged": len(existing) + len(results),
        "finished_at": _utc_now(),
    }
    _append_jsonl(CHECKPOINT_PATH, [summary])
    _append_report_checkpoint(summary)
    return summary


def _append_report_checkpoint(summary: dict) -> None:
    if not REPORT_PATH.is_file():
        REPORT_PATH.write_text(
            "# Campagne de recherches internet — 18 décembre 2026\n\n",
            encoding="utf-8", newline="\n",
        )
    marker = f"## Point {summary['batch']} / {TOTAL_BATCHES}"
    text = REPORT_PATH.read_text(encoding="utf-8")
    if marker in text:
        return
    lines = [
        marker + f" — {summary.get('theme') or ''}",
        "",
        (
            f"- {summary.get('done_now', 0)} recherches planifiées : {summary.get('ok', 0)} réussies, "
            f"{summary.get('errors', 0)} erreur(s) temporaire(s) à rejouer ; "
            f"cumul : {int(summary.get('batch') or 0) * BATCH_SIZE} recherches."
        ),
        "- Sources : " + ", ".join(
            f"{source} {count}" for source, count in sorted((summary.get("by_source") or {}).items())
        ) + ".",
    ]
    for item in (summary.get("top_recent") or [])[:4]:
        lines.append(
            f"- Piste récente ({item.get('source')}, {item.get('date') or 'date n.c.'}) : "
            f"{item.get('title')} — {item.get('url')}"
        )
    if summary.get("errors"):
        lines.append(
            "- Erreurs : " + " ; ".join(
                f"{err.get('source')} ({err.get('error')})"
                for err in (summary.get("error_samples") or [])
            )
        )
    lines.append(
        "- Action : recherches journalisées et dédupliquées ; pistes versées au rapport et à la mémoire."
    )
    lines.append("")
    with REPORT_PATH.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


def retry_errors(limit: int = 50) -> dict:
    """Rejoue les recherches en erreur (même source, même requête) et journalise le succès."""
    plan = build_plan()
    by_key = {
        (str(item["source"]).strip().lower(), normalize_query(item["query"])): item for item in plan
    }
    existing = _load_jsonl(LOG_PATH)
    failed = [row for row in effective_research_map(existing).values() if not row.get("ok")]
    retried = 0
    recovered = 0
    for row in failed[:limit]:
        key = (str(row.get("source") or "").strip().lower(), normalize_query(row.get("query")))
        item = by_key.get(key)
        if not item:
            continue
        retried += 1
        result = _search(item)
        result.update({k: item[k] for k in ("num", "batch", "theme")})
        result["retry_of"] = row.get("searched_at")
        _append_jsonl(LOG_PATH, [result])
        if result.get("ok"):
            recovered += 1
        time.sleep(0.5)
    return {"retried": retried, "recovered": recovered, "failed_before": len(failed)}


def status() -> dict:
    plan = build_plan()
    existing = _load_jsonl(LOG_PATH)
    latest = effective_research_map(existing)
    planned = {
        (str(item["source"]).strip().lower(), normalize_query(item["query"])) for item in plan
    }
    covered = sum(1 for key in planned if key in latest and latest[key].get("ok"))
    attempted = len(planned & set(latest))
    verification = [row for row in latest.values() if str(row.get("batch")) == "verif"]
    plan_batches = sorted({
        int(row.get("batch") or 0) for row in latest.values()
        if str(row.get("batch") or "").isdigit()
    })
    return {
        "plan_total": len(plan),
        "unique_done": covered,
        "unique_attempted": attempted,
        "logged": len(existing),
        "effective_total": len(latest),
        "effective_ok": sum(1 for row in latest.values() if row.get("ok")),
        "effective_errors": sum(1 for row in latest.values() if not row.get("ok")),
        "verification_searches": len(verification),
        "errors_raw_retries": sum(1 for row in existing if not row.get("ok")),
        "batches_done": plan_batches,
    }


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "plan":
        plan = build_plan()
        print(json.dumps({"total": len(plan), "batches": TOTAL_BATCHES, "batch_size": BATCH_SIZE,
                          "first": plan[0], "last": plan[-1]}, ensure_ascii=False, indent=2))
        return 0
    if len(argv) >= 2 and argv[1] == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=2))
        return 0
    if len(argv) >= 3 and argv[1] == "batch":
        summary = run_batch(int(argv[2]))
        compact = {k: summary.get(k) for k in (
            "batch", "theme", "done_now", "ok", "errors", "by_source", "total_logged"
        )}
        compact["top_recent"] = [
            {"date": item.get("date"), "source": item.get("source"), "title": item.get("title"),
             "url": item.get("url")}
            for item in (summary.get("top_recent") or [])[:4]
        ]
        compact["error_samples"] = summary.get("error_samples") or []
        print(json.dumps(compact, ensure_ascii=False, indent=2))
        return 0
    if len(argv) >= 2 and argv[1] == "retry-errors":
        print(json.dumps(retry_errors(int(argv[2]) if len(argv) >= 3 else 50), ensure_ascii=False, indent=2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
