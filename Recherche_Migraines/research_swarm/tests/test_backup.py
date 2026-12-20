"""Tests internes : Sauvegarde, restauration et intégrité."""
from __future__ import annotations

from tests.base import *  # noqa: F401,F403
from tests.base import _relative_path  # noqa: F401

class BackupIntegrityTests(unittest.TestCase):
    def _faire_racine(self, tmp: str) -> Path:
        root = Path(tmp) / "Recherche_Migraines"
        (root / "research_swarm" / "data").mkdir(parents=True)
        store = Store(root / DB_ARCHIVE_PATH)
        store.upsert_publication({
            "source": "pubmed", "source_id": "1", "title": "Menstrual migraine",
            "abstract": "", "year": 2026, "cited_by": 0,
        })
        for rel in (
            "research_swarm/appels.json",
            "research_swarm/benchmark_reviews.json",
            "research_swarm/claims.json",
        ):
            (root / rel).write_text(json.dumps({"test": rel}, ensure_ascii=False), encoding="utf-8")
        (root / "RAPPORT_ESSAIM.md").write_text("# Rapport\n", encoding="utf-8")
        (root / "etat_veille.json").write_text('{"statut": "ok"}\n', encoding="utf-8")
        return root

    def test_save_verification_and_restore_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._faire_racine(tmp)
            out = Path(tmp) / "backups"
            moment = datetime(2026, 12, 17, 13, 0, 0, tzinfo=timezone.utc)
            result = creer_sauvegarde(racine=root, out_dir=out, keep=2, maintenant=moment)
            self.assertTrue(result["ok"])
            archive = Path(result["archive"])
            self.assertEqual(archive.name, "sauvegarde_20261217-130000.zip")
            self.assertTrue(archive.is_file())
            self.assertEqual(result["application_version"], config.VERSION)
            self.assertEqual(result["schema_version"], SCHEMA_VERSION)
            self.assertIn("research_swarm/benchmark_checks.json", result["fichiers_absents"])
            self.assertEqual(result["verification"]["ok"], True)
            self.assertEqual(result["verification"]["base"]["compteurs"]["publications"], 1)

            with zipfile.ZipFile(archive) as zf:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                names = set(zf.namelist())
            self.assertIn(DB_ARCHIVE_PATH, names)
            self.assertIn("RAPPORT_ESSAIM.md", names)
            self.assertEqual(manifest["schema_version"], SCHEMA_VERSION)
            self.assertTrue(all(len(entry["sha256"]) == 64 for entry in manifest["fichiers"]))
            self.assertTrue(verifier_archive(archive)["ok"])

            (root / "RAPPORT_ESSAIM.md").write_text("modifié", encoding="utf-8")
            dest = Path(tmp) / "restauration"
            restored = restaurer_sauvegarde(archive, dest)
            self.assertTrue(restored["ok"])
            self.assertEqual(restored["fichiers_restaures"], result["fichiers"])
            self.assertEqual((dest / "RAPPORT_ESSAIM.md").read_text(encoding="utf-8"), "# Rapport\n")
            self.assertTrue((dest / DB_ARCHIVE_PATH).is_file())
            restored_store = Store(dest / DB_ARCHIVE_PATH)
            self.assertEqual(len(restored_store.list_publications()), 1)
            self.assertEqual(restored["base"]["compteurs"]["publications"], 1)
            with self.assertRaises(ValueError):
                restaurer_sauvegarde(archive, dest)

    def test_legacy_schema_one_backup_is_verified_restored_and_migrated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._faire_racine(tmp)
            db = root / DB_ARCHIVE_PATH
            conn = sqlite3.connect(str(db))
            conn.executescript(
                "DROP TABLE cycle_checkpoints;"
                "DROP TABLE review_items;"
                "DROP TABLE pistes;"
                "DROP TABLE app_state;"
                "DROP TABLE source_diagnostics;"
                "ALTER TABLE french_source_health RENAME TO health_new;"
                "CREATE TABLE french_source_health ("
                "source TEXT PRIMARY KEY, label TEXT DEFAULT '', last_run_id INTEGER, "
                "last_run_at TEXT DEFAULT '', last_state TEXT DEFAULT '', last_items INTEGER DEFAULT 0, "
                "last_error TEXT DEFAULT '', last_success_run INTEGER, last_success_at TEXT DEFAULT '', "
                "silence_cycles INTEGER DEFAULT 0, error_cycles INTEGER DEFAULT 0);"
                "INSERT INTO french_source_health SELECT source, label, last_run_id, last_run_at, "
                "last_state, last_items, last_error, last_success_run, last_success_at, "
                "silence_cycles, error_cycles FROM health_new;"
                "DROP TABLE health_new;"
                "PRAGMA user_version = 1;"
            )
            conn.commit()
            conn.close()
            before = inspecter_base(db)
            self.assertTrue(before["ok"])
            self.assertEqual(before["schema_version"], 1)
            self.assertFalse(before["schema_a_jour"])
            self.assertTrue(before["migration_requise"])
            self.assertIn("source_diagnostics", before["elements_a_migrer"])
            self.assertIn("cycle_checkpoints", before["elements_a_migrer"])
            self.assertIn("review_items", before["elements_a_migrer"])
            self.assertIn("french_source_health.last_recent_item_date", before["elements_a_migrer"])
            out = Path(tmp) / "backups"
            moment = datetime(2026, 12, 17, 13, 0, 0, tzinfo=timezone.utc)
            result = creer_sauvegarde(racine=root, out_dir=out, keep=2, maintenant=moment)
            self.assertTrue(result["ok"])
            self.assertEqual(result["schema_version"], 1)
            archive = Path(result["archive"])
            verification = verifier_archive(archive)
            self.assertTrue(verification["ok"])
            self.assertTrue(verification["base"]["migration_requise"])
            dest = Path(tmp) / "restauration"
            restored = restaurer_sauvegarde(archive, dest)
            self.assertTrue(restored["ok"])
            self.assertTrue(restored["base"]["migration_requise"])
            restored_store = Store(dest / DB_ARCHIVE_PATH)
            self.assertEqual(len(restored_store.list_publications()), 1)
            after = inspecter_base(dest / DB_ARCHIVE_PATH)
            self.assertTrue(after["ok"])
            self.assertTrue(after["schema_a_jour"])
            self.assertEqual(after["schema_version"], SCHEMA_VERSION)
            self.assertFalse(after["migration_requise"])
            self.assertEqual(after["compteurs"]["publications"], 1)
            conn = sqlite3.connect(str(dest / DB_ARCHIVE_PATH))
            tables_after = {
                row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            conn.close()
            self.assertIn("cycle_checkpoints", tables_after)
            self.assertIn("source_diagnostics", tables_after)
            self.assertIn("review_items", tables_after)
            self.assertIn("pistes", tables_after)
            self.assertIn("app_state", tables_after)

    def test_schema_two_backup_is_accepted_and_migrated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._faire_racine(tmp)
            db = root / DB_ARCHIVE_PATH
            conn = sqlite3.connect(str(db))
            conn.executescript(
                "DROP TABLE cycle_checkpoints;"
                "DROP TABLE review_items;"
                "DROP TABLE pistes;"
                "DROP TABLE app_state;"
                "PRAGMA user_version = 2;"
            )
            conn.commit()
            conn.close()
            before = inspecter_base(db)
            self.assertTrue(before["ok"])
            self.assertEqual(before["schema_version"], 2)
            self.assertFalse(before["schema_a_jour"])
            self.assertTrue(before["migration_requise"])
            self.assertEqual(
                before["elements_a_migrer"],
                ["review_items", "pistes", "app_state", "cycle_checkpoints"],
            )
            out = Path(tmp) / "backups"
            moment = datetime(2026, 12, 17, 13, 0, 0, tzinfo=timezone.utc)
            result = creer_sauvegarde(racine=root, out_dir=out, keep=2, maintenant=moment)
            self.assertTrue(result["ok"])
            self.assertEqual(result["schema_version"], 2)
            archive = Path(result["archive"])
            verification = verifier_archive(archive)
            self.assertTrue(verification["ok"])
            self.assertTrue(verification["base"]["migration_requise"])
            self.assertEqual(
                verification["base"]["elements_a_migrer"],
                ["review_items", "pistes", "app_state", "cycle_checkpoints"],
            )
            dest = Path(tmp) / "restauration"
            restored = restaurer_sauvegarde(archive, dest)
            self.assertTrue(restored["ok"])
            self.assertTrue(restored["base"]["migration_requise"])
            restored_store = Store(dest / DB_ARCHIVE_PATH)
            self.assertEqual(len(restored_store.list_publications()), 1)
            after = inspecter_base(dest / DB_ARCHIVE_PATH)
            self.assertTrue(after["ok"])
            self.assertTrue(after["schema_a_jour"])
            self.assertEqual(after["schema_version"], SCHEMA_VERSION)
            self.assertFalse(after["migration_requise"])

    def test_schema_zero_backup_is_accepted_and_migrated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._faire_racine(tmp)
            db = root / DB_ARCHIVE_PATH
            conn = sqlite3.connect(str(db))
            conn.executescript(
                "DROP TABLE cycle_checkpoints;"
                "DROP TABLE review_items;"
                "DROP TABLE pistes;"
                "DROP TABLE app_state;"
                "DROP TABLE source_diagnostics;"
                "ALTER TABLE french_source_health RENAME TO health_new;"
                "CREATE TABLE french_source_health ("
                "source TEXT PRIMARY KEY, label TEXT DEFAULT '', last_run_id INTEGER, "
                "last_run_at TEXT DEFAULT '', last_state TEXT DEFAULT '', last_items INTEGER DEFAULT 0, "
                "last_error TEXT DEFAULT '', last_success_run INTEGER, last_success_at TEXT DEFAULT '', "
                "silence_cycles INTEGER DEFAULT 0, error_cycles INTEGER DEFAULT 0);"
                "INSERT INTO french_source_health SELECT source, label, last_run_id, last_run_at, "
                "last_state, last_items, last_error, last_success_run, last_success_at, "
                "silence_cycles, error_cycles FROM health_new;"
                "DROP TABLE health_new;"
                "PRAGMA user_version = 0;"
            )
            conn.commit()
            conn.close()
            before = inspecter_base(db)
            self.assertTrue(before["ok"])
            self.assertEqual(before["schema_version"], 0)
            self.assertFalse(before["schema_a_jour"])
            self.assertTrue(before["migration_requise"])
            self.assertIn("cycle_checkpoints", before["elements_a_migrer"])
            self.assertIn("review_items", before["elements_a_migrer"])
            self.assertIn("source_diagnostics", before["elements_a_migrer"])
            out = Path(tmp) / "backups"
            moment = datetime(2026, 12, 17, 13, 0, 0, tzinfo=timezone.utc)
            result = creer_sauvegarde(racine=root, out_dir=out, keep=2, maintenant=moment)
            self.assertTrue(result["ok"])
            self.assertEqual(result["schema_version"], 0)
            archive = Path(result["archive"])
            verification = verifier_archive(archive)
            self.assertTrue(verification["ok"])
            self.assertTrue(verification["base"]["migration_requise"])
            dest = Path(tmp) / "restauration"
            restored = restaurer_sauvegarde(archive, dest)
            self.assertTrue(restored["ok"])
            restored_store = Store(dest / DB_ARCHIVE_PATH)
            self.assertEqual(len(restored_store.list_publications()), 1)
            after = inspecter_base(dest / DB_ARCHIVE_PATH)
            self.assertTrue(after["ok"])
            self.assertTrue(after["schema_a_jour"])
            self.assertEqual(after["schema_version"], SCHEMA_VERSION)
            self.assertFalse(after["migration_requise"])

    def test_retention_keeps_newest_and_ignores_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._faire_racine(tmp)
            out = Path(tmp) / "backups"
            out.mkdir()
            (out / "sauvegarde_perso.zip").write_text("archive personnelle", encoding="utf-8")
            (out / "notes.txt").write_text("à conserver", encoding="utf-8")
            base = datetime(2026, 12, 17, 13, 0, 0, tzinfo=timezone.utc)
            first = creer_sauvegarde(racine=root, out_dir=out, keep=2, maintenant=base)
            second = creer_sauvegarde(
                racine=root, out_dir=out, keep=2, maintenant=base + timedelta(minutes=1)
            )
            third = creer_sauvegarde(
                racine=root, out_dir=out, keep=2, maintenant=base + timedelta(minutes=2)
            )
            self.assertEqual(third["retention"]["supprimees"], [first["nom"]])
            self.assertEqual(third["retention"]["restantes"], [second["nom"], third["nom"]])
            self.assertFalse(Path(first["archive"]).exists())
            self.assertTrue(Path(second["archive"]).exists())
            self.assertTrue((out / "notes.txt").is_file())
            self.assertTrue((out / "sauvegarde_perso.zip").is_file())
            fourth = creer_sauvegarde(
                racine=root, out_dir=out, keep=1, maintenant=base + timedelta(minutes=3)
            )
            self.assertEqual(fourth["retention"]["supprimees"], [second["nom"], third["nom"]])
            self.assertEqual(fourth["retention"]["restantes"], [fourth["nom"]])
            self.assertTrue((out / "sauvegarde_perso.zip").is_file())
            with self.assertRaises(ValueError):
                creer_sauvegarde(racine=root, out_dir=out, keep=0)

    def test_tampered_archive_and_extra_file_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._faire_racine(tmp)
            result = creer_sauvegarde(
                racine=root, out_dir=Path(tmp) / "backups",
                maintenant=datetime(2026, 12, 17, 13, 0, 0, tzinfo=timezone.utc),
            )
            with zipfile.ZipFile(result["archive"]) as zf:
                members = {name: zf.read(name) for name in zf.namelist()}

            members["RAPPORT_ESSAIM.md"] = b"falsifie"
            tampered = Path(tmp) / "falsifiee.zip"
            with zipfile.ZipFile(tampered, "w", zipfile.ZIP_DEFLATED) as zf:
                for name, data in members.items():
                    zf.writestr(name, data)
            check = verifier_archive(tampered)
            self.assertFalse(check["ok"])
            self.assertTrue(any("empreinte incohérente" in err for err in check["erreurs"]))
            dest = Path(tmp) / "dest_falsifiee"
            with self.assertRaises(ValueError):
                restaurer_sauvegarde(tampered, dest)
            self.assertFalse(dest.exists())

            with zipfile.ZipFile(result["archive"]) as zf:
                originals = {name: zf.read(name) for name in zf.namelist()}
            evil = Path(tmp) / "evil.zip"
            with zipfile.ZipFile(evil, "w", zipfile.ZIP_DEFLATED) as zf:
                for name, data in originals.items():
                    zf.writestr(name, data)
                zf.writestr("../evasion.txt", b"x")
            self.assertFalse(verifier_archive(evil)["ok"])
            dest_evil = Path(tmp) / "dest_evil"
            with self.assertRaises(ValueError):
                restaurer_sauvegarde(evil, dest_evil)
            self.assertFalse((Path(tmp) / "evasion.txt").exists())
            self.assertFalse(dest_evil.exists())

            with zipfile.ZipFile(result["archive"]) as zf:
                originals = {name: zf.read(name) for name in zf.namelist()}
            manifest = json.loads(originals["manifest.json"].decode("utf-8"))
            manifest["fichiers"].append({
                "chemin": "../evasion.txt", "categorie": "document",
                "octets": 1, "sha256": hashlib.sha256(b"x").hexdigest(),
            })
            traversal = Path(tmp) / "traversal.zip"
            with zipfile.ZipFile(traversal, "w", zipfile.ZIP_DEFLATED) as zf:
                for name, data in originals.items():
                    if name == "manifest.json":
                        data = json.dumps(manifest, ensure_ascii=False).encode("utf-8")
                    zf.writestr(name, data)
                zf.writestr("../evasion.txt", b"x")
            check_traversal = verifier_archive(traversal)
            self.assertFalse(check_traversal["ok"])
            self.assertTrue(
                any("chemin d'archive refusé" in err for err in check_traversal["erreurs"])
            )
            dest_traversal = Path(tmp) / "dest_traversal"
            with self.assertRaises(ValueError):
                restaurer_sauvegarde(traversal, dest_traversal)
            self.assertFalse(dest_traversal.exists())

            invalide = Path(tmp) / "invalide.zip"
            invalide.write_text("pas une archive", encoding="utf-8")
            self.assertFalse(verifier_archive(invalide)["ok"])

    def test_integrity_checks_database_schema_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "s.sqlite"
            store = Store(db)
            store.start_run("essai")
            store.upsert_publication({
                "source": "pubmed", "source_id": "1", "title": "Migraine",
                "abstract": "", "year": 2026, "cited_by": 0,
            })
            report = inspecter_base(db)
            self.assertTrue(report["ok"])
            self.assertEqual(report["integrite_sqlite"], "ok")
            self.assertEqual(report["schema_version"], SCHEMA_VERSION)
            self.assertTrue(report["schema_a_jour"])
            self.assertEqual(report["compteurs"]["publications"], 1)
            self.assertEqual(report["compteurs"]["runs"], 1)

            missing_column_db = Path(tmp) / "colonne.sqlite"
            Store(missing_column_db)
            conn = sqlite3.connect(str(missing_column_db))
            conn.execute("ALTER TABLE actions DROP COLUMN horizon")
            conn.commit()
            conn.close()
            incomplete_columns = inspecter_base(missing_column_db)
            self.assertFalse(incomplete_columns["ok"])
            self.assertIn("actions.horizon", incomplete_columns["colonnes_manquantes"])
            self.assertIn("colonnes manquantes", incomplete_columns["erreur"])

            conn = sqlite3.connect(str(db))
            conn.execute("DROP TABLE actions")
            conn.commit()
            conn.close()
            missing = inspecter_base(db)
            self.assertFalse(missing["ok"])
            self.assertIn("actions", missing["tables_manquantes"])

            future = Path(tmp) / "future.sqlite"
            Store(future)
            conn = sqlite3.connect(str(future))
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
            conn.commit()
            conn.close()
            incompatible = inspecter_base(future)
            self.assertFalse(incompatible["ok"])
            self.assertFalse(incompatible["schema_a_jour"])
            self.assertIn("version de schéma", incompatible["erreur"])
            with self.assertRaises(RuntimeError):
                Store(future)

            bad = Path(tmp) / "bad.sqlite"
            bad.write_bytes(b"pas une base sqlite")
            corrupted = inspecter_base(bad)
            self.assertFalse(corrupted["ok"])
            self.assertTrue(corrupted["erreur"])
            absent = inspecter_base(Path(tmp) / "absent.sqlite")
            self.assertFalse(absent["ok"])
            self.assertIn("introuvable", absent["erreur"])

    def test_installation_fingerprint_is_stable_and_sensitive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Recherche_Migraines"
            (root / "research_swarm" / "swarm_app").mkdir(parents=True)
            (root / "research_swarm" / "swarm.py").write_text("print('a')\n", encoding="utf-8")
            (root / "research_swarm" / "swarm_app" / "config.py").write_text("VERSION = 'x'\n", encoding="utf-8")
            (root / "research_swarm" / "appels.json").write_text("{}", encoding="utf-8")
            (root / "RAPPORT_ESSAIM.md").write_text("hors empreinte", encoding="utf-8")
            first = empreinte_installation(root)
            second = empreinte_installation(root)
            self.assertEqual(first["algorithme"], "sha256")
            self.assertEqual(first["empreinte"], second["empreinte"])
            self.assertEqual(first["fichiers"], 3)
            self.assertEqual(len(first["empreinte"]), 64)
            (root / "RAPPORT_ESSAIM.md").write_text("changé", encoding="utf-8")
            self.assertEqual(empreinte_installation(root)["empreinte"], first["empreinte"])
            (root / "research_swarm" / "swarm_app" / "config.py").write_text("VERSION = 'y'\n", encoding="utf-8")
            self.assertNotEqual(empreinte_installation(root)["empreinte"], first["empreinte"])
            with self.assertRaises(ValueError):
                empreinte_installation(Path(tmp) / "dossier_absent")
            empty = Path(tmp) / "dossier_vide"
            empty.mkdir()
            with self.assertRaises(ValueError):
                empreinte_installation(empty)

    def test_compare_copies_reports_differences_and_ignores_runtime_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / "a"
            b = Path(tmp) / "b"
            for root in (a, b):
                (root / "research_swarm" / "data" / "logs").mkdir(parents=True)
                (root / "research_swarm" / "data" / "http_cache").mkdir(parents=True)
                (root / "research_swarm" / "swarm.py").write_text("code\n", encoding="utf-8")
                (root / "RAPPORT_ESSAIM.md").write_text("rapport\n", encoding="utf-8")
            (a / "research_swarm" / "data" / "watch.lock").write_text("123", encoding="utf-8")
            (a / "research_swarm" / "data" / "logs" / "swarm.log").write_text("log", encoding="utf-8")
            (a / "research_swarm" / "data" / "http_cache" / "cache.txt").write_text("cache", encoding="utf-8")
            (b / "research_swarm" / "data" / "backups").mkdir()
            (b / "research_swarm" / "data" / "backups" / "sauvegarde_1.zip").write_bytes(b"zip")
            (b / "research_swarm" / "data" / "swarm.sqlite-wal").write_bytes(b"wal")
            (b / "research_swarm" / "__pycache__").mkdir()
            (b / "research_swarm" / "__pycache__" / "x.pyc").write_bytes(b"pyc")
            report = comparer_copies(a, b)
            self.assertTrue(report["identiques"])
            self.assertEqual(report["fichiers_communs"], 2)
            self.assertEqual(report["fichiers_identiques"], 2)
            (b / "RAPPORT_ESSAIM.md").write_text("autre\n", encoding="utf-8")
            (b / "uniquement_b.txt").write_text("x", encoding="utf-8")
            changed = comparer_copies(a, b)
            self.assertFalse(changed["identiques"])
            self.assertEqual(changed["differents"], ["RAPPORT_ESSAIM.md"])
            self.assertEqual(changed["uniquement_b"], ["uniquement_b.txt"])
            self.assertEqual(changed["uniquement_a"], [])
            with self.assertRaises(ValueError):
                comparer_copies(a, a)

    def test_cli_backup_restore_integrity_and_compare(self):
        import swarm  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            root = self._faire_racine(tmp)
            out = Path(tmp) / "cli_backups"
            buffer = io.StringIO()
            with patch("sys.stdout", buffer):
                code = swarm.main([
                    "sauvegarde", "--dossier", str(root),
                    "--out-dir", str(out), "--garder", "2",
                ])
            self.assertEqual(code, 0)
            payload = json.loads(buffer.getvalue())
            archive = Path(payload["archive"])
            self.assertTrue(archive.is_file())

            dest = Path(tmp) / "cli_restore"
            with patch("sys.stdout", io.StringIO()):
                restored_code = swarm.main([
                    "restauration", str(archive), "--destination", str(dest),
                ])
            self.assertEqual(restored_code, 0)
            self.assertTrue((dest / "RAPPORT_ESSAIM.md").is_file())

            out_integrity = io.StringIO()
            with patch("sys.stdout", out_integrity):
                integrity_code = swarm.main([
                    "integrite", "--base", str(root / DB_ARCHIVE_PATH), "--dossier", str(root),
                ])
            self.assertEqual(integrity_code, 0)
            integrity = json.loads(out_integrity.getvalue())
            self.assertTrue(integrity["ok"])
            self.assertEqual(integrity["empreinte_installation"]["fichiers"], 3)

            autre = Path(tmp) / "autre_copie"
            shutil.copytree(root, autre)
            with patch("sys.stdout", io.StringIO()):
                same_code = swarm.main(["comparer", str(autre), "--dossier", str(root)])
            self.assertEqual(same_code, 0)
            (autre / "RAPPORT_ESSAIM.md").write_text("écart", encoding="utf-8")
            out_compare = io.StringIO()
            with patch("sys.stdout", out_compare):
                diff_code = swarm.main(["comparer", str(autre), "--dossier", str(root)])
            self.assertEqual(diff_code, 1)
            self.assertIn("RAPPORT_ESSAIM.md", json.loads(out_compare.getvalue())["differents"])
