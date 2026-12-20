"""Tableau de bord longitudinal : fenêtres glissantes et comparaison de périodes."""
from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone


def _parse_dt(value):
    if value is None or str(value).strip() == "":
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            try:
                parsed = datetime.strptime(text[:10], "%Y-%m-%d")
            except ValueError:
                return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _count_in_window(items, time_fn, start: datetime, end: datetime) -> int:
    total = 0
    for item in items:
        stamp = _parse_dt(time_fn(item))
        if stamp is not None and start <= stamp < end:
            total += 1
    return total


def _collect_items(store):
    pubs = store.list_publications() if hasattr(store, "list_publications") else []
    trials = store.list_trials() if hasattr(store, "list_trials") else []
    french = store.list_french_items() if hasattr(store, "list_french_items") else []
    reviews = store.list_review_items(limit=None) if hasattr(store, "list_review_items") else []
    pistes = store.list_pistes(limit=None) if hasattr(store, "list_pistes") else []
    alerts = store.list_alerts() if hasattr(store, "list_alerts") else []
    history = store.list_cycle_history() if hasattr(store, "list_cycle_history") else []
    action_events = []
    if hasattr(store, "list_actions"):
        for action in store.list_actions():
            for event in action.get("events") or []:
                action_events.append(event)
    return {
        "publications": pubs, "trials": trials, "french": french,
        "reviews": reviews, "pistes": pistes, "alerts": alerts,
        "history": history, "action_events": action_events,
    }


def build_dashboard(store, *, days: int = 30, now=None) -> dict:
    """Calcule les compteurs de la période et leur variation sur la période précédente."""
    try:
        window_days = max(1, int(days))
    except (TypeError, ValueError):
        window_days = 30
    reference = _parse_dt(now) if now is not None else datetime.now(timezone.utc)
    end = reference
    start = end - timedelta(days=window_days)
    previous_start = start - timedelta(days=window_days)
    items = _collect_items(store)

    def metric(items_list, time_key):
        return {
            "courant": _count_in_window(
                items_list, lambda item: item.get(time_key), start, end
            ),
            "precedent": _count_in_window(
                items_list, lambda item: item.get(time_key), previous_start, start
            ),
        }

    metrics = {
        "cycles": metric(items["history"], "recorded_at"),
        "articles": metric(items["publications"], "fetched_at"),
        "essais": metric(items["trials"], "fetched_at"),
        "veille_fr": metric(items["french"], "first_seen_at"),
        "relecture": metric(items["reviews"], "created_at"),
        "pistes": metric(items["pistes"], "created_at"),
        "alertes": metric(items["alerts"], "created_at"),
        "evenements_actions": metric(items["action_events"], "created_at"),
    }
    for values in metrics.values():
        current, previous = values["courant"], values["precedent"]
        if previous > 0:
            values["variation_pct"] = round((current - previous) * 100.0 / previous, 1)
        else:
            values["variation_pct"] = None if current == 0 else "nouveau"

    series_days: list[dict] = []
    for offset in range(window_days - 1, -1, -1):
        day_end = end - timedelta(days=offset)
        day_start = day_end - timedelta(days=1)
        series_days.append({
            "date": day_end.date().isoformat(),
            "cycles": _count_in_window(items["history"], lambda i: i.get("recorded_at"), day_start, day_end),
            "articles": _count_in_window(items["publications"], lambda i: i.get("fetched_at"), day_start, day_end),
            "essais": _count_in_window(items["trials"], lambda i: i.get("fetched_at"), day_start, day_end),
            "alertes": _count_in_window(items["alerts"], lambda i: i.get("created_at"), day_start, day_end),
        })

    counts = store.counts() if hasattr(store, "counts") else {}
    payload = {
        "genere_le": end.isoformat(timespec="seconds"),
        "jours": window_days,
        "debut": start.isoformat(timespec="seconds"),
        "fin": end.isoformat(timespec="seconds"),
        "debut_precedent": previous_start.isoformat(timespec="seconds"),
        "metriques": metrics,
        "serie_jours": series_days,
        "corpus": counts,
        "relecture": store.review_counts() if hasattr(store, "review_counts") else {},
        "pistes": store.piste_counts() if hasattr(store, "piste_counts") else {},
        "alertes": store.alert_counts() if hasattr(store, "alert_counts") else {},
        "fiches": store.fiche_counts() if hasattr(store, "fiche_counts") else {},
        "identite": store.identity_counts() if hasattr(store, "identity_counts") else {},
    }
    payload["texte"] = format_dashboard_text(payload)
    payload["html"] = render_dashboard_html(payload)
    return payload


def _variation_label(value) -> str:
    if value is None:
        return "—"
    if value == "nouveau":
        return "nouveau"
    return f"{value:+.1f} %"


