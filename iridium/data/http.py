"""
Tiny HTTP helper on the standard library (no third-party runtime dependency):
timeouts, bounded retries for retryable failures, a polite User-Agent, rate-limit
back-off, and optional store-backed caching that keeps the ORIGINAL fetch time.

Responses distinguish the states the audit asks for: a provider error (raised),
an empty body (returned as None) and a valid "no markets" answer (returned as-is).
"""
from __future__ import annotations

import gzip
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

from .. import __version__
from . import sources
from .sources import SourceGated
from .store import Store

log = logging.getLogger("iridium.http")
UA = f"Iridium/{__version__} (desktop sports-analytics app; one local user per install)"


def user_agent() -> str:
    """Who is calling: the app, its version, and the owner's contact address when one is configured (CONTACT_EMAIL)."""
    import os
    contact = (os.environ.get("CONTACT_EMAIL") or "").strip()
    return f"{UA[:-1]}; contact {contact})" if contact else UA
_SSL_CTX = None


def _ssl_context():
    """A verified SSL context; honours REQUESTS_CA_BUNDLE / SSL_CERT_FILE when set (corporate proxies)."""
    global _SSL_CTX
    if _SSL_CTX is None:
        import os
        import ssl
        ctx = ssl.create_default_context()
        bundle = os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("SSL_CERT_FILE")
        if bundle:
            try:
                ctx.load_verify_locations(bundle)
            except Exception as e:  # pragma: no cover
                log.warning("could not load CA bundle %s: %s", bundle, e)
        _SSL_CTX = ctx
    return _SSL_CTX


class HttpError(RuntimeError):
    def __init__(self, url: str, status: Optional[int], text: str = ""):
        super().__init__(f"GET {url} -> HTTP {status}: {text[:200]}" if status else f"GET {url} failed: {text[:200]}")
        self.url, self.status, self.text = url, status, text


class Http:
    def __init__(self, store: Optional[Store] = None, timeout: float = 15.0, retries: int = 2, source: Optional[str] = None, settings: Any = None):
        self.store = store
        self.source = source              # registry key when the host is the user's own choice (alert server, venue base URL)
        self.settings = settings          # whose LICENSE_MODE applies; None = the process settings
        self.timeout = timeout
        self.retries = retries
        self.last_headers: Dict[str, str] = {}
        self.last_status: Optional[int] = None
        self.stats = {"requests": 0, "failures": 0, "cache_hits": 0}

    # ------------------------------------------------------------------ core
    def request(self, url: str, params: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None, method: str = "GET",
                data: Optional[bytes] = None, accept: str = "application/json") -> Tuple[int, Dict[str, str], bytes]:
        if params:
            q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
            url = f"{url}{'&' if '?' in url else '?'}{q}"
        sources.check(url, self.source, self.settings)      # the licence gate: a gated or unregistered host gets no request at all
        hdrs = {"User-Agent": user_agent(), "Accept": accept, "Accept-Encoding": "gzip"}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        self.stats["requests"] += 1
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=_ssl_context()) as r:
                landed = r.geturl() if hasattr(r, "geturl") else url
                if landed and urllib.parse.urlsplit(landed).hostname != urllib.parse.urlsplit(url).hostname:
                    sources.check(landed, None, self.settings)      # ponytail: checked on arrival, so the redirected request was made but its answer is never read; a redirect handler would stop it earlier
                body = r.read()
                if r.headers.get("Content-Encoding", "").lower() == "gzip":
                    body = gzip.decompress(body)
                return r.status, {k.lower(): v for k, v in r.headers.items()}, body
        except urllib.error.HTTPError as e:
            body = b""
            try:
                body = e.read()
                if e.headers.get("Content-Encoding", "").lower() == "gzip":
                    body = gzip.decompress(body)
            except Exception:
                pass
            return e.code, {k.lower(): v for k, v in e.headers.items()}, body

    def get_json(self, url: str, params: Optional[Dict[str, Any]] = None, cache_key: Optional[str] = None,
                 max_age: Optional[float] = None, headers: Optional[Dict[str, str]] = None) -> Any:
        if cache_key and self.store and max_age is not None:
            cached = self.store.cache_get(cache_key, max_age)
            if cached is not None:
                self.stats["cache_hits"] += 1
                return cached
        last_err: Optional[Exception] = None
        for attempt in range(self.retries + 1):
            try:
                status, hdrs, body = self.request(url, params, headers)
                self.last_headers, self.last_status = hdrs, status
                if status == 429:
                    wait = float(hdrs.get("retry-after", "2") or 2)
                    log.warning("rate limited by %s; waiting %.0fs", url, wait)
                    time.sleep(min(wait, 10))
                    continue
                if 400 <= status < 500:
                    raise HttpError(url, status, body.decode("utf-8", "replace"))   # no point retrying a 4xx
                if status >= 500:
                    raise RuntimeError(f"HTTP {status}")
                text = body.decode("utf-8", "replace")
                if not text.strip():
                    return None                                                   # empty body is its own state
                data = json.loads(text)
                if cache_key and self.store:
                    self.store.cache_put(cache_key, data, expiry_seconds=max_age)
                return data
            except SourceGated:
                self.stats["gated"] = self.stats.get("gated", 0) + 1     # refused before sending: not a failure, never retried
                raise
            except HttpError:
                self.stats["failures"] += 1
                raise
            except Exception as e:  # noqa: BLE001
                last_err = e
                if attempt < self.retries:
                    time.sleep(0.8 * (attempt + 1))
        self.stats["failures"] += 1
        raise RuntimeError(f"GET {url} failed: {last_err}")

    def get_text(self, url: str, params: Optional[Dict[str, Any]] = None, accept: str = "text/csv,*/*", timeout: Optional[float] = None) -> str:
        old = self.timeout
        if timeout:
            self.timeout = timeout
        try:
            status, hdrs, body = self.request(url, params, None, accept=accept)
        finally:
            self.timeout = old
        self.last_headers, self.last_status = hdrs, status
        if status >= 400:
            raise HttpError(url, status, body.decode("utf-8", "replace"))
        return body.decode("utf-8", "replace")

    def post(self, url: str, data: Optional[Dict[str, Any]] = None, json_body: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None,
             raw: Optional[bytes] = None, timeout: float = 10.0) -> int:
        hdrs = dict(headers or {})
        if json_body is not None:
            payload = json.dumps(json_body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        elif data is not None:
            payload = urllib.parse.urlencode(data).encode("utf-8")
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            payload = raw or b""
        old = self.timeout
        self.timeout = timeout
        try:
            status, _h, _b = self.request(url, None, hdrs, method="POST", data=payload, accept="*/*")
        finally:
            self.timeout = old
        return status
