"""Configuration de l'essaim : sources, débit, chemins, requêtes par défaut."""
import os
import re
import unicodedata
from pathlib import Path

APP_NAME = "migraine-research-swarm"
VERSION = "0.17.0"
# Identité réelle configurable par variables d'environnement (jamais dans le dépôt).
CONTACT_EMAIL = os.environ.get("MIGRAINE_CONTACT_EMAIL", "").strip()
NCBI_API_KEY = os.environ.get("MIGRAINE_NCBI_API_KEY", "").strip()


def build_user_agent(contact_email=None, version=None) -> str:
    contact = str(CONTACT_EMAIL if contact_email is None else contact_email).strip()
    contact_part = f"contact: {contact}" if contact else "contact non renseigne"
    return (
        f"MigraineResearchSwarm/{version or VERSION} "
        f"({APP_NAME}; outil de recherche autonome; {contact_part})"
    )


USER_AGENT = build_user_agent()

# Sources publiques (aucune clé requise).
PUBMED_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CTGOV_URL = "https://clinicaltrials.gov/api/v2/studies"
OPENALEX_URL = "https://api.openalex.org/works"
EPMC_BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"

DEFAULT_TOPIC = "Migraine liée aux règles (menstrual migraine)"
DEFAULT_QUERIES = [
    "menstrual migraine",
    "menstrually related migraine",
    "catamenial migraine",
    "menstrual migraine treatment",
    "estrogen withdrawal migraine",
    "contraceptive migraine",
    "menopausal migraine",
]

# Périmètres de recherche : « regles » (défaut, migraine liée au cycle) ou
# « migraine » (tous les sujets migraine, sans filtre de cycle).
DEFAULT_SCOPE = "regles"
SEARCH_SCOPES = ("regles", "migraine")
SCOPE_TOPICS = {
    "regles": DEFAULT_TOPIC,
    "migraine": "Migraine (tous sujets, pas seulement liée aux règles)",
}
SCOPE_QUERIES = {
    "regles": DEFAULT_QUERIES,
    "migraine": [
        "migraine",
        "migraine treatment",
        "migraine prevention",
        "migraine diagnosis",
        "migraine guideline",
        "migraine CGRP",
        "migraine France",
    ],
}


def scope_topic(scope: str) -> str:
    """Sujet affiché du périmètre (repli sur le périmètre par défaut)."""
    return SCOPE_TOPICS.get(str(scope or DEFAULT_SCOPE), DEFAULT_TOPIC)


def queries_for_scope(scope: str) -> list[str]:
    """Requêtes par défaut du périmètre (copie pour éviter toute mutation)."""
    return list(SCOPE_QUERIES.get(str(scope or DEFAULT_SCOPE), DEFAULT_QUERIES))

# Nombre de résultats demandés par requête.
DEFAULT_MAX_PAPERS = 15
DEFAULT_MAX_TRIALS = 50
DEFAULT_MAX_PREPRINTS = 10

# Veille France : essais actifs sur la migraine avec au moins un site en France (tous sujets).
FRANCE_WATCH_CONDITION = "migraine"
FRANCE_WATCH_STATUSES = "RECRUITING,ACTIVE_NOT_RECRUITING,NOT_YET_RECRUITING,ENROLLING_BY_INVITATION"
FRANCE_WATCH_MAX = 100

