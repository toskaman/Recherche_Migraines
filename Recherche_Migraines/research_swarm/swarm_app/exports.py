"""Exports partageables : brief HTML/PDF court et données CSV/JSON.

Aucune donnée de santé n'est exportée. Les textes restent des aides au tri à
relire avant usage ; ils ne constituent pas un avis médical.
"""
from __future__ import annotations

import csv
import html
import json
import re
import textwrap
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .fulltext import FULLTEXT_CSV_HEADERS, build_fulltext_worklist, fulltext_csv_rows
from .review_exports import (
    REVIEW_EXPORT_WARNING,
    build_asreview_csv,
    build_bibtex,
    build_prisma_counts,
    build_ris,
    select_unique_publications,
)
from .search_log import (
    JOURNAL_CSV_HEADERS,
    journal_csv_rows,
    public_search_entry,
)

EXPORT_WARNING = (
    "Document d'aide au tri. Les notes d'IA (Neon) et les chiffres datés restent "
    "à revérifier avant usage. Ce document n'est pas un avis médical."
)


def _md_inline(text: str) -> str:
    escaped = html.escape(str(text or ""))
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        r'<a href="\2">\1</a>',
        escaped,
    )
    escaped = re.sub(
        r"(?<![\"'=])(https?://[^\s<]+)",
        r'<a href="\1">\1</a>',
        escaped,
    )
    return escaped


def markdown_brief_to_html(markdown_text: str) -> str:
    """Convertit le brief markdown en HTML simple (sans script ni ressource externe)."""
    out: list[str] = []
    in_list = ""
    for raw in str(markdown_text or "").splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            if in_list:
                out.append(f"</{in_list}>")
                in_list = ""
            continue
        if stripped == "---":
            break
        if stripped.startswith("### "):
            if in_list:
                out.append(f"</{in_list}>")
                in_list = ""
            out.append(f"<h3>{_md_inline(stripped[4:])}</h3>")
            continue
        if stripped.startswith("## "):
            if in_list:
                out.append(f"</{in_list}>")
                in_list = ""
            out.append(f"<h2>{_md_inline(stripped[3:])}</h2>")
            continue
        if stripped.startswith("# "):
            if in_list:
                out.append(f"</{in_list}>")
                in_list = ""
            out.append(f"<h1>{_md_inline(stripped[2:])}</h1>")
            continue
        bullet = re.match(r"^[-*]\s+(.*)$", stripped)
        numbered = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if bullet:
            if in_list != "ul":
                if in_list:
                    out.append(f"</{in_list}>")
                out.append("<ul>")
                in_list = "ul"
            out.append(f"<li>{_md_inline(bullet.group(1))}</li>")
            continue
        if numbered:
            if in_list != "ol":
                if in_list:
                    out.append(f"</{in_list}>")
                out.append("<ol>")
                in_list = "ol"
            out.append(f"<li>{_md_inline(numbered.group(2))}</li>")
            continue
        if in_list:
            out.append(f"</{in_list}>")
            in_list = ""
        out.append(f"<p>{_md_inline(stripped)}</p>")
    if in_list:
        out.append(f"</{in_list}>")
    return "\n".join(out)


def _deadline_rows(evaluated_deadlines) -> list[dict]:
    rows = []
    for item in evaluated_deadlines or []:
        if not isinstance(item, dict):
            continue
        if item.get("clos"):
            continue
        date_text = str(item.get("date") or "")
        try:
            y, m, d = date_text[:10].split("-")
            date_fr = f"{d}/{m}/{y}"
        except ValueError:
            date_fr = date_text
        label = str(item.get("appel") or "")
        if item.get("jalon"):
            label += f" — {item.get('jalon')}"
        rows.append({
            "appel": label,
            "date": date_fr,
            "heure": str(item.get("heure") or ""),
            "statut": str(item.get("statut") or ""),
            "responsable": str(item.get("responsable") or ""),
            "etat": str(item.get("etat_libelle") or ""),
        })
    return rows


