"""Parseurs des réponses (PubMed XML, ClinicalTrials.gov JSON, OpenAlex JSON) et utilitaires texte."""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET


def clean_text(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def strip_markup(text: str) -> str:
    text = re.sub(r"<script.*?</script>", " ", text or "", flags=re.I | re.S)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return clean_text(text)


def _text_of(element) -> str:
    if element is None:
        return ""
    return clean_text("".join(element.itertext()))


def parse_pubmed_xml(xml_text: str) -> list[dict]:
    """Transforme une réponse efetch PubMed (XML) en liste d'articles."""
    root = ET.fromstring(xml_text)
    records = []
    for art in root.findall(".//PubmedArticle"):
        citation = art.find("MedlineCitation")
        article = citation.find("Article") if citation is not None else None
        pmid = citation.findtext("PMID") if citation is not None else None
        if not pmid or article is None:
            continue
        title = _text_of(article.find("ArticleTitle"))
        abstract_parts = []
        for part in article.findall(".//Abstract/AbstractText"):
            text = _text_of(part)
            label = part.get("Label")
            if text:
                abstract_parts.append(f"{label}: {text}" if label else text)
        journal = _text_of(article.find("Journal/Title"))
        year = None
        pubdate = article.find("Journal/JournalIssue/PubDate")
        if pubdate is not None:
            y = pubdate.findtext("Year")
            if y and y.isdigit():
                year = int(y)
            else:
                match = re.search(r"(19|20)\d{2}", pubdate.findtext("MedlineDate") or "")
                if match:
                    year = int(match.group(0))
        authors = []
        for author in article.findall(".//AuthorList/Author")[:8]:
            last = author.findtext("LastName")
            initials = author.findtext("Initials")
            collective = author.findtext("CollectiveName")
            name = f"{last} {initials or ''}".strip() if last else (collective or "")
            if name:
                authors.append(clean_text(name))
        doi = ""
        pmcid = ""
        for aid in art.findall(".//PubmedData/ArticleIdList/ArticleId"):
            kind = aid.get("IdType")
            if kind == "doi":
                doi = (aid.text or "").strip()
            elif kind == "pmc":
                pmcid = (aid.text or "").strip()
        records.append({
            "source": "pubmed",
            "source_id": str(pmid),
            "title": title,
            "abstract": " ".join(abstract_parts),
            "authors": authors,
            "journal": journal,
            "year": year,
            "doi": doi,
            "pmcid": pmcid,
            "cited_by": 0,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        })
    return records


def parse_ctgov_studies(payload: dict) -> list[dict]:
    """Transforme une réponse ClinicalTrials.gov API v2 en liste d'essais."""
    records = []
    for study in (payload or {}).get("studies", []) or []:
        protocol = study.get("protocolSection", {}) or {}
        ident = protocol.get("identificationModule", {}) or {}
        nct = ident.get("nctId")
        if not nct:
            continue
        status_mod = protocol.get("statusModule", {}) or {}
        start = (status_mod.get("startDateStruct") or {}).get("date") or ""
        year = int(start[:4]) if len(start) >= 4 and start[:4].isdigit() else None
        countries: list[str] = []
        for loc in (protocol.get("contactsLocationsModule", {}) or {}).get("locations", []) or []:
            country = loc.get("country")
            if country and country not in countries:
                countries.append(country)
        interventions: list[str] = []
        for item in (protocol.get("armsInterventionsModule", {}) or {}).get("interventions", []) or []:
            name = clean_text(item.get("name"))
            if name and name not in interventions:
                interventions.append(name)
        sponsor = ((protocol.get("sponsorCollaboratorsModule", {}) or {}).get("leadSponsor") or {}).get("name", "")
        records.append({
            "source": "ctgov",
            "source_id": nct,
            "title": clean_text(ident.get("briefTitle") or ident.get("officialTitle") or ""),
            "status": status_mod.get("overallStatus", ""),
            "year": year,
            "countries": countries,
            "interventions": interventions,
            "sponsor": clean_text(sponsor),
            "study_type": (protocol.get("designModule", {}) or {}).get("studyType", ""),
            "conditions": (protocol.get("conditionsModule", {}) or {}).get("conditions", []) or [],
            "url": f"https://clinicaltrials.gov/study/{nct}",
        })
    return records


def abstract_from_inverted_index(index) -> str:
    """Reconstruit un résumé OpenAlex à partir de son index inversé."""
    if not isinstance(index, dict):
        return ""
    positions: dict[int, str] = {}
    for word, places in index.items():
        for place in places or []:
            try:
                positions[int(place)] = word
            except (TypeError, ValueError):
                continue
    if not positions:
        return ""
    return " ".join(positions[i] for i in sorted(positions))


def parse_openalex_works(payload: dict) -> list[dict]:
    """Transforme une réponse OpenAlex en liste d'articles."""
    records = []
    for work in (payload or {}).get("results", []) or []:
        wid = (work.get("id") or "").rsplit("/", 1)[-1]
        if not wid:
            continue
        doi = (work.get("doi") or "").replace("https://doi.org/", "")
        source = ((work.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
        records.append({
            "source": "openalex",
            "source_id": wid,
            "title": clean_text(work.get("title") or work.get("display_name") or ""),
            "abstract": abstract_from_inverted_index(work.get("abstract_inverted_index")),
            "authors": [],
            "journal": source,
            "year": work.get("publication_year"),
            "doi": doi,
            "pmcid": "",
            "cited_by": int(work.get("cited_by_count") or 0),
            "url": work.get("doi") or work.get("id") or "",
        })
    return records


def parse_epmc_preprints(payload: dict) -> list[dict]:
    """Transforme une réponse de recherche Europe PMC (préprints) en liste d'articles."""
    records = []
    results = ((payload or {}).get("resultList") or {}).get("result") or []
    for item in results:
        pid = str(item.get("id") or "").strip()
        if not pid:
            continue
        authors = [clean_text(a) for a in (item.get("authorString") or "").split(",") if a.strip()][:8]
        year = None
        raw_year = str(item.get("pubYear") or "")
        if raw_year.isdigit():
            year = int(raw_year)
        records.append({
            "source": "europepmc",
            "source_id": pid,
            "title": clean_text(item.get("title") or ""),
            "abstract": strip_markup(item.get("abstractText") or ""),
            "authors": authors,
            "journal": "Preprint (Europe PMC)",
            "year": year,
            "doi": (item.get("doi") or "").strip(),
            "pmcid": "",
            "cited_by": int(item.get("citedByCount") or 0),
            "url": f"https://europepmc.org/article/PPR/{pid}",
        })
    return records


def _pick(item: dict, keys, default=""):
    for key in keys:
        value = item.get(key)
        if value not in (None, "", []):
            return value
    return default


def _names_from(value) -> list[str]:
    names: list[str] = []
    values = value if isinstance(value, list) else [value]
    for entry in values:
        if isinstance(entry, dict):
            label = _pick(entry, ("name", "title", "label", "country", "countryName", "productName"))
        else:
            label = entry
        label = clean_text(label)
        if label and label not in names:
            names.append(label)
    return names


_CTIS_STATUS = {
    1: "Under evaluation", 2: "Authorised", 3: "Authorised", 4: "Authorised",
    5: "Authorised", 6: "Halted", 7: "Suspended", 8: "Ended", 9: "Expired",
    10: "Revoked", 11: "Not authorised", 12: "Cancelled",
}


def _year_from_date(value):
    text = str(value or "").strip()
    match = re.search(r"\b(19|20)\d{2}\b", text)
    if match:
        return int(match.group(0))
    match = re.search(r"\b\d{1,2}/\d{1,2}/(\d{4})\b", text)
    return int(match.group(1)) if match else None


def parse_ctis_trials(payload) -> list[dict]:
    """Transforme une réponse de recherche CTIS (essais européens) en essais."""
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = payload.get("trials") or payload.get("data") or payload.get("content") or payload.get("results") or []
        if isinstance(rows, dict):
            rows = rows.get("trials") or rows.get("content") or rows.get("data") or []
    else:
        return []
    records: list[dict] = []
    for entry in rows or []:
        if not isinstance(entry, dict):
            continue
        item = entry.get("trial") if isinstance(entry.get("trial"), dict) else entry
        ct_number = str(_pick(item, ("ctNumber", "ct_number", "trialId", "id", "number"), "")).strip()
        if not ct_number:
            continue
        title = clean_text(str(_pick(item, ("title", "publicTitle", "public_title", "scientificTitle", "ctTitle", "shortTitle"), "")))
        conditions = _names_from(_pick(item, ("conditions", "condition", "medicalCondition", "medicalConditions"), []))
        countries = _names_from(_pick(item, ("countries", "trialCountries", "memberStates", "locations", "countriesConcerned"), []))
        countries = [re.sub(r":\d+$", "", country).strip() for country in countries]
        interventions = _names_from(_pick(item, ("interventions", "products", "activeSubstances", "medicinalProducts"), []))
        raw_date = str(_pick(item, ("startDateEU", "startDate", "decisionDateOverall", "decisionDate", "authorisationDate", "submissionDate"), ""))
        year = _year_from_date(raw_date)
        raw_status = _pick(item, ("overallStatus", "overall_status", "status", "trialStatus", "statusLabel", "ctStatus"), "")
        status = str(raw_status or "")
        if status.isdigit():
            status = _CTIS_STATUS.get(int(status), status)
        sponsor = clean_text(str(_pick(item, ("sponsor", "sponsorName", "sponsor_name"), "")))
        url = str(_pick(item, ("url", "link"), "")) or f"https://euclinicaltrials.eu/ctis-public/search?trial={ct_number}"
        records.append({
            "source": "ctis",
            "source_id": ct_number,
            "title": title,
            "status": status,
            "year": year,
            "countries": countries,
            "interventions": interventions,
            "sponsor": sponsor,
            "study_type": clean_text(str(_pick(item, ("phase", "trialPhase", "studyType"), ""))),
            "conditions": conditions,
            "url": url,
        })
    return records


def parse_ictrp_html(html_text: str) -> list[dict]:
    """Extrait les essais de la page de résultats HTML du portail OMS ICTRP."""
    records: list[dict] = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html_text or "", flags=re.I | re.S):
        match = re.search(r"Trial2\.aspx\?TrialID=([^\"'&<>\s]+)", row, re.I)
        if not match:
            continue
        trial_id = html.unescape(match.group(1)).strip()
        if not trial_id:
            continue
        title_match = re.search(
            r'<a[^>]*href=["\']Trial2\.aspx\?TrialID=[^"\']*["\'][^>]*>(.*?)</a>',
            row, flags=re.I | re.S,
        )
        title = strip_markup(title_match.group(1)) if title_match else ""
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.I | re.S)
        status = strip_markup(cells[0]) if cells else ""
        date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", row)
        year = int(date_match.group(1)[:4]) if date_match else None
        records.append({
            "source": "ictrp",
            "source_id": trial_id,
            "title": title,
            "status": status,
            "year": year,
            "countries": [],
            "interventions": [],
            "sponsor": "",
            "study_type": "",
            "conditions": [],
            "url": f"https://trialsearch.who.int/Trial2.aspx?TrialID={trial_id}",
        })
    return records


def parse_ictrp_trials(payload) -> list[dict]:
    """Transforme une réponse JSON du portail OMS ICTRP en essais."""
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = payload.get("trials") or payload.get("results") or payload.get("data") or []
        if isinstance(rows, dict):
            rows = rows.get("trials") or rows.get("content") or []
    else:
        return []
    records: list[dict] = []
    for item in rows or []:
        if not isinstance(item, dict):
            continue
        trial_id = str(_pick(item, ("trial_id", "trialId", "id", "utn", "main_id"), "")).strip()
        if not trial_id:
            continue
        raw_date = str(_pick(item, ("registration_date", "registrationDate", "date_registration", "start_date"), ""))
        year = int(raw_date[:4]) if len(raw_date) >= 4 and raw_date[:4].isdigit() else None
        records.append({
            "source": "ictrp",
            "source_id": trial_id,
            "title": clean_text(str(_pick(item, ("title", "scientific_title", "public_title", "name"), ""))),
            "status": str(_pick(item, ("recruitment_status", "recruitmentStatus", "status", "trial_status"), "")),
            "year": year,
            "countries": _names_from(_pick(item, ("countries", "country", "location_countries"), [])),
            "interventions": _names_from(_pick(item, ("interventions", "intervention"), [])),
            "sponsor": clean_text(str(_pick(item, ("sponsor", "primary_sponsor", "source_register"), ""))),
            "study_type": clean_text(str(_pick(item, ("study_type", "studyType", "phase"), ""))),
            "conditions": _names_from(_pick(item, ("conditions", "condition", "health_condition"), [])),
            "url": str(_pick(item, ("url", "record_url", "link"), "")) or f"https://trialsearch.who.int/Trial2.aspx?TrialID={trial_id}",
        })
    return records


_URL_RE = re.compile(r"https?://[^\s\)\]\|<>\"']+")


def extract_links(markdown_text: str) -> list[str]:
    """Extrait les URL uniques d'un texte markdown, dans l'ordre d'apparition."""
    seen: list[str] = []
    for match in _URL_RE.finditer(markdown_text or ""):
        url = match.group(0).rstrip(".,;:")
        while url.endswith(")") and url.count("(") < url.count(")"):
            url = url[:-1]
        if url and url not in seen:
            seen.append(url)
    return seen