# Veille ciblée des sources françaises non couvertes par les API scientifiques.
FRENCH_WATCH_MAX_ITEMS = 15
# Open Medic : une seule ressource ATC5 par millésime, limitée aux derniers millésimes.
FRENCH_WATCH_OPEN_MEDIC_YEARS = 3
# Google News RSS renvoie jusqu'à 100 éléments ; un élément pertinent peut être loin dans la liste.
GOOGLE_NEWS_FALLBACK_MAX_ITEMS = 100
FRENCH_WATCH_HAL_ROWS = 30
FRENCH_WATCH_THESES_ROWS = 30
FRENCH_WATCH_TIMEOUT = 15.0
FRENCH_WATCH_PAGE_TIMEOUT = 8.0
OPEN_MEDIC_DATASET_URL = "https://www.data.gouv.fr/api/1/datasets/open-medic-base-complete-sur-les-depenses-de-medicaments-interregimes/"
HAL_SEARCH_URL = "https://api.archives-ouvertes.fr/search/"
THESES_FR_SEARCH_URL = "https://theses.fr/api/v1/theses/recherche/"
THESES_FR_QUERY = "(titrePrincipal:(migraine) OR sujetsLibelle:(migraine))"
SFEMC_FEED_URL = "https://sfemc.fr/feed/"
SFETD_FEED_URL = "https://sfetd-douleur.org/feed/"
SFETD_FALLBACK_RSS = "https://news.google.com/rss/search?q=site:sfetd-douleur.org+migraine+OR+c%C3%A9phal%C3%A9es+OR+triptan&hl=fr&gl=FR&ceid=FR:fr"
HAS_FALLBACK_RSS = "https://news.google.com/rss/search?q=site:has-sante.fr+(migraine+OR+c%C3%A9phal%C3%A9es+OR+triptan+OR+CGRP)&hl=fr&gl=FR&ceid=FR:fr"
ANSM_FALLBACK_RSS = "https://news.google.com/rss/search?q=site:ansm.sante.fr+(migraine+OR+c%C3%A9phal%C3%A9es+OR+triptan+OR+CGRP)&hl=fr&gl=FR&ceid=FR:fr"
HAS_FEEDS = [
    ("https://www.has-sante.fr/feed/Rss2.jsp?id=p_3081452", "recommandation"),
    ("https://www.has-sante.fr/feed/Rss2.jsp?id=p_3081449", "medicament"),
    ("https://www.has-sante.fr/feed/Rss2.jsp?id=p_3081656", "actualite"),
]
ANSM_FEEDS = [
    ("https://ansm.sante.fr/rss/actualites", "actualite"),
    ("https://ansm.sante.fr/rss/informations_securite", "securite"),
]
ANSM_PAGES = [
    "https://ansm.sante.fr/actualites/",
    "https://ansm.sante.fr/informations-de-securite/",
]
HAS_PAGES = [
    "https://www.has-sante.fr/jcms/fc_2875171/fr/recherche?q=migraine",
]
SFETD_PAGES = [
    "https://sfetd-douleur.org/actualites/",
]
# Registres d'essais complémentaires (CTIS : essais européens ; ICTRP : portail OMS).
CTIS_SEARCH_URL = "https://euclinicaltrials.eu/ctis-public-api/search"
CTIS_PAGE_SIZE = 50
ICTRP_SEARCH_URL = "https://trialsearch.who.int/Default.aspx"
ICTRP_PAGE_SIZE = 50
LAVOIX_FEED_URL = "https://lavoixdesmigraineux.fr/feed/"
ENDOFRANCE_ACTUS_URL = "https://www.endofrance.org/les-actualites"
ENDOFRANCE_FALLBACK_RSS = "https://news.google.com/rss/search?q=site:endofrance.org+migraine+OR+c%C3%A9phal%C3%A9es&hl=fr&gl=FR&ceid=FR:fr"
AFC_FEED_URL = "https://associationfrancaisedescephalees.fr/feed/"
EDOL_CEPHAMIG_URL = "https://www.fondation-analgesia.org/projets-recherche-douleur-france/suivi-douleur-chronique-edol"
MIG_ESND_URL = "https://health-data-hub.fr/projets/etude-mig-esnd-parcours-de-soin-des-patients-migraineux-en-france-0"

REQUEST_TIMEOUT = 20.0
LINK_PROBE_TIMEOUT = 10.0
MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.5
RETRY_AFTER_MAX_SECONDS = 120.0
NCBI_MIN_INTERVAL_WITH_KEY = 0.12

# Intervalle minimal (secondes) entre deux requêtes vers le même hôte.
HOST_MIN_INTERVAL = {
    "eutils.ncbi.nlm.nih.gov": 0.4,
    "clinicaltrials.gov": 0.4,
    "api.openalex.org": 0.4,
    "www.ebi.ac.uk": 0.4,
    "theses.fr": 1.0,
    "api.crossref.org": 1.0,
}
DEFAULT_MIN_INTERVAL = 0.5

# Correspondance hôte HTTP -> clé de source pour les compteurs d'erreurs.
HOST_SOURCE_KEYS = {
    "eutils.ncbi.nlm.nih.gov": "pubmed",
    "clinicaltrials.gov": "ctgov",
    "api.openalex.org": "openalex",
    "ebi.ac.uk": "europepmc",
    "api.crossref.org": "crossref",
    "api.archives-ouvertes.fr": "hal",
    "theses.fr": "theses_fr",
    "data.gouv.fr": "open_medic",
    "euclinicaltrials.eu": "ctis",
    "trialsearch.who.int": "ictrp",
    "news.google.com": "google_news",
    "has-sante.fr": "has",
    "ansm.sante.fr": "ansm",
    "sfemc.fr": "sfemc",
    "sfetd-douleur.org": "sfetd",
    "lavoixdesmigraineux.fr": "lavoix",
    "endofrance.org": "endofrance",
    "associationfrancaisedescephalees.fr": "afc",
    "fondation-analgesia.org": "edol_cephamig",
    "health-data-hub.fr": "mig_esnd",
}


def source_for_host(host: str) -> str:
    """Clé de source stable à partir d'un hôte HTTP (sans préfixe www.)."""
    normalized = str(host or "").strip().lower().split(":", 1)[0]
    if normalized.startswith("www."):
        normalized = normalized[4:]
    if not normalized:
        return "inconnue"
    return HOST_SOURCE_KEYS.get(normalized, normalized)

# Durée de vie du cache HTTP (secondes) avant de redemander la source.
CACHE_TTL_SECONDS = 12 * 3600

# Statuts d'essai considérés comme actifs (après normalisation).
ACTIVE_TRIAL_STATUSES = frozenset({
    "recruiting",
    "active not recruiting",
    "not yet recruiting",
    "enrolling by invitation",
})


def normalize_status(value) -> str:
    """Normalise un statut d'essai : minuscules, sans tiret bas ni virgule."""
    return str(value or "").lower().replace("_", " ").replace(",", "").strip()


def normalize_query_key(value) -> str:
    """Clé de comparaison d'une requête : minuscules, sans accents, espaces réduits."""
    decomposed = unicodedata.normalize("NFKD", str(value or ""))
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_accents).strip().lower()

TOOL_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR_DEFAULT = TOOL_DIR.parent
DATA_DIR = TOOL_DIR / "data"
OUTPUT_DIR = TOOL_DIR / "output"
CACHE_DIR = DATA_DIR / "http_cache"
DB_PATH = DATA_DIR / "swarm.sqlite"
LOG_PATH = DATA_DIR / "logs" / "swarm.log"
CLAIMS_PATH = TOOL_DIR / "claims.json"
DEADLINES_PATH = TOOL_DIR / "appels.json"

# Gemini Neon (via BridgeNeon local) et mode continu.
NEON_PYTHON = os.environ.get("MIGRAINE_NEON_PYTHON", "Z:/Hackatons/BridgeNeon/.venv/Scripts/python.exe")
NEON_SCRIPT = os.environ.get("MIGRAINE_NEON_SCRIPT", "Z:/Hackatons/BridgeNeon/neon.py")
NEON_WORKSPACE = os.environ.get("MIGRAINE_NEON_WORKSPACE", str(TOOL_DIR.parent))
NEON_MODEL = "Neon"
NEON_THINKING_LEVEL = "Élevé"
NEON_RETRIES = 3
NEON_RETRY_DELAY_S = 5.0
NEON_TIMEOUT_S = 900
NEON_MAX_REPORT_CHARS = 50000
NEON_MAX_PROMPT_CHARS = 42000
NEON_MAX_PROPOSED_QUERIES = 5
NEON_QUERY_MIN_CHARS = 3
NEON_MAX_QUERY_CHARS = 120
PROMPT_MEGA_PATH = TOOL_DIR / "PROMPT_MEGA.md"
BENCHMARK_REFERENCE_PATH = TOOL_DIR / "BENCHMARK_OUTILS_BASES.md"
BENCHMARK_CHECKS_PATH = TOOL_DIR / "benchmark_checks.json"
BENCHMARK_REVIEWS_PATH = TOOL_DIR / "benchmark_reviews.json"
BENCHMARK_REVIEW_DEFAULT_DAYS = 30
DEEP_RESEARCH_REPORT_PATH = TOOL_DIR.parent / "RAPPORT_DEEP_RESEARCH_2027.md"
NEON_OUTPUT_DIR = OUTPUT_DIR / "neon"
NEON_LATEST_PATH = OUTPUT_DIR / "latest" / "neon_analysis.json"
WATCH_DEFAULT_INTERVAL_MINUTES = 360
WATCH_LOCK_PATH = DATA_DIR / "watch.lock"

# Sauvegarde, restauration et intégrité.
BACKUP_DIR = DATA_DIR / "backups"
BACKUP_KEEP = 14

# Santé de la veille, revue périodique et historique.
HEALTH_PATH = DOCS_DIR_DEFAULT / "etat_veille.json"
HEALTH_MAX_CYCLE_SECONDS = 1800
HEALTH_NEON_WARN_SECONDS = 1200
HEALTH_PROMPT_MARGIN_WARN = 5000
HEALTH_REPORT_MAX_AGE_HOURS = 8.0
HEALTH_QUOTA_ERROR_ALERT_THRESHOLD = 1
FRENCH_SOURCE_SILENCE_ALERT_CYCLES = 3

# Supervision de la veille planifiée.
SUPERVISION_REPORT_MAX_AGE_HOURS = 12.0
SUPERVISION_CYCLE_MAX_AGE_HOURS = 36.0
SUPERVISION_CHECKPOINT_MAX_AGE_HOURS = 24.0
SUPERVISION_BACKUP_MAX_AGE_DAYS = 7.0

# Fiches de lecture, alertes d'événements et tableau de bord.
ALERT_DEADLINE_DAYS = 7
ALERT_RETRACTION_RE = (
    r"\bretract(?:ed|ion|ions|s)?\b|\brétract(?:ation|ations|é|ée|és|ées|er)?\b"
    r"|\bwithdrawn\s+by\s+(?:the\s+)?(?:authors?|publishers?|journal|editors?)\b"
    r"|\bnotice\s+of\s+withdrawal\b|\bwithdrawal\s+notice\b"
    r"|\b(?:article|paper|study|publication|manuscript)\s+(?:has\s+been\s+|was\s+|is\s+)?withdrawn\b"
    r"|\b(?:article|publication|étude|etude)\s+retir[ée]e?\b"
)
DASHBOARD_DAYS_DEFAULT = 30

# Rétractations structurées : OpenAlex (include_pulled=true) + Crossref (updated-by).
OPENALEX_RETRACTION_SELECT = "id,doi,title,is_retracted,is_pulled,pull_notice_works"
RETRACTION_OPENALEX_BATCH_SIZE = 50
RETRACTION_CHECK_MAX_DOIS = 250
RETRACTION_TIMEOUT = 15.0
CROSSREF_WORKS_URL = "https://api.crossref.org/works/"
RETRACTION_UPDATE_TYPES = frozenset({"retraction", "withdrawal", "removal", "partial_retraction"})

# Suivi des sujets à date précise (publications, avis, décisions, cohortes).
SUIVIS_PATH = TOOL_DIR / "suivis.json"
FOLLOWUP_TIMEOUT = 15.0


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


# Cycles bornés : budget de temps par défaut (secondes), réglable par
# --budget-secondes (0 = sans limite) ou par MIGRAINE_CYCLE_BUDGET_SECONDS.
CYCLE_BUDGET_SECONDS = max(0, _env_int("MIGRAINE_CYCLE_BUDGET_SECONDS", 2400))

# Sauvegarde automatique : une archive après N cycles terminés (0 = désactivée).
AUTO_BACKUP_EVERY_CYCLES = max(0, _env_int("MIGRAINE_AUTO_BACKUP_CYCLES", 5))

# Seuil de fraîcheur commun à la veille, au rapport, au brief et à la santé.
# Réglable par variable d'environnement MIGRAINE_FRESHNESS_DAYS (jours).
FRENCH_SOURCE_FRESHNESS_DAYS = max(1, _env_int("MIGRAINE_FRESHNESS_DAYS", 365))
ACTION_STALE_CYCLES = 6
BRIEFS_DIR = OUTPUT_DIR / "briefs"

# Documents markdown dont les liens sont vérifiés.
DOCS_TO_CHECK = [
    "DOSSIER_PROJET_MIGRAINE.md",
    "KIT_DEMARRAGE_MIGRAINE.md",
    "PRIX_FINANCEMENT_MIGRAINE.md",
    "RECHERCHE_APPROFONDIE_MIGRAINE.md",
]
