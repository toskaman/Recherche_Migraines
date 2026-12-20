"""Sauvegarde, restauration, contrôle d'intégrité et comparaison des copies."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from . import config
from .store import SCHEMA, SCHEMA_VERSION

BACKUP_FORMAT = "migraine-swarm-backup"
BACKUP_FORMAT_VERSION = 1
BACKUP_PREFIX = "sauvegarde_"
BACKUP_NAME_RE = re.compile(r"^sauvegarde_\d{8}-\d{6}(?:-\d+)?\.zip$")
_RESEARCH_REL = config.TOOL_DIR.name


def _sous_recherche(path) -> str:
    return f"{_RESEARCH_REL}/{Path(path).name}"


def _rel_doc(path) -> str:
    value = Path(path)
    try:
        return value.relative_to(config.DOCS_DIR_DEFAULT).as_posix()
    except ValueError:
        return value.name


DB_ARCHIVE_PATH = f"{_RESEARCH_REL}/{config.DB_PATH.parent.name}/{config.DB_PATH.name}"

# Fichiers de pilotage, de configuration et documents sauvegardés avec la base.
# Les exports de output/latest et output/briefs se régénèrent depuis le rapport et la base.
FICHIERS_A_INCLURE = (
    (_sous_recherche(config.DEADLINES_PATH), "pilotage"),
    (_sous_recherche(config.BENCHMARK_CHECKS_PATH), "pilotage"),
    (_sous_recherche(config.BENCHMARK_REVIEWS_PATH), "pilotage"),
    (_sous_recherche(config.CLAIMS_PATH), "pilotage"),
    (_sous_recherche(config.SUIVIS_PATH), "pilotage"),
    (_sous_recherche(config.PROMPT_MEGA_PATH), "configuration"),
    (_sous_recherche(config.BENCHMARK_REFERENCE_PATH), "configuration"),
    (_rel_doc(config.DOCS_DIR_DEFAULT / "RAPPORT_ESSAIM.md"), "rapport"),
    (_rel_doc(config.HEALTH_PATH), "rapport"),
) + tuple((_rel_doc(config.DOCS_DIR_DEFAULT / doc), "document") for doc in config.DOCS_TO_CHECK)

REQUIRED_TABLES = tuple(
    re.findall(r"CREATE TABLE IF NOT EXISTS\s+([A-Za-z_][A-Za-z0-9_]*)", SCHEMA)
)


def _colonnes_attendues() -> dict[str, tuple[str, ...]]:
    memory = sqlite3.connect(":memory:")
    try:
        memory.executescript(SCHEMA)
        return {
            table: tuple(
                str(row[1])
                for row in memory.execute(f'PRAGMA table_info("{table}")').fetchall()
            )
            for table in REQUIRED_TABLES
        }
    finally:
        memory.close()


REQUIRED_COLUMNS = _colonnes_attendues()

# Ajouts des schémas 2 à 7 : une base plus ancienne peut encore les ignorer,
# puisque Store() les ajoute automatiquement au premier accès.
SCHEMA_7_NEW_TABLES = frozenset({"fulltext_reviews"})
SCHEMA_6_NEW_TABLES = frozenset({"search_log"})
SCHEMA_5_NEW_TABLES = frozenset({
    "evidence_links", "merge_candidates", "reading_sheets", "event_alerts",
    "review_decisions", "qualification_rules",
})
SCHEMA_4_NEW_TABLES = frozenset({"review_items", "pistes", "app_state"})
SCHEMA_3_NEW_TABLES = frozenset({"cycle_checkpoints"})
SCHEMA_2_TABLES = frozenset({"source_diagnostics"})
SCHEMA_2_COLUMNS = frozenset({
    "french_source_health.last_items_recent",
    "french_source_health.last_items_old",
    "french_source_health.last_items_undated",
    "french_source_health.last_item_date",
    "french_source_health.last_recent_item_date",
})

# Dossiers et fichiers techniques ignorés par la comparaison de deux copies.
EXCLUDED_DIRS = frozenset({
    ".git", ".neon", ".neon_artifacts", "__pycache__", ".pytest_cache",
    "logs", "http_cache", "backups", "restaurations",
})
EXCLUDED_FILENAMES = frozenset({"watch.lock", "Thumbs.db", ".DS_Store"})
EXCLUDED_SUFFIXES = (".pyc", ".pyo", "-wal", "-shm", "-journal")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _horodatage_utc(value=None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    parsed = value
    if isinstance(parsed, str):
        parsed = datetime.fromisoformat(parsed.replace("Z", "+00:00"))
    if not isinstance(parsed, datetime):
        raise ValueError("horodatage invalide")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _chemin_relatif_sur(nom) -> PurePosixPath:
    text = str(nom or "")
    if (
        not text
        or "\\" in text
        or text.startswith("/")
        or text.endswith("/")
        or ":" in text
    ):
        raise ValueError(f"chemin d'archive refusé : {nom!r}")
    path = PurePosixPath(text)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError(f"chemin d'archive refusé : {nom!r}")
    return path


# ---------------------------------------------------------------------------
# Intégrité de la base et empreinte de l'installation
# ---------------------------------------------------------------------------
def inspecter_base(db_path=None) -> dict:
    """Contrôle la base SQLite sans la modifier (intégrité, tables et version du schéma)."""
    path = Path(db_path) if db_path else config.DB_PATH
    report = {
        "chemin": str(path),
        "ok": False,
        "integrite_sqlite": "",
        "schema_version": None,
        "schema_version_attendue": SCHEMA_VERSION,
        "schema_a_jour": False,
        "migration_requise": False,
        "elements_a_migrer": [],
        "tables_attendues": len(REQUIRED_TABLES),
        "tables_manquantes": [],
        "colonnes_manquantes": [],
        "compteurs": {},
        "erreur": "",
    }
    if not path.is_file():
        report["erreur"] = f"base introuvable : {path}"
        return report
    conn = None
    try:
        conn = sqlite3.connect(str(path))
        rows = [str(row[0]) for row in conn.execute("PRAGMA integrity_check").fetchall()]
        integrity = "ok" if rows == ["ok"] else "; ".join(rows) or "inconnu"
        report["integrite_sqlite"] = integrity
        if integrity != "ok":
            report["erreur"] = f"intégrité SQLite : {integrity}"
            return report
        tables = {
            str(row[0])
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        version = int(conn.execute("PRAGMA user_version").fetchone()[0] or 0)
        report["schema_version"] = version
        report["schema_a_jour"] = version == SCHEMA_VERSION
        report["migration_requise"] = version < SCHEMA_VERSION
        missing = [name for name in REQUIRED_TABLES if name not in tables]
        missing_columns: list[str] = []
        for table in REQUIRED_TABLES:
            if table not in tables:
                continue
            actual = {
                str(row[1])
                for row in conn.execute(f'PRAGMA table_info("{table}")').fetchall()
            }
            for column in REQUIRED_COLUMNS.get(table, ()):
                if column not in actual:
                    missing_columns.append(f"{table}.{column}")
            report["compteurs"][table] = int(
                conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            )
        elements_a_migrer: list[str] = []
        if version <= 6:
            elements_a_migrer.extend(name for name in missing if name in SCHEMA_7_NEW_TABLES)
            missing = [name for name in missing if name not in SCHEMA_7_NEW_TABLES]
        if version <= 5:
            elements_a_migrer.extend(name for name in missing if name in SCHEMA_6_NEW_TABLES)
            missing = [name for name in missing if name not in SCHEMA_6_NEW_TABLES]
        if version <= 4:
            elements_a_migrer.extend(name for name in missing if name in SCHEMA_5_NEW_TABLES)
            missing = [name for name in missing if name not in SCHEMA_5_NEW_TABLES]
        if version <= 3:
            elements_a_migrer.extend(name for name in missing if name in SCHEMA_4_NEW_TABLES)
            missing = [name for name in missing if name not in SCHEMA_4_NEW_TABLES]
        if version <= 2:
            elements_a_migrer.extend(name for name in missing if name in SCHEMA_3_NEW_TABLES)
            missing = [name for name in missing if name not in SCHEMA_3_NEW_TABLES]
        if version <= 1:
            elements_a_migrer.extend(name for name in missing if name in SCHEMA_2_TABLES)
            missing = [name for name in missing if name not in SCHEMA_2_TABLES]
            elements_a_migrer.extend(
                column for column in missing_columns if column in SCHEMA_2_COLUMNS
            )
            missing_columns = [
                column for column in missing_columns if column not in SCHEMA_2_COLUMNS
            ]
        report["tables_manquantes"] = missing
        report["colonnes_manquantes"] = missing_columns
        report["elements_a_migrer"] = elements_a_migrer
        # Une base antérieure au schéma courant reste lisible si ses tables et colonnes
        # de base sont complètes ; Store() la migre au prochain accès (ajouts des schémas
        # 2 à 7 listés dans elements_a_migrer).
        version_ok = version <= SCHEMA_VERSION
        report["ok"] = not missing and not missing_columns and version_ok
        if missing:
            report["erreur"] = "tables manquantes : " + ", ".join(missing)
        elif missing_columns:
            report["erreur"] = "colonnes manquantes : " + ", ".join(missing_columns)
        elif not version_ok:
            report["erreur"] = (
                f"version de schéma {version} incompatible (attendue {SCHEMA_VERSION})"
            )
    except sqlite3.DatabaseError as exc:
        report["integrite_sqlite"] = "erreur"
        report["erreur"] = f"base illisible : {exc}"
        report["ok"] = False
    finally:
        if conn is not None:
            conn.close()
    return report


def _fichiers_installation(root: Path) -> list[str]:
    fixed = (
        f"{_RESEARCH_REL}/swarm.py",
        _sous_recherche(config.PROMPT_MEGA_PATH),
        _sous_recherche(config.BENCHMARK_REFERENCE_PATH),
        _sous_recherche(config.DEADLINES_PATH),
        _sous_recherche(config.BENCHMARK_CHECKS_PATH),
        _sous_recherche(config.BENCHMARK_REVIEWS_PATH),
        _sous_recherche(config.CLAIMS_PATH),
        _sous_recherche(config.SUIVIS_PATH),
    )
    rels = {rel for rel in fixed if (root / rel).is_file()}
    app_dir = root / _RESEARCH_REL / "swarm_app"
    if app_dir.is_dir():
        for path in sorted(app_dir.glob("*.py")):
            if path.is_file():
                rels.add(f"{_RESEARCH_REL}/swarm_app/{path.name}")
    return sorted(rels)


def empreinte_installation(racine=None) -> dict:
    """Calcule une empreinte SHA-256 stable du code, de la configuration et des fichiers de pilotage."""
    root = Path(racine).resolve() if racine else config.DOCS_DIR_DEFAULT
    if not root.is_dir():
        raise ValueError(f"dossier introuvable : {root}")
    rels = _fichiers_installation(root)
    if not rels:
        raise ValueError(f"aucun fichier d'installation dans : {root}")
    digest = hashlib.sha256()
    for rel in rels:
        file_digest = _sha256_file(root / rel)
        digest.update(f"{file_digest}  {rel}\n".encode("utf-8"))
    return {
        "algorithme": "sha256",
        "empreinte": digest.hexdigest(),
        "fichiers": len(rels),
        "racine": str(root),
    }


# ---------------------------------------------------------------------------
# Archive de sauvegarde et restauration vérifiée
# ---------------------------------------------------------------------------
def _sauvegarder_base_sqlite(source_path: Path, dest_path: Path) -> None:
    source = sqlite3.connect(str(source_path))
    try:
        dest = sqlite3.connect(str(dest_path))
        try:
            source.backup(dest)
        finally:
            dest.close()
    finally:
        source.close()


def _analyser_archive(archive_path) -> tuple[dict, dict | None, dict[str, bytes]]:
    """Vérifie une archive et renvoie le rapport, le manifeste et les données vérifiées."""
    path = Path(archive_path)
    result = {
        "ok": False,
        "archive": str(path),
        "nom": path.name,
        "octets": 0,
        "sha256": "",
        "format": "",
        "format_version": None,
        "cree_le": "",
        "application_version": "",
        "schema_version": None,
        "fichiers": 0,
        "base": {},
        "erreurs": [],
    }
    if not path.is_file():
        result["erreurs"].append("archive introuvable")
        return result, None, {}
    result["octets"] = path.stat().st_size
    result["sha256"] = _sha256_file(path)
    manifest = None
    datas: dict[str, bytes] = {}
    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
            if len(names) != len(set(names)):
                result["erreurs"].append("entrées en double dans l'archive")
            if "manifest.json" not in names:
                raise ValueError("manifest.json absent")
            try:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"manifest.json illisible : {exc}") from exc
            if not isinstance(manifest, dict):
                raise ValueError("manifest.json invalide")
            if manifest.get("format") != BACKUP_FORMAT:
                raise ValueError("format d'archive inconnu")
            if manifest.get("format_version") != BACKUP_FORMAT_VERSION:
                raise ValueError("version de format d'archive non prise en charge")
            entries = manifest.get("fichiers")
            if not isinstance(entries, list) or not entries:
                raise ValueError("liste de fichiers absente du manifeste")
            result["format"] = str(manifest.get("format") or "")
            result["format_version"] = manifest.get("format_version")
            result["cree_le"] = str(manifest.get("cree_le") or "")
            result["application_version"] = str(manifest.get("application_version") or "")
            result["schema_version"] = manifest.get("schema_version")

            vus: set[str] = set()
            for entry in entries:
                if not isinstance(entry, dict) or not entry.get("chemin"):
                    raise ValueError("entrée de fichier invalide dans le manifeste")
                rel = _chemin_relatif_sur(entry.get("chemin"))
                rel_str = rel.as_posix()
                if rel_str in vus or rel_str == "manifest.json":
                    raise ValueError(f"chemin en double ou réservé : {rel_str}")
                vus.add(rel_str)
                if rel_str not in names:
                    result["erreurs"].append(f"fichier manquant dans l'archive : {rel_str}")
                    continue
                data = zf.read(rel_str)
                datas[rel_str] = data
                if len(data) != int(entry.get("octets") or -1):
                    result["erreurs"].append(f"taille incohérente : {rel_str}")
                if _sha256_bytes(data) != str(entry.get("sha256") or ""):
                    result["erreurs"].append(f"empreinte incohérente : {rel_str}")

            extras = sorted(set(names) - {"manifest.json"} - vus)
            if extras:
                result["erreurs"].append(
                    "fichiers non déclarés dans l'archive : " + ", ".join(extras)
                )
            if DB_ARCHIVE_PATH not in vus:
                result["erreurs"].append("base SQLite absente du manifeste")
            elif DB_ARCHIVE_PATH not in datas:
                result["erreurs"].append("base SQLite absente de l'archive")
            else:
                with tempfile.TemporaryDirectory(prefix="swarm_restore_check_") as tmp:
                    tmp_db = Path(tmp) / "swarm.sqlite"
                    tmp_db.write_bytes(datas[DB_ARCHIVE_PATH])
                    base_report = inspecter_base(tmp_db)
                base_report["chemin"] = DB_ARCHIVE_PATH
                result["base"] = base_report
                if not base_report.get("ok"):
                    result["erreurs"].append(
                        "base SQLite invalide : " + str(base_report.get("erreur") or "intégrité")
                    )
                db_manifest = manifest.get("base") if isinstance(manifest.get("base"), dict) else {}
                entry_db = next(
                    (
                        entry for entry in entries
                        if isinstance(entry, dict) and entry.get("chemin") == DB_ARCHIVE_PATH
                    ),
                    {},
                )
                if db_manifest.get("sha256") and db_manifest.get("sha256") != entry_db.get("sha256"):
                    result["erreurs"].append(
                        "empreinte de la base incohérente entre le manifeste et la liste des fichiers"
                    )
            result["fichiers"] = len(vus)
            result["ok"] = not result["erreurs"]
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        result["erreurs"].append(str(exc))
        result["ok"] = False
    if result.get("ok") and isinstance(manifest, dict):
        return result, manifest, datas
    return result, None, {}


def verifier_archive(archive_path) -> dict:
    """Vérifie le manifeste, les empreintes de chaque fichier et la base SQLite d'une archive."""
    result, _manifest, _datas = _analyser_archive(archive_path)
    return result


