"""Identité des preuves : clés stables, liens entre versions et fusions à valider.

Les publications sont rapprochées par DOI, PMID, PMCID ou titre normalisé ;
les essais par numéro NCT ou titre. Les rapprochements automatiques sont
tracés dans `evidence_links` ; les titres seulement proches deviennent des
candidats de fusion à valider dans `merge_candidates`.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from difflib import SequenceMatcher

MERGE_STATUS_LABELS = {
    "a_valider": "à valider",
    "fusionnee": "fusionnée",
    "ecartee": "écartée",
}

_GENERIC_TITLE_WORDS = {
    "migraine", "migraines", "menstrual", "menstruelle", "menstruelles", "women",
    "woman", "study", "trial", "essai", "randomized", "randomised", "treatment",
    "with", "using", "dans", "pour", "chez", "les", "des", "une", "and", "the",
    "for", "from", "among", "versus", "compared", "effect", "effects", "patients",
}


def _normalize_token(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[\s\-]+", "_", text)


def canonical_merge_status(value) -> str:
    token = _normalize_token(value)
    aliases = {
        "a_valider": "a_valider", "a_verifier": "a_valider", "en_attente": "a_valider",
        "fusionnee": "fusionnee", "fusionne": "fusionnee", "fusionner": "fusionnee",
        "ecartee": "ecartee", "ecarte": "ecartee", "ecarter": "ecartee",
    }
    if token not in aliases:
        raise ValueError(
            f"statut de fusion invalide : {value!r} (attendu : a_valider, fusionnee, ecartee)"
        )
    return aliases[token]


def normalize_doi(value) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", text)
    text = re.sub(r"^doi:\s*", "", text)
    return text.rstrip(". ")


def normalize_title(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def title_tokens(value) -> set[str]:
    return {
        token for token in normalize_title(value).split()
        if len(token) >= 4 and token not in _GENERIC_TITLE_WORDS
    }


def _title_hash(value) -> str:
    return hashlib.sha1(normalize_title(value).encode("utf-8")).hexdigest()[:12]


def publication_key(pub: dict) -> str:
    return f"publication:{pub.get('source') or '?'}:{pub.get('source_id') or '?'}"


def trial_key(trial: dict) -> str:
    return f"essai:{trial.get('source') or 'ctgov'}:{trial.get('source_id') or '?'}"


def _publication_is_preprint(pub: dict) -> bool:
    tags = [str(tag).lower() for tag in (pub.get("tags") or [])]
    journal = str(pub.get("journal") or "").lower()
    doi = normalize_doi(pub.get("doi"))
    source_id = str(pub.get("source_id") or "")
    return (
        "preprint" in tags
        or "préprint" in tags
        or "medrxiv" in journal
        or "biorxiv" in journal
        or "research square" in journal
        or source_id.startswith("PPR")
        or doi.startswith(("10.1101/", "10.21203/", "10.31219/"))
    )


def _publication_identifiers(pub: dict) -> dict[str, str]:
    ids: dict[str, str] = {}
    doi = normalize_doi(pub.get("doi"))
    url = str(pub.get("url") or "")
    if not doi:
        match = re.search(r"doi\.org/(10\.\d{4,9}/[^\s?#]+)", url, re.I)
        if match:
            doi = normalize_doi(match.group(1))
    if doi:
        ids["doi"] = doi
    pmid = ""
    source = str(pub.get("source") or "").lower()
    source_id = str(pub.get("source_id") or "")
    if source == "pubmed" and source_id.isdigit():
        pmid = source_id
    else:
        match = re.search(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d+)", url, re.I)
        if match:
            pmid = match.group(1)
    if pmid:
        ids["pmid"] = pmid
    pmcid = str(pub.get("pmcid") or "").strip()
    if not pmcid:
        match = re.search(r"(PMC\d+)", url, re.I)
        if match:
            pmcid = match.group(1).upper()
    if pmcid:
        ids["pmcid"] = pmcid.upper()
    title = normalize_title(pub.get("title"))
    if len(title) >= 25:
        ids["titre"] = title
    return ids


def _trial_identifiers(trial: dict) -> dict[str, str]:
    ids: dict[str, str] = {}
    source_id = str(trial.get("source_id") or "")
    url = str(trial.get("url") or "")
    text = f"{source_id} {url}"
    match = re.search(r"\b(NCT\d{8})\b", text, re.I)
    if match:
        ids["nct"] = match.group(1).upper()
    match = re.search(r"\b(20\d{2}-\d{6}-\d{2})\b", text)
    if match:
        ids["eudract"] = match.group(1)
    title = normalize_title(trial.get("title"))
    if len(title) >= 25:
        ids["titre"] = title
    return ids


def identity_markers(entity_type: str, item: dict) -> set[tuple[str, str, str]]:
    """Marqueurs d'identité partagés avec le dédoublonnage PRISMA.

    Les identifiants forts (DOI, PMID, PMCID, NCT, EudraCT) et les titres assez
    longs sont repris de `_publication_identifiers` / `_trial_identifiers`. Un
    titre court sans aucun identifiant reçoit un marqueur de repli, comme la clé
    canonique `titre:<hash>` de `compute_identity`.
    """
    item = item if isinstance(item, dict) else {}
    if entity_type == "publication":
        ids = _publication_identifiers(item)
        markers = {("publication", kind, str(value)) for kind, value in ids.items()}
        markers.add(("publication", "source", publication_key(item)))
        if not ids:
            title = normalize_title(item.get("title"))
            if title:
                markers.add(("publication", "titre_court", title))
        return markers
    ids = _trial_identifiers(item)
    markers = {("essai", kind, str(value)) for kind, value in ids.items()}
    markers.add(("essai", "source", trial_key(item)))
    if not ids:
        title = normalize_title(item.get("title"))
        if title:
            markers.add(("essai", "titre_court", title))
    return markers


class _UnionFind:
    def __init__(self, size: int):
        self.parent = list(range(size))

    def find(self, item: int) -> int:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def union(self, left: int, right: int) -> None:
        root_left, root_right = self.find(left), self.find(right)
        if root_left != root_right:
            self.parent[root_right] = root_left


def _cluster_entities(items, key_fn, identifiers_fn):
    uf = _UnionFind(len(items))
    seen: dict[tuple[str, str], int] = {}
    identifier_maps: list[dict[str, str]] = []
    for index, item in enumerate(items):
        ids = identifiers_fn(item)
        identifier_maps.append(ids)
        for kind, value in ids.items():
            marker = (kind, value)
            if marker in seen:
                uf.union(seen[marker], index)
            else:
                seen[marker] = index
    groups: dict[int, list[int]] = {}
    for index in range(len(items)):
        groups.setdefault(uf.find(index), []).append(index)
    return list(groups.values()), identifier_maps


def _is_preprint_doi(doi: str) -> bool:
    return str(doi or "").startswith(("10.1101/", "10.21203/", "10.31219/"))


def _canonical_for_cluster(members, identifier_maps, prefix: str, title_fn) -> tuple[str, str]:
    """Retourne (clé canonique, type de lien principal).

    Un DOI d'article publié passe avant un DOI de préprint ; PMID/PMCID/NCT/EudraCT
    passent aussi avant un DOI de préprint.
    """
    preprint_doi = ""
    for kind, label in (("doi", "doi"), ("pmid", "pmid"), ("pmcid", "pmcid"),
                        ("nct", "nct"), ("eudract", "eudract")):
        values = sorted({identifier_maps[i][kind] for i in members if identifier_maps[i].get(kind)})
        if not values:
            continue
        if kind == "doi":
            published = [value for value in values if not _is_preprint_doi(value)]
            if published:
                return f"doi:{published[0]}", label
            preprint_doi = values[0]
            continue
        return f"{kind}:{values[0]}", label
    if preprint_doi:
        return f"doi:{preprint_doi}", "doi"
    title = normalize_title(title_fn(members[0]))
    return f"{prefix}:titre:{_title_hash(title)}", "titre"


def _similarity(left: str, right: str) -> float:
    return round(SequenceMatcher(None, left, right).ratio(), 3)


def _worth_candidate(left: dict, right: dict) -> tuple[bool, float, str]:
    left_title = normalize_title(left.get("title"))
    right_title = normalize_title(right.get("title"))
    if not left_title or not right_title or left_title == right_title:
        return False, 0.0, ""
    tokens_left, tokens_right = title_tokens(left_title), title_tokens(right_title)
    if len(tokens_left) < 3 or len(tokens_right) < 3:
        return False, 0.0, ""
    union = tokens_left | tokens_right
    overlap = len(tokens_left & tokens_right) / len(union) if union else 0.0
    ratio = _similarity(left_title, right_title)
    if ratio < 0.86 or overlap < 0.72:
        return False, 0.0, ""
    left_year, right_year = left.get("year"), right.get("year")
    try:
        if left_year is not None and right_year is not None and abs(int(left_year) - int(right_year)) > 1:
            return False, 0.0, ""
    except (TypeError, ValueError):
        pass
    reason = f"titres proches ({int(round(ratio * 100))} %, mots communs {int(round(overlap * 100))} %)"
    return True, round((ratio + overlap) / 2.0, 3), reason


def compute_identity(pubs=None, trials=None) -> dict:
    """Calcule les liens certains et les candidats de fusion incertains."""
    pubs = list(pubs or [])
    trials = list(trials or [])
    links: list[dict] = []
    candidates: list[dict] = []

    pub_clusters, pub_ids = _cluster_entities(pubs, publication_key, _publication_identifiers)
    pub_cluster_by_key: dict[str, str] = {}
    for members in pub_clusters:
        canonical, main_type = _canonical_for_cluster(
            members, pub_ids, "publication", lambda idx: pubs[idx].get("title")
        )
        has_published = any(not _publication_is_preprint(pubs[i]) for i in members)
        for index in members:
            key = publication_key(pubs[index])
            pub_cluster_by_key[key] = canonical
            link_type = main_type
            if has_published and _publication_is_preprint(pubs[index]):
                link_type = "version"
            links.append({
                "entity_type": "publication", "entity_key": key,
                "canonical_key": canonical, "link_type": link_type,
            })

    trial_clusters, trial_ids = _cluster_entities(trials, trial_key, _trial_identifiers)
    trial_cluster_by_key: dict[str, str] = {}
    for members in trial_clusters:
        canonical, main_type = _canonical_for_cluster(
            members, trial_ids, "essai", lambda idx: trials[idx].get("title")
        )
        for index in members:
            key = trial_key(trials[index])
            trial_cluster_by_key[key] = canonical
            links.append({
                "entity_type": "essai", "entity_key": key,
                "canonical_key": canonical, "link_type": main_type,
            })

    def add_candidates(entity_type, items, cluster_by_key, key_fn, limit=80):
        ordered = sorted(items, key=lambda item: str(key_fn(item)))
        count = 0
        for left_index in range(len(ordered)):
            left = ordered[left_index]
            left_key = key_fn(left)
            for right_index in range(left_index + 1, len(ordered)):
                right = ordered[right_index]
                right_key = key_fn(right)
                if cluster_by_key.get(left_key) == cluster_by_key.get(right_key):
                    continue
                okay, confidence, reason = _worth_candidate(left, right)
                if not okay:
                    continue
                candidates.append({
                    "entity_type": entity_type, "left_key": left_key,
                    "right_key": right_key, "reason": reason, "confidence": confidence,
                })
                count += 1
                if count >= limit:
                    return

    add_candidates("publication", pubs, pub_cluster_by_key, publication_key)
    add_candidates("essai", trials, trial_cluster_by_key, trial_key)
    return {"links": links, "candidates": candidates}


def sync_identity(store, pubs=None, trials=None, now=None) -> dict:
    """Enregistre les liens et candidats de fusion pour le corpus courant."""
    if not hasattr(store, "save_evidence_link"):
        return {}
    payload = compute_identity(pubs, trials)
    for link in payload["links"]:
        store.save_evidence_link(
            link["entity_type"], link["entity_key"], link["canonical_key"],
            link_type=link["link_type"], now=now,
        )
    for candidate in payload["candidates"]:
        store.save_merge_candidate(
            candidate["entity_type"], candidate["left_key"], candidate["right_key"],
            reason=candidate["reason"], confidence=candidate["confidence"], now=now,
        )
    return store.identity_counts() if hasattr(store, "identity_counts") else {}


def apply_merge_decision(store, candidate_id, status, note=None, now=None) -> dict:
    """Enregistre la décision humaine ; une fusion ajoute un lien tracé."""
    canonical = canonical_merge_status(status)
    candidate = store.update_merge_candidate(candidate_id, canonical, note=note, now=now)
    if hasattr(store, "save_evidence_link"):
        if canonical == "fusionnee":
            store.save_evidence_link(
                candidate.get("entity_type"), candidate.get("right_key"),
                candidate.get("left_key"), "fusion_humaine", now=now,
            )
        elif hasattr(store, "delete_evidence_link"):
            store.delete_evidence_link(
                candidate.get("entity_type"), candidate.get("right_key"),
                candidate.get("left_key"), link_type="fusion_humaine",
            )
    return candidate


def format_identity_summary(counts: dict) -> str:
    counts = counts or {}
    total = int(counts.get("candidats") or 0)
    if total <= 0 and not counts.get("liens"):
        return ""
    text = (
        f"**Identité des preuves** : {int(counts.get('liens') or 0)} lien(s), "
        f"{int(counts.get('grappes') or 0)} grappe(s), "
        f"{int(counts.get('a_valider') or 0)} fusion(s) à valider"
    )
    if int(counts.get("fusionnees") or 0):
        text += f", {int(counts.get('fusionnees') or 0)} validée(s)"
    return text + " (annexe §15)."