def build_short_html(
    brief_markdown: str,
    *,
    topic: str = config.DEFAULT_TOPIC,
    generated_at: str | None = None,
    evaluated_deadlines=None,
) -> str:
    """HTML autonome : brief, dates clés et avertissement de relecture."""
    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    rows = _deadline_rows(evaluated_deadlines)
    dates_html = ""
    if rows:
        body = "".join(
            "<tr>"
            f"<td>{html.escape(row['appel'])}</td>"
            f"<td>{html.escape(row['date'] + (' ' + row['heure'] if row['heure'] else ''))}</td>"
            f"<td>{html.escape(row['statut'])}</td>"
            f"<td>{html.escape(row['responsable'])}</td>"
            f"<td>{html.escape(row['etat'])}</td>"
            "</tr>"
            for row in rows
        )
        dates_html = (
            "<section class=\"dates\"><h2>Dates clés</h2>"
            "<table><thead><tr><th>Appel</th><th>Échéance</th><th>Statut</th>"
            "<th>Responsable</th><th>État</th></tr></thead>"
            f"<tbody>{body}</tbody></table></section>"
        )
    brief_html = markdown_brief_to_html(brief_markdown)
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Brief de décision — {html.escape(topic)}</title>
<style>
body {{ font-family: -apple-system, "Segoe UI", Roboto, Arial, sans-serif; line-height: 1.5;
  color: #1c2430; max-width: 860px; margin: 2rem auto; padding: 0 1.2rem; }}
h1 {{ font-size: 1.55rem; border-bottom: 3px solid #1f6f8b; padding-bottom: .4rem; }}
h2 {{ font-size: 1.15rem; margin-top: 1.6rem; color: #14506a; }}
h3 {{ font-size: 1rem; }}
table {{ border-collapse: collapse; width: 100%; font-size: .9rem; margin: .6rem 0; }}
th, td {{ border: 1px solid #c9d3dc; padding: .4rem .5rem; text-align: left; vertical-align: top; }}
th {{ background: #eef4f7; }}
.warning {{ background: #fff7e6; border-left: 4px solid #c47f00; padding: .7rem 1rem; margin: 1rem 0; }}
.meta {{ color: #5a6772; font-size: .85rem; }}
@media print {{ body {{ margin: 0; max-width: none; }} }}
</style>
</head>
<body>
<p class="meta">Généré le {html.escape(stamp)} — brief de décision court, sans l'annexe complète.</p>
<div class="warning"><strong>À relire avant usage.</strong> {html.escape(EXPORT_WARNING)}</div>
{brief_html}
{dates_html}
<footer class="meta"><p>{html.escape(EXPORT_WARNING)}</p></footer>
</body>
</html>
"""


_PDF_REPLACEMENTS = {
    "\u2212": "-", "\u2192": "->", "\u2019": "'", "\u2018": "'",
    "\u201c": '"', "\u201d": '"', "\u2026": "...", "\u2013": "-", "\u2014": "-",
    "\u00a0": " ", "\u202f": " ", "\u2264": "<=", "\u2265": ">=",
    "\u00d7": "x", "\u00b7": "-", "\u2022": "-",
    "\u0153": "oe", "\u0152": "OE", "\u20ac": "EUR",
    "\u00ab": '"', "\u00bb": '"',
}


def _pdf_safe(text: str) -> str:
    value = str(text or "")
    for source, target in _PDF_REPLACEMENTS.items():
        value = value.replace(source, target)
    value = re.sub(r"\*\*(.+?)\*\*", r"\1", value)
    value = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", value)
    value = value.encode("cp1252", errors="replace").decode("cp1252")
    return value


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdf_layout_lines(brief_markdown: str, deadlines=None) -> list[tuple[str, str, float]]:
    """Retourne des lignes (style, texte, espacement avant) pour le PDF."""
    rows = _deadline_rows(deadlines)
    lines: list[tuple[str, str, float]] = []
    for raw in str(brief_markdown or "").splitlines():
        stripped = raw.strip()
        if not stripped or stripped == "---":
            continue
        if stripped.startswith("# "):
            style, text = "title", stripped[2:]
        elif stripped.startswith("## "):
            style, text = "h2", stripped[3:]
        elif stripped.startswith("### "):
            style, text = "h3", stripped[4:]
        else:
            style, text = "body", re.sub(r"^([-*]|\d+\.)\s+", "", stripped)
        lines.append((style, text, 2.0 if style == "body" else 6.0))
    if rows:
        lines.append(("h2", "Dates clés", 8.0))
        for row in rows:
            due = row["date"] + (f" {row['heure']}" if row["heure"] else "")
            label = f"- {row['appel']} : {due} ({row['etat'] or row['statut']})"
            lines.append(("body", label, 1.0))
    lines.append(("note", EXPORT_WARNING, 10.0))
    return lines


def _wrap_pdf_text(text: str, width: int) -> list[str]:
    value = re.sub(r"\s+", " ", _pdf_safe(text)).strip()
    if not value:
        return [""]
    return textwrap.wrap(value, width=width, break_long_words=True, break_on_hyphens=False) or [""]


def build_short_pdf(
    brief_markdown: str,
    *,
    topic: str = config.DEFAULT_TOPIC,
    generated_at: str | None = None,
    evaluated_deadlines=None,
) -> bytes:
    """Construit un PDF A4 minimal (Helvetica, texte sélectionnable) sans dépendance."""
    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    all_lines: list[tuple[str, str, float]] = [
        ("title", topic, 0.0),
        ("meta", f"Généré le {stamp} — brief court, sans l'annexe complète.", 4.0),
    ]
    all_lines.extend(_pdf_layout_lines(brief_markdown, evaluated_deadlines))
    pages: list[list[tuple[str, str, float]]] = []
    current: list[tuple[str, str, float]] = []
    y = 800.0
    for style, text, space_before in all_lines:
        if style == "title":
            font, size, leading, width = "F2", 16.0, 20.0, 66
        elif style == "h2":
            font, size, leading, width = "F2", 12.0, 16.0, 80
        elif style == "h3":
            font, size, leading, width = "F2", 10.5, 14.0, 86
        elif style == "meta":
            font, size, leading, width = "F1", 9.0, 12.0, 96
        elif style == "note":
            font, size, leading, width = "F1", 8.5, 11.0, 100
        else:
            font, size, leading, width = "F1", 10.0, 13.5, 92
        chunks = _wrap_pdf_text(text, width)
        need = space_before + leading * len(chunks)
        if current and y - need < 46:
            pages.append(current)
            current = []
            y = 800.0
        y -= space_before
        for chunk in chunks:
            if y < 40:
                pages.append(current)
                current = []
                y = 800.0
            current.append((font, size, y, chunk))
            y -= leading
    if current or not pages:
        pages.append(current)

    objects: list[bytes] = []

    def add_object(data: bytes) -> int:
        objects.append(data)
        return len(objects)

    # IDs fixes : 1 catalogue, 2 pages, 3 police normale, 4 police grasse.
    objects.extend([
        b"",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ])
    page_ids: list[int] = []
    for page in pages:
        commands = ["BT"]
        for font, size, y_pos, chunk in page:
            commands.append(f"/{font} {size:.1f} Tf")
            commands.append(f"1 0 0 1 48 {y_pos:.1f} Tm")
            commands.append(f"({_pdf_escape(chunk)}) Tj")
        commands.append("ET")
        stream = "\n".join(commands).encode("latin-1", errors="replace")
        content_id = add_object(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
        page_id = add_object(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode("ascii"))
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref_pos = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)


def _write_csv(path: Path, headers: list[str], rows) -> int:
    count = 0
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def export_data(
    store,
    output_dir,
    *,
    evaluated_deadlines=None,
    topic: str = config.DEFAULT_TOPIC,
    generated_at: str | None = None,
    brief_markdown: str = "",
    dashboard_payload: dict | None = None,
    prisma_counts: dict | None = None,
) -> dict:
    """Écrit les exports HTML, PDF, CSV, JSON, RIS, BibTeX, ASReview, PRISMA et journal."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pubs = store.list_publications() if hasattr(store, "list_publications") else []
    trials = store.list_trials() if hasattr(store, "list_trials") else []
    deadlines = list(evaluated_deadlines or [])
    files: dict[str, str] = {}

    html_path = out / "brief_decision.html"
    if brief_markdown:
        html_path.write_text(
            build_short_html(
                brief_markdown, topic=topic, generated_at=stamp, evaluated_deadlines=deadlines
            ),
            encoding="utf-8",
        )
        files["brief_html"] = str(html_path)
        pdf_path = out / "brief_decision.pdf"
        pdf_path.write_bytes(
            build_short_pdf(
                brief_markdown, topic=topic, generated_at=stamp, evaluated_deadlines=deadlines
            )
        )
        files["brief_pdf"] = str(pdf_path)

    article_rows = [
        [
            p.get("id") or "", p.get("source") or "", p.get("source_id") or "",
            p.get("title") or "", p.get("year") or "", p.get("journal") or "",
            p.get("doi") or "", p.get("pmcid") or "", p.get("cited_by") or 0,
            p.get("study_type") or "", ", ".join(p.get("tags") or []),
            p.get("url") or "", p.get("fetched_at") or "",
        ]
        for p in pubs
    ]
    article_headers = [
        "id", "source", "source_id", "titre", "annee", "revue", "doi", "pmcid",
        "citations", "type_etude", "etiquettes", "url", "recupere_le",
    ]
    articles_csv = out / "articles.csv"
    _write_csv(articles_csv, article_headers, article_rows)
    files["articles_csv"] = str(articles_csv)
    articles_json = out / "articles.json"
    articles_json.write_text(json.dumps(pubs, ensure_ascii=False, indent=2), encoding="utf-8")
    files["articles_json"] = str(articles_json)

    trial_rows = [
        [
            t.get("id") or "", t.get("source") or "", t.get("source_id") or "",
            t.get("title") or "", t.get("status") or "", t.get("year") or "",
            ", ".join(t.get("countries") or []), ", ".join(t.get("interventions") or []),
            t.get("sponsor") or "", t.get("study_type") or "",
            ", ".join(t.get("conditions") or []), ", ".join(t.get("tags") or []),
            t.get("url") or "", t.get("fetched_at") or "",
        ]
        for t in trials
    ]
    trial_headers = [
        "id", "source", "source_id", "titre", "statut", "annee", "pays",
        "interventions", "promoteur", "type_etude", "conditions", "etiquettes",
        "url", "recupere_le",
    ]
    trials_csv = out / "essais.csv"
    _write_csv(trials_csv, trial_headers, trial_rows)
    files["trials_csv"] = str(trials_csv)
    trials_json = out / "essais.json"
    trials_json.write_text(json.dumps(trials, ensure_ascii=False, indent=2), encoding="utf-8")
    files["trials_json"] = str(trials_json)

    screening_pubs = select_unique_publications(pubs)
    ris_path = out / "articles.ris"
    ris_path.write_bytes(build_ris(screening_pubs).encode("utf-8"))
    files["articles_ris"] = str(ris_path)
    bib_path = out / "articles.bib"
    bib_path.write_bytes(build_bibtex(screening_pubs).encode("utf-8"))
    files["articles_bib"] = str(bib_path)
    asreview_path = out / "asreview.csv"
    asreview_path.write_bytes(build_asreview_csv(screening_pubs).encode("utf-8"))
    files["asreview_csv"] = str(asreview_path)

    deadline_rows = [
        [
            d.get("id") or "", d.get("appel") or "", d.get("jalon") or "",
            d.get("date") or "", d.get("heure") or "", d.get("statut") or "",
            d.get("responsable") or "", d.get("source") or "",
            d.get("jours_restants") if d.get("jours_restants") is not None else "",
            d.get("etat_libelle") or "", "oui" if d.get("clos") else "non",
            d.get("note") or "",
        ]
        for d in deadlines
    ]
    deadline_headers = [
        "id", "appel", "jalon", "date", "heure", "statut", "responsable", "source",
        "jours_restants", "etat", "clos", "note",
    ]
    deadlines_csv = out / "echeances.csv"
    _write_csv(deadlines_csv, deadline_headers, deadline_rows)
    files["deadlines_csv"] = str(deadlines_csv)
    deadlines_json = out / "echeances.json"
    deadlines_json.write_text(json.dumps(deadlines, ensure_ascii=False, indent=2), encoding="utf-8")
    files["deadlines_json"] = str(deadlines_json)

    review_items = store.list_review_items(limit=None) if hasattr(store, "list_review_items") else []
    review_rows = [
        [
            item.get("id") or "", item.get("kind") or "", item.get("title") or "",
            item.get("classe") or "", item.get("motif") or "", item.get("status") or "",
            item.get("note") or "", item.get("source") or "", item.get("url") or "",
            item.get("first_seen_run") if item.get("first_seen_run") is not None else "",
            item.get("last_seen_run") if item.get("last_seen_run") is not None else "",
            item.get("reviewed_at") or "",
        ]
        for item in review_items
    ]
    review_headers = [
        "id", "type", "titre", "qualification", "motif", "statut", "note", "source",
        "url", "premier_cycle", "dernier_cycle", "relu_le",
    ]
    review_csv = out / "relecture.csv"
    _write_csv(review_csv, review_headers, review_rows)
    files["relecture_csv"] = str(review_csv)
    review_json = out / "relecture.json"
    review_json.write_text(json.dumps(review_items, ensure_ascii=False, indent=2), encoding="utf-8")
    files["relecture_json"] = str(review_json)

    pistes = store.list_pistes(limit=None) if hasattr(store, "list_pistes") else []
    piste_rows = [
        [
            item.get("id") or "", item.get("title") or "", item.get("score") or 0,
            item.get("statut") or "", item.get("decision") or "", item.get("note") or "",
            item.get("seen_count") or 0, item.get("first_seen_run") or "",
            item.get("last_seen_run") or "", len(item.get("evidence") or []),
        ]
        for item in pistes
    ]
    piste_headers = [
        "id", "piste", "score", "evolution", "decision", "note", "cycles_vus",
        "premier_cycle", "dernier_cycle", "preuves",
    ]
    pistes_csv = out / "pistes.csv"
    _write_csv(pistes_csv, piste_headers, piste_rows)
    files["pistes_csv"] = str(pistes_csv)
    pistes_json = out / "pistes.json"
    pistes_json.write_text(json.dumps(pistes, ensure_ascii=False, indent=2), encoding="utf-8")
    files["pistes_json"] = str(pistes_json)

    fiches = store.list_reading_sheets(limit=None) if hasattr(store, "list_reading_sheets") else []
    fiche_rows = [
        [
            item.get("id") or "", item.get("entity_key") or "", item.get("entity_type") or "",
            item.get("title") or "", item.get("design") or "", item.get("population") or "",
            item.get("hormonal_link") or "", item.get("intervention") or "",
            item.get("comparison") or "", item.get("result") or "", item.get("limits") or "",
            item.get("citation") or "", "oui" if item.get("verifie") else "non",
            item.get("status") or "", item.get("note") or "",
        ]
        for item in fiches
    ]
    fiche_headers = [
        "id", "cle", "type", "titre", "design", "population", "lien_hormonal",
        "intervention", "comparateur", "resultat", "limites", "citation", "verifie",
        "statut", "note",
    ]
    fiches_csv = out / "fiches.csv"
    _write_csv(fiches_csv, fiche_headers, fiche_rows)
    files["fiches_csv"] = str(fiches_csv)
    fiches_json = out / "fiches.json"
    fiches_json.write_text(json.dumps(fiches, ensure_ascii=False, indent=2), encoding="utf-8")
    files["fiches_json"] = str(fiches_json)

    alerts = store.list_alerts() if hasattr(store, "list_alerts") else []
    alert_rows = [
        [
            item.get("id") or "", item.get("kind") or "", item.get("title") or "",
            item.get("detail") or "", item.get("source") or "", item.get("url") or "",
            item.get("severity") or "", item.get("status") or "",
            item.get("first_seen_run") if item.get("first_seen_run") is not None else "",
            item.get("last_seen_run") if item.get("last_seen_run") is not None else "",
            item.get("created_at") or "",
        ]
        for item in alerts
    ]
    alert_headers = [
        "id", "type", "titre", "detail", "source", "url", "gravite", "statut",
        "premier_cycle", "dernier_cycle", "cree_le",
    ]
    alertes_csv = out / "alertes.csv"
    _write_csv(alertes_csv, alert_headers, alert_rows)
    files["alertes_csv"] = str(alertes_csv)
    alertes_json = out / "alertes.json"
    alertes_json.write_text(json.dumps(alerts, ensure_ascii=False, indent=2), encoding="utf-8")
    files["alertes_json"] = str(alertes_json)

    journal_entries = (
        store.list_search_log(chronological=True)
        if hasattr(store, "list_search_log") else []
    )
    journal_public = [public_search_entry(entry) for entry in journal_entries]
    journal_csv = out / "journal_recherche.csv"
    _write_csv(journal_csv, JOURNAL_CSV_HEADERS, journal_csv_rows(journal_entries))
    files["journal_recherche_csv"] = str(journal_csv)
    journal_json = out / "journal_recherche.json"
    journal_json.write_text(
        json.dumps(journal_public, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    files["journal_recherche_json"] = str(journal_json)

    fulltext_records = (
        store.list_fulltext_reviews()
        if hasattr(store, "list_fulltext_reviews") else []
    )
    fulltext_rows = build_fulltext_worklist(pubs, review_items, fulltext_records)
    fulltext_csv = out / "texte_integral.csv"
    _write_csv(fulltext_csv, FULLTEXT_CSV_HEADERS, fulltext_csv_rows(fulltext_rows))
    files["texte_integral_csv"] = str(fulltext_csv)
    fulltext_json = out / "texte_integral.json"
    fulltext_json.write_text(
        json.dumps(fulltext_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    files["texte_integral_json"] = str(fulltext_json)

    if prisma_counts is None:
        prisma_counts = build_prisma_counts(
            store, publications=pubs, generated_at=stamp,
            fulltext_reviews=fulltext_records,
        )
    prisma_json = out / "prisma.json"
    prisma_json.write_text(
        json.dumps(prisma_counts, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    files["prisma_json"] = str(prisma_json)

    if dashboard_payload is None:
        try:
            from .dashboard import build_dashboard
            dashboard_payload = build_dashboard(store)
        except Exception:  # noqa: BLE001
            dashboard_payload = {}
    if dashboard_payload:
        dashboard_json = out / "tableau_bord.json"
        dashboard_json.write_text(
            json.dumps(
                {key: value for key, value in dashboard_payload.items() if key != "html"},
                ensure_ascii=False, indent=2, default=str,
            ),
            encoding="utf-8",
        )
        files["tableau_bord_json"] = str(dashboard_json)
        dashboard_html = out / "tableau_bord.html"
        dashboard_html.write_text(
            str(dashboard_payload.get("html") or ""), encoding="utf-8"
        )
        files["tableau_bord_html"] = str(dashboard_html)

    manifest = {
        "genere_le": stamp,
        "avertissement": EXPORT_WARNING,
        "avertissement_revue": REVIEW_EXPORT_WARNING,
        "fichiers": files,
        "compteurs": {
            "articles": len(pubs),
            "essais": len(trials),
            "echeances": len(deadlines),
            "relecture": len(review_items),
            "pistes": len(pistes),
            "fiches": len(fiches),
            "alertes": len(alerts),
            "journal_recherche": len(journal_entries),
            "texte_integral": len(fulltext_rows),
        },
        "prisma": prisma_counts,
    }
    (out / "exports_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest
