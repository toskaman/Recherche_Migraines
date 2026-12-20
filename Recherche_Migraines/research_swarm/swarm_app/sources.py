"""Connecteurs vers les sources publiques : PubMed, ClinicalTrials.gov, OpenAlex, Europe PMC."""
from __future__ import annotations

import hashlib
import re
from urllib.parse import quote

from . import config
from .parsers import (
    parse_ctgov_studies, parse_ctis_trials, parse_epmc_preprints, parse_ictrp_html,
    parse_ictrp_trials, parse_openalex_works, parse_pubmed_xml, strip_markup,
)


class SourceError(Exception):
    """Erreur de récupération ou de format d'une source."""


def _ncbi_identity_params(extra: dict | None = None) -> dict:
    """Paramètres d'identité NCBI : outil, e-mail réel si configuré, clé optionnelle."""
    params = dict(extra or {})
    params["tool"] = config.APP_NAME
    if config.CONTACT_EMAIL:
        params["email"] = config.CONTACT_EMAIL
    if config.NCBI_API_KEY:
        params["api_key"] = config.NCBI_API_KEY
    return params


def search_pubmed(client, query: str, retmax: int = 15, sort: str = "relevance") -> list[dict]:
    """Recherche PubMed (esearch) puis télécharge les notices (efetch)."""
    params = _ncbi_identity_params(
        {"db": "pubmed", "term": query, "retmax": str(max(1, retmax)), "retmode": "json"}
    )
    if sort:
        params["sort"] = sort
    data = client.get_json(f"{config.PUBMED_BASE}/esearch.fcgi", params)
    ids = (data.get("esearchresult") or {}).get("idlist") or []
    if not ids:
        return []
    records: list[dict] = []
    for start in range(0, len(ids), 100):
        batch = ids[start:start + 100]
        xml = client.get_text(
            f"{config.PUBMED_BASE}/efetch.fcgi",
            _ncbi_identity_params({"db": "pubmed", "id": ",".join(batch), "retmode": "xml"}),
        )
        try:
            records.extend(parse_pubmed_xml(xml))
        except Exception as exc:  # XML invalide ou réponse inattendue
            raise SourceError(f"XML PubMed invalide : {exc}") from exc
    if not records:
        raise SourceError("PubMed n'a renvoyé aucune notice exploitable")
    return records


def search_ctgov(client, query: str, page_size: int = 50) -> list[dict]:
    """Recherche les essais cliniques sur ClinicalTrials.gov (API v2)."""
    params = {"query.term": query, "pageSize": str(max(1, min(int(page_size), 200))), "countTotal": "true"}
    data = client.get_json(config.CTGOV_URL, params)
    return parse_ctgov_studies(data)


def search_openalex(client, query: str, per_page: int = 15) -> list[dict]:
    """Recherche les articles les plus cités sur OpenAlex."""
    params = _polite_params({
        "search": query,
        "per-page": str(max(1, min(int(per_page), 200))),
        "sort": "cited_by_count:desc",
    })
    data = client.get_json(config.OPENALEX_URL, params)
    return parse_openalex_works(data)


def search_ctgov_france(client, condition: str | None = None, page_size: int = 100, active_only: bool = True) -> list[dict]:
    """Recherche les essais migraine actifs avec au moins un site en France (tous sujets)."""
    params = {
        "query.cond": condition or config.FRANCE_WATCH_CONDITION,
        "query.locn": "France",
        "pageSize": str(max(1, min(int(page_size), 200))),
        "countTotal": "true",
    }
    if active_only:
        params["filter.overallStatus"] = config.FRANCE_WATCH_STATUSES
    data = client.get_json(config.CTGOV_URL, params)
    return parse_ctgov_studies(data)


