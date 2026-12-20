"""Alertes d'événements : essais France, statuts, résultats, recommandations,
rétractations (titre/résumé et détection structurée OpenAlex/Crossref) et
échéances proches. Les alertes sont dédoublonnées par clé d'événement et
restent locales.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import config
from .french_watch import normalize_doi
from .sources import fetch_crossref_work, fetch_openalex_works_by_dois

ALERT_KIND_LABELS = {
    "essai_france": "Essai avec site en France",
    "essai_statut": "Changement de statut d'essai",
    "resultat_essai": "Résultat d'essai publié",
    "publication_resultat": "Publication de résultat",
    "recommandation": "Recommandation ou actualité officielle",
    "securite": "Information de sécurité",
    "retractation": "Rétractation / retrait",
    "suivi_date": "Date publiée (suivi)",
    "echeance": "Échéance proche",
}

_RETRACTION_RE = re.compile(config.ALERT_RETRACTION_RE, re.I)
_RESULT_RE = re.compile(
    r"\b(result|résultat|résultats|findings|efficacy|efficacité|outcome|"
    r"primary endpoint|critère principal|randomi[sz]ed|essai randomisé)\b",
    re.I,
)
_GUIDELINE_RE = re.compile(
    r"recommandation|avis|actualité|mise à jour|médicament|medicament|"
    r"sécurité|securite|information|portail|dossier",
    re.I,
)
_NCT_RE = re.compile(r"\bNCT\d{8}\b", re.I)
_FRANCE_RE = re.compile(r"france|français|francais", re.I)
_RETRACTION_UPDATE_TYPES = {
    str(value).strip().lower() for value in config.RETRACTION_UPDATE_TYPES
}


def _short(text, limit: int = 240) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def _is_new(item: dict, run_id, cutoff: str, time_key: str) -> bool:
    if run_id is not None and item.get("first_seen_run") == run_id:
        return True
    if cutoff and str(item.get(time_key) or "") >= cutoff:
        return True
    return False


def _openalex_retraction_record(item: dict) -> dict:
    notices: list[dict] = []
    for notice in item.get("pull_notice_works") or []:
        if not isinstance(notice, dict):
            continue
        notices.append({
            "id": str(notice.get("id") or ""),
            "title": _short(notice.get("display_name") or "", 180),
            "link_type": str(notice.get("link_type") or ""),
        })
    return {
        "id": str(item.get("id") or ""),
        "doi": normalize_doi(item.get("doi") or ""),
        "title": _short(item.get("title") or item.get("display_name") or "", 180),
        "is_retracted": bool(item.get("is_retracted")),
        "is_pulled": bool(item.get("is_pulled")),
        "notices": notices,
    }


def _crossref_retraction_record(message: dict) -> dict:
    updates: list[dict] = []
    for update in message.get("updated-by") or []:
        if not isinstance(update, dict):
            continue
        kind = str(update.get("type") or "").strip().lower()
        if kind not in _RETRACTION_UPDATE_TYPES:
            continue
        updated = update.get("updated") or {}
        date = ""
        if isinstance(updated, dict):
            date = str(updated.get("date-time") or "")[:10]
        updates.append({
            "doi": normalize_doi(update.get("DOI") or ""),
            "type": kind,
            "label": _short(update.get("label") or kind, 80),
            "source": str(update.get("source") or ""),
            "date": date,
        })
    raw_title = message.get("title")
    if isinstance(raw_title, list):
        raw_title = raw_title[0] if raw_title else ""
    return {"title": _short(raw_title or "", 180), "updates": updates}


def _structured_retraction_detail(signal: dict) -> str:
    parts: list[str] = []
    oa_flags = signal.get("openalex_flags") or []
    if oa_flags:
        text = "OpenAlex : " + ", ".join(oa_flags)
        notices = signal.get("openalex_notices") or []
        if notices:
            first = notices[0] or {}
            if first.get("title"):
                text += f" (avis : {_short(first.get('title'), 60)})"
            elif first.get("id"):
                text += f" (avis : {first.get('id')})"
        parts.append(text)
    cr_updates = signal.get("crossref_updates") or []
    if cr_updates:
        labels: list[str] = []
        for index, update in enumerate(cr_updates[:2]):
            label = _short(
                str(update.get("label") or update.get("type") or "mise à jour"), 40
            )
            date = str(update.get("date") or "")
            notice_doi = str(update.get("doi") or "")
            entry = label + (f" du {date}" if date else "")
            if notice_doi and index == 0:
                entry += f" (DOI {notice_doi})"
            labels.append(entry)
        parts.append("Crossref : " + " ; ".join(labels))
    prefix = "Détection structurée"
    count = len(signal.get("publications") or [])
    if count > 1:
        prefix += f" ({count} publications)"
    return _short(prefix + " — " + " ; ".join(parts) + ".", 320)


def detect_retractions(client, publications, max_dois: int | None = None) -> dict:
    """Détecte les rétractations structurées des DOI du corpus via OpenAlex et Crossref.

    OpenAlex est interrogé par lots avec include_pulled=true (les travaux retirés
    sont exclus par défaut depuis le 19/11/2026). Crossref est interrogé fiche par
    fiche (updated-by). Une erreur d'une source n'empêche pas l'autre ; une fiche
    Crossref absente (404) n'est pas une erreur.
    """
    limit = max(1, int(max_dois or config.RETRACTION_CHECK_MAX_DOIS))
    pubs_by_doi: dict[str, list[dict]] = {}
    for pub in publications or []:
        if not isinstance(pub, dict):
            continue
        doi = normalize_doi(pub.get("doi") or "")
        if not doi:
            continue
        pubs_by_doi.setdefault(doi, []).append(pub)
    dois = list(pubs_by_doi.keys())[:limit]
    result = {
        "signaux": [], "erreurs": [], "dois_verifies": 0,
        "dois_total": len(pubs_by_doi), "openalex_ok": False, "crossref_ok": False,
    }
    if not dois:
        return result
    result["dois_verifies"] = len(dois)

    openalex_by_doi: dict[str, dict] = {}
    try:
        for item in fetch_openalex_works_by_dois(client, dois):
            record = _openalex_retraction_record(item)
            if record["doi"]:
                openalex_by_doi[record["doi"]] = record
        result["openalex_ok"] = True
    except Exception as exc:  # noqa: BLE001
        result["erreurs"].append({"source": "openalex", "error": str(exc)})

    crossref_by_doi: dict[str, dict] = {}
    crossref_errors = 0
    if hasattr(client, "get_json"):
        def _fetch(doi):
            return doi, fetch_crossref_work(client, doi)

        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = {pool.submit(_fetch, doi): doi for doi in dois}
            for future in as_completed(futures):
                doi = futures[future]
                try:
                    got_doi, data = future.result()
                except Exception as exc:  # noqa: BLE001
                    if getattr(exc, "status", None) == 404:
                        continue
                    crossref_errors += 1
                    if crossref_errors <= 5:
                        result["erreurs"].append(
                            {"source": "crossref", "doi": doi, "error": str(exc)}
                        )
                    continue
                message = data.get("message") if isinstance(data, dict) else None
                if not isinstance(message, dict):
                    crossref_errors += 1
                    if crossref_errors <= 5:
                        result["erreurs"].append(
                            {"source": "crossref", "doi": got_doi,
                             "error": "réponse Crossref sans message"}
                        )
                    continue
                crossref_by_doi[doi] = _crossref_retraction_record(message)
                result["crossref_ok"] = True
        if crossref_errors > 5:
            result["erreurs"].append({
                "source": "crossref",
                "error": f"{crossref_errors - 5} autre(s) erreur(s) Crossref",
            })

    for doi in dois:
        oa = openalex_by_doi.get(doi) or {}
        cr = crossref_by_doi.get(doi) or {}
        oa_flags = [
            flag for flag, active in (
                ("is_retracted", oa.get("is_retracted")),
                ("is_pulled", oa.get("is_pulled")),
            ) if active
        ]
        cr_updates = cr.get("updates") or []
        if not oa_flags and not cr_updates:
            continue
        detected_by = []
        if oa_flags:
            detected_by.append("openalex")
        if cr_updates:
            detected_by.append("crossref")
        publications: list[dict] = []
        for pub in pubs_by_doi.get(doi, []):
            publications.append({
                "publication_key": (
                    f"publication:{pub.get('source') or 'publication'}:{pub.get('source_id') or '?'}"
                ),
                "source": str(pub.get("source") or "publication"),
                "source_id": str(pub.get("source_id") or "?"),
            })
        first_pub = pubs_by_doi.get(doi, [{}])[0]
        pub_sources: list[str] = []
        for entry in publications:
            if entry["source"] not in pub_sources:
                pub_sources.append(entry["source"])
        signal = {
            "event_key": f"retractation:doi:{doi}",
            "doi": doi,
            "publication_key": publications[0]["publication_key"] if publications else "",
            "publications": publications,
            "source": ", ".join(pub_sources) if pub_sources else "publication",
            "source_id": publications[0]["source_id"] if publications else "?",
            "title": first_pub.get("title") or oa.get("title") or cr.get("title")
            or f"Publication {doi}",
            "url": str(first_pub.get("url") or f"https://doi.org/{doi}"),
            "openalex_flags": oa_flags,
            "openalex_notices": oa.get("notices") or [],
            "crossref_updates": cr_updates,
            "detected_by": detected_by,
        }
        signal["detail"] = _structured_retraction_detail(signal)
        result["signaux"].append(signal)
    return result


def collect_alerts(
    store,
    run_id,
    *,
    pubs=None,
    trials=None,
    french_items=None,
    evaluated_deadlines=None,
    run_started_at: str = "",
    now=None,
    previous_statuses=None,
    retraction_signals=None,
    followup_signals=None,
) -> list[dict]:
    """Construit la liste des événements du cycle avant enregistrement."""
    cutoff = str(run_started_at or "")
    alerts: list[dict] = []

    def add(kind, event_key, title, detail="", source="", url="", severity="info"):
        alerts.append({
            "event_key": event_key, "kind": kind, "title": _short(title, 220),
            "detail": _short(detail, 320), "source": source, "url": url,
            "severity": severity, "first_seen_run": run_id, "last_seen_run": run_id,
        })

    structured_dois = {
        normalize_doi(signal.get("doi") or "")
        for signal in (retraction_signals or [])
        if isinstance(signal, dict)
    }
    structured_dois.discard("")
    all_trials = list(trials or [])
    tracked_ncts = {
        str(match).upper()
        for trial in all_trials
        for match in _NCT_RE.findall(f"{trial.get('source_id') or ''} {trial.get('url') or ''}")
    }

    for trial in all_trials:
        source = str(trial.get("source") or "ctgov")
        source_id = str(trial.get("source_id") or "?")
        key = f"essai:{source}:{source_id}"
        countries = " ".join(str(c) for c in (trial.get("countries") or []))
        status = str(trial.get("status") or "")
        normalized_status = config.normalize_status(status)
        if _is_new(trial, run_id, cutoff, "fetched_at") and _FRANCE_RE.search(countries):
            add(
                "essai_france", f"essai_france:{key}",
                trial.get("title") or f"Essai {source_id}",
                f"Statut : {status or 'inconnu'} — pays : {countries or 'non précisés'}.",
                source=source, url=str(trial.get("url") or ""), severity="moyenne",
            )
        state_key = f"trial_status:{source}:{source_id}"
        previous = (
            str(previous_statuses.get(state_key, "") or "")
            if previous_statuses is not None else ""
        )
        if previous and normalized_status and previous != normalized_status:
            add(
                "essai_statut", f"essai_statut:{key}:{previous}->{normalized_status}",
                trial.get("title") or f"Essai {source_id}",
                f"Statut modifié : {previous} → {normalized_status}.",
                source=source, url=str(trial.get("url") or ""), severity="haute",
            )

    for pub in pubs or []:
        source = str(pub.get("source") or "publication")
        source_id = str(pub.get("source_id") or "?")
        pub_key = f"publication:{source}:{source_id}"
        text = f"{pub.get('title') or ''} {pub.get('abstract') or ''}"
        new = _is_new(pub, run_id, cutoff, "fetched_at")
        pub_doi = normalize_doi(pub.get("doi") or "")
        if _RETRACTION_RE.search(text) and pub_doi not in structured_dois:
            add(
                "retractation", f"retractation:{pub_key}",
                pub.get("title") or f"Publication {source_id}",
                "Rétractation ou retrait signalé dans le titre ou le résumé.",
                source=source, url=str(pub.get("url") or ""), severity="haute",
            )
        if new and _RESULT_RE.search(text) and re.search(r"\d", text):
            ncts = [n.upper() for n in _NCT_RE.findall(text)]
            linked = [n for n in ncts if n in tracked_ncts]
            if linked:
                add(
                    "resultat_essai", f"resultat_essai:{pub_key}",
                    pub.get("title") or f"Publication {source_id}",
                    f"Résultat lié à l'essai {', '.join(linked[:3])} : {_short(pub.get('abstract'), 160)}",
                    source=source, url=str(pub.get("url") or ""), severity="haute",
                )
            else:
                add(
                    "publication_resultat", f"publication_resultat:{pub_key}",
                    pub.get("title") or f"Publication {source_id}",
                    f"Publication avec résultat chiffré : {_short(pub.get('abstract'), 160)}",
                    source=source, url=str(pub.get("url") or ""), severity="info",
                )

    for item in french_items or []:
        source = str(item.get("source") or "veille_fr")
        source_id = str(item.get("source_id") or "?")
        key = f"veille_fr:{source}:{source_id}"
        text = f"{item.get('title') or ''} {item.get('summary') or ''}"
        new = _is_new(item, run_id, cutoff, "first_seen_at")
        if _RETRACTION_RE.search(text):
            add(
                "retractation", f"retractation:{key}",
                item.get("title") or f"Veille {source_id}",
                "Rétractation ou retrait signalé dans la veille française.",
                source=source, url=str(item.get("url") or ""), severity="haute",
            )
        if new and source in ("has", "ansm") and _GUIDELINE_RE.search(text):
            kind = "securite" if source == "ansm" else "recommandation"
            add(
                kind, f"{kind}:{key}",
                item.get("title") or f"Veille {source}",
                f"{ALERT_KIND_LABELS.get(kind, kind)} — {_short(item.get('summary') or item.get('title'), 180)}",
                source=source, url=str(item.get("url") or ""), severity="moyenne",
            )

    for signal in retraction_signals or []:
        if not isinstance(signal, dict):
            continue
        doi = normalize_doi(signal.get("doi") or "")
        publications = [
            entry for entry in (signal.get("publications") or []) if isinstance(entry, dict)
        ]
        pub_key = str(
            signal.get("publication_key")
            or (publications[0].get("publication_key") if publications else "")
            or ""
        )
        if not doi and not pub_key:
            continue
        event_key = str(
            signal.get("event_key")
            or (f"retractation:doi:{doi}" if doi else f"retractation:{pub_key}")
        )
        record = {
            "event_key": event_key, "kind": "retractation",
            "title": _short(
                signal.get("title") or f"Publication {signal.get('source_id') or '?'}", 220
            ),
            "detail": _short(
                signal.get("detail")
                or "Rétractation ou retrait confirmé par OpenAlex/Crossref.", 320
            ),
            "source": str(signal.get("source") or "retraction"),
            "url": str(signal.get("url") or ""),
            "severity": "haute", "first_seen_run": run_id, "last_seen_run": run_id,
        }
        # Remplace l'alerte textuelle de même clé pour garder la preuve structurée.
        existing = next((a for a in alerts if a.get("event_key") == event_key), None)
        if existing is not None:
            existing.update(record)
        else:
            alerts.append(record)

    for signal in followup_signals or []:
        if not isinstance(signal, dict):
            continue
        topic_id = str(signal.get("topic_id") or "").strip()
        date_iso = str(signal.get("date") or "").strip()
        if not topic_id or not date_iso:
            continue
        event_key = str(signal.get("event_key") or f"suivi:{topic_id}:{date_iso}")
        add(
            "suivi_date", event_key,
            signal.get("title") or f"Date publiée — {topic_id}",
            signal.get("detail") or f"Date précise publiée : {date_iso}.",
            source=str(signal.get("source") or "suivi"),
            url=str(signal.get("url") or ""),
            severity=str(signal.get("severity") or "moyenne"),
        )

    for deadline in evaluated_deadlines or []:
        if deadline.get("clos"):
            continue
        days = deadline.get("jours_restants")
        try:
            days_int = int(days)
        except (TypeError, ValueError):
            continue
        if days_int > int(config.ALERT_DEADLINE_DAYS):
            continue
        label = " — ".join(
            part for part in (deadline.get("appel"), deadline.get("jalon")) if part
        ) or str(deadline.get("id") or "échéance")
        detail = (
            f"Échéance dépassée de {abs(days_int)} jour(s)." if days_int < 0
            else f"Échéance dans {days_int} jour(s) ({deadline.get('date') or 'date ?'})."
        )
        add(
            "echeance",
            f"echeance:{deadline.get('id') or label}:{deadline.get('date') or ''}:j7",
            label, detail, source="appels.json", url=str(deadline.get("source") or ""),
            severity="haute" if days_int <= 1 else "moyenne",
        )
    return alerts


def sync_alerts(
    store,
    run_id,
    *,
    pubs=None,
    trials=None,
    french_items=None,
    evaluated_deadlines=None,
    run_started_at: str = "",
    now=None,
    retraction_signals=None,
    followup_signals=None,
) -> dict:
    """Enregistre les alertes dédoublonnées et retourne les compteurs."""
    if not hasattr(store, "save_alert"):
        return {}
    previous_statuses: dict[str, str] = {}
    if hasattr(store, "get_app_state"):
        for trial in trials or []:
            source = str(trial.get("source") or "ctgov")
            source_id = str(trial.get("source_id") or "?")
            state_key = f"trial_status:{source}:{source_id}"
            previous_statuses[state_key] = str(store.get_app_state(state_key, "") or "")
    alerts = collect_alerts(
        store, run_id, pubs=pubs, trials=trials, french_items=french_items,
        evaluated_deadlines=evaluated_deadlines, run_started_at=run_started_at, now=now,
        previous_statuses=previous_statuses, retraction_signals=retraction_signals,
        followup_signals=followup_signals,
    )
    if (
        hasattr(store, "delete_alert")
        and hasattr(store, "list_alerts")
        and (pubs is not None or french_items is not None)
    ):
        current_retract_keys = {
            str(alert.get("event_key") or "")
            for alert in alerts
            if alert.get("kind") == "retractation"
        }
        for old_alert in store.list_alerts(kind="retractation"):
            event_key = str(old_alert.get("event_key") or "")
            if event_key.startswith("retractation:doi:"):
                continue
            if event_key and event_key not in current_retract_keys:
                store.delete_alert(old_alert.get("id"))
    new_count = 0
    for alert in alerts:
        result = store.save_alert(alert, now=now)
        if result.get("nouvelle"):
            new_count += 1
    if hasattr(store, "set_app_state"):
        for trial in trials or []:
            normalized_status = config.normalize_status(trial.get("status"))
            if not normalized_status:
                continue
            source = str(trial.get("source") or "ctgov")
            source_id = str(trial.get("source_id") or "?")
            store.set_app_state(
                f"trial_status:{source}:{source_id}", normalized_status, now=now
            )
    counts = store.alert_counts() if hasattr(store, "alert_counts") else {}
    counts = dict(counts or {})
    counts["nouvelles_ce_cycle"] = new_count
    return counts


def format_alert_summary(counts: dict) -> str:
    counts = counts or {}
    total = int(counts.get("total") or 0)
    if total <= 0:
        return ""
    return (
        f"**Alertes** : {int(counts.get('nouvelles_ce_cycle') or 0)} nouvelle(s) ce cycle ; "
        f"{int(counts.get('nouvelles') or 0)} à voir, {int(counts.get('vues') or 0)} vue(s), "
        f"{total} au total (annexe §17)."
    )


def format_alert_line(alert: dict) -> str:
    label = ALERT_KIND_LABELS.get(str(alert.get("kind") or ""), str(alert.get("kind") or ""))
    title = str(alert.get("title") or "—")
    detail = str(alert.get("detail") or "")
    status = str(alert.get("status") or "nouvelle")
    line = f"- **{label}** — {title}"
    if detail:
        line += f" : {detail}"
    line += f" (statut {status})"
    return line