def creer_sauvegarde(
    racine=None,
    out_dir=None,
    keep: int | None = None,
    maintenant=None,
) -> dict:
    """Crée une archive datée vérifiée, puis applique la règle de conservation."""
    root = Path(racine).resolve() if racine else config.DOCS_DIR_DEFAULT
    db_source = root / DB_ARCHIVE_PATH
    if not db_source.is_file():
        raise ValueError(f"base introuvable : {db_source}")
    keep_count = config.BACKUP_KEEP if keep is None else int(keep)
    if keep_count < 1:
        raise ValueError("le nombre de sauvegardes à garder doit être au moins 1")
    now = _horodatage_utc(maintenant)
    out = Path(out_dir).resolve() if out_dir else config.BACKUP_DIR
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="swarm_backup_") as tmp:
        snapshot = Path(tmp) / "swarm.sqlite"
        _sauvegarder_base_sqlite(db_source, snapshot)
        base_info = inspecter_base(snapshot)
        if not base_info.get("ok"):
            raise ValueError(
                "base invalide, sauvegarde refusée : "
                + str(base_info.get("erreur") or base_info.get("integrite_sqlite") or "erreur")
            )
        db_bytes = snapshot.read_bytes()

    entries: list[dict] = []
    payloads: list[tuple[str, bytes]] = []
    absent: list[str] = []
    db_entry = {
        "chemin": DB_ARCHIVE_PATH,
        "categorie": "base",
        "octets": len(db_bytes),
        "sha256": _sha256_bytes(db_bytes),
    }
    entries.append(db_entry)
    payloads.append((DB_ARCHIVE_PATH, db_bytes))
    for rel, categorie in FICHIERS_A_INCLURE:
        source = root / rel
        if not source.is_file():
            absent.append(rel)
            continue
        data = source.read_bytes()
        entries.append({
            "chemin": rel,
            "categorie": categorie,
            "octets": len(data),
            "sha256": _sha256_bytes(data),
        })
        payloads.append((rel, data))

    manifest = {
        "format": BACKUP_FORMAT,
        "format_version": BACKUP_FORMAT_VERSION,
        "application": config.APP_NAME,
        "application_version": config.VERSION,
        "cree_le": now.isoformat(timespec="seconds"),
        "schema_version": base_info.get("schema_version"),
        "schema_version_attendue": SCHEMA_VERSION,
        "base": {
            "chemin": DB_ARCHIVE_PATH,
            "integrite_sqlite": base_info.get("integrite_sqlite"),
            "schema_version": base_info.get("schema_version"),
            "compteurs": base_info.get("compteurs") or {},
            "octets": len(db_bytes),
            "sha256": _sha256_bytes(db_bytes),
        },
        "fichiers": entries,
        "fichiers_absents": absent,
    }

    stamp = now.strftime("%Y%m%d-%H%M%S")
    archive = out / f"{BACKUP_PREFIX}{stamp}.zip"
    suffix = 2
    while archive.exists():
        archive = out / f"{BACKUP_PREFIX}{stamp}-{suffix}.zip"
        suffix += 1
    tmp_archive = archive.with_name(archive.name + ".tmp")
    try:
        with zipfile.ZipFile(tmp_archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            for rel, data in payloads:
                zf.writestr(rel, data)
        os.replace(tmp_archive, archive)
    finally:
        if tmp_archive.exists():
            tmp_archive.unlink()
    verification = verifier_archive(archive)
    if not verification.get("ok"):
        archive.unlink(missing_ok=True)
        raise ValueError(
            "sauvegarde créée mais invalide : " + "; ".join(verification.get("erreurs") or [])
        )

    def archives_generees() -> list[Path]:
        return sorted(
            (
                p for p in out.glob(f"{BACKUP_PREFIX}*.zip")
                if p.is_file() and BACKUP_NAME_RE.fullmatch(p.name)
            ),
            key=lambda p: p.name,
        )

    archives = archives_generees()
    autres = [p for p in archives if p.resolve() != archive.resolve()]
    slots = max(0, keep_count - 1)
    a_supprimer = autres[: max(0, len(autres) - slots)]
    supprimees: list[str] = []
    erreurs_retention: list[str] = []
    for old in a_supprimer:
        try:
            old.unlink()
            supprimees.append(old.name)
        except OSError as exc:
            erreurs_retention.append(f"{old.name} : {exc}")
    restantes = [p.name for p in archives_generees()]

    return {
        "ok": True,
        "archive": str(archive),
        "nom": archive.name,
        "octets": archive.stat().st_size,
        "sha256": _sha256_file(archive),
        "cree_le": manifest["cree_le"],
        "application_version": config.VERSION,
        "schema_version": manifest["schema_version"],
        "fichiers": len(entries),
        "fichiers_absents": absent,
        "base": manifest["base"],
        "verification": verification,
        "retention": {
            "garder": keep_count,
            "supprimees": supprimees,
            "restantes": restantes,
            "erreurs": erreurs_retention,
        },
    }


def _date_archive(path: Path) -> datetime:
    name = Path(path).name
    try:
        return datetime.strptime(name[11:26], "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
    except (ValueError, IndexError):
        return datetime.fromtimestamp(Path(path).stat().st_mtime, tz=timezone.utc)


def derniere_sauvegarde(out_dir=None, now=None) -> dict | None:
    """Retourne la dernière archive de sauvegarde générée et son âge, ou None."""
    out = Path(out_dir) if out_dir else config.BACKUP_DIR
    if not out.is_dir():
        return None
    archives = sorted(
        (
            p for p in out.glob(f"{BACKUP_PREFIX}*.zip")
            if p.is_file() and BACKUP_NAME_RE.fullmatch(p.name)
        ),
        key=lambda p: p.name,
    )
    if not archives:
        return None
    latest = archives[-1]
    created = _date_archive(latest)
    reference = _horodatage_utc(now) if now is not None else datetime.now(timezone.utc)
    age_days = round(max(0.0, (reference - created).total_seconds() / 86400.0), 2)
    return {
        "nom": latest.name,
        "chemin": str(latest),
        "cree_le": created.isoformat(timespec="seconds"),
        "age_jours": age_days,
        "octets": latest.stat().st_size,
    }


def sauvegarde_auto_si_due(
    store,
    *,
    every=None,
    racine=None,
    out_dir=None,
    keep=None,
    maintenant=None,
) -> dict | None:
    """Crée une sauvegarde si N cycles sont terminés depuis la dernière archive."""
    try:
        seuil = int(config.AUTO_BACKUP_EVERY_CYCLES if every is None else every)
    except (TypeError, ValueError):
        seuil = int(config.AUTO_BACKUP_EVERY_CYCLES)
    if seuil <= 0:
        return None
    out = Path(out_dir).resolve() if out_dir else config.BACKUP_DIR
    last = derniere_sauvegarde(out, now=maintenant)
    if last is not None:
        count = 0
        if hasattr(store, "count_finished_cycles_since"):
            count = int(store.count_finished_cycles_since(last["cree_le"]))
        if count < seuil:
            return None
        motif = f"{count} cycle(s) terminé(s) depuis la dernière archive"
    else:
        motif = "première sauvegarde automatique"
    report = creer_sauvegarde(racine=racine, out_dir=out, keep=keep, maintenant=maintenant)
    report["declenchee"] = True
    report["motif"] = motif
    return report


def restaurer_sauvegarde(archive_path, destination) -> dict:
    """Restaure une archive vérifiée dans un dossier nouveau ou vide, puis recontrôle le résultat."""
    if destination is None or not str(destination).strip():
        raise ValueError("destination de restauration requise")
    archive = Path(archive_path)
    verification, manifest, datas = _analyser_archive(archive)
    if not verification.get("ok") or not isinstance(manifest, dict):
        raise ValueError(
            "archive invalide : " + "; ".join(verification.get("erreurs") or ["vérification impossible"])
        )
    dest = Path(destination).resolve()
    if dest.exists():
        if not dest.is_dir() or any(dest.iterdir()):
            raise ValueError(f"destination non vide : {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    entries = manifest.get("fichiers") or []
    for entry in entries:
        rel = _chemin_relatif_sur(entry.get("chemin"))
        target = dest.joinpath(*rel.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(datas[rel.as_posix()])

    restored: list[str] = []
    for entry in entries:
        rel = _chemin_relatif_sur(entry.get("chemin"))
        target = dest.joinpath(*rel.parts)
        if not target.is_file() or _sha256_file(target) != str(entry.get("sha256") or ""):
            raise ValueError(f"fichier restauré altéré : {rel.as_posix()}")
        restored.append(rel.as_posix())
    base_report = inspecter_base(dest / DB_ARCHIVE_PATH)
    if not base_report.get("ok"):
        raise ValueError(
            "base restaurée invalide : " + str(base_report.get("erreur") or "intégrité")
        )
    total_bytes = sum((dest / PurePosixPath(rel)).stat().st_size for rel in restored)
    return {
        "ok": True,
        "archive": str(archive),
        "destination": str(dest),
        "fichiers_restaures": len(restored),
        "fichiers": restored,
        "octets": total_bytes,
        "cree_le": str(manifest.get("cree_le") or ""),
        "base": base_report,
    }


# ---------------------------------------------------------------------------
# Comparaison de deux copies du dossier Recherche_Migraines
# ---------------------------------------------------------------------------
def _indexer_dossier(root: Path) -> dict[str, str]:
    index: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        for name in sorted(filenames):
            if name in EXCLUDED_FILENAMES or name.endswith(EXCLUDED_SUFFIXES):
                continue
            full = Path(dirpath) / name
            rel = full.relative_to(root).as_posix()
            index[rel] = _sha256_file(full)
    return index


def comparer_copies(dossier_a, dossier_b) -> dict:
    """Compare deux copies de Recherche_Migraines, hors caches, journaux et sauvegardes."""
    a = Path(dossier_a).resolve()
    b = Path(dossier_b).resolve()
    if not a.is_dir():
        raise ValueError(f"dossier introuvable : {a}")
    if not b.is_dir():
        raise ValueError(f"dossier introuvable : {b}")
    if a == b:
        raise ValueError("les deux dossiers sont identiques")
    index_a = _indexer_dossier(a)
    index_b = _indexer_dossier(b)
    only_a = sorted(set(index_a) - set(index_b))
    only_b = sorted(set(index_b) - set(index_a))
    common = sorted(set(index_a) & set(index_b))
    differ = sorted(rel for rel in common if index_a[rel] != index_b[rel])
    return {
        "dossier_a": str(a),
        "dossier_b": str(b),
        "identiques": not differ and not only_a and not only_b,
        "fichiers_communs": len(common),
        "fichiers_identiques": len(common) - len(differ),
        "differents": differ,
        "uniquement_a": only_a,
        "uniquement_b": only_b,
        "exclusions": sorted(EXCLUDED_DIRS),
    }
