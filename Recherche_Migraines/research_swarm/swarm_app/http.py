"""Client HTTP minimal : cache disque, limitation de débit, reprises automatiques."""
from __future__ import annotations

import hashlib
import http.cookiejar
import json
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from . import config


class HttpError(Exception):
    """Erreur HTTP ou réseau."""

    def __init__(
        self,
        message: str,
        status: int | None = None,
        url: str | None = None,
        retry_after: str | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.url = url
        self.retry_after = retry_after


class OfflineCacheMiss(HttpError):
    """Aucune réponse en cache alors que le mode hors ligne est actif."""


_SENSITIVE_QUERY_RE = re.compile(
    r"(?i)([?&](?:api_key|apikey|key|token|secret)=)[^&#\s]*"
)
SOURCE_COUNTER_KEYS = ("requetes", "erreurs", "429", "403", "autres")


def redact_url(url) -> str:
    """Masque les secrets (clé API, jeton) dans une URL avant journalisation."""
    return _SENSITIVE_QUERY_RE.sub(r"\1***", str(url or ""))


def normalize_source_counters(raw) -> dict[str, dict[str, int]]:
    """Normalise les compteurs par source (schéma unique pour scout et santé)."""
    counters: dict[str, dict[str, int]] = {}
    if not isinstance(raw, dict):
        return counters
    for source, values in sorted(raw.items()):
        if not isinstance(values, dict):
            continue
        entry: dict[str, int] = {}
        for key in SOURCE_COUNTER_KEYS:
            try:
                entry[key] = max(0, int(values.get(key, 0) or 0))
            except (TypeError, ValueError):
                entry[key] = 0
        counters[str(source)] = entry
    return counters


def merge_source_counters(*collections) -> dict[str, dict[str, int]]:
    """Fusionne des compteurs (scout, client) sans double compte : maximum par champ."""
    merged: dict[str, dict[str, int]] = {}
    for raw in collections:
        for source, values in normalize_source_counters(raw).items():
            current = merged.get(source)
            if current is None:
                merged[source] = dict(values)
                continue
            for key in SOURCE_COUNTER_KEYS:
                current[key] = max(current[key], values[key])
    return merged


def parse_retry_after(value, now=None) -> float | None:
    """Lit un en-tête Retry-After (secondes ou date HTTP) et le plafonne."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except ValueError:
        try:
            parsed = parsedate_to_datetime(text)
        except (TypeError, ValueError, IndexError):
            return None
        if parsed is None:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        reference = now or datetime.now(timezone.utc)
        if reference.tzinfo is None:
            reference = reference.replace(tzinfo=timezone.utc)
        seconds = (parsed - reference).total_seconds()
    if seconds != seconds:
        return None
    return max(0.0, min(float(seconds), float(config.RETRY_AFTER_MAX_SECONDS)))


def retry_delay(attempt: int, retry_after=None, base_delay: float | None = None) -> float:
    """Délai progressif : Retry-After si fourni, sinon backoff exponentiel avec jitter."""
    base = float(config.RETRY_BASE_DELAY if base_delay is None else base_delay)
    backoff = base * (2 ** max(0, int(attempt))) + random.uniform(0, 0.3)
    header_delay = parse_retry_after(retry_after)
    if header_delay is not None:
        return max(header_delay, backoff)
    return backoff


def _retry_after_from_error(exc) -> str | None:
    headers = getattr(exc, "headers", None)
    if headers is None:
        return None
    value = None
    try:
        value = headers.get("Retry-After")
    except Exception:  # noqa: BLE001
        value = None
    if value is None and hasattr(headers, "items"):
        for key, candidate in headers.items():
            if str(key).lower() == "retry-after":
                value = candidate
                break
    return str(value) if value is not None else None


class HttpClient:
    def __init__(self, cache_dir=None, offline=False, timeout=None, max_retries=None, user_agent=None, cache_ttl=None, force_refresh=False):
        self.cache_dir = Path(cache_dir) if cache_dir else config.CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.offline = offline
        self.cache_ttl = config.CACHE_TTL_SECONDS if cache_ttl is None else cache_ttl
        self.force_refresh = force_refresh
        self.timeout = timeout if timeout is not None else config.REQUEST_TIMEOUT
        self.max_retries = max_retries if max_retries is not None else config.MAX_RETRIES
        self.user_agent = user_agent or config.build_user_agent()
        self._lock = threading.Lock()
        self._last_request: dict[str, float] = {}
        self.stats = {
            "requests": 0,
            "cache_hits": 0,
            "errors": 0,
            "http_429": 0,
            "http_403": 0,
            "by_source": {},
        }

    # -- cache -------------------------------------------------------------
    def _full_url(self, url: str, params: dict | None = None) -> str:
        if not params:
            return url
        return url + ("&" if "?" in url else "?") + urllib.parse.urlencode(sorted(params.items()))

    def _cache_file(self, url: str, params: dict | None = None) -> Path:
        full = self._full_url(url, params)
        digest = hashlib.sha256(full.encode("utf-8")).hexdigest()[:40]
        return self.cache_dir / f"{digest}.txt"

    # -- compteurs par source ---------------------------------------------
    def _source_entry_locked(self, host: str) -> dict:
        source = config.source_for_host(host)
        entry = self.stats["by_source"].get(source)
        if entry is None:
            entry = {key: 0 for key in SOURCE_COUNTER_KEYS}
            self.stats["by_source"][source] = entry
        return entry

    def _bump_source(self, host: str, field: str, amount: int = 1) -> None:
        with self._lock:
            entry = self._source_entry_locked(host)
            entry[field] = int(entry.get(field, 0)) + amount

    def _record_http_status_error(self, host: str, status: int) -> None:
        with self._lock:
            entry = self._source_entry_locked(host)
            if status == 429:
                entry["429"] += 1
                self.stats["http_429"] += 1
            elif status == 403:
                entry["403"] += 1
                self.stats["http_403"] += 1
            else:
                entry["autres"] += 1

    def _record_final_error(self, host: str, status: int | None = None) -> None:
        with self._lock:
            self.stats["errors"] += 1
            entry = self._source_entry_locked(host)
            entry["erreurs"] += 1
            if status is None:
                entry["autres"] += 1

    def _record_content_error(self, host: str) -> None:
        with self._lock:
            self.stats["errors"] += 1
            entry = self._source_entry_locked(host)
            entry["erreurs"] += 1
            entry["autres"] += 1

    # -- débit -------------------------------------------------------------
    def _throttle(self, host: str) -> None:
        interval = config.HOST_MIN_INTERVAL.get(host, config.DEFAULT_MIN_INTERVAL)
        if host == "eutils.ncbi.nlm.nih.gov" and getattr(config, "NCBI_API_KEY", ""):
            interval = min(interval, float(config.NCBI_MIN_INTERVAL_WITH_KEY))
        with self._lock:
            now = time.monotonic()
            last = self._last_request.get(host, 0.0)
            wait = interval - (now - last)
            if wait > 0:
                time.sleep(wait)
            self._last_request[host] = time.monotonic()

    # -- GET texte / JSON --------------------------------------------------
    def get_text(self, url: str, params: dict | None = None, cache: bool = True, retries: int | None = None, timeout: float | None = None) -> str:
        full = self._full_url(url, params)
        cfile = self._cache_file(url, params)
        if cache and not self.force_refresh and cfile.exists():
            age = time.time() - cfile.stat().st_mtime
            if age <= self.cache_ttl:
                self.stats["cache_hits"] += 1
                return cfile.read_text(encoding="utf-8", errors="replace")
        safe_full = redact_url(full)
        if self.offline:
            raise OfflineCacheMiss(f"Cache absent ou expiré hors ligne : {safe_full}", url=safe_full)
        attempts = self.max_retries if retries is None else max(1, int(retries))
        last_error: HttpError | None = None
        for attempt in range(attempts):
            host = urllib.parse.urlsplit(full).netloc
            self._throttle(host)
            self._bump_source(host, "requetes")
            req = urllib.request.Request(full, headers={"User-Agent": self.user_agent, "Accept": "*/*"})
            try:
                with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                    body = resp.read().decode("utf-8", errors="replace")
                with self._lock:
                    self.stats["requests"] += 1
                if cache:
                    try:
                        cfile.write_text(body, encoding="utf-8")
                    except OSError:
                        pass
                return body
            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                try:
                    exc.read()
                except Exception:
                    pass
                self._record_http_status_error(host, status)
                retry_after = _retry_after_from_error(exc)
                last_error = HttpError(
                    f"HTTP {status} pour {safe_full}", status=status, url=safe_full,
                    retry_after=retry_after,
                )
                if status in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                    time.sleep(retry_delay(attempt, retry_after=retry_after))
                    continue
                self._record_final_error(host, status)
                raise last_error
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = HttpError(redact_url(f"Erreur réseau pour {full} : {exc}"), url=safe_full)
                if attempt < attempts - 1:
                    time.sleep(retry_delay(attempt))
                    continue
                self._record_final_error(host)
                raise last_error
        raise last_error if last_error else HttpError(f"Échec pour {full}", url=full)

    def get_json(self, url: str, params: dict | None = None, cache: bool = True, retries: int | None = None, timeout: float | None = None):
        text = self.get_text(url, params=params, cache=cache, retries=retries, timeout=timeout)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            host = urllib.parse.urlsplit(url).netloc
            self._record_content_error(host)
            safe_url = redact_url(url)
            raise HttpError(f"Réponse JSON invalide pour {safe_url} : {exc}", url=safe_url) from exc

    def post_json(self, url: str, payload: dict | None = None, retries: int | None = None, timeout: float | None = None):
        """Envoie un JSON en POST et retourne la réponse JSON (ex. recherche CTIS)."""
        safe_url = redact_url(url)
        if self.offline:
            raise OfflineCacheMiss(f"POST impossible hors ligne : {safe_url}", url=safe_url)
        data = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
        attempts = self.max_retries if retries is None else max(1, int(retries))
        last_error: HttpError | None = None
        host = urllib.parse.urlsplit(url).netloc
        for attempt in range(attempts):
            self._throttle(host)
            self._bump_source(host, "requetes")
            req = urllib.request.Request(
                url, data=data, method="POST",
                headers={
                    "User-Agent": self.user_agent,
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                    body = resp.read().decode("utf-8", errors="replace")
                with self._lock:
                    self.stats["requests"] += 1
                try:
                    return json.loads(body)
                except json.JSONDecodeError as exc:
                    self._record_content_error(host)
                    raise HttpError(f"Réponse JSON invalide pour {safe_url} : {exc}", url=safe_url) from exc
            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                try:
                    exc.read()
                except Exception:
                    pass
                self._record_http_status_error(host, status)
                retry_after = _retry_after_from_error(exc)
                last_error = HttpError(
                    f"HTTP {status} pour {safe_url}", status=status, url=safe_url,
                    retry_after=retry_after,
                )
                if status in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                    time.sleep(retry_delay(attempt, retry_after=retry_after))
                    continue
                self._record_final_error(host, status)
                raise last_error
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = HttpError(redact_url(f"Erreur réseau pour {url} : {exc}"), url=safe_url)
                if attempt < attempts - 1:
                    time.sleep(retry_delay(attempt))
                    continue
                self._record_final_error(host)
                raise last_error
        raise last_error if last_error else HttpError(f"Échec du POST pour {url}", url=url)

    def ictrp_search(self, query: str, timeout: float | None = None) -> str:
        """Recherche sur le portail OMS ICTRP (formulaire ASP.NET avec session)."""
        if self.offline:
            raise OfflineCacheMiss(f"Recherche ICTRP impossible hors ligne : {query}")
        url = config.ICTRP_SEARCH_URL
        host = urllib.parse.urlsplit(url).netloc
        browser_ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120 Safari/537.36 "
            f"{self.user_agent}"
        )
        headers = {
            "User-Agent": browser_ua,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        }
        attempts = self.max_retries
        last_error: HttpError | None = None
        for attempt in range(attempts):
            self._throttle(host)
            jar = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
            try:
                self._bump_source(host, "requetes")
                req = urllib.request.Request(url, headers=headers)
                with opener.open(req, timeout=timeout or self.timeout) as resp:
                    page = resp.read().decode("utf-8", errors="replace")
                fields = dict(re.findall(
                    r'<input[^>]+name="([^"]+)"[^>]*value="([^"]*)"', page
                ))
                fields["TextBox1"] = query
                fields["Button1"] = "Search"
                body = urllib.parse.urlencode(fields).encode("utf-8")
                post_headers = dict(headers)
                post_headers.update({
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Referer": url,
                    "Origin": "https://trialsearch.who.int",
                })
                self._bump_source(host, "requetes")
                req = urllib.request.Request(url, data=body, headers=post_headers, method="POST")
                with opener.open(req, timeout=timeout or self.timeout) as resp:
                    html_text = resp.read().decode("utf-8", errors="replace")
                with self._lock:
                    self.stats["requests"] += 2
                return html_text
            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                try:
                    exc.read()
                except Exception:
                    pass
                self._record_http_status_error(host, status)
                retry_after = _retry_after_from_error(exc)
                last_error = HttpError(
                    f"HTTP {status} pour la recherche ICTRP", status=status, url=url,
                    retry_after=retry_after,
                )
                if status in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                    time.sleep(retry_delay(attempt, retry_after=retry_after))
                    continue
                self._record_final_error(host, status)
                raise last_error from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = HttpError(f"Erreur réseau pour la recherche ICTRP : {exc}", url=url)
                if attempt < attempts - 1:
                    time.sleep(retry_delay(attempt))
                    continue
                self._record_final_error(host)
                raise last_error from exc
        raise last_error if last_error else HttpError("Échec de la recherche ICTRP", url=url)

    # -- sonde pour la vérification de liens ------------------------------
    def probe(self, url: str, timeout: float | None = None) -> tuple[int, str]:
        """Renvoie (code HTTP, message d'erreur). Code 0 = erreur réseau."""
        host = urllib.parse.urlsplit(url).netloc
        self._throttle(host)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": self.user_agent, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout or config.LINK_PROBE_TIMEOUT) as resp:
                try:
                    resp.read(512)
                except Exception:
                    pass
                return int(getattr(resp, "status", 200)), ""
        except urllib.error.HTTPError as exc:
            return int(exc.code), ""
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return 0, str(exc)