def format_dashboard_text(payload: dict) -> str:
    days = payload.get("jours") or 30
    lines = [
        f"### Tableau de bord — {days} derniers jours (comparé aux {days} jours précédents)",
        "",
        "| Indicateur | Période | Précédente | Variation |",
        "| --- | ---: | ---: | ---: |",
    ]
    labels = {
        "cycles": "Cycles enregistrés",
        "articles": "Nouveaux articles",
        "essais": "Nouveaux essais",
        "veille_fr": "Nouveaux éléments de veille française",
        "relecture": "Nouveaux éléments de relecture",
        "pistes": "Nouvelles pistes",
        "alertes": "Nouvelles alertes",
        "evenements_actions": "Événements d'actions",
    }
    for key, label in labels.items():
        values = (payload.get("metriques") or {}).get(key) or {}
        lines.append(
            f"| {label} | {int(values.get('courant') or 0)} | "
            f"{int(values.get('precedent') or 0)} | "
            f"{_variation_label(values.get('variation_pct'))} |"
        )
    lines.append("")
    lines.append(
        "Lecture : les compteurs portent sur l'activité enregistrée dans la base ; "
        "les variations négatives signalent une baisse d'activité, pas une perte de données."
    )
    return "\n".join(lines)


def render_dashboard_html(payload: dict) -> str:
    """Produit un HTML autonome, sans script ni ressource externe."""
    days = int(payload.get("jours") or 30)
    labels = {
        "cycles": "Cycles enregistrés",
        "articles": "Nouveaux articles",
        "essais": "Nouveaux essais",
        "veille_fr": "Nouveaux éléments de veille française",
        "relecture": "Nouveaux éléments de relecture",
        "pistes": "Nouvelles pistes",
        "alertes": "Nouvelles alertes",
        "evenements_actions": "Événements d'actions",
    }
    rows = []
    for key, label in labels.items():
        values = (payload.get("metriques") or {}).get(key) or {}
        rows.append(
            "<tr>"
            f"<td>{html.escape(label)}</td>"
            f"<td>{int(values.get('courant') or 0)}</td>"
            f"<td>{int(values.get('precedent') or 0)}</td>"
            f"<td>{html.escape(_variation_label(values.get('variation_pct')))}</td>"
            "</tr>"
        )
    max_articles = max(
        [1] + [int(day.get("articles") or 0) for day in (payload.get("serie_jours") or [])]
    )
    bars = []
    for day in payload.get("serie_jours") or []:
        count = int(day.get("articles") or 0)
        width = max(2, int(round(200 * count / max_articles))) if count else 0
        bars.append(
            f"<div class=\"bar\"><span>{html.escape(str(day.get('date') or ''))}</span>"
            f"<i style=\"width:{width}px\"></i><b>{count}</b></div>"
        )
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tableau de bord — veille migraine</title>
<style>
body {{ font-family: -apple-system, "Segoe UI", Roboto, Arial, sans-serif; line-height: 1.5;
  color: #1c2430; max-width: 900px; margin: 2rem auto; padding: 0 1.2rem; }}
h1 {{ font-size: 1.45rem; border-bottom: 3px solid #1f6f8b; padding-bottom: .4rem; }}
h2 {{ font-size: 1.1rem; margin-top: 1.6rem; color: #14506a; }}
table {{ border-collapse: collapse; width: 100%; font-size: .92rem; margin: .7rem 0; }}
th, td {{ border: 1px solid #c9d3dc; padding: .4rem .55rem; text-align: left; }}
th {{ background: #eef4f7; }}
td:nth-child(n+2), th:nth-child(n+2) {{ text-align: right; }}
.meta {{ color: #5a6772; font-size: .85rem; }}
.bar {{ display: flex; align-items: center; gap: .5rem; font-size: .78rem; margin: .15rem 0; }}
.bar span {{ width: 6.2rem; color: #5a6772; }}
.bar i {{ display: inline-block; height: .75rem; background: #1f6f8b; min-width: 2px; }}
.bar b {{ min-width: 2rem; text-align: right; }}
</style>
</head>
<body>
<h1>Tableau de bord — {days} derniers jours</h1>
<p class="meta">Généré le {html.escape(str(payload.get('genere_le') or ''))} — période du
{html.escape(str(payload.get('debut') or ''))} au {html.escape(str(payload.get('fin') or ''))}.</p>
<table><thead><tr><th>Indicateur</th><th>Période</th><th>Précédente</th><th>Variation</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<h2>Activité quotidienne (nouveaux articles)</h2>
{''.join(bars)}
<p class="meta">Aide au tri : les compteurs décrivent l'activité de la base et ne remplacent pas une relecture humaine.</p>
</body>
</html>
"""


def format_dashboard_short(payload: dict) -> str:
    days = payload.get("jours") or 30
    metrics = payload.get("metriques") or {}
    articles = metrics.get("articles") or {}
    essais = metrics.get("essais") or {}
    alertes = metrics.get("alertes") or {}
    return (
        f"**Tableau de bord {days} j** : {int(metrics.get('cycles', {}).get('courant') or 0)} cycle(s), "
        f"{int(articles.get('courant') or 0)} nouvel(s) article(s) ({_variation_label(articles.get('variation_pct'))}), "
        f"{int(essais.get('courant') or 0)} nouvel(s) essai(s), "
        f"{int(alertes.get('courant') or 0)} alerte(s) (annexe §18)."
    )

