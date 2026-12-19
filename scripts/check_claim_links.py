"""Validate every source link in the EvenField evidence documents.

DOIs are verified against the doi.org handle registry (authoritative, and immune to
publisher bot-blocking). Every other URL is fetched with a GET request that follows
redirects. HTTP 401/403/429 count as "reachable but bot-protected", not broken.

Usage:
    python scripts/check_claim_links.py [docs/PROBLEM_AND_CLAIMS.md ...]

Exit code 1 if any link is definitively broken (404/410, DNS failure, unknown DOI).
Uses only the standard library, so it runs before the project environment exists.
"""

from __future__ import annotations

import json
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

URL_PATTERN = re.compile(r"https?://[^\s<>\]\"'`]+")
DOI_PREFIX = "https://doi.org/"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0"}
USER_AGENT = "Mozilla/5.0 (compatible; EvenField-LinkCheck/1.0; +https://doi.org)"
BOT_BLOCK_CODES = {401, 403, 405, 406, 429, 999}
TIMEOUT_S = 30


@dataclass(frozen=True)
class LinkResult:
    url: str
    status: str
    detail: str

    @property
    def broken(self) -> bool:
        return self.status == "BROKEN"


def extract_urls(markdown: str) -> list[str]:
    """Return unique URLs in order of first appearance, with trailing markdown punctuation removed."""
    seen: dict[str, None] = {}
    for raw in URL_PATTERN.findall(markdown):
        url = raw.rstrip(".,;:")
        # A markdown link closes with ')'; keep balanced parentheses that belong to the URL.
        while url.endswith(")") and url.count("(") < url.count(")"):
            url = url[:-1]
        if urllib.parse.urlparse(url).hostname in LOCAL_HOSTS:  # local servers in run instructions, not sources
            continue
        seen.setdefault(url, None)
    return list(seen)


def _open(url: str, method: str = "GET") -> tuple[int, str]:
    request = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S, context=context) as response:
            return response.status, response.geturl()
    except urllib.error.HTTPError as exc:
        return exc.code, url


def check_doi(url: str) -> LinkResult:
    doi = urllib.parse.unquote(url[len(DOI_PREFIX) :])
    api = "https://doi.org/api/handles/" + urllib.parse.quote(doi, safe="/")
    try:
        request = urllib.request.Request(api, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return LinkResult(url, "BROKEN", "DOI not registered")
        return LinkResult(url, "WARN", f"handle API HTTP {exc.code}")
    except (urllib.error.URLError, TimeoutError) as exc:
        return LinkResult(url, "WARN", f"handle API unreachable: {exc}")
    if payload.get("responseCode") == 1:
        target = next(
            (v["data"]["value"] for v in payload.get("values", []) if v.get("type") == "URL"),
            "registered",
        )
        return LinkResult(url, "OK", f"DOI resolves -> {target}")
    return LinkResult(url, "BROKEN", f"DOI responseCode={payload.get('responseCode')}")


def check_url(url: str) -> LinkResult:
    if url.startswith(DOI_PREFIX):
        return check_doi(url)
    try:
        code, final = _open(url)
    except urllib.error.URLError as exc:
        return LinkResult(url, "BROKEN", f"unreachable: {exc.reason}")
    except (TimeoutError, ConnectionError, ssl.SSLError) as exc:
        return LinkResult(url, "WARN", f"transient error: {exc}")
    if 200 <= code < 400:
        note = f"HTTP {code}" + (f" -> {final}" if final != url else "")
        return LinkResult(url, "OK", note)
    if code in BOT_BLOCK_CODES:
        return LinkResult(url, "BLOCKED", f"HTTP {code} (server refuses automated clients)")
    if code in (404, 410):
        return LinkResult(url, "BROKEN", f"HTTP {code}")
    return LinkResult(url, "WARN", f"HTTP {code}")


def main(argv: list[str]) -> int:
    paths = [Path(p) for p in argv] or [Path("docs/PROBLEM_AND_CLAIMS.md")]
    urls: list[str] = []
    for path in paths:
        for url in extract_urls(path.read_text(encoding="utf-8")):
            if url not in urls:
                urls.append(url)
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(check_url, urls))
    width = max((len(r.status) for r in results), default=2)
    for result in results:
        print(f"{result.status:<{width}}  {result.url}\n{'':<{width}}  {result.detail}")
    counts = {s: sum(r.status == s for r in results) for s in ("OK", "BLOCKED", "WARN", "BROKEN")}
    print(f"\n{len(results)} links: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    return 1 if counts["BROKEN"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
