"""Stockage SQLite de l'essaim : articles, essais, exécutions, découvertes, vérifications."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import config

SCHEMA_VERSION = 7

# Condition SQL d'un point de reprise encore valide (alias c = cycle_checkpoints, r = runs).
RESUMABLE_CHECKPOINT_SQL = (
    "c.status IN ('en_cours', 'interrompu') "
    "AND r.id IS NOT NULL AND COALESCE(r.status, '') != 'ok'"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS publications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    title TEXT DEFAULT '',
    abstract TEXT DEFAULT '',
    authors TEXT DEFAULT '[]',
    journal TEXT DEFAULT '',
    year INTEGER,
    doi TEXT DEFAULT '',
    pmcid TEXT DEFAULT '',
    cited_by INTEGER DEFAULT 0,
    url TEXT DEFAULT '',
    study_type TEXT DEFAULT '',
    tags TEXT DEFAULT '[]',
    fetched_at TEXT,
    raw TEXT,
    UNIQUE(source, source_id)
);
CREATE TABLE IF NOT EXISTS trials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL DEFAULT 'ctgov',
    source_id TEXT NOT NULL,
    title TEXT DEFAULT '',
    status TEXT DEFAULT '',
    year INTEGER,
    countries TEXT DEFAULT '[]',
    interventions TEXT DEFAULT '[]',
    sponsor TEXT DEFAULT '',
    study_type TEXT DEFAULT '',
    conditions TEXT DEFAULT '[]',
    url TEXT DEFAULT '',
    tags TEXT DEFAULT '[]',
    fetched_at TEXT,
    raw TEXT,
    UNIQUE(source, source_id)
);
CREATE TABLE IF NOT EXISTS france_trials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL UNIQUE,
    title TEXT DEFAULT '',
    status TEXT DEFAULT '',
    year INTEGER,
    countries TEXT DEFAULT '[]',
    interventions TEXT DEFAULT '[]',
    sponsor TEXT DEFAULT '',
    url TEXT DEFAULT '',
    fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT,
    finished_at TEXT,
    topic TEXT,
    status TEXT,
    summary TEXT
);
CREATE TABLE IF NOT EXISTS discoveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    key TEXT,
    title TEXT,
    detail TEXT,
    score REAL,
    evidence TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS verifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    target TEXT,
    kind TEXT,
    status TEXT,
    detail TEXT,
    source TEXT,
    checked_at TEXT,
    extra TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS neon_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    started_at TEXT DEFAULT '',
    finished_at TEXT DEFAULT '',
    status TEXT DEFAULT '',
    model TEXT DEFAULT '',
    thinking_level TEXT DEFAULT '',
    prompt_path TEXT DEFAULT '',
    answer_path TEXT DEFAULT '',
    prompt_chars INTEGER DEFAULT 0,
    answer_chars INTEGER DEFAULT 0,
    elapsed_s REAL DEFAULT 0.0,
    error TEXT DEFAULT '',
    answer TEXT DEFAULT '',
    created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS neon_queries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    neon_run_id INTEGER,
    proposed_run_id INTEGER,
    query TEXT NOT NULL,
    normalized TEXT NOT NULL,
    created_at TEXT DEFAULT '',
    used_at TEXT DEFAULT '',
    used_run_id INTEGER
);
CREATE INDEX IF NOT EXISTS idx_neon_queries_pending ON neon_queries(used_at);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    normalized TEXT NOT NULL UNIQUE,
    status TEXT DEFAULT 'à faire',
    horizon TEXT DEFAULT '',
    first_seen_run INTEGER,
    last_seen_run INTEGER,
    seen_count INTEGER DEFAULT 0,
    created_at TEXT DEFAULT '',
    updated_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS action_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_id INTEGER NOT NULL,
    run_id INTEGER,
    event TEXT NOT NULL,
    detail TEXT DEFAULT '',
    created_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_action_events_action ON action_events(action_id);
CREATE TABLE IF NOT EXISTS french_watch (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    title TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    url TEXT DEFAULT '',
    published_at TEXT DEFAULT '',
    kind TEXT DEFAULT '',
    doi TEXT DEFAULT '',
    tags TEXT DEFAULT '[]',
    duplicate_of TEXT DEFAULT '',
    first_seen_at TEXT,
    first_seen_run INTEGER,
    last_seen_at TEXT,
    last_run_id INTEGER,
    raw TEXT,
    UNIQUE(source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_french_watch_source ON french_watch(source);
CREATE TABLE IF NOT EXISTS french_source_health (
    source TEXT PRIMARY KEY,
    label TEXT DEFAULT '',
    last_run_id INTEGER,
    last_run_at TEXT DEFAULT '',
    last_state TEXT DEFAULT '',
    last_items INTEGER DEFAULT 0,
    last_items_recent INTEGER DEFAULT 0,
    last_items_old INTEGER DEFAULT 0,
    last_items_undated INTEGER DEFAULT 0,
    last_item_date TEXT DEFAULT '',
    last_recent_item_date TEXT DEFAULT '',
    last_error TEXT DEFAULT '',
    last_success_run INTEGER,
    last_success_at TEXT DEFAULT '',
    silence_cycles INTEGER DEFAULT 0,
    error_cycles INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS source_diagnostics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    checked_at TEXT NOT NULL,
    source TEXT NOT NULL,
    label TEXT DEFAULT '',
    statut TEXT DEFAULT '',
    joignable INTEGER DEFAULT 0,
    elements INTEGER DEFAULT 0,
    elements_recents INTEGER DEFAULT 0,
    elements_anciens INTEGER DEFAULT 0,
    elements_sans_date INTEGER DEFAULT 0,
    dernier_element TEXT DEFAULT '',
    dernier_element_recent TEXT DEFAULT '',
    age_jours REAL,
    seuil_jours INTEGER DEFAULT 0,
    fraicheur TEXT DEFAULT '',
    reference TEXT DEFAULT '',
    alerte TEXT DEFAULT '',
    detail TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_source_diagnostics_checked ON source_diagnostics(checked_at);
CREATE TABLE IF NOT EXISTS cycle_checkpoints (
    run_id INTEGER PRIMARY KEY,
    updated_at TEXT NOT NULL,
    status TEXT DEFAULT 'en_cours',
    state TEXT DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_cycle_checkpoints_status ON cycle_checkpoints(status, updated_at);
CREATE TABLE IF NOT EXISTS cycle_history (
    run_id INTEGER PRIMARY KEY,
    recorded_at TEXT NOT NULL,
    cycle_status TEXT DEFAULT '',
    duration_s REAL DEFAULT 0,
    papers INTEGER DEFAULT 0,
    trials INTEGER DEFAULT 0,
    pmc_papers INTEGER DEFAULT 0,
    french_unique INTEGER DEFAULT 0,
    french_duplicates INTEGER DEFAULT 0,
    actions_total INTEGER DEFAULT 0,
    actions_open INTEGER DEFAULT 0,
    actions_closed INTEGER DEFAULT 0,
    benchmark_total INTEGER DEFAULT 0,
    benchmark_ecarts INTEGER DEFAULT 0,
    benchmark_a_reconfirmer INTEGER DEFAULT 0,
    benchmark_confirmes INTEGER DEFAULT 0,
    deadlines_open INTEGER DEFAULT 0,
    next_deadline_date TEXT DEFAULT '',
    neon_status TEXT DEFAULT '',
    neon_elapsed_s REAL DEFAULT 0,
    prompt_chars INTEGER DEFAULT 0,
    prompt_margin INTEGER DEFAULT 0,
    sources_ok INTEGER DEFAULT 0,
    sources_empty INTEGER DEFAULT 0,
    sources_error INTEGER DEFAULT 0,
    report_chars INTEGER DEFAULT 0,
    brief_chars INTEGER DEFAULT 0,
    details TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS review_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_key TEXT NOT NULL UNIQUE,
    kind TEXT DEFAULT '',
    title TEXT DEFAULT '',
    detail TEXT DEFAULT '',
    source TEXT DEFAULT '',
    url TEXT DEFAULT '',
    classe TEXT DEFAULT '',
    motif TEXT DEFAULT '',
    status TEXT DEFAULT 'a_verifier',
    note TEXT DEFAULT '',
    first_seen_run INTEGER,
    last_seen_run INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    reviewed_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_review_items_status ON review_items(status, updated_at);
CREATE TABLE IF NOT EXISTS pistes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    piste_key TEXT NOT NULL UNIQUE,
    title TEXT DEFAULT '',
    detail TEXT DEFAULT '',
    score REAL DEFAULT 0,
    statut TEXT DEFAULT 'nouvelle',
    decision TEXT DEFAULT 'a_valider',
    note TEXT DEFAULT '',
    seen_count INTEGER DEFAULT 0,
    first_seen_run INTEGER,
    last_seen_run INTEGER,
    evidence TEXT DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pistes_decision ON pistes(decision, updated_at);
CREATE TABLE IF NOT EXISTS app_state (
    key TEXT PRIMARY KEY,
    value TEXT DEFAULT '',
    updated_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS evidence_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_key TEXT NOT NULL,
    canonical_key TEXT NOT NULL,
    link_type TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(entity_type, entity_key, canonical_key)
);
CREATE INDEX IF NOT EXISTS idx_evidence_links_canonical ON evidence_links(entity_type, canonical_key);
CREATE TABLE IF NOT EXISTS merge_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    left_key TEXT NOT NULL,
    right_key TEXT NOT NULL,
    reason TEXT DEFAULT '',
    confidence REAL DEFAULT 0,
    status TEXT DEFAULT 'a_valider',
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    reviewed_at TEXT DEFAULT '',
    UNIQUE(entity_type, left_key, right_key)
);
CREATE INDEX IF NOT EXISTS idx_merge_candidates_status ON merge_candidates(status);
CREATE TABLE IF NOT EXISTS reading_sheets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_key TEXT NOT NULL UNIQUE,
    entity_type TEXT DEFAULT '',
    title TEXT DEFAULT '',
    design TEXT DEFAULT '',
    population TEXT DEFAULT '',
    hormonal_link TEXT DEFAULT '',
    intervention TEXT DEFAULT '',
    comparison TEXT DEFAULT '',
    result TEXT DEFAULT '',
    limits TEXT DEFAULT '',
    citation TEXT DEFAULT '',
    verifie INTEGER DEFAULT 0,
    status TEXT DEFAULT 'a_relire',
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reading_sheets_status ON reading_sheets(status, updated_at);
CREATE TABLE IF NOT EXISTS event_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_key TEXT NOT NULL UNIQUE,
    kind TEXT DEFAULT '',
    title TEXT DEFAULT '',
    detail TEXT DEFAULT '',
    source TEXT DEFAULT '',
    url TEXT DEFAULT '',
    severity TEXT DEFAULT 'info',
    status TEXT DEFAULT 'nouvelle',
    first_seen_run INTEGER,
    last_seen_run INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_event_alerts_kind ON event_alerts(kind, status);
CREATE TABLE IF NOT EXISTS review_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    review_item_id INTEGER NOT NULL,
    old_status TEXT DEFAULT '',
    new_status TEXT DEFAULT '',
    old_note TEXT DEFAULT '',
    new_note TEXT DEFAULT '',
    old_classe TEXT DEFAULT '',
    new_classe TEXT DEFAULT '',
    old_motif TEXT DEFAULT '',
    new_motif TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_review_decisions_item ON review_decisions(review_item_id);
CREATE TABLE IF NOT EXISTS qualification_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_key TEXT NOT NULL UNIQUE,
    kind TEXT DEFAULT '',
    pattern TEXT NOT NULL,
    classe TEXT DEFAULT '',
    motif TEXT DEFAULT '',
    active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS search_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    searched_at TEXT NOT NULL,
    source TEXT NOT NULL,
    query TEXT NOT NULL,
    scope TEXT DEFAULT 'publication',
    results_count INTEGER DEFAULT 0,
    filtered_count INTEGER DEFAULT 0,
    retained_count INTEGER DEFAULT 0,
    new_count INTEGER DEFAULT 0,
    duplicate_count INTEGER DEFAULT 0,
    error TEXT DEFAULT '',
    details TEXT DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_search_log_date ON search_log(searched_at);
CREATE INDEX IF NOT EXISTS idx_search_log_source ON search_log(source, scope);
CREATE INDEX IF NOT EXISTS idx_search_log_run ON search_log(run_id);
CREATE TABLE IF NOT EXISTS fulltext_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_key TEXT NOT NULL UNIQUE,
    status TEXT DEFAULT 'a_recuperer',
    exclusion_reason TEXT DEFAULT '',
    exclusion_detail TEXT DEFAULT '',
    retrieval_detail TEXT DEFAULT '',
    retrieval_source TEXT DEFAULT '',
    retrieval_url TEXT DEFAULT '',
    license TEXT DEFAULT '',
    text_file TEXT DEFAULT '',
    text_sha256 TEXT DEFAULT '',
    text_chars INTEGER DEFAULT 0,
    retrieved_at TEXT DEFAULT '',
    decided_at TEXT DEFAULT '',
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_fulltext_reviews_status ON fulltext_reviews(status, updated_at);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _loads(value, default):
    try:
        parsed = json.loads(value) if value else default
        return parsed if isinstance(parsed, type(default)) else default
    except (json.JSONDecodeError, TypeError):
        return default


def _text(value) -> str:
    return "" if value is None else str(value)


def _release_neon_ids(conn, query_ids, run_id) -> None:
    ids: list[int] = []
    for value in query_ids or []:
        try:
            ids.append(int(value))
        except (TypeError, ValueError):
            continue
    if not ids:
        return
    placeholders = ",".join("?" for _ in ids)
    conn.execute(
        f"UPDATE neon_queries SET used_at='', used_run_id=NULL "
        f"WHERE id IN ({placeholders}) AND used_run_id=?",
        (*ids, int(run_id)),
    )


class Store:
    def __init__(self, path=None):
        self.path = Path(path) if path else config.DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            current = int(conn.execute("PRAGMA user_version").fetchone()[0] or 0)
            if current > SCHEMA_VERSION:
                raise RuntimeError(
                    f"base au schéma {current} plus récent que le code ({SCHEMA_VERSION})"
                )
            conn.executescript(SCHEMA)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(verifications)")}
            if "extra" not in columns:
                conn.execute("ALTER TABLE verifications ADD COLUMN extra TEXT DEFAULT '{}'")
            health_columns = {
                "last_items_recent": "INTEGER DEFAULT 0",
                "last_items_old": "INTEGER DEFAULT 0",
                "last_items_undated": "INTEGER DEFAULT 0",
                "last_item_date": "TEXT DEFAULT ''",
                "last_recent_item_date": "TEXT DEFAULT ''",
            }
            existing_health = {
                row["name"] for row in conn.execute("PRAGMA table_info(french_source_health)")
            }
            health_migrated = False
            for name, ddl in health_columns.items():
                if name not in existing_health:
                    conn.execute(f"ALTER TABLE french_source_health ADD COLUMN {name} {ddl}")
                    health_migrated = True
            diagnostics_columns = {
                "fraicheur": "TEXT DEFAULT ''",
                "reference": "TEXT DEFAULT ''",
            }
            existing_diagnostics = {
                row["name"] for row in conn.execute("PRAGMA table_info(source_diagnostics)")
            }
            for name, ddl in diagnostics_columns.items():
                if name not in existing_diagnostics:
                    conn.execute(f"ALTER TABLE source_diagnostics ADD COLUMN {name} {ddl}")
            if current < 2 and health_migrated:
                # Les anciens last_success_* comptaient tout élément (même ancien) :
                # on les vide pour ne pas afficher un faux succès récent après migration.
                conn.execute(
                    "UPDATE french_source_health SET last_success_run=NULL, last_success_at='', "
                    "last_items_recent=0"
                )
            if current != SCHEMA_VERSION:
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # -- publications ------------------------------------------------------
    def upsert_publication(self, p: dict) -> bool:
        source = p.get("source") or "unknown"
        sid = str(p.get("source_id") or "")
        if not sid:
            raise ValueError("source_id manquant pour une publication")
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM publications WHERE source=? AND source_id=?", (source, sid)
            ).fetchone()
            if row is None:
                conn.execute(
                    """INSERT INTO publications
                    (source, source_id, title, abstract, authors, journal, year, doi, pmcid, cited_by, url, fetched_at, raw)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        source, sid, p.get("title") or "", p.get("abstract") or "",
                        json.dumps(p.get("authors") or [], ensure_ascii=False),
                        p.get("journal") or "", p.get("year"), p.get("doi") or "", p.get("pmcid") or "",
                        int(p.get("cited_by") or 0), p.get("url") or "", _now(),
                        json.dumps(p, ensure_ascii=False),
                    ),
                )
                return True
            merged = {key: (row[key] if row[key] else (p.get(key) or "")) for key in ("title", "abstract", "journal", "doi", "pmcid", "url")}
            year = row["year"] if row["year"] is not None else p.get("year")
            cited = max(int(row["cited_by"] or 0), int(p.get("cited_by") or 0))
            conn.execute(
                """UPDATE publications SET title=?, abstract=?, journal=?, year=?, doi=?, pmcid=?, cited_by=?, url=?
                   WHERE id=?""",
                (merged["title"], merged["abstract"], merged["journal"], year, merged["doi"], merged["pmcid"], cited, merged["url"], row["id"]),
            )
            return False

    def update_publication_analysis(self, pid: int, study_type: str, tags: list[str]) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE publications SET study_type=?, tags=? WHERE id=?",
                (study_type or "", json.dumps(tags or [], ensure_ascii=False), pid),
            )

    def _pub_from_row(self, row) -> dict:
        item = dict(row)
        item["authors"] = _loads(item.get("authors"), [])
        item["tags"] = _loads(item.get("tags"), [])
        return item

    def list_publications(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM publications ORDER BY COALESCE(cited_by,0) DESC, COALESCE(year,0) DESC, id DESC").fetchall()
        return [self._pub_from_row(r) for r in rows]

    # -- essais ------------------------------------------------------------
    def upsert_trial(self, t: dict) -> bool:
        source = t.get("source") or "ctgov"
        sid = str(t.get("source_id") or "")
        if not sid:
            raise ValueError("source_id manquant pour un essai")
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM trials WHERE source=? AND source_id=?", (source, sid)).fetchone()
            if row is None:
                conn.execute(
                    """INSERT INTO trials
                    (source, source_id, title, status, year, countries, interventions, sponsor, study_type, conditions, url, fetched_at, raw)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        source, sid, t.get("title") or "", t.get("status") or "", t.get("year"),
                        json.dumps(t.get("countries") or [], ensure_ascii=False),
                        json.dumps(t.get("interventions") or [], ensure_ascii=False),
                        t.get("sponsor") or "", t.get("study_type") or "",
                        json.dumps(t.get("conditions") or [], ensure_ascii=False),
                        t.get("url") or "", _now(), json.dumps(t, ensure_ascii=False),
                    ),
                )
                return True
            conn.execute(
                """UPDATE trials SET title=?, status=?, year=?, countries=?, interventions=?, sponsor=?, study_type=?, conditions=?, url=?
                   WHERE id=?""",
                (
                    t.get("title") or row["title"], t.get("status") or row["status"],
                    t.get("year") if t.get("year") is not None else row["year"],
                    json.dumps(t.get("countries") or _loads(row["countries"], []), ensure_ascii=False),
                    json.dumps(t.get("interventions") or _loads(row["interventions"], []), ensure_ascii=False),
                    t.get("sponsor") or row["sponsor"], t.get("study_type") or row["study_type"],
                    json.dumps(t.get("conditions") or _loads(row["conditions"], []), ensure_ascii=False),
                    t.get("url") or row["url"], row["id"],
                ),
            )
            return False

    def update_trial_tags(self, tid: int, tags: list[str]) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE trials SET tags=? WHERE id=?", (json.dumps(tags or [], ensure_ascii=False), tid))

    def _trial_from_row(self, row) -> dict:
        item = dict(row)
        for key, default in (("countries", []), ("interventions", []), ("conditions", []), ("tags", [])):
            item[key] = _loads(item.get(key), default)
        return item

    def list_trials(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM trials ORDER BY COALESCE(year,0) DESC, id DESC").fetchall()
        return [self._trial_from_row(r) for r in rows]

    # -- veille France (essais migraine actifs avec site en France) ----------
    def upsert_france_trial(self, t: dict) -> bool:
        sid = str(t.get("source_id") or "")
        if not sid:
            raise ValueError("source_id manquant pour un essai France")
        values = (
            t.get("title") or "", t.get("status") or "", t.get("year"),
            json.dumps(t.get("countries") or [], ensure_ascii=False),
            json.dumps(t.get("interventions") or [], ensure_ascii=False),
            t.get("sponsor") or "", t.get("url") or "",
        )
        with self._conn() as conn:
            row = conn.execute("SELECT id FROM france_trials WHERE source_id=?", (sid,)).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO france_trials (source_id, title, status, year, countries, interventions, sponsor, url, fetched_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (sid, *values, _now()),
                )
                return True
            conn.execute(
                "UPDATE france_trials SET title=?, status=?, year=?, countries=?, interventions=?, sponsor=?, url=? WHERE source_id=?",
                (*values, sid),
            )
            return False

    def list_france_trials(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM france_trials ORDER BY COALESCE(year,0) DESC, source_id").fetchall()
        out = []
        for row in rows:
            item = dict(row)
            for key in ("countries", "interventions"):
                item[key] = _loads(item.get(key), [])
            out.append(item)
        return out

    # -- veille ciblée des sources françaises -------------------------------
    def upsert_french_item(self, item: dict, run_id=None, duplicate_of: str = "") -> tuple[bool, int]:
        source = str(item.get("source") or "unknown")
        sid = str(item.get("source_id") or "")
        if not sid:
            raise ValueError("source_id manquant pour un élément de veille française")
        now = _now()
        values = (
            item.get("title") or "", item.get("summary") or "", item.get("url") or "",
            item.get("published_at") or "", item.get("kind") or "", item.get("doi") or "",
            json.dumps(item.get("tags") or [], ensure_ascii=False),
            str(duplicate_of or ""),
        )
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id, duplicate_of, published_at FROM french_watch WHERE source=? AND source_id=?", (source, sid)
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    """INSERT INTO french_watch
                    (source, source_id, title, summary, url, published_at, kind, doi, tags, duplicate_of,
                     first_seen_at, first_seen_run, last_seen_at, last_run_id, raw)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (source, sid, *values, now, run_id, now, run_id, json.dumps(item, ensure_ascii=False, default=str)),
                )
                return True, int(cur.lastrowid)
            dup = duplicate_of or row["duplicate_of"] or ""
            published_at = row["published_at"] or values[3]
            conn.execute(
                """UPDATE french_watch SET title=?, summary=?, url=?, published_at=?, kind=?, doi=?, tags=?,
                   duplicate_of=?, last_seen_at=?, last_run_id=? WHERE id=?""",
                (*values[:3], published_at, *values[4:7], dup, now, run_id, row["id"]),
            )
            return False, int(row["id"])

    def list_french_items(self, include_duplicates: bool = True) -> list[dict]:
        query = "SELECT * FROM french_watch"
        if not include_duplicates:
            query += " WHERE duplicate_of IS NULL OR duplicate_of = ''"
        query += " ORDER BY COALESCE(NULLIF(published_at,''), substr(first_seen_at,1,10)) DESC, id DESC"
        with self._conn() as conn:
            rows = conn.execute(query).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["tags"] = _loads(item.get("tags"), [])
            out.append(item)
        return out

    # -- exécutions ----------------------------------------------------------
    def start_run(self, topic: str) -> int:
        with self._conn() as conn:
            cur = conn.execute("INSERT INTO runs (started_at, topic, status) VALUES (?,?,?)", (_now(), topic, "running"))
            return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, summary: dict) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE runs SET finished_at=?, status=?, summary=? WHERE id=?",
                (_now(), status, json.dumps(summary, ensure_ascii=False), run_id),
            )

    def last_run(self) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
        if row is None:
            return None
        item = dict(row)
        item["summary"] = _loads(item.get("summary"), {})
        return item

    def last_cycle_run(self) -> dict | None:
        """Dernier cycle complet (résumé contenant scout), hors vérification ou Neon seul."""
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 50").fetchall()
        for row in rows:
            item = dict(row)
            summary = _loads(item.get("summary"), {})
            item["summary"] = summary
            if isinstance(summary, dict) and "scout" in summary:
                return item
        return self.last_run()

    def get_run(self, run_id: int) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id=?", (int(run_id),)).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["summary"] = _loads(item.get("summary"), {})
        return item

    # -- actions suivies -----------------------------------------------------
    def _actions_with_events(self, conn) -> list[dict]:
        rows = conn.execute("SELECT * FROM actions ORDER BY id ASC").fetchall()
        events = conn.execute("SELECT * FROM action_events ORDER BY id ASC").fetchall()
        by_action: dict[int, list[dict]] = {}
        for event in events:
            item = dict(event)
            by_action.setdefault(int(item["action_id"]), []).append(item)
        out = []
        for row in rows:
            item = dict(row)
            item["events"] = by_action.get(int(item["id"]), [])
            out.append(item)
        return out

    def sync_actions(self, run_id, items, source: str = "neon", now=None) -> list[dict]:
        """Rapproche les actions d'un cycle du registre, crée les nouvelles et journalise les passages.

        `now` fixe l'horodatage des créations et passages (défaut : heure UTC courante).
        """
        from .actions import ACTION_MATCH_THRESHOLD, action_similarity, canonical_action_status, normalize_action_text

        now = str(now) if now else _now()
        tracked_ids: list[int] = []
        with self._conn() as conn:
            existing = self._actions_with_events(conn)
            by_normalized = {item["normalized"]: item for item in existing}
            seen_keys: set[str] = set()
            for raw in items or []:
                if isinstance(raw, str):
                    raw = {"text": raw}
                if not isinstance(raw, dict):
                    continue
                title = str(raw.get("title") or raw.get("text") or "").strip()
                normalized = normalize_action_text(title)
                if not normalized or normalized in seen_keys:
                    continue
                seen_keys.add(normalized)
                horizon = str(raw.get("horizon") or "").strip()
                source_label = str(raw.get("source") or source or "").strip()
                try:
                    status = canonical_action_status(raw.get("status") or "à faire")
                except ValueError:
                    status = "à faire"
                match = by_normalized.get(normalized)
                if match is None:
                    best_score = 0.0
                    for candidate in existing:
                        if int(candidate["id"]) in tracked_ids:
                            continue
                        score = action_similarity(title, candidate["title"])
                        if score > best_score:
                            best_score = score
                            match = candidate
                    if match is not None and best_score < ACTION_MATCH_THRESHOLD:
                        match = None
                if match is None:
                    cur = conn.execute(
                        "INSERT INTO actions (title, normalized, status, horizon, first_seen_run, last_seen_run, seen_count, created_at, updated_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (title, normalized, status, horizon, run_id, run_id, 1, now, now),
                    )
                    action_id = int(cur.lastrowid)
                    detail = horizon or source_label
                    conn.execute(
                        "INSERT INTO action_events (action_id, run_id, event, detail, created_at) VALUES (?,?,?,?,?)",
                        (action_id, run_id, "apparue", detail, now),
                    )
                    fresh = conn.execute("SELECT * FROM actions WHERE id=?", (action_id,)).fetchone()
                    created = dict(fresh)
                    created["events"] = []
                    existing.append(created)
                    by_normalized[normalized] = created
                    tracked_ids.append(action_id)
                    continue
                action_id = int(match["id"])
                already_seen = run_id is not None and match.get("last_seen_run") == run_id
                new_horizon = match.get("horizon") or horizon
                new_count = int(match.get("seen_count") or 0) + (0 if already_seen else 1)
                new_last = run_id if run_id is not None else match.get("last_seen_run")
                conn.execute(
                    "UPDATE actions SET horizon=?, last_seen_run=?, seen_count=?, updated_at=? WHERE id=?",
                    (new_horizon, new_last, new_count, now, action_id),
                )
                match["horizon"] = new_horizon
                match["last_seen_run"] = new_last
                match["seen_count"] = new_count
                match["updated_at"] = now
                if not already_seen:
                    conn.execute(
                        "INSERT INTO action_events (action_id, run_id, event, detail, created_at) VALUES (?,?,?,?,?)",
                        (action_id, run_id, "revue", horizon or source_label, now),
                    )
                if action_id not in tracked_ids:
                    tracked_ids.append(action_id)
            everything = self._actions_with_events(conn)
        by_id = {int(item["id"]): item for item in everything}
        return [by_id[action_id] for action_id in tracked_ids if action_id in by_id]

    def list_actions(self) -> list[dict]:
        with self._conn() as conn:
            return self._actions_with_events(conn)

    def update_action_status(self, action_id: int, status=None, note: str = "", run_id=None) -> dict:
        """Change le statut d'une action et/ou ajoute une note, avec événement d'historique."""
        from .actions import canonical_action_status

        now = _now()
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM actions WHERE id=?", (int(action_id),)).fetchone()
            if row is None:
                raise ValueError(f"Action introuvable : {action_id}")
            current = dict(row)
            new_status = current.get("status") or "à faire"
            if status is not None and str(status).strip() != "":
                new_status = canonical_action_status(status)
            note = str(note or "").strip()
            if new_status != current.get("status"):
                detail = f"{current.get('status') or 'à faire'} → {new_status}"
                if note:
                    detail += f" — {note}"
                conn.execute("UPDATE actions SET status=?, updated_at=? WHERE id=?", (new_status, now, int(action_id)))
                conn.execute(
                    "INSERT INTO action_events (action_id, run_id, event, detail, created_at) VALUES (?,?,?,?,?)",
                    (int(action_id), run_id, "statut", detail, now),
                )
            elif note:
                conn.execute("UPDATE actions SET updated_at=? WHERE id=?", (now, int(action_id)))
                conn.execute(
                    "INSERT INTO action_events (action_id, run_id, event, detail, created_at) VALUES (?,?,?,?,?)",
                    (int(action_id), run_id, "note", note, now),
                )
        action = next((item for item in self.list_actions() if int(item["id"]) == int(action_id)), None)
        if action is None:
            raise ValueError(f"Action introuvable : {action_id}")
        return action

    def merge_actions(self, source_id: int, target_id: int, note: str = "") -> dict:
        """Fusionne une action en double dans l'action cible et reconstruit son historique."""
        target_id, source_id = int(target_id), int(source_id)
        if target_id == source_id:
            raise ValueError("Les identifiants source et cible doivent être différents.")
        now = _now()
        note = str(note or "").strip()
        suffix = f" — {note}" if note else ""
        with self._conn() as conn:
            target_row = conn.execute("SELECT * FROM actions WHERE id=?", (target_id,)).fetchone()
            source_row = conn.execute("SELECT * FROM actions WHERE id=?", (source_id,)).fetchone()
            if target_row is None:
                raise ValueError(f"Action introuvable : {target_id}")
            if source_row is None:
                raise ValueError(f"Action introuvable : {source_id}")
            target = dict(target_row)
            source = dict(source_row)
            source_events = conn.execute(
                "SELECT * FROM action_events WHERE action_id=? ORDER BY id ASC", (source_id,)
            ).fetchall()
            for event_row in source_events:
                event = dict(event_row)
                event_name = event.get("event") or "note"
                detail = event.get("detail") or ""
                if event_name == "apparue":
                    conn.execute(
                        "INSERT INTO action_events (action_id, run_id, event, detail, created_at) VALUES (?,?,?,?,?)",
                        (target_id, event.get("run_id"), "revue", f"fusion de l'action #{source_id}{suffix}", event.get("created_at") or now),
                    )
                else:
                    if note and event_name in ("statut", "note"):
                        detail = f"{detail}{suffix}" if detail else note
                    conn.execute(
                        "INSERT INTO action_events (action_id, run_id, event, detail, created_at) VALUES (?,?,?,?,?)",
                        (target_id, event.get("run_id"), event_name, detail, event.get("created_at") or now),
                    )
            history_runs = conn.execute(
                "SELECT run_id, event FROM action_events WHERE action_id=? AND event IN ('apparue','revue')",
                (target_id,),
            ).fetchall()
            runs = sorted({int(row["run_id"]) for row in history_runs if row["run_id"] is not None})
            first_seen = runs[0] if runs else target.get("first_seen_run")
            last_seen = runs[-1] if runs else target.get("last_seen_run")
            seen_count = max(
                len(runs),
                int(target.get("seen_count") or 0),
                int(source.get("seen_count") or 0),
            ) if runs else max(int(target.get("seen_count") or 0), int(source.get("seen_count") or 0))
            horizon = target.get("horizon") or ""
            source_last = source.get("last_seen_run")
            target_last = target.get("last_seen_run")
            if source.get("horizon") and (source_last is not None and (target_last is None or source_last >= target_last)):
                horizon = source.get("horizon")
            conn.execute(
                "UPDATE actions SET horizon=?, first_seen_run=?, last_seen_run=?, seen_count=?, updated_at=? WHERE id=?",
                (horizon, first_seen, last_seen, seen_count, now, target_id),
            )
            conn.execute("DELETE FROM action_events WHERE action_id=?", (source_id,))
            conn.execute("DELETE FROM actions WHERE id=?", (source_id,))
        merged = next((item for item in self.list_actions() if int(item["id"]) == target_id), None)
        if merged is None:
            raise ValueError(f"Action introuvable : {target_id}")
        return merged

    # -- découvertes et vérifications ----------------------------------------
    def save_discoveries(self, run_id: int, items: list[dict]) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM discoveries WHERE run_id=?", (run_id,))
            for item in items:
                conn.execute(
                    "INSERT INTO discoveries (run_id, key, title, detail, score, evidence, created_at) VALUES (?,?,?,?,?,?,?)",
                    (run_id, item.get("key", ""), item.get("title", ""), item.get("detail", ""), float(item.get("score") or 0.0),
                     json.dumps(item.get("evidence") or [], ensure_ascii=False), _now()),
                )

    def get_discoveries(self, run_id: int) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM discoveries WHERE run_id=? ORDER BY score DESC, id ASC", (run_id,)).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["evidence"] = _loads(item.get("evidence"), [])
            out.append(item)
        return out

    def latest_discoveries(self, run_id: int | None = None) -> list[dict]:
        if run_id is not None:
            items = self.get_discoveries(run_id)
            if items:
                return items
        with self._conn() as conn:
            row = conn.execute(
                "SELECT run_id FROM discoveries WHERE run_id IS NOT NULL ORDER BY id DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return []
        return self.get_discoveries(int(row["run_id"]))

    def save_verifications(self, run_id: int, items: list[dict]) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM verifications WHERE run_id=?", (run_id,))
            for item in items:
                extra = {
                    key: item[key]
                    for key in (
                        "label", "figure", "reference_date", "auto_status",
                        "review_status", "review_status_label", "proof_source",
                        "proof_checked_at", "proof_next_review", "proof_note",
                        "review_due",
                    )
                    if key in item and item.get(key) not in (None, "")
                }
                conn.execute(
                    "INSERT INTO verifications (run_id, target, kind, status, detail, source, checked_at, extra) VALUES (?,?,?,?,?,?,?,?)",
                    (run_id, item.get("target", ""), item.get("kind", ""), item.get("status", ""), item.get("detail", ""), item.get("source", ""), _now(), json.dumps(extra, ensure_ascii=False)),
                )

    def get_verifications(self, run_id: int) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM verifications WHERE run_id=? ORDER BY kind DESC, id ASC", (run_id,)).fetchall()
        items: list[dict] = []
        for row in rows:
            item = dict(row)
            extra = _loads(item.pop("extra", "{}"), {})
            for key, value in extra.items():
                item.setdefault(key, value)
            items.append(item)
        return items

    def latest_verifications(self, run_id: int | None = None) -> list[dict]:
        if run_id is not None:
            items = self.get_verifications(run_id)
            if items:
                return items
        with self._conn() as conn:
            row = conn.execute(
                "SELECT run_id FROM verifications WHERE run_id IS NOT NULL ORDER BY id DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return []
        return self.get_verifications(int(row["run_id"]))

    # -- analyses Gemini Neon ------------------------------------------------
    def save_neon_run(self, record: dict) -> int:
        rec = record or {}
        now = _now()
        run_id = rec.get("run_id")
        if run_id is not None:
            run_id = int(run_id)
        values = (
            run_id,
            _text(rec.get("started_at")) or now,
            _text(rec.get("finished_at")) or now,
            _text(rec.get("status")),
            _text(rec.get("model")),
            _text(rec.get("thinking_level")),
            _text(rec.get("prompt_path")),
            _text(rec.get("answer_path")),
            int(rec.get("prompt_chars") or 0),
            int(rec.get("answer_chars") or 0),
            float(rec.get("elapsed_s") or 0.0),
            _text(rec.get("error")),
            _text(rec.get("answer")),
            _text(rec.get("created_at")) or now,
        )
        with self._conn() as conn:
            cur = conn.execute(
                """INSERT INTO neon_runs
                (run_id, started_at, finished_at, status, model, thinking_level, prompt_path,
                 answer_path, prompt_chars, answer_chars, elapsed_s, error, answer, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                values,
            )
            return int(cur.lastrowid)

    def last_neon_run(self, ok_only: bool = False) -> dict | None:
        query = "SELECT * FROM neon_runs"
        if ok_only:
            query += " WHERE status='ok'"
        query += " ORDER BY id DESC LIMIT 1"
        with self._conn() as conn:
            row = conn.execute(query).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["id"] = int(item["id"])
        item["run_id"] = int(item["run_id"]) if item.get("run_id") is not None else None
        item["prompt_chars"] = int(item.get("prompt_chars") or 0)
        item["answer_chars"] = int(item.get("answer_chars") or 0)
        item["elapsed_s"] = float(item.get("elapsed_s") or 0.0)
        for key in (
            "started_at",
            "finished_at",
            "status",
            "model",
            "thinking_level",
            "prompt_path",
            "answer_path",
            "error",
            "answer",
            "created_at",
        ):
            item[key] = _text(item.get(key))
        return item

    def last_neon_answer(self) -> str:
        row = self.last_neon_run(ok_only=True)
        return row["answer"] if row else ""

    def neon_run_for(self, run_id, ok_only: bool = False) -> dict | None:
        """Dernier appel Neon enregistré pour un cycle donné."""
        query = "SELECT * FROM neon_runs WHERE run_id=?"
        if ok_only:
            query += " AND status='ok'"
        query += " ORDER BY id DESC LIMIT 1"
        with self._conn() as conn:
            row = conn.execute(query, (int(run_id),)).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["prompt_chars"] = int(item.get("prompt_chars") or 0)
        item["elapsed_s"] = float(item.get("elapsed_s") or 0.0)
        return item

    # -- requêtes proposées par Neon -----------------------------------------
    def save_neon_queries(self, neon_run_id, proposed_run_id, queries) -> list[str]:
        """Enregistre les requêtes validées ; écarte tout doublon de l'historique."""
        now = _now()
        saved: list[str] = []
        with self._conn() as conn:
            for raw in queries or []:
                query = " ".join(str(raw or "").split())
                key = config.normalize_query_key(query)
                if not query or not key:
                    continue
                exists = conn.execute(
                    "SELECT 1 FROM neon_queries WHERE normalized=?",
                    (key,),
                ).fetchone()
                if exists:
                    continue
                conn.execute(
                    "INSERT INTO neon_queries (neon_run_id, proposed_run_id, query, normalized, created_at) "
                    "VALUES (?,?,?,?,?)",
                    (neon_run_id, proposed_run_id, query, key, now),
                )
                saved.append(query)
        return saved

    def claim_pending_neon_queries(self, run_id, limit: int | None = None) -> list[dict]:
        """Réserve atomiquement les requêtes en attente pour un cycle (usage unique)."""
        max_items = int(config.NEON_MAX_PROPOSED_QUERIES if limit is None else limit)
        if max_items <= 0:
            return []
        now = _now()
        with self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT id, neon_run_id, proposed_run_id, query, normalized, created_at FROM neon_queries "
                "WHERE used_at='' OR used_at IS NULL ORDER BY id ASC LIMIT ?",
                (max_items,),
            ).fetchall()
            items = [dict(r) for r in rows]
            if items:
                ids = [int(item["id"]) for item in items]
                placeholders = ",".join("?" for _ in ids)
                conn.execute(
                    f"UPDATE neon_queries SET used_at=?, used_run_id=? WHERE id IN ({placeholders}) "
                    "AND (used_at='' OR used_at IS NULL)",
                    (now, run_id, *ids),
                )
        return items

    def release_neon_queries(self, query_ids, run_id) -> None:
        """Remet en attente des requêtes réservées par un cycle qui a échoué avant collecte."""
        with self._conn() as conn:
            _release_neon_ids(conn, query_ids, run_id)

    def pending_neon_queries(self, limit: int | None = None) -> list[dict]:
        """Retourne les requêtes Neon en attente, dans l'ordre d'insertion."""
        max_items = int(config.NEON_MAX_PROPOSED_QUERIES if limit is None else limit)
        if max_items <= 0:
            return []
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, neon_run_id, proposed_run_id, query, normalized, created_at FROM neon_queries "
                "WHERE used_at='' OR used_at IS NULL ORDER BY id ASC LIMIT ?",
                (max_items,),
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_neon_queries_used(self, query_ids, run_id) -> None:
        """Marque des requêtes en attente comme consommées par un cycle."""
        ids: list[int] = []
        for value in query_ids or []:
            try:
                ids.append(int(value))
            except (TypeError, ValueError):
                continue
        if not ids:
            return
        placeholders = ",".join("?" for _ in ids)
        with self._conn() as conn:
            conn.execute(
                f"UPDATE neon_queries SET used_at=?, used_run_id=? WHERE id IN ({placeholders}) "
                "AND (used_at='' OR used_at IS NULL)",
                (_now(), run_id, *ids),
            )

    # -- santé des sources françaises et historique des cycles -------------
    def update_french_source_health(self, source_statuses, run_id=None, now=None) -> dict[str, dict]:
        """Met à jour le compteur de silence par source (idempotent pour un même cycle).

        Seul un élément récent remet le silence à zéro ; un contenu ancien ou sans date
        laisse le silence augmenter et conserve le dernier succès récent.
        """
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            for status in source_statuses or []:
                if not isinstance(status, dict):
                    continue
                source = str(status.get("source") or "").strip()
                if not source:
                    continue
                label = str(status.get("label") or "")
                ok = bool(status.get("ok"))
                items = int(status.get("items") or 0)
                has_freshness = "recents" in status
                if has_freshness:
                    recent = int(status.get("recents") or 0)
                    old = int(status.get("anciens") or 0)
                    undated = int(status.get("sans_date") or 0)
                    latest_date = str(status.get("dernier_element") or "")
                    latest_recent = str(status.get("dernier_element_recent") or "")
                    if not ok:
                        state = "erreur"
                    elif items == 0:
                        state = "vide"
                    elif recent > 0:
                        state = "ok"
                    elif old > 0:
                        state = "ancien"
                    else:
                        state = "sans_date"
                    success = ok and recent > 0
                else:
                    # Statuts anciens (relevés sans fraîcheur) : aucun élément n'est prouvé
                    # récent, donc le silence n'est pas remis à zéro.
                    recent = 0
                    old = 0
                    undated = 0
                    latest_date = ""
                    latest_recent = ""
                    state = str(
                        status.get("state")
                        or ("ok" if ok and items > 0 else ("vide" if ok else "erreur"))
                    )
                    success = False
                errors = status.get("errors") or []
                error_text = " ; ".join(
                    str(err.get("error") if isinstance(err, dict) else err) for err in errors[:2]
                )
                row = conn.execute("SELECT * FROM french_source_health WHERE source=?", (source,)).fetchone()
                if row is None:
                    initial_silence = 0 if success else 1
                    initial_errors = 0 if ok else 1
                    initial_success_run = run_id if success else None
                    initial_success_at = stamp if success else ""
                    conn.execute(
                        "INSERT INTO french_source_health (source, label, last_run_id, last_run_at, last_state, "
                        "last_items, last_items_recent, last_items_old, last_items_undated, last_item_date, "
                        "last_recent_item_date, last_error, last_success_run, last_success_at, "
                        "silence_cycles, error_cycles) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            source, label or source, run_id, stamp, state, items,
                            recent, old, undated, latest_date, latest_recent, error_text,
                            initial_success_run, initial_success_at, initial_silence, initial_errors,
                        ),
                    )
                    row = conn.execute("SELECT * FROM french_source_health WHERE source=?", (source,)).fetchone()
                same_run = run_id is not None and row["last_run_id"] == run_id
                if same_run:
                    silence_cycles = int(row["silence_cycles"] or 0)
                    error_cycles = int(row["error_cycles"] or 0)
                    success_run = row["last_success_run"]
                    success_at = row["last_success_at"] or ""
                elif success:
                    silence_cycles = 0
                    error_cycles = 0
                    success_run = run_id
                    success_at = stamp
                else:
                    silence_cycles = int(row["silence_cycles"] or 0) + 1
                    error_cycles = (int(row["error_cycles"] or 0) + 1) if not ok else 0
                    success_run = row["last_success_run"]
                    success_at = row["last_success_at"] or ""
                recent_item_date = (
                    latest_recent
                    if success and latest_recent
                    else str(row["last_recent_item_date"] or "")
                )
                conn.execute(
                    "UPDATE french_source_health SET label=?, last_run_id=?, last_run_at=?, last_state=?, "
                    "last_items=?, last_items_recent=?, last_items_old=?, last_items_undated=?, "
                    "last_item_date=?, last_recent_item_date=?, last_error=?, last_success_run=?, "
                    "last_success_at=?, silence_cycles=?, error_cycles=? WHERE source=?",
                    (
                        label or row["label"] or source, run_id, stamp, state, items,
                        recent, old, undated, latest_date, recent_item_date, error_text,
                        success_run, success_at, silence_cycles, error_cycles, source,
                    ),
                )
        return self.list_french_source_health()

    def record_source_diagnostics(self, results, checked_at=None) -> int:
        """Enregistre un passage de diagnostic-sources (une ligne par source)."""
        stamp = str(checked_at) if checked_at else _now()
        count = 0
        with self._conn() as conn:
            for item in results or []:
                if not isinstance(item, dict):
                    continue
                source = str(item.get("source") or "").strip()
                if not source:
                    continue
                age = item.get("age_jours")
                try:
                    age_value = float(age) if age not in (None, "") else None
                except (TypeError, ValueError):
                    age_value = None
                try:
                    seuil = int(item.get("seuil_jours") or 0)
                except (TypeError, ValueError):
                    seuil = 0
                conn.execute(
                    "INSERT INTO source_diagnostics (checked_at, source, label, statut, joignable, "
                    "elements, elements_recents, elements_anciens, elements_sans_date, dernier_element, "
                    "dernier_element_recent, age_jours, seuil_jours, fraicheur, reference, alerte, detail) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        stamp, source, str(item.get("label") or ""), str(item.get("statut") or ""),
                        1 if item.get("joignable") else 0, int(item.get("elements") or 0),
                        int(item.get("elements_recents") or 0), int(item.get("elements_anciens") or 0),
                        int(item.get("elements_sans_date") or 0),
                        str(item.get("dernier_element") or ""),
                        str(item.get("dernier_element_recent") or ""),
                        age_value, seuil, str(item.get("fraicheur") or ""),
                        str(item.get("reference") or ""), str(item.get("alerte") or ""),
                        str(item.get("detail") or ""),
                    ),
                )
                count += 1
        return count

    def list_source_diagnostics(self, limit: int = 30, sources=None) -> list[dict]:
        """Retourne l'historique des diagnostics, du plus récent au plus ancien."""
        names = [str(source) for source in (sources or []) if str(source)]
        query = "SELECT * FROM source_diagnostics"
        params: list = []
        if names:
            query += " WHERE source IN (" + ",".join("?" for _ in names) + ")"
            params.extend(names)
        query += " ORDER BY checked_at DESC, id DESC LIMIT ?"
        try:
            limite = max(1, int(30 if limit is None else limit))
        except (TypeError, ValueError):
            limite = 30
        params.append(limite)
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        output: list[dict] = []
        for row in rows:
            item = dict(row)
            item["joignable"] = bool(item.get("joignable"))
            output.append(item)
        return output

    def list_french_source_health(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM french_source_health ORDER BY source").fetchall()
        return [dict(row) for row in rows]

    # -- cycles bornés et reprenables --------------------------------------–
    def save_cycle_checkpoint(self, run_id, state, status: str = "en_cours", now=None) -> None:
        """Enregistre ou met à jour le point de reprise d'un cycle."""
        stamp = str(now) if now else _now()
        payload = json.dumps(state or {}, ensure_ascii=False, default=str)
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO cycle_checkpoints (run_id, updated_at, status, state) VALUES (?,?,?,?) "
                "ON CONFLICT(run_id) DO UPDATE SET updated_at=excluded.updated_at, "
                "status=excluded.status, state=excluded.state",
                (int(run_id), stamp, str(status or "en_cours"), payload),
            )

    @staticmethod
    def _checkpoint_from_row(row) -> dict | None:
        if row is None:
            return None
        item = dict(row)
        item["state"] = _loads(item.get("state"), {})
        return item

    def get_cycle_checkpoint(self, run_id) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM cycle_checkpoints WHERE run_id=?", (int(run_id),)
            ).fetchone()
        return self._checkpoint_from_row(row)

    def latest_resumable_checkpoint(self) -> dict | None:
        """Retourne le dernier point de reprise encore valide (interrompu ou crash)."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT c.* FROM cycle_checkpoints c JOIN runs r ON r.id = c.run_id "
                f"WHERE {RESUMABLE_CHECKPOINT_SQL} "
                "ORDER BY c.updated_at DESC, c.run_id DESC LIMIT 1"
            ).fetchone()
        return self._checkpoint_from_row(row)

    def list_cycle_checkpoints(self, limit: int = 10, resumable_only: bool = False) -> list[dict]:
        query = "SELECT c.* FROM cycle_checkpoints c"
        if resumable_only:
            query += f" JOIN runs r ON r.id = c.run_id WHERE {RESUMABLE_CHECKPOINT_SQL}"
        query += " ORDER BY c.updated_at DESC, c.run_id DESC LIMIT ?"
        try:
            limite = max(1, int(10 if limit is None else limit))
        except (TypeError, ValueError):
            limite = 10
        with self._conn() as conn:
            rows = conn.execute(query, (limite,)).fetchall()
        return [item for item in (self._checkpoint_from_row(row) for row in rows) if item]

    def prune_cycle_checkpoints(self, keep_run_id=None) -> int:
        """Supprime les points de reprise obsolètes et retourne le nombre supprimé.

        Un point est valide s'il est reprenable (statut `en_cours` ou `interrompu`),
        si son exécution existe encore et si elle n'est pas terminée avec succès.
        Sans `keep_run_id`, seul le plus récent point valide est conservé.
        Avec `keep_run_id`, seul ce cycle est conservé. Les requêtes Neon réservées
        par un cycle supprimé avant l'étape `scout` sont remises en attente.
        """
        keep = int(keep_run_id) if keep_run_id is not None else None
        with self._conn() as conn:
            if keep is None:
                row = conn.execute(
                    "SELECT c.run_id FROM cycle_checkpoints c JOIN runs r ON r.id = c.run_id "
                    f"WHERE {RESUMABLE_CHECKPOINT_SQL} "
                    "ORDER BY c.updated_at DESC, c.run_id DESC LIMIT 1"
                ).fetchone()
                keep = int(row["run_id"]) if row else None
            if keep is None:
                doomed = conn.execute("SELECT run_id, state FROM cycle_checkpoints").fetchall()
            else:
                doomed = conn.execute(
                    "SELECT run_id, state FROM cycle_checkpoints WHERE run_id != ?", (keep,)
                ).fetchall()
            for row in doomed:
                run_id = int(row["run_id"])
                state = _loads(row["state"], {})
                results = state.get("results") if isinstance(state.get("results"), dict) else {}
                scout = results.get("scout") if isinstance(results.get("scout"), dict) else {}
                if state.get("neon_query_ids") and not scout.get("ok"):
                    _release_neon_ids(conn, state.get("neon_query_ids"), run_id)
                conn.execute("DELETE FROM cycle_checkpoints WHERE run_id=?", (run_id,))
        return len(doomed)

    def delete_cycle_checkpoint(self, run_id) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM cycle_checkpoints WHERE run_id=?", (int(run_id),))

    def count_finished_cycles_since(self, stamp: str) -> int:
        """Compte les cycles terminés depuis un horodatage UTC (hors vérification ou Neon seul)."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM runs WHERE finished_at IS NOT NULL AND finished_at != '' "
                "AND finished_at > ? AND topic NOT IN ('Vérification seule', 'Analyse Neon seule')",
                (str(stamp),),
            ).fetchone()
        return int(row[0] or 0)

    # -- file de relecture humaine ------------------------------------------–
    def save_review_item(
        self,
        item_key,
        kind,
        title,
        detail,
        source,
        url,
        first_seen_run,
        last_seen_run,
        classe: str = "",
        motif: str = "",
        now=None,
    ) -> int:
        """Ajoute un élément à relire ou met à jour ses données sans toucher au statut humain."""
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id, classe, motif, reviewed_at FROM review_items WHERE item_key=?",
                (str(item_key),),
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO review_items (item_key, kind, title, detail, source, url, classe, motif, "
                    "status, note, first_seen_run, last_seen_run, created_at, updated_at, reviewed_at) "
                    "VALUES (?,?,?,?,?,?,?,?,'a_verifier','',?,?,?,?,'')",
                    (
                        str(item_key), str(kind or ""), str(title or ""), str(detail or ""),
                        str(source or ""), str(url or ""), str(classe or ""), str(motif or ""),
                        first_seen_run, last_seen_run, stamp, stamp,
                    ),
                )
                return int(cur.lastrowid)
            human_touched = bool(str(row["reviewed_at"] or "").strip())
            new_classe = str(row["classe"] or "") if human_touched else str(classe or "")
            new_motif = str(row["motif"] or "") if human_touched else str(motif or "")
            conn.execute(
                "UPDATE review_items SET kind=?, title=?, detail=?, source=?, url=?, classe=?, motif=?, "
                "last_seen_run=?, updated_at=? WHERE id=?",
                (
                    str(kind or ""), str(title or ""), str(detail or ""), str(source or ""),
                    str(url or ""), new_classe, new_motif, last_seen_run, stamp,
                    int(row["id"]),
                ),
            )
            return int(row["id"])

    @staticmethod
    def _review_from_row(row) -> dict | None:
        if row is None:
            return None
        item = dict(row)
        key = str(item.get("item_key") or "")
        related = None
        if key.startswith("action:"):
            related = {"type": "action", "id": key.split(":", 1)[1]}
        elif key.startswith("benchmark:"):
            related = {"type": "benchmark", "target": key.split(":", 1)[1]}
        elif key.startswith("essai:"):
            parts = key.split(":")
            if len(parts) >= 3:
                related = {"type": "essai", "source": parts[1], "source_id": ":".join(parts[2:])}
        item["related"] = related
        return item

    def get_review_item(self, item_id) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM review_items WHERE id=?", (int(item_id),)
            ).fetchone()
        return self._review_from_row(row)

    def list_review_items(
        self, status=None, kind=None, limit: int | None = 50, pending_only: bool = False
    ) -> list[dict]:
        query = "SELECT * FROM review_items WHERE 1=1"
        params: list = []
        if pending_only:
            status = "a_verifier"
        if status:
            query += " AND status=?"
            params.append(str(status))
        if kind:
            query += " AND kind=?"
            params.append(str(kind))
        query += " ORDER BY CASE status WHEN 'a_verifier' THEN 0 ELSE 1 END, updated_at DESC, id DESC"
        if limit is not None:
            try:
                query += " LIMIT ?"
                params.append(max(1, int(limit)))
            except (TypeError, ValueError):
                query += " LIMIT 50"
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        return [item for item in (self._review_from_row(row) for row in rows) if item]

    def update_review_item(
        self, item_id, status=None, note=None, now=None, classe=None, motif=None
    ) -> dict:
        if status is not None:
            from .review import canonical_review_status

            status = canonical_review_status(status)
        if classe is not None:
            from .review import canonical_review_classe

            classe = canonical_review_classe(classe)
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM review_items WHERE id=?", (int(item_id),)
            ).fetchone()
            if row is None:
                raise ValueError(f"élément de relecture introuvable : {item_id}")
            new_status = str(status) if status is not None else str(row["status"] or "a_verifier")
            new_note = str(note) if note is not None else str(row["note"] or "")
            new_classe = str(classe) if classe is not None else str(row["classe"] or "")
            new_motif = str(motif) if motif is not None else str(row["motif"] or "")
            changed = (
                new_status != str(row["status"] or "")
                or new_note != str(row["note"] or "")
                or new_classe != str(row["classe"] or "")
                or new_motif != str(row["motif"] or "")
            )
            touched = any(value is not None for value in (status, note, classe, motif))
            reviewed_at = stamp if touched else str(row["reviewed_at"] or "")
            conn.execute(
                "UPDATE review_items SET status=?, note=?, classe=?, motif=?, updated_at=?, reviewed_at=? WHERE id=?",
                (new_status, new_note, new_classe, new_motif, stamp, reviewed_at, int(item_id)),
            )
            if changed:
                conn.execute(
                    "INSERT INTO review_decisions (review_item_id, old_status, new_status, old_note, new_note, "
                    "old_classe, new_classe, old_motif, new_motif, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        int(item_id), str(row["status"] or ""), new_status,
                        str(row["note"] or ""), new_note, str(row["classe"] or ""),
                        new_classe, str(row["motif"] or ""), new_motif, stamp,
                    ),
                )
            fresh = conn.execute(
                "SELECT * FROM review_items WHERE id=?", (int(item_id),)
            ).fetchone()
        return self._review_from_row(fresh) or {}

    def review_counts(self) -> dict:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT status, kind, COUNT(*) AS n FROM review_items GROUP BY status, kind"
            ).fetchall()
        counts = {"total": 0, "a_verifier": 0, "retenu": 0, "ecarte": 0, "par_type": {}}
        for row in rows:
            number = int(row["n"] or 0)
            status = str(row["status"] or "a_verifier")
            kind = str(row["kind"] or "?")
            counts["total"] += number
            if status in ("a_verifier", "retenu", "ecarte"):
                counts[status] += number
            counts["par_type"][kind] = counts["par_type"].get(kind, 0) + number
        return counts

    # -- pistes suivies et preuves ------------------------------------------–
    @staticmethod
    def _piste_from_row(row) -> dict | None:
        if row is None:
            return None
        item = dict(row)
        item["evidence"] = _loads(item.get("evidence"), [])
        return item

    def get_piste(self, piste_id) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM pistes WHERE id=?", (int(piste_id),)).fetchone()
        return self._piste_from_row(row)

    def save_piste(self, record: dict, now=None) -> int:
        """Crée ou met à jour une piste ; le statut d'évolution est calculé par cycle."""
        rec = dict(record or {})
        key = str(rec.get("piste_key") or "").strip()
        if not key:
            raise ValueError("clé de piste manquante")
        stamp = str(now) if now else _now()
        run_id = rec.get("last_seen_run")
        evidence = rec.get("evidence") or []
        evidence_json = json.dumps(evidence, ensure_ascii=False, default=str)
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM pistes WHERE piste_key=?", (key,)).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO pistes (piste_key, title, detail, score, statut, decision, note, "
                    "seen_count, first_seen_run, last_seen_run, evidence, created_at, updated_at) "
                    "VALUES (?,?,?,?,'nouvelle','a_valider','',1,?,?,?,?,?)",
                    (
                        key, str(rec.get("title") or ""), str(rec.get("detail") or ""),
                        float(rec.get("score") or 0.0), rec.get("first_seen_run"), run_id,
                        evidence_json, stamp, stamp,
                    ),
                )
                return int(cur.lastrowid)
            seen_count = int(row["seen_count"] or 1)
            statut = str(row["statut"] or "nouvelle")
            if row["last_seen_run"] != run_id:
                seen_count += 1
                statut = "suivie"
            elif statut == "disparue":
                statut = "suivie"
            conn.execute(
                "UPDATE pistes SET title=?, detail=?, score=?, statut=?, seen_count=?, "
                "last_seen_run=?, evidence=?, updated_at=? WHERE id=?",
                (
                    str(rec.get("title") or ""), str(rec.get("detail") or ""),
                    float(rec.get("score") or 0.0), statut, seen_count, run_id, evidence_json,
                    stamp, int(row["id"]),
                ),
            )
            return int(row["id"])

    def list_pistes(self, limit: int | None = None, decision=None, statut=None) -> list[dict]:
        query = "SELECT * FROM pistes"
        clauses: list[str] = []
        params: list = []
        if decision:
            clauses.append("decision=?")
            params.append(str(decision))
        if statut:
            clauses.append("statut=?")
            params.append(str(statut))
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY COALESCE(last_seen_run, 0) DESC, score DESC, id ASC"
        if limit is not None:
            try:
                query += " LIMIT ?"
                params.append(max(1, int(limit)))
            except (TypeError, ValueError):
                query += " LIMIT 50"
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        return [item for item in (self._piste_from_row(row) for row in rows) if item]

    def update_piste_decision(self, piste_id, decision, note=None, now=None) -> dict:
        from .pistes import canonical_piste_decision

        decision = canonical_piste_decision(decision)
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM pistes WHERE id=?", (int(piste_id),)).fetchone()
            if row is None:
                raise ValueError(f"piste introuvable : {piste_id}")
            new_note = str(note) if note is not None else str(row["note"] or "")
            conn.execute(
                "UPDATE pistes SET decision=?, note=?, updated_at=? WHERE id=?",
                (str(decision), new_note, stamp, int(piste_id)),
            )
            fresh = conn.execute("SELECT * FROM pistes WHERE id=?", (int(piste_id),)).fetchone()
        return self._piste_from_row(fresh) or {}

    def mark_pistes_disparues(self, current_run_id, now=None) -> int:
        """Marque disparues les pistes non revues lors du cycle courant."""
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE pistes SET statut='disparue', updated_at=? "
                "WHERE last_seen_run IS NOT NULL AND last_seen_run < ? AND statut != 'disparue'",
                (stamp, int(current_run_id)),
            )
            return int(cur.rowcount or 0)

    def piste_counts(self) -> dict:
        with self._conn() as conn:
            rows = conn.execute("SELECT statut, decision, COUNT(*) AS n FROM pistes GROUP BY statut, decision").fetchall()
        counts = {
            "total": 0, "nouvelles": 0, "suivies": 0, "disparues": 0,
            "a_valider": 0, "confirmees": 0, "infirmees": 0,
        }
        for row in rows:
            number = int(row["n"] or 0)
            statut = str(row["statut"] or "")
            decision = str(row["decision"] or "a_valider")
            counts["total"] += number
            if statut == "nouvelle":
                counts["nouvelles"] += number
            elif statut == "suivie":
                counts["suivies"] += number
            elif statut == "disparue":
                counts["disparues"] += number
            if decision == "a_valider":
                counts["a_valider"] += number
            elif decision == "confirmee":
                counts["confirmees"] += number
            elif decision == "infirmee":
                counts["infirmees"] += number
        return counts

    # -- état persistant de l'application ------------------------------------
    def get_app_state(self, key, default=None):
        with self._conn() as conn:
            row = conn.execute("SELECT value FROM app_state WHERE key=?", (str(key),)).fetchone()
        return str(row["value"]) if row is not None else default

    def set_app_state(self, key, value, now=None) -> str:
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO app_state (key, value, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (str(key), str(value), stamp),
            )
        return str(value)

    def record_cycle_history(self, record: dict) -> None:
        """Enregistre ou met à jour le relevé d'un cycle pour les tendances."""
        rec = dict(record or {})
        run_id = rec.get("run_id")
        if run_id is None:
            raise ValueError("run_id manquant pour l'historique")
        recorded_at = str(rec.get("recorded_at") or _now())
        details = rec.get("details") or {}
        if not isinstance(details, str):
            details = json.dumps(details, ensure_ascii=False)
        columns = (
            "run_id", "recorded_at", "cycle_status", "duration_s", "papers", "trials",
            "pmc_papers", "french_unique", "french_duplicates", "actions_total",
            "actions_open", "actions_closed", "benchmark_total", "benchmark_ecarts",
            "benchmark_a_reconfirmer", "benchmark_confirmes", "deadlines_open",
            "next_deadline_date", "neon_status", "neon_elapsed_s", "prompt_chars",
            "prompt_margin", "sources_ok", "sources_empty", "sources_error",
            "report_chars", "brief_chars", "details",
        )
        values = (
            int(run_id), recorded_at, _text(rec.get("cycle_status")), float(rec.get("duration_s") or 0.0),
            int(rec.get("papers") or 0), int(rec.get("trials") or 0), int(rec.get("pmc_papers") or 0),
            int(rec.get("french_unique") or 0), int(rec.get("french_duplicates") or 0),
            int(rec.get("actions_total") or 0), int(rec.get("actions_open") or 0),
            int(rec.get("actions_closed") or 0), int(rec.get("benchmark_total") or 0),
            int(rec.get("benchmark_ecarts") or 0), int(rec.get("benchmark_a_reconfirmer") or 0),
            int(rec.get("benchmark_confirmes") or 0), int(rec.get("deadlines_open") or 0),
            _text(rec.get("next_deadline_date")), _text(rec.get("neon_status")),
            float(rec.get("neon_elapsed_s") or 0.0), int(rec.get("prompt_chars") or 0),
            int(rec.get("prompt_margin") or 0), int(rec.get("sources_ok") or 0),
            int(rec.get("sources_empty") or 0), int(rec.get("sources_error") or 0),
            int(rec.get("report_chars") or 0), int(rec.get("brief_chars") or 0), details,
        )
        placeholders = ",".join("?" for _ in columns)
        updates = ", ".join(f"{name}=excluded.{name}" for name in columns if name != "run_id")
        with self._conn() as conn:
            conn.execute(
                f"INSERT INTO cycle_history ({', '.join(columns)}) VALUES ({placeholders}) "
                f"ON CONFLICT(run_id) DO UPDATE SET {updates}",
                values,
            )

    def update_cycle_history_status(self, run_id, status: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE cycle_history SET cycle_status=? WHERE run_id=?",
                (str(status or ""), int(run_id)),
            )

    def list_cycle_history(self, limit: int | None = None) -> list[dict]:
        query = "SELECT * FROM cycle_history ORDER BY run_id ASC"
        params: tuple = ()
        if limit is not None and int(limit) > 0:
            with self._conn() as conn:
                fetched = conn.execute(
                    "SELECT * FROM cycle_history ORDER BY run_id DESC LIMIT ?", (int(limit),)
                ).fetchall()
            out = []
            for row in reversed(fetched):
                item = dict(row)
                item["details"] = _loads(item.get("details"), {})
                out.append(item)
            return out
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["details"] = _loads(item.get("details"), {})
            out.append(item)
        return out

    # -- compteurs -----------------------------------------------------------
    def counts(self) -> dict:
        with self._conn() as conn:
            papers = conn.execute("SELECT COUNT(*) FROM publications").fetchone()[0]
            trials = conn.execute("SELECT COUNT(*) FROM trials").fetchone()[0]
            pmc = conn.execute("SELECT COUNT(*) FROM publications WHERE pmcid IS NOT NULL AND pmcid != ''").fetchone()[0]
            rows = conn.execute("SELECT countries, status FROM trials").fetchall()
            french_total = conn.execute("SELECT COUNT(*) FROM french_watch").fetchone()[0]
            french_dups = conn.execute(
                "SELECT COUNT(*) FROM french_watch WHERE duplicate_of IS NOT NULL AND duplicate_of != ''"
            ).fetchone()[0]
        france = 0
        recruiting = 0
        for row in rows:
            countries = _loads(row["countries"], [])
            if any("france" in str(c).lower() for c in countries):
                france += 1
            if config.normalize_status(row["status"]) in config.ACTIVE_TRIAL_STATUSES:
                recruiting += 1
        return {
            "papers": papers, "trials": trials, "pmc_papers": pmc,
            "france_trials": france, "recruiting_trials": recruiting,
            "french_watch": french_total, "french_watch_duplicates": french_dups,
        }

    # -- identité et dédoublonnage des preuves ------------------------------–
    def save_evidence_link(
        self, entity_type, entity_key, canonical_key, link_type="", now=None
    ) -> int:
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id, link_type FROM evidence_links "
                "WHERE entity_type=? AND entity_key=? AND canonical_key=?",
                (str(entity_type), str(entity_key), str(canonical_key)),
            ).fetchone()
            if row is not None:
                if link_type and str(link_type) != str(row["link_type"] or ""):
                    conn.execute(
                        "UPDATE evidence_links SET link_type=? WHERE id=?",
                        (str(link_type), int(row["id"])),
                    )
                return int(row["id"])
            cur = conn.execute(
                "INSERT INTO evidence_links "
                "(entity_type, entity_key, canonical_key, link_type, created_at) VALUES (?,?,?,?,?)",
                (str(entity_type), str(entity_key), str(canonical_key), str(link_type), stamp),
            )
            return int(cur.lastrowid)

    def delete_evidence_link(
        self, entity_type, entity_key, canonical_key, link_type=None
    ) -> int:
        query = "DELETE FROM evidence_links WHERE entity_type=? AND entity_key=? AND canonical_key=?"
        params: list = [str(entity_type), str(entity_key), str(canonical_key)]
        if link_type is not None:
            query += " AND link_type=?"
            params.append(str(link_type))
        with self._conn() as conn:
            cur = conn.execute(query, params)
            return int(cur.rowcount or 0)

    def list_evidence_links(self, entity_type=None, canonical_key=None, limit=None) -> list[dict]:
        query = "SELECT * FROM evidence_links"
        clauses: list[str] = []
        params: list = []
        if entity_type:
            clauses.append("entity_type=?")
            params.append(str(entity_type))
        if canonical_key:
            clauses.append("canonical_key=?")
            params.append(str(canonical_key))
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY canonical_key, entity_key"
        if limit is not None:
            query += " LIMIT ?"
            params.append(max(1, int(limit)))
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def save_merge_candidate(
        self, entity_type, left_key, right_key, reason="", confidence=0.0, now=None
    ) -> int:
        left, right = sorted((str(left_key), str(right_key)))
        if not left or not right or left == right:
            raise ValueError("paire de fusion invalide")
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM merge_candidates WHERE entity_type=? AND left_key=? AND right_key=?",
                (str(entity_type), left, right),
            ).fetchone()
            if row is not None:
                conn.execute(
                    "UPDATE merge_candidates SET reason=?, confidence=? WHERE id=? AND status='a_valider'",
                    (str(reason), float(confidence or 0.0), int(row["id"])),
                )
                return int(row["id"])
            cur = conn.execute(
                "INSERT INTO merge_candidates "
                "(entity_type, left_key, right_key, reason, confidence, status, note, created_at) "
                "VALUES (?,?,?,?,?,'a_valider','',?)",
                (str(entity_type), left, right, str(reason), float(confidence or 0.0), stamp),
            )
            return int(cur.lastrowid)

    def get_merge_candidate(self, candidate_id) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM merge_candidates WHERE id=?", (int(candidate_id),)
            ).fetchone()
        return dict(row) if row is not None else None

    def list_merge_candidates(self, status=None, limit=None) -> list[dict]:
        query = "SELECT * FROM merge_candidates"
        params: list = []
        if status:
            query += " WHERE status=?"
            params.append(str(status))
        query += " ORDER BY CASE status WHEN 'a_valider' THEN 0 ELSE 1 END, confidence DESC, id ASC"
        if limit is not None:
            query += " LIMIT ?"
            params.append(max(1, int(limit)))
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def update_merge_candidate(self, candidate_id, status, note=None, now=None) -> dict:
        from .identity import canonical_merge_status

        canonical = canonical_merge_status(status)
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM merge_candidates WHERE id=?", (int(candidate_id),)
            ).fetchone()
            if row is None:
                raise ValueError(f"candidat de fusion introuvable : {candidate_id}")
            new_note = str(note) if note is not None else str(row["note"] or "")
            conn.execute(
                "UPDATE merge_candidates SET status=?, note=?, reviewed_at=? WHERE id=?",
                (canonical, new_note, stamp, int(candidate_id)),
            )
            fresh = conn.execute(
                "SELECT * FROM merge_candidates WHERE id=?", (int(candidate_id),)
            ).fetchone()
        return dict(fresh) if fresh is not None else {}

    def identity_counts(self) -> dict:
        with self._conn() as conn:
            links = conn.execute("SELECT COUNT(*) FROM evidence_links").fetchone()[0]
            grappes = conn.execute(
                "SELECT COUNT(*) FROM (SELECT DISTINCT entity_type, canonical_key "
                "FROM evidence_links WHERE link_type != 'fusion_humaine')"
            ).fetchone()[0]
            rows = conn.execute(
                "SELECT status, COUNT(*) AS n FROM merge_candidates GROUP BY status"
            ).fetchall()
        counts = {"liens": int(links or 0), "grappes": int(grappes or 0),
                  "candidats": 0, "a_valider": 0, "fusionnees": 0, "ecartees": 0}
        for row in rows:
            number = int(row["n"] or 0)
            counts["candidats"] += number
            status = str(row["status"] or "")
            if status == "a_valider":
                counts["a_valider"] += number
            elif status == "fusionnee":
                counts["fusionnees"] += number
            elif status == "ecartee":
                counts["ecartees"] += number
        return counts

    # -- fiches de lecture structurées ---------------------------------------
    def save_reading_sheet(self, record: dict, now=None) -> int:
        rec = dict(record or {})
        key = str(rec.get("entity_key") or "").strip()
        if not key:
            raise ValueError("clé de fiche manquante")
        stamp = str(now) if now else _now()
        fields = (
            str(rec.get("entity_type") or ""), str(rec.get("title") or ""),
            str(rec.get("design") or ""), str(rec.get("population") or ""),
            str(rec.get("hormonal_link") or ""), str(rec.get("intervention") or ""),
            str(rec.get("comparison") or ""), str(rec.get("result") or ""),
            str(rec.get("limits") or ""), str(rec.get("citation") or ""),
            1 if rec.get("verifie") else 0,
        )
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id, status, note FROM reading_sheets WHERE entity_key=?", (key,)
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO reading_sheets (entity_key, entity_type, title, design, population, "
                    "hormonal_link, intervention, comparison, result, limits, citation, verifie, "
                    "status, note, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        key, *fields, str(rec.get("status") or "a_relire"),
                        str(rec.get("note") or ""), stamp, stamp,
                    ),
                )
                return int(cur.lastrowid)
            # Fiche enrichie manuellement (marqueur dans la note) : ne pas réécrire
            # son contenu lors des synchronisations automatiques.
            if "ne pas écraser automatiquement" in str(row["note"] or ""):
                return int(row["id"])
            conn.execute(
                "UPDATE reading_sheets SET entity_type=?, title=?, design=?, population=?, "
                "hormonal_link=?, intervention=?, comparison=?, result=?, limits=?, citation=?, "
                "verifie=?, updated_at=? WHERE id=?",
                (*fields, stamp, int(row["id"])),
            )
            return int(row["id"])

    def get_reading_sheet(self, sheet_id) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM reading_sheets WHERE id=?", (int(sheet_id),)
            ).fetchone()
        return dict(row) if row is not None else None

    def list_reading_sheets(self, status=None, verifie=None, limit=None) -> list[dict]:
        query = "SELECT * FROM reading_sheets"
        clauses: list[str] = []
        params: list = []
        if status:
            clauses.append("status=?")
            params.append(str(status))
        if verifie is not None:
            clauses.append("verifie=?")
            params.append(1 if verifie else 0)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY updated_at DESC, id DESC"
        if limit is not None:
            query += " LIMIT ?"
            params.append(max(1, int(limit)))
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def update_reading_sheet_status(self, sheet_id, status, note=None, now=None) -> dict:
        from .fiches import canonical_fiche_status

        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM reading_sheets WHERE id=?", (int(sheet_id),)
            ).fetchone()
            if row is None:
                raise ValueError(f"fiche de lecture introuvable : {sheet_id}")
            canonical = (
                canonical_fiche_status(status) if status is not None
                else str(row["status"] or "a_relire")
            )
            new_note = str(note) if note is not None else str(row["note"] or "")
            conn.execute(
                "UPDATE reading_sheets SET status=?, note=?, updated_at=? WHERE id=?",
                (canonical, new_note, stamp, int(sheet_id)),
            )
            fresh = conn.execute(
                "SELECT * FROM reading_sheets WHERE id=?", (int(sheet_id),)
            ).fetchone()
        return dict(fresh) if fresh is not None else {}

    def fiche_counts(self) -> dict:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT status, verifie, COUNT(*) AS n FROM reading_sheets GROUP BY status, verifie"
            ).fetchall()
        counts = {"total": 0, "verifiees": 0, "a_verifier": 0,
                  "a_relire": 0, "validees": 0, "rejetees": 0}
        for row in rows:
            number = int(row["n"] or 0)
            counts["total"] += number
            if int(row["verifie"] or 0):
                counts["verifiees"] += number
            else:
                counts["a_verifier"] += number
            status = str(row["status"] or "a_relire")
            if status == "a_relire":
                counts["a_relire"] += number
            elif status == "validee":
                counts["validees"] += number
            elif status == "rejetee":
                counts["rejetees"] += number
        return counts

    # -- alertes d'événements -----------------------------------------------–
    def save_alert(self, record: dict, now=None) -> dict:
        rec = dict(record or {})
        key = str(rec.get("event_key") or "").strip()
        if not key:
            raise ValueError("clé d'alerte manquante")
        stamp = str(now) if now else _now()
        run_id = rec.get("first_seen_run")
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM event_alerts WHERE event_key=?", (key,)
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO event_alerts (event_key, kind, title, detail, source, url, severity, "
                    "status, first_seen_run, last_seen_run, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,'nouvelle',?,?,?,?)",
                    (
                        key, str(rec.get("kind") or ""), str(rec.get("title") or ""),
                        str(rec.get("detail") or ""), str(rec.get("source") or ""),
                        str(rec.get("url") or ""), str(rec.get("severity") or "info"),
                        run_id, run_id, stamp, stamp,
                    ),
                )
                return {"id": int(cur.lastrowid), "nouvelle": True}
            conn.execute(
                "UPDATE event_alerts SET kind=?, title=?, detail=?, source=?, url=?, severity=?, "
                "last_seen_run=?, updated_at=? WHERE id=?",
                (
                    str(rec.get("kind") or row["kind"] or ""),
                    str(rec.get("title") or row["title"] or ""),
                    str(rec.get("detail") or row["detail"] or ""),
                    str(rec.get("source") or row["source"] or ""),
                    str(rec.get("url") or row["url"] or ""),
                    str(rec.get("severity") or row["severity"] or "info"),
                    run_id if run_id is not None else row["last_seen_run"], stamp, int(row["id"]),
                ),
            )
            return {"id": int(row["id"]), "nouvelle": False}

    def delete_alert(self, alert_id) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM event_alerts WHERE id=?", (int(alert_id),))
        return cur.rowcount > 0

    def get_alert(self, alert_id) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM event_alerts WHERE id=?", (int(alert_id),)
            ).fetchone()
        return dict(row) if row is not None else None

    def list_alerts(self, status=None, kind=None, limit=None) -> list[dict]:
        query = "SELECT * FROM event_alerts"
        clauses: list[str] = []
        params: list = []
        if status:
            clauses.append("status=?")
            params.append(str(status))
        if kind:
            clauses.append("kind=?")
            params.append(str(kind))
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY CASE severity WHEN 'haute' THEN 0 WHEN 'moyenne' THEN 1 ELSE 2 END, id DESC"
        if limit is not None:
            query += " LIMIT ?"
            params.append(max(1, int(limit)))
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def mark_alert_seen(self, alert_id, now=None) -> dict:
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM event_alerts WHERE id=?", (int(alert_id),)
            ).fetchone()
            if row is None:
                raise ValueError(f"alerte introuvable : {alert_id}")
            conn.execute(
                "UPDATE event_alerts SET status='vue', updated_at=? WHERE id=?",
                (stamp, int(alert_id)),
            )
            fresh = conn.execute(
                "SELECT * FROM event_alerts WHERE id=?", (int(alert_id),)
            ).fetchone()
        return dict(fresh) if fresh is not None else {}

    def alert_counts(self) -> dict:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT kind, status, COUNT(*) AS n FROM event_alerts GROUP BY kind, status"
            ).fetchall()
        counts = {"total": 0, "nouvelles": 0, "vues": 0, "par_type": {}}
        for row in rows:
            number = int(row["n"] or 0)
            kind = str(row["kind"] or "?")
            status = str(row["status"] or "nouvelle")
            counts["total"] += number
            counts["par_type"][kind] = counts["par_type"].get(kind, 0) + number
            if status == "nouvelle":
                counts["nouvelles"] += number
            elif status == "vue":
                counts["vues"] += number
        return counts

    # -- historique des décisions et règles de qualification ----------------–
    def list_review_decisions(self, item_id=None, limit=100) -> list[dict]:
        query = "SELECT * FROM review_decisions"
        params: list = []
        if item_id is not None:
            query += " WHERE review_item_id=?"
            params.append(int(item_id))
        query += " ORDER BY id DESC"
        if limit is not None:
            query += " LIMIT ?"
            params.append(max(1, int(limit)))
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def save_qualification_rule(
        self, rule_key, kind, pattern, classe, motif="", active=True, now=None
    ) -> dict:
        from .review import canonical_review_classe

        key = str(rule_key or "").strip()
        pattern = str(pattern or "").strip()
        if not key or not pattern:
            raise ValueError("règle de qualification invalide")
        canonical_classe = canonical_review_classe(classe)
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM qualification_rules WHERE rule_key=?", (key,)
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO qualification_rules (rule_key, kind, pattern, classe, motif, "
                    "active, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                    (key, str(kind or ""), pattern, canonical_classe, str(motif or ""),
                     1 if active else 0, stamp, stamp),
                )
                rule_id = int(cur.lastrowid)
            else:
                rule_id = int(row["id"])
                conn.execute(
                    "UPDATE qualification_rules SET kind=?, pattern=?, classe=?, motif=?, active=?, "
                    "updated_at=? WHERE id=?",
                    (str(kind or ""), pattern, canonical_classe, str(motif or ""),
                     1 if active else 0, stamp, rule_id),
                )
            fresh = conn.execute(
                "SELECT * FROM qualification_rules WHERE id=?", (rule_id,)
            ).fetchone()
        return dict(fresh) if fresh is not None else {}

    def list_qualification_rules(self, active_only=False) -> list[dict]:
        query = "SELECT * FROM qualification_rules"
        if active_only:
            query += " WHERE active=1"
        query += " ORDER BY id ASC"
        with self._conn() as conn:
            rows = conn.execute(query).fetchall()
        return [dict(row) for row in rows]

    def get_qualification_rule(self, rule_id) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM qualification_rules WHERE id=?", (int(rule_id),)
            ).fetchone()
        return dict(row) if row is not None else None

    def set_qualification_rule_active(self, rule_id, active, now=None) -> dict:
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM qualification_rules WHERE id=?", (int(rule_id),)
            ).fetchone()
            if row is None:
                raise ValueError(f"règle de qualification introuvable : {rule_id}")
            conn.execute(
                "UPDATE qualification_rules SET active=?, updated_at=? WHERE id=?",
                (1 if active else 0, stamp, int(rule_id)),
            )
            fresh = conn.execute(
                "SELECT * FROM qualification_rules WHERE id=?", (int(rule_id),)
            ).fetchone()
        return dict(fresh) if fresh is not None else {}

    # -- étape texte intégral et motifs d'exclusion --------------------------
    @staticmethod
    def _fulltext_from_row(row) -> dict | None:
        return dict(row) if row is not None else None

    def get_fulltext_review_by_id(self, review_id) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM fulltext_reviews WHERE id=?", (int(review_id),)
            ).fetchone()
        return self._fulltext_from_row(row)

    def get_fulltext_review(self, item_key) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM fulltext_reviews WHERE item_key=?", (str(item_key),)
            ).fetchone()
        return self._fulltext_from_row(row)

    def list_fulltext_reviews(self, status=None, limit=None) -> list[dict]:
        query = "SELECT * FROM fulltext_reviews WHERE 1=1"
        params: list = []
        if status:
            query += " AND status=?"
            params.append(str(status))
        query += " ORDER BY updated_at DESC, id DESC"
        if limit is not None and int(limit) > 0:
            query += " LIMIT ?"
            params.append(int(limit))
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._fulltext_from_row(row) for row in rows if row is not None]

    def save_fulltext_retrieval(
        self,
        item_key,
        *,
        status,
        retrieval_detail="",
        retrieval_source="",
        retrieval_url="",
        license="",
        text_file="",
        text_sha256="",
        text_chars=0,
        retrieved_at="",
        now=None,
    ) -> dict:
        """Enregistre un constat de récupération sans jamais toucher une décision humaine."""
        from .fulltext import (
            HUMAN_FULLTEXT_STATUSES,
            RETRIEVAL_STATUSES,
            canonical_fulltext_status,
        )

        canonical = canonical_fulltext_status(status)
        if canonical not in RETRIEVAL_STATUSES:
            raise ValueError(
                f"statut de récupération invalide : {status!r} "
                f"(attendu : {', '.join(RETRIEVAL_STATUSES)})"
            )
        key = str(item_key or "").strip()
        if not key:
            raise ValueError("clé texte intégral manquante")
        stamp = str(now) if now else _now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM fulltext_reviews WHERE item_key=?", (key,)
            ).fetchone()
            if row is not None and str(row["status"] or "") in HUMAN_FULLTEXT_STATUSES:
                return dict(row)
            if row is None:
                cur = conn.execute(
                    "INSERT INTO fulltext_reviews (item_key, status, exclusion_reason, "
                    "exclusion_detail, retrieval_detail, retrieval_source, retrieval_url, "
                    "license, text_file, text_sha256, text_chars, retrieved_at, decided_at, "
                    "note, created_at, updated_at) "
                    "VALUES (?,?,'','',?,?,?,?,?,?,?,?,'','',?,?)",
                    (
                        key, canonical, str(retrieval_detail or ""),
                        str(retrieval_source or ""), str(retrieval_url or ""),
                        str(license or ""), str(text_file or ""), str(text_sha256 or ""),
                        int(text_chars or 0), str(retrieved_at or ""), stamp, stamp,
                    ),
                )
                review_id = int(cur.lastrowid)
            else:
                review_id = int(row["id"])
                conn.execute(
                    "UPDATE fulltext_reviews SET status=?, exclusion_reason='', "
                    "exclusion_detail='', retrieval_detail=?, retrieval_source=?, "
                    "retrieval_url=?, license=?, text_file=?, text_sha256=?, text_chars=?, "
                    "retrieved_at=?, decided_at='', updated_at=? WHERE id=?",
                    (
                        canonical, str(retrieval_detail or ""), str(retrieval_source or ""),
                        str(retrieval_url or ""), str(license or ""), str(text_file or ""),
                        str(text_sha256 or ""), int(text_chars or 0), str(retrieved_at or ""),
                        stamp, review_id,
                    ),
                )
            fresh = conn.execute(
                "SELECT * FROM fulltext_reviews WHERE id=?", (review_id,)
            ).fetchone()
        return self._fulltext_from_row(fresh) or {}

    def decide_fulltext_review(
        self,
        item_key,
        status,
        *,
        exclusion_reason="",
        exclusion_detail="",
        note=None,
        now=None,
    ) -> dict:
        """Enregistre un statut humain de texte intégral et son motif éventuel."""
        from .fulltext import (
            HUMAN_FULLTEXT_STATUSES,
            canonical_exclusion_reason,
            canonical_fulltext_status,
        )

        canonical = canonical_fulltext_status(status)
        if canonical == "exclu":
            reason = canonical_exclusion_reason(exclusion_reason, required=True)
        else:
            if str(exclusion_reason or "").strip():
                raise ValueError(
                    "un motif d'exclusion n'est accepté qu'avec le statut exclu"
                )
            reason = ""
        key = str(item_key or "").strip()
        if not key:
            raise ValueError("clé texte intégral manquante")
        stamp = str(now) if now else _now()
        detail = str(exclusion_detail or "").strip()
        decided_at = stamp if canonical in HUMAN_FULLTEXT_STATUSES else ""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM fulltext_reviews WHERE item_key=?", (key,)
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO fulltext_reviews (item_key, status, exclusion_reason, "
                    "exclusion_detail, retrieval_detail, retrieval_source, retrieval_url, "
                    "license, text_file, text_sha256, text_chars, retrieved_at, decided_at, "
                    "note, created_at, updated_at) "
                    "VALUES (?,?,?,?,'','','','','','',0,'',?,?,?,?)",
                    (
                        key, canonical, reason, detail, decided_at,
                        "" if note is None else str(note), stamp, stamp,
                    ),
                )
                review_id = int(cur.lastrowid)
            else:
                review_id = int(row["id"])
                new_note = str(row["note"] or "") if note is None else str(note)
                conn.execute(
                    "UPDATE fulltext_reviews SET status=?, exclusion_reason=?, "
                    "exclusion_detail=?, decided_at=?, note=?, updated_at=? WHERE id=?",
                    (
                        canonical, reason, detail, decided_at, new_note, stamp, review_id,
                    ),
                )
            fresh = conn.execute(
                "SELECT * FROM fulltext_reviews WHERE id=?", (review_id,)
            ).fetchone()
        return self._fulltext_from_row(fresh) or {}

    def fulltext_counts(self) -> dict:
        from .fulltext import FULLTEXT_STATUSES

        with self._conn() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS n FROM fulltext_reviews GROUP BY status"
            ).fetchall()
            reasons = conn.execute(
                "SELECT exclusion_reason, COUNT(*) AS n FROM fulltext_reviews "
                "WHERE status='exclu' GROUP BY exclusion_reason ORDER BY exclusion_reason"
            ).fetchall()
        counts = {"total": 0, **{status: 0 for status in FULLTEXT_STATUSES}, "par_motif": {}}
        for row in rows:
            number = int(row["n"] or 0)
            status = str(row["status"] or "a_recuperer")
            counts["total"] += number
            counts[status] = counts.get(status, 0) + number
        counts["par_motif"] = {
            str(row["exclusion_reason"] or "autre"): int(row["n"] or 0)
            for row in reasons
        }
        return counts

    # -- journal de recherche reproductible -----------------------------------
    def save_search_log(self, entries, run_id=None, *, replace_run=False, now=None) -> int:
        """Enregistre des entrées de journal ; remplace celles du cycle si demandé."""
        from .search_log import normalize_search_entry

        stamp = str(now) if now else _now()
        normalized: list[dict] = []
        for raw in entries or []:
            item = normalize_search_entry(raw, run_id=run_id, default_time=stamp)
            if item is not None:
                normalized.append(item)
        with self._conn() as conn:
            if replace_run:
                if run_id is not None:
                    conn.execute("DELETE FROM search_log WHERE run_id=?", (int(run_id),))
                else:
                    conn.execute("DELETE FROM search_log WHERE run_id IS NULL")
            for item in normalized:
                details = item.get("details") or {}
                if not isinstance(details, str):
                    details = json.dumps(details, ensure_ascii=False, sort_keys=True)
                conn.execute(
                    "INSERT INTO search_log (run_id, searched_at, source, query, scope, "
                    "results_count, filtered_count, retained_count, new_count, duplicate_count, "
                    "error, details) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        item.get("run_id"), item["searched_at"], item["source"],
                        item["query"], item["scope"], int(item["results_count"]),
                        int(item["filtered_count"]), int(item["retained_count"]),
                        int(item["new_count"]), int(item["duplicate_count"]),
                        item.get("error") or "", details,
                    ),
                )
        return len(normalized)

    def list_search_log(
        self, run_id=None, source=None, scope=None, limit=None, chronological=False
    ) -> list[dict]:
        query = "SELECT * FROM search_log"
        clauses: list[str] = []
        params: list = []
        if run_id is not None:
            clauses.append("run_id=?")
            params.append(int(run_id))
        if source:
            clauses.append("source=?")
            params.append(str(source).strip().lower())
        if scope:
            clauses.append("scope=?")
            params.append(str(scope).strip().lower())
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        if chronological:
            query += " ORDER BY searched_at ASC, id ASC"
        else:
            query += " ORDER BY searched_at DESC, id DESC"
        if limit is not None and int(limit) > 0:
            query += " LIMIT ?"
            params.append(int(limit))
        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
        out: list[dict] = []
        for row in rows:
            item = dict(row)
            item["details"] = _loads(item.get("details"), {})
            out.append(item)
        return out

    def search_log_counts(self) -> dict:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total, "
                "COALESCE(SUM(results_count), 0) AS resultats, "
                "COALESCE(SUM(filtered_count), 0) AS filtres, "
                "COALESCE(SUM(retained_count), 0) AS retenus, "
                "COALESCE(SUM(new_count), 0) AS nouveaux, "
                "COALESCE(SUM(duplicate_count), 0) AS doublons, "
                "COALESCE(SUM(CASE WHEN TRIM(COALESCE(error, '')) != '' THEN 1 ELSE 0 END), 0) AS erreurs "
                "FROM search_log"
            ).fetchone()
            by_source = conn.execute(
                "SELECT source, COUNT(*) AS n FROM search_log GROUP BY source ORDER BY source"
            ).fetchall()
            by_scope = conn.execute(
                "SELECT scope, COUNT(*) AS n FROM search_log GROUP BY scope ORDER BY scope"
            ).fetchall()
        return {
            "total": int(row["total"] or 0),
            "resultats": int(row["resultats"] or 0),
            "filtres": int(row["filtres"] or 0),
            "retenus": int(row["retenus"] or 0),
            "nouveaux": int(row["nouveaux"] or 0),
            "doublons": int(row["doublons"] or 0),
            "erreurs": int(row["erreurs"] or 0),
            "par_source": {str(item["source"]): int(item["n"] or 0) for item in by_source},
            "par_perimetre": {str(item["scope"]): int(item["n"] or 0) for item in by_scope},
        }