def search_epmc_preprints(client, query: str, page_size: int = 10) -> list[dict]:
    """Recherche les préprints (medRxiv, bioRxiv, Research Square…) indexés par Europe PMC."""
    params = {
        "query": f'("{query}") AND SRC:PPR',
        "format": "json",
        "pageSize": str(max(1, min(int(page_size), 100))),
        "resultType": "core",
    }
    data = client.get_json(f"{config.EPMC_BASE}/search", params)
    return parse_epmc_preprints(data)


def search_ctis(client, query: str, page_size: int = config.CTIS_PAGE_SIZE) -> list[dict]:
    """Recherche les essais européens dans CTIS (API publique, requête POST JSON)."""
    if not hasattr(client, "post_json"):
        raise SourceError("Client sans POST JSON pour CTIS")
    payload = {
        "pagination": {"page": 1, "size": max(1, min(int(page_size), 100))},
        "searchCriteria": {"containAll": query},
    }
    data = client.post_json(config.CTIS_SEARCH_URL, payload)
    return parse_ctis_trials(data)


def search_ictrp(client, query: str, page_size: int = config.ICTRP_PAGE_SIZE) -> list[dict]:
    """Recherche les essais internationaux via le portail OMS ICTRP."""
    if hasattr(client, "ictrp_search"):
        html_text = client.ictrp_search(query)
        return parse_ictrp_html(html_text)[: max(1, int(page_size))]
    params = {"query": query, "limit": max(1, min(int(page_size), 100))}
    data = client.get_json(config.ICTRP_SEARCH_URL, params)
    return parse_ictrp_trials(data)


def _polite_params(extra: dict | None = None) -> dict:
    params = dict(extra or {})
    if config.CONTACT_EMAIL:
        params["mailto"] = config.CONTACT_EMAIL
    return params


def fetch_openalex_works_by_dois(client, dois, batch_size: int | None = None) -> list[dict]:
    """Lit les champs de rétractation OpenAlex pour une liste de DOI (travaux retirés inclus)."""
    unique: list[str] = []
    for doi in dois or []:
        value = str(doi or "").strip()
        if value and value not in unique:
            unique.append(value)
    size = max(1, int(batch_size or config.RETRACTION_OPENALEX_BATCH_SIZE))
    records: list[dict] = []
    for start in range(0, len(unique), size):
        chunk = unique[start:start + size]
        params = _polite_params({
            "filter": "doi:" + "|".join(chunk),
            "include_pulled": "true",
            "per-page": str(len(chunk)),
            "select": config.OPENALEX_RETRACTION_SELECT,
        })
        data = client.get_json(config.OPENALEX_URL, params)
        if not isinstance(data, dict):
            raise SourceError("réponse OpenAlex inattendue")
        results = data.get("results")
        if not isinstance(results, list):
            raise SourceError("réponse OpenAlex sans liste de résultats")
        records.extend(item for item in results if isinstance(item, dict))
    return records


def fetch_crossref_work(client, doi: str) -> dict:
    """Lit la fiche Crossref d'un DOI (champ updated-by ; update-to n'est pas exploité)."""
    value = str(doi or "").strip()
    if not value:
        raise SourceError("DOI manquant pour Crossref")
    url = config.CROSSREF_WORKS_URL + quote(value, safe="/")
    params = _polite_params()
    try:
        data = client.get_json(url, params=params, timeout=config.RETRACTION_TIMEOUT)
    except TypeError:
        data = client.get_json(url, params=params)
    if not isinstance(data, dict):
        raise SourceError("réponse Crossref inattendue")
    return data


def _open_license_details(raw_xml: str, pmcid: str) -> tuple[str, str]:
    """Vérifie une licence ouverte explicite dans tous les blocs du XML."""
    blocks = re.findall(
        r"<license\b[^>]*>.*?</license>", raw_xml or "",
        re.IGNORECASE | re.DOTALL,
    )
    if not blocks:
        raise SourceError(f"licence ouverte non explicite pour {pmcid} : récupération refusée")
    combined = "\n".join(blocks)
    plain = strip_markup(combined)
    lowered = f"{combined} {plain}".lower()
    restricted = (
        "all rights reserved",
        "tous droits reserves",
        "tous droits réservés",
        "not open access",
        "closed access",
    )
    if any(marker in lowered for marker in restricted):
        raise SourceError(f"licence ouverte non explicite pour {pmcid} : récupération refusée")
    urls = re.findall(
        r"https?://[^\s\"'<>]+", f"{combined} {plain}", re.IGNORECASE
    )
    precise_cc = None
    for raw_url in urls:
        match = re.search(
            r"creativecommons\.org/(?:licenses/(by(?:-[a-z]{2}){0,2})/(\d+\.\d+)"
            r"|publicdomain/zero/(\d+\.\d+))",
            raw_url.lower(),
        )
        if not match:
            continue
        if match.group(1):
            code = match.group(1).replace("-", " ").upper()
            precise_cc = (f"CC {code} {match.group(2)}", raw_url)
        else:
            precise_cc = (f"CC0 {match.group(3)}", raw_url)
        break
    has_generic_cc = "creativecommons.org" in lowered
    open_markers = ("open access", "cc0", "public domain", "domaine public")
    explicit_text = any(marker in lowered for marker in open_markers)
    if precise_cc is None and has_generic_cc and not explicit_text:
        raise SourceError(
            f"licence ouverte non explicite pour {pmcid} : licence Creative Commons "
            "sans version ni identifiant de licence"
        )
    if precise_cc is None and not explicit_text and not re.search(r"\bcc[- ]?by\b", lowered):
        raise SourceError(f"licence ouverte non explicite pour {pmcid} : récupération refusée")
    if precise_cc is not None:
        label, license_url = precise_cc
    elif "cc0" in lowered:
        label, license_url = "CC0", ""
    elif "public domain" in lowered or "domaine public" in lowered:
        label, license_url = "Domaine public", ""
    elif "open access" in lowered:
        label, license_url = "Open Access", ""
    else:
        label, license_url = "CC BY", ""
    if not license_url:
        for raw_url in urls:
            if "creativecommons.org" in raw_url.lower() or "openaccess" in raw_url.lower():
                license_url = raw_url
                break
    return label, license_url


def fetch_epmc_open_text(client, pmcid: str) -> dict:
    """Télécharge un texte intégral ouvert Europe PMC/PMC OA avec licence explicite.

    Retourne le texte extrait, son empreinte SHA-256, sa taille et la licence.
    Refuse les contenus sans licence ouverte explicite ou trop courts.
    """
    pmcid = re.sub(r"\s+", "", str(pmcid or "")).upper()
    if not re.fullmatch(r"PMC\d+", pmcid):
        raise SourceError(f"PMCID invalide : {pmcid or 'vide'}")
    url = f"{config.EPMC_BASE}/{pmcid}/fullTextXML"
    raw = client.get_text(url)
    if not raw or "<" not in raw:
        raise SourceError(f"Texte intégral indisponible pour {pmcid}")
    license_label, license_url = _open_license_details(raw, pmcid)
    text = strip_markup(raw)
    if len(text) < 200:
        raise SourceError(f"Texte intégral trop court pour {pmcid}")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {
        "pmcid": pmcid,
        "text": text,
        "chars": len(text),
        "sha256": digest,
        "license": license_label,
        "license_url": license_url,
        "source": "europepmc_pmc_oa",
        "source_url": url,
    }


def fetch_epmc_fulltext(client, pmcid: str) -> str:
    """Télécharge le texte intégral ouvert d'un article Europe PMC et retire le balisage XML."""
    pmcid = (pmcid or "").strip()
    if not pmcid:
        raise SourceError("PMCID manquant")
    raw = client.get_text(f"{config.EPMC_BASE}/{pmcid}/fullTextXML")
    if not raw or "<" not in raw:
        raise SourceError(f"Texte intégral indisponible pour {pmcid}")
    text = strip_markup(raw)
    if len(text) < 200:
        raise SourceError(f"Texte intégral trop court pour {pmcid}")
    return text
