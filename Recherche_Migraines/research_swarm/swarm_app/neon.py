"""Client BridgeNeon, construction du méga prompt et agent Neon."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .benchmark import format_reference_date, split_benchmark_detail, summarize_benchmark_checks
from .proposed_queries import extract_proposed_queries, validate_proposed_query


class NeonError(Exception):
    """Erreur liée à la préparation ou à l'exécution d'une analyse Gemini Neon."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _relative_path(path) -> str:
    """Chemin relatif à research_swarm si possible, sinon chemin d'origine."""
    if not path:
        return ""
    try:
        return Path(path).resolve().relative_to(config.TOOL_DIR.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


def _clean_inline(text, limit: int = 220) -> str:
    value = re.sub(r"\s+", " ", "" if text is None else str(text)).strip()
    if not value:
        return ""
    if len(value) > limit:
        return value[: limit - 1].rstrip() + "…"
    return value


def _normalize_label(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(value or ""))
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_accents).strip().lower()


def _parse_cli_json(stdout: str) -> dict:
    raw = stdout or ""
    idx = raw.find("{")
    if idx == -1:
        raise ValueError("Aucun objet JSON trouvé dans la sortie BridgeNeon.")
    decoder = json.JSONDecoder()
    data, _ = decoder.raw_decode(raw, idx)
    if not isinstance(data, dict):
        raise ValueError("La sortie JSON BridgeNeon n'est pas un objet.")
    return data


class BridgeNeonClient:
    """Client local appelant Gemini Neon via le CLI BridgeNeon."""

    def __init__(
        self,
        python_exe=None,
        script=None,
        workspace=None,
        runner=None,
        sleep_fn=time.sleep,
        retries=None,
        retry_delay=None,
        timeout=None,
        max_report_chars=None,
        model=None,
        thinking_level=None,
    ):
        self.python_exe = str(python_exe or config.NEON_PYTHON)
        self.script = str(script or config.NEON_SCRIPT)
        self.workspace = str(workspace or config.NEON_WORKSPACE)
        self.runner = runner
        self.sleep_fn = sleep_fn
        self.retries = max(1, int(config.NEON_RETRIES if retries is None else retries))
        self.retry_delay = float(config.NEON_RETRY_DELAY_S if retry_delay is None else retry_delay)
        self.timeout = int(config.NEON_TIMEOUT_S if timeout is None else timeout)
        self.max_report_chars = int(config.NEON_MAX_REPORT_CHARS if max_report_chars is None else max_report_chars)
        self.model = str(config.NEON_MODEL if model is None else model)
        self.thinking_level = str(config.NEON_THINKING_LEVEL if thinking_level is None else thinking_level)

    def _default_runner(self, cmd: list[str], timeout_s: int) -> tuple[int, str, str]:
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8:replace"
        kwargs = {
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "cwd": self.workspace,
            "timeout": timeout_s,
            "env": env,
        }
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            proc = subprocess.run(cmd, **kwargs)
            return int(proc.returncode), proc.stdout or "", proc.stderr or ""
        except subprocess.TimeoutExpired:
            return -1, "", f"Délai dépassé ({timeout_s} s) lors de l'appel BridgeNeon."
        except OSError as exc:
            return -1, "", f"Impossible de lancer BridgeNeon : {exc}"

    def _validate_model_and_thinking(self, data: dict) -> tuple[str, str]:
        returned_model = str(data.get("model") or "").strip()
        returned_thinking = str(data.get("thinkingLevel") or data.get("thinking_level") or "").strip()

        if returned_model:
            if _normalize_label(returned_model) != _normalize_label(self.model):
                raise NeonError(
                    f"Modèle inattendu renvoyé par BridgeNeon : {returned_model} (attendu : {self.model})."
                )

        if returned_thinking:
            norm_ret = _normalize_label(returned_thinking)
            norm_exp = _normalize_label(self.thinking_level)
            accepted = {norm_exp}
            if norm_exp in ("eleve", "high"):
                accepted.update({"eleve", "high"})
            if norm_ret not in accepted:
                raise NeonError(
                    f"Niveau de réflexion inattendu renvoyé par BridgeNeon : {returned_thinking} (attendu : {self.thinking_level})."
                )

        return returned_model or self.model, returned_thinking or self.thinking_level

    @staticmethod
    def _extract_answer(data: dict) -> str:
        answer = ""
        for key in ("inline_text", "report", "summary"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                answer = val.strip()
                break
        file_ref = data.get("output_file") or data.get("responsePath") or ""
        is_truncated = bool(data.get("truncated"))
        if file_ref and (not answer or is_truncated):
            ref_path = Path(str(file_ref))
            if ref_path.is_file():
                try:
                    file_text = ref_path.read_text(encoding="utf-8", errors="replace").strip()
                    if file_text:
                        answer = file_text
                except OSError:
                    pass
        return answer

    def _run_once(self, cmd: list[str]) -> dict:
        runner = self.runner or self._default_runner
        timeout_s = self.timeout + 60
        try:
            code, stdout, stderr = runner(cmd, timeout_s)
        except subprocess.TimeoutExpired:
            raise NeonError(f"Délai dépassé ({timeout_s} s) lors de l'appel BridgeNeon.")
        except OSError as exc:
            raise NeonError(f"Erreur système lors de l'appel BridgeNeon : {exc}")
        except Exception as exc:  # noqa: BLE001
            raise NeonError(f"Erreur d'exécution BridgeNeon : {exc}")

        parsed = None
        parse_err = ""
        if (stdout or "").strip():
            try:
                parsed = _parse_cli_json(stdout)
            except Exception as exc:  # noqa: BLE001
                parse_err = str(exc)

        if code != 0:
            detail = ""
            if isinstance(parsed, dict):
                detail = str(parsed.get("error") or parsed.get("message") or "").strip()
            if not detail:
                detail = (stderr or "").strip() or parse_err or f"Code de sortie BridgeNeon {code}"
            raise NeonError(detail)

        if parsed is None:
            detail = parse_err or "Sortie BridgeNeon vide"
            if (stderr or "").strip():
                detail = f"{detail} ({stderr.strip()})"
            raise NeonError(detail)

        if not parsed.get("ok", False):
            detail = str(
                parsed.get("error")
                or parsed.get("message")
                or (stderr or "").strip()
                or "BridgeNeon a renvoyé ok=false."
            )
            raise NeonError(detail)

        model, thinking_level = self._validate_model_and_thinking(parsed)
        answer = self._extract_answer(parsed)
        if not answer:
            raise NeonError("Réponse BridgeNeon vide.")

        session = str(parsed.get("session") or parsed.get("session_id") or parsed.get("chat_id") or "")
        return {
            "answer": answer,
            "model": model,
            "thinking_level": thinking_level,
            "session": session,
        }

    def complete(self, prompt: str) -> dict:
        started = time.monotonic()
        if not prompt or not str(prompt).strip():
            return {
                "ok": False,
                "answer": "",
                "model": self.model,
                "thinking_level": self.thinking_level,
                "error": "Prompt vide.",
                "attempts": 0,
                "elapsed_s": 0.0,
                "session": "",
            }

        payload = {
            "task": str(prompt),
            "workspace_dir": str(self.workspace),
            "mode": "answer",
            "ephemeral": True,
            "model": self.model,
            "thinking_level": self.thinking_level,
            "tldr_only": False,
            "max_report_chars": self.max_report_chars,
            "timeout_seconds": self.timeout,
            "new_chat": True,
        }

        tmp_path: Path | None = None
        last_error = ""
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".json",
                prefix="migraine_neon_",
                encoding="utf-8",
                delete=False,
            ) as handle:
                json.dump(payload, handle, ensure_ascii=False)
                tmp_path = Path(handle.name)

            cmd = [self.python_exe, self.script, "call", "delegate", "--payload-file", str(tmp_path)]

            for attempt in range(1, self.retries + 1):
                try:
                    outcome = self._run_once(cmd)
                    return {
                        "ok": True,
                        "answer": outcome["answer"],
                        "model": outcome["model"],
                        "thinking_level": outcome["thinking_level"],
                        "error": "",
                        "attempts": attempt,
                        "elapsed_s": round(time.monotonic() - started, 3),
                        "session": outcome["session"],
                    }
                except NeonError as exc:
                    last_error = str(exc) or "Erreur BridgeNeon"
                    if attempt < self.retries:
                        self.sleep_fn(self.retry_delay)
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass

        return {
            "ok": False,
            "answer": "",
            "model": self.model,
            "thinking_level": self.thinking_level,
            "error": last_error or "Échec BridgeNeon.",
            "attempts": self.retries,
            "elapsed_s": round(time.monotonic() - started, 3),
            "session": "",
        }


def _read_nonempty_text(path, default_path, label: str) -> str:
    target = Path(path) if path else default_path
    if not target.exists() or not target.is_file():
        raise NeonError(f"{label} introuvable : {target}")
    try:
        content = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise NeonError(f"Impossible de lire {label} ({target}) : {exc}")
    if not content.strip():
        raise NeonError(f"{label} vide : {target}")
    return content.strip()


def load_prompt_template(path=None) -> str:
    """Lit le fichier de méga prompt (UTF-8) et lève NeonError s'il est absent ou vide."""
    return _read_nonempty_text(path, config.PROMPT_MEGA_PATH, "Fichier de méga prompt")


def load_benchmark_reference(path=None) -> str:
    """Lit le résumé de référence du benchmark (outils et bases françaises)."""
    return _read_nonempty_text(path, config.BENCHMARK_REFERENCE_PATH, "Fichier de référence benchmark")


def _format_trial_line(trial: dict) -> str:
    sid = trial.get("source_id") or "NCT?"
    title = _clean_inline(trial.get("title"), 130) or "Sans titre"
    status = _clean_inline(trial.get("status"), 40) or "statut inconnu"
    year = trial.get("year") if trial.get("year") is not None else "année inconnue"
    interventions = ", ".join(str(x) for x in (trial.get("interventions") or [])[:4]) or "non précisé"
    countries = ", ".join(str(x) for x in (trial.get("countries") or [])[:4]) or "non précisé"
    url = _clean_inline(trial.get("url"), 160) or "sans lien"
    return f"- {sid} — {title} — {status} — {year} — {interventions} — {countries} — {url}"


def build_digest(store, run_id: int | None = None, max_papers: int = 12, max_trials: int = 12, max_french_items: int = 10) -> str:
    """Construit un condensé markdown en français des données de la base pour Gemini Neon."""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    counts = store.counts()
    pubs = store.list_publications()
    trials = store.list_trials()
    france_watch = store.list_france_trials() if hasattr(store, "list_france_trials") else []
    french_items = store.list_french_items() if hasattr(store, "list_french_items") else []
    french_unique = [item for item in french_items if not item.get("duplicate_of")]
    discoveries = store.latest_discoveries(run_id) if hasattr(store, "latest_discoveries") else []
    verifications = store.latest_verifications(run_id) if hasattr(store, "latest_verifications") else []
    last_ok = store.last_neon_run(ok_only=True) if hasattr(store, "last_neon_run") else None
    since = (last_ok or {}).get("started_at") or ""

    lines: list[str] = []
    add = lines.append

    add("## Compteurs du corpus")
    add(f"- Date UTC : {now_str}")
    add(
        f"- Articles : {counts.get('papers', 0)} (dont texte libre PMC : {counts.get('pmc_papers', 0)}) ; "
        f"essais cliniques du corpus : {counts.get('trials', 0)} (dont France : {counts.get('france_trials', 0)}, "
        f"actifs/en recrutement : {counts.get('recruiting_trials', 0)}) ; "
        f"veille essais migraine actifs avec site en France (tous sujets) : {len(france_watch)} ; "
        f"veille sources françaises : {len(french_unique)} élément(s) unique(s) sur {len(french_items)} collecté(s)."
    )
    add("")

    add("## Articles")
    if pubs:
        new_pubs = [p for p in pubs if since and (p.get("fetched_at") or "") > since]
        new_ids = {p.get("id") for p in new_pubs}
        ordered_pubs = sorted(
            pubs,
            key=lambda p: (
                1 if p.get("id") in new_ids else 0,
                p.get("fetched_at") or "",
                int(p.get("year") or 0),
                int(p.get("cited_by") or 0),
            ),
            reverse=True,
        )
        selected_pubs = ordered_pubs[:max_papers]
        if new_pubs:
            add(
                f"Sélection : {len(selected_pubs)} sur {len(pubs)} article(s) au total "
                f"({len(new_pubs)} ajouté(s) depuis la dernière analyse Neon réussie du {since})."
            )
        else:
            add(f"Sélection : {len(selected_pubs)} article(s) les plus récents sur {len(pubs)} au total.")
        for pub in selected_pubs:
            sid = pub.get("source_id") or "?"
            title = _clean_inline(pub.get("title"), 150) or "Sans titre"
            journal = _clean_inline(pub.get("journal"), 60) or "Revue non renseignée"
            year = pub.get("year") if pub.get("year") is not None else "année inconnue"
            tags = ", ".join(str(t) for t in (pub.get("tags") or [])) or "sans étiquette"
            url = _clean_inline(pub.get("url"), 160) or "sans lien"
            prefix = "[NOUVEAU] " if pub.get("id") in new_ids else ""
            add(f"- {prefix}[{sid}] {title} — {journal} ({year}) — {tags} — {url}")
            abstract_excerpt = _clean_inline(pub.get("abstract"), 220)
            if abstract_excerpt:
                add(f"  Extrait : {abstract_excerpt}")
    else:
        add("Aucun article dans la base.")
    add("")

    add("## Essais cliniques")
    active_corpus = [t for t in trials if config.normalize_status(t.get("status")) in config.ACTIVE_TRIAL_STATUSES]
    if active_corpus:
        ordered_active = sorted(active_corpus, key=lambda t: int(t.get("year") or 0), reverse=True)
        add(
            f"### Essais actifs du corpus ({min(len(ordered_active), max_trials)} affichés sur "
            f"{len(ordered_active)} actifs / {len(trials)} au total)"
        )
        for trial in ordered_active[:max_trials]:
            add(_format_trial_line(trial))
    elif trials:
        add(f"### Essais du corpus (0 actif sur {len(trials)} au total ; aperçu des plus récents)")
        ordered_all = sorted(trials, key=lambda t: int(t.get("year") or 0), reverse=True)
        for trial in ordered_all[:max_trials]:
            add(_format_trial_line(trial))
    else:
        add("Aucun essai clinique dans le corpus.")
    add("")

    add(f"### Veille France (essais migraine actifs avec site en France, tous sujets : {len(france_watch)})")
    if france_watch:
        for trial in france_watch[:max_trials]:
            add(_format_trial_line(trial))
    else:
        add("Aucun essai migraine actif avec site en France enregistré.")
    add("")

    from .french_watch import SOURCE_LABELS

    add(
        f"## Veille ciblée des sources françaises ({len(french_unique)} élément(s) unique(s) "
        f"sur {len(french_items)} collecté(s))"
    )
    if french_items:
        by_source: dict[str, int] = {}
        for item in french_unique:
            source = str(item.get("source") or "?")
            by_source[source] = by_source.get(source, 0) + 1
        add(
            "Sources : "
            + ", ".join(
                f"{SOURCE_LABELS.get(source, source)} : {count}"
                for source, count in sorted(by_source.items())
            )
            + f" ; doublons écartés : {len(french_items) - len(french_unique)}."
        )
        add(
            "Filtre HAL/thèses : le titre doit contenir « migraine » ou « céphalalgie » ; "
            "les faux positifs génériques (headache + cycle/femme) sont écartés."
        )
        # Tourniquet par source : chaque source avec éléments est représentée avant les doublons de source.
        by_source_lists: dict[str, list[dict]] = {}
        for item in french_unique:
            by_source_lists.setdefault(str(item.get("source") or "?"), []).append(item)
        for source_key, source_items in by_source_lists.items():
            if source_key == "open_medic":
                # Pour Open Medic, montrer le millésime le plus récent (2025) avant les mises à jour de fichiers plus anciens.
                def _open_medic_key(it):
                    match = re.search(r"(20\d{2})", str(it.get("title") or ""))
                    year = int(match.group(1)) if match else 0
                    return (year, it.get("published_at") or "", int(it.get("id") or 0))
                source_items.sort(key=_open_medic_key, reverse=True)
            else:
                source_items.sort(
                    key=lambda it: (it.get("published_at") or "", int(it.get("id") or 0)),
                    reverse=True,
                )
        selected_french: list[dict] = []
        source_keys = sorted(by_source_lists)
        while len(selected_french) < max_french_items:
            added = False
            for source_key in source_keys:
                if by_source_lists[source_key]:
                    selected_french.append(by_source_lists[source_key].pop(0))
                    added = True
                    if len(selected_french) >= max_french_items:
                        break
            if not added:
                break
        for item in selected_french:
            source = str(item.get("source") or "?")
            label = SOURCE_LABELS.get(source, source)
            title = _clean_inline(item.get("title"), 150) or "Sans titre"
            date = _clean_inline(item.get("published_at"), 20) or "date inconnue"
            kind = _clean_inline(item.get("kind"), 30) or "info"
            url = _clean_inline(item.get("url"), 160) or "sans lien"
            add(f"- [{label}] {title} — {date} — {kind} — {url}")
            excerpt = _clean_inline(item.get("summary"), 150)
            if excerpt:
                add(f"  Extrait : {excerpt}")
        if len(french_unique) > len(selected_french):
            add(
                f"- … {len(french_unique) - len(selected_french)} autre(s) élément(s) unique(s) "
                "non détaillé(s) dans ce condensé (liste complète en section 11 du rapport)."
            )
    else:
        add("Aucun élément de veille française collecté.")
    add("")

    add("## Découvertes de l'essaim")
    if discoveries:
        for item in discoveries:
            score = float(item.get("score") or 0.0)
            title = _clean_inline(item.get("title") or item.get("key"), 140)
            detail = _clean_inline(item.get("detail"), 260)
            evidence = ", ".join(str(e) for e in (item.get("evidence") or [])[:8])
            suffix = f" (sources : {evidence})" if evidence else ""
            add(f"- {score:.1f}/10 — {title} : {detail}{suffix}")
    else:
        add("Aucune découverte enregistrée.")
    add("")

    add("## Vérifications")
    if verifications:
        claims = [v for v in verifications if v.get("kind") == "claim"]
        links = [v for v in verifications if v.get("kind") == "link"]
        if claims:
            c_ok = sum(1 for c in claims if c.get("status") == "confirme")
            c_miss = sum(1 for c in claims if c.get("status") == "introuvable")
            c_err = sum(1 for c in claims if c.get("status") not in ("confirme", "introuvable"))
            add(f"- Affirmations chiffrées : {c_ok}/{len(claims)} confirmées, {c_miss} introuvables, {c_err} erreurs.")
            for c in claims:
                if c.get("status") != "confirme":
                    add(
                        f"  - [{c.get('status') or 'erreur'}] {c.get('target') or '?'} ({c.get('source') or '?'}) : "
                        f"{_clean_inline(c.get('detail'), 200)}"
                    )
        else:
            add("- Affirmations chiffrées : aucune vérifiée.")

        if links:
            l_ok = sum(1 for l in links if l.get("status") == "ok")
            l_prot = sum(1 for l in links if l.get("status") == "protege")
            l_broken = [l for l in links if l.get("status") == "casse"]
            l_other = len(links) - l_ok - l_prot - len(l_broken)
            add(
                f"- Liens des documents : {l_ok} ok, {l_prot} protégés, {len(l_broken)} cassés, "
                f"{l_other} autres (total {len(links)})."
            )
            for l in l_broken[:10]:
                add(
                    f"  - Lien cassé : {l.get('target') or '?'} "
                    f"({l.get('detail') or ''}, dans {l.get('source') or 'document'})"
                )
        else:
            add("- Liens des documents : aucun vérifié.")
    else:
        add("Aucune vérification enregistrée.")

    benchmark_checks = [v for v in (verifications or []) if v.get("kind") == "benchmark"]
    if benchmark_checks:
        bench = summarize_benchmark_checks(benchmark_checks)
        bench_ref = next(
            (format_reference_date(v.get("reference_date"), short=True) for v in benchmark_checks if v.get("reference_date")),
            "",
        )
        ref_part = f"repère daté du {bench_ref}" if bench_ref else "repère daté"
        add("")
        add("### Contrôle des chiffres clés du benchmark")
        add(
            f"- {bench['total']} chiffre(s) clé(s) contrôlé(s) : {bench['ecarts']} écart(s), "
            f"{bench.get('confirmes', 0)} confirmé(s), {bench['a_reconfirmer']} à reconfirmer "
            f"({ref_part} ; détail section 6.3 du rapport)."
        )
        for item in benchmark_checks:
            if item.get("status") == "ecart":
                add(f"- ÉCART — {_clean_inline(item.get('detail'), 400)}")
        reconfirm_labels = []
        confirmed_labels = []
        for item in benchmark_checks:
            label, _message = split_benchmark_detail(item)
            if not label:
                continue
            if item.get("status") == "confirme":
                if label not in confirmed_labels:
                    confirmed_labels.append(label)
            elif item.get("status") == "a_reconfirmer":
                if label not in reconfirm_labels:
                    reconfirm_labels.append(label)
        if confirmed_labels:
            extra = ""
            if len(confirmed_labels) > 12:
                extra = f" (+{len(confirmed_labels) - 12})"
            add("- Confirmés à la revue humaine : " + ", ".join(confirmed_labels[:12]) + extra + ".")
        if reconfirm_labels:
            extra = ""
            if len(reconfirm_labels) > 12:
                extra = f" (+{len(reconfirm_labels) - 12})"
            add("- À reconfirmer : " + ", ".join(reconfirm_labels[:12]) + extra + ".")
    add("")

    add("## Analyse précédente (pour continuité)")
    prev_answer = store.last_neon_answer() if hasattr(store, "last_neon_answer") else ""
    if prev_answer and prev_answer.strip():
        prev_text = prev_answer.strip()
        if len(prev_text) > 2000:
            prev_text = prev_text[:1999].rstrip() + "… (tronquée à 2000 caractères)"
        add(prev_text)
    else:
        add("Aucune analyse précédente enregistrée.")
    add("")

    add("## Consigne de continuité")
    add(
        "Continue l'analyse précédente, signale ce qui a changé depuis le dernier cycle, "
        "ne répète que l'essentiel et n'invente rien."
    )
    return "\n".join(lines)


def build_mega_prompt(
    template: str,
    digest: str,
    generated_at: str | None = None,
    max_chars: int | None = None,
    reference: str = "",
) -> str:
    """Assemble le modèle, le benchmark de référence et le digest, en plafonnant le digest."""
    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    template_clean = (template or "").rstrip()
    reference_clean = (reference or "").strip()
    digest_clean = (digest or "").strip()
    limit = int(config.NEON_MAX_PROMPT_CHARS if max_chars is None else max_chars)

    parts = [template_clean]
    if reference_clean:
        parts.append("---")
        parts.append(
            "# RÉFÉRENCE — Benchmark des outils et bases françaises (rapport de deep research)\n\n"
            + reference_clean
        )
    parts.append("---")
    parts.append(f"# DONNÉES DU CYCLE — {stamp}")
    prefix = "\n\n".join(parts) + "\n\n"
    if len(prefix) >= limit:
        raise NeonError(
            f"Le modèle et la référence dépassent le plafond de {limit} caractères "
            f"(préfixe : {len(prefix)})."
        )
    full = f"{prefix}{digest_clean}\n"
    if len(full) <= limit:
        return full

    avail = limit - len(prefix)
    placeholder = f"\n\n(données tronquées à {avail} caractères)\n"
    keep = max(0, avail - len(placeholder))
    truncated = digest_clean[:keep].rstrip()
    note = f"\n\n(données tronquées à {len(truncated)} caractères)\n"
    result = f"{prefix}{truncated}{note}"
    if len(result) > limit and keep > 0:
        overflow = len(result) - limit
        truncated = digest_clean[: max(0, keep - overflow)].rstrip()
        note = f"\n\n(données tronquées à {len(truncated)} caractères)\n"
        result = f"{prefix}{truncated}{note}"
    return result


def build_current_mega_prompt(store, run_id: int | None = None, prompt_path=None, reference_path=None) -> str:
    """Lit PROMPT_MEGA.md, le benchmark de référence et assemble le méga prompt complet."""
    template = load_prompt_template(prompt_path)
    reference = load_benchmark_reference(reference_path)
    digest = build_digest(store, run_id=run_id)
    return build_mega_prompt(template, digest, reference=reference)


def _unique_stamp(output_dir: Path, base_stamp: str) -> str:
    stamp = base_stamp
    counter = 2
    while (output_dir / f"mega_prompt_{stamp}.md").exists() or (output_dir / f"analyse_{stamp}.md").exists():
        stamp = f"{base_stamp}_{counter}"
        counter += 1
    return stamp


class NeonAgent:
    """Agent qui construit le méga prompt et interroge Gemini Neon via BridgeNeon."""

    name = "neon"

    def run(self, ctx) -> dict:
        if not getattr(ctx, "run_neon", True):
            return {
                "ok": True,
                "status": "ignore",
                "summary": {"statut": "ignore", "raison": "option --no-neon", "requetes_proposees": 0},
                "answer": "",
                "model": "",
                "thinking_level": "",
                "answer_path": "",
                "prompt_path": "",
                "generated_at": "",
                "proposed_queries": [],
                "rejected_queries": [],
                "error": "",
            }

        started_dt = datetime.now(timezone.utc)
        started_at = started_dt.isoformat(timespec="seconds")
        t0 = time.monotonic()

        output_dir = Path(getattr(ctx, "neon_output_dir", None) or config.NEON_OUTPUT_DIR)
        latest_path = Path(getattr(ctx, "neon_latest_path", None) or config.NEON_LATEST_PATH)
        stamp = _unique_stamp(output_dir, started_dt.strftime("%Y%m%d-%H%M%S"))
        prompt_file = output_dir / f"mega_prompt_{stamp}.md"
        answer_file = output_dir / f"analyse_{stamp}.md"

        prompt_path_str = ""
        prompt_chars = 0
        model = config.NEON_MODEL
        thinking_level = config.NEON_THINKING_LEVEL

        try:
            prompt = build_current_mega_prompt(
                ctx.store,
                run_id=getattr(ctx, "run_id", None),
                prompt_path=getattr(ctx, "prompt_path", None),
                reference_path=getattr(ctx, "benchmark_path", None),
            )
            output_dir.mkdir(parents=True, exist_ok=True)
            prompt_file.write_text(prompt, encoding="utf-8")
            prompt_path_str = _relative_path(prompt_file)
            prompt_chars = len(prompt)

            client = getattr(ctx, "neon_client", None) or BridgeNeonClient()
            res = client.complete(prompt)
            model = str(res.get("model") or getattr(client, "model", config.NEON_MODEL) or config.NEON_MODEL)
            thinking_level = str(
                res.get("thinking_level")
                or getattr(client, "thinking_level", config.NEON_THINKING_LEVEL)
                or config.NEON_THINKING_LEVEL
            )
            answer = str(res.get("answer") or "").strip()
            if not res.get("ok") or not answer:
                raise NeonError(str(res.get("error") or "Réponse Neon vide."))
            from .brief import split_neon_sections

            sections = split_neon_sections(answer)
            missing = [number for number in range(1, 7) if number not in sections]
            if missing:
                excerpt = " ".join(answer.split())[:120]
                raise NeonError(
                    "Réponse Gemini Neon inexploitable : sections manquantes ("
                    + ", ".join(str(number) for number in missing)
                    + f") ; {len(answer)} caractères reçus ; extrait : « {excerpt} »."
                )

            answer_file.write_text(answer, encoding="utf-8")
            answer_path_str = _relative_path(answer_file)
            finished_at = _now_iso()
            elapsed_s = round(float(res.get("elapsed_s") or (time.monotonic() - t0)), 2)
            answer_bytes = len(answer.encode("utf-8"))

            neon_run_id = ctx.store.save_neon_run({
                "run_id": getattr(ctx, "run_id", None),
                "started_at": started_at,
                "finished_at": finished_at,
                "status": "ok",
                "model": model,
                "thinking_level": thinking_level,
                "prompt_path": prompt_path_str,
                "answer_path": answer_path_str,
                "prompt_chars": prompt_chars,
                "answer_chars": len(answer),
                "elapsed_s": elapsed_s,
                "error": "",
                "answer": answer,
            })

            parsed_queries = extract_proposed_queries(answer)
            proposed_queries = parsed_queries["queries"]
            rejected_queries = parsed_queries["rejected"]
            saved_queries: list[str] = []
            log_fn = getattr(ctx, "log", None)
            if proposed_queries:
                try:
                    saved_queries = ctx.store.save_neon_queries(
                        neon_run_id, getattr(ctx, "run_id", None), proposed_queries
                    )
                except Exception as exc:  # noqa: BLE001
                    if callable(log_fn):
                        log_fn(f"Neon : requêtes proposées non enregistrées ({exc})")
                    saved_queries = []
            elif not parsed_queries["found"] and callable(log_fn):
                log_fn("Neon : aucun bloc JSON requetes_collecte trouvé dans la section 3.")
            skipped_history = max(0, len(proposed_queries) - len(saved_queries))
            if skipped_history and callable(log_fn):
                log_fn(f"Neon : {skipped_history} requête(s) déjà utilisée(s) ou en attente, écartée(s).")
            if rejected_queries and callable(log_fn):
                log_fn(f"Neon : {len(rejected_queries)} requête(s) proposée(s) ignorée(s) par le garde-fou.")

            latest_path.parent.mkdir(parents=True, exist_ok=True)
            latest_payload = {
                "status": "ok",
                "run_id": getattr(ctx, "run_id", None),
                "started_at": started_at,
                "finished_at": finished_at,
                "generated_at": finished_at,
                "model": model,
                "thinking_level": thinking_level,
                "elapsed_s": elapsed_s,
                "prompt_path": prompt_path_str,
                "answer_path": answer_path_str,
                "excerpt": answer[:500],
                "answer": answer,
                "proposed_queries": saved_queries,
                "error": "",
            }
            try:
                latest_path.write_text(json.dumps(latest_payload, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception as exc:  # noqa: BLE001
                if callable(log_fn):
                    log_fn(f"Neon : fichier latest non écrit ({exc}).")

            return {
                "ok": True,
                "status": "ok",
                "summary": {
                    "statut": "ok",
                    "modele": model,
                    "thinking": thinking_level,
                    "secondes": elapsed_s,
                    "octets_reponse": answer_bytes,
                    "fichier_reponse": answer_path_str,
                    "fichier_prompt": prompt_path_str,
                    "requetes_proposees": len(saved_queries),
                    "requetes_ignorees": len(rejected_queries) + skipped_history,
                    "prompt_chars": prompt_chars,
                },
                "answer": answer,
                "model": model,
                "thinking_level": thinking_level,
                "answer_path": answer_path_str,
                "prompt_path": prompt_path_str,
                "generated_at": finished_at,
                "proposed_queries": saved_queries,
                "rejected_queries": rejected_queries,
                "error": "",
            }
        except Exception as exc:  # noqa: BLE001
            err_msg = str(exc).strip()
            if not err_msg or err_msg == "None":
                err_msg = type(exc).__name__
            finished_at = _now_iso()
            elapsed_s = round(time.monotonic() - t0, 2)
            try:
                ctx.store.save_neon_run({
                    "run_id": getattr(ctx, "run_id", None),
                    "started_at": started_at,
                    "finished_at": finished_at,
                    "status": "erreur",
                    "model": model,
                    "thinking_level": thinking_level,
                    "prompt_path": prompt_path_str,
                    "answer_path": "",
                    "prompt_chars": prompt_chars,
                    "answer_chars": 0,
                    "elapsed_s": elapsed_s,
                    "error": err_msg,
                    "answer": "",
                })
            except Exception:  # noqa: BLE001
                pass
            return {
                "ok": False,
                "status": "erreur",
                "summary": {
                    "statut": "erreur",
                    "secondes": elapsed_s,
                    "erreur": err_msg,
                    "requetes_proposees": 0,
                    "prompt_chars": prompt_chars,
                },
                "answer": "",
                "model": model,
                "thinking_level": thinking_level,
                "answer_path": "",
                "prompt_path": prompt_path_str,
                "generated_at": finished_at,
                "proposed_queries": [],
                "rejected_queries": [],
                "error": err_msg,
            }
