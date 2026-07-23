#!/usr/bin/env python3
"""One-time scraper: sea-partners.org WP REST -> content/ archive.

READ-ONLY. Never writes to the live site.

Cloudflare on this site intermittently 301s REST calls; every request
goes through fetch() with a retry loop, a shared cookie jar, and a real
browser UA. Credential comes from macOS Keychain (sea-partners-wp-rest),
never from this repo.

Usage:
    python3 scrape/scrape.py            # pages, posts, media metadata, categories, tags
    python3 scrape/scrape.py --media    # also download every media file (originals)
"""

import json
import pathlib
import urllib.error
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import http.cookiejar

BASE = "https://sea-partners.org"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36")
ROOT = pathlib.Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
MEDIA_DIR = CONTENT / "media"

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Cloudflare intermittently 301s REST URLs to a query-less copy of
    themselves, silently dropping per_page/context params. Following that
    redirect returns wrong data; refusing it lets the retry loop win."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code,
                                     f"redirect refused -> {newurl}",
                                     headers, fp)


_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(_jar), _NoRedirect())


def keychain_password() -> str:
    return subprocess.run(
        ["security", "find-generic-password", "-s", "sea-partners-wp-rest",
         "-a", "dbrake", "-w"],
        capture_output=True, text=True, check=True).stdout.strip()


import base64
_AUTH = "Basic " + base64.b64encode(
    f"dbrake:{keychain_password()}".encode()).decode()


def fetch(url: str, binary: bool = False, tries: int = 12, auth: bool = True,
          params: dict | None = None):
    """Fetch with retries around Cloudflare's intermittent hiccups.

    Cloudflare on this site 301s any query-stringed /wp-json/ URL (dropping
    the query), so collection params CANNOT go in the URL. Instead we send
    POST + X-HTTP-Method-Override: GET with a JSON body — Cloudflare sees a
    query-less POST and passes it; WP serves the overridden GET with the
    body params honored. Verified working 2026-07-23.
    """
    last_err = None
    for attempt in range(tries):
        headers = {"User-Agent": UA}
        if auth:
            headers["Authorization"] = _AUTH
        data = None
        if params is not None:
            headers["X-HTTP-Method-Override"] = "GET"
            headers["Content-Type"] = "application/json"
            data = json.dumps(params).encode()
        req = urllib.request.Request(url, headers=headers, data=data)
        try:
            with _opener.open(req, timeout=30) as resp:
                body = resp.read()
                if binary:
                    return body, dict(resp.headers)
                text = body.decode("utf-8", "replace")
                # Cloudflare hiccup pages are HTML, not JSON
                if text.lstrip().startswith("<"):
                    raise ValueError("HTML instead of JSON (CF hiccup)")
                # lowercase keys: header case varies (HTTP/1.1 vs 2)
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                return json.loads(text), hdrs
        except urllib.error.HTTPError as e:
            if e.code == 400:      # rest_post_invalid_page_number -> done paging
                raise
            last_err = e
            time.sleep(min(1.5 * attempt + 0.5, 8))
        except Exception as e:  # noqa: BLE001 - retry everything, report last
            last_err = e
            time.sleep(min(1.5 * attempt + 0.5, 8))
    raise RuntimeError(f"gave up on {url}: {last_err}")


def fetch_all(endpoint: str, params: dict | None = None) -> list:
    """Walk a paged collection endpoint to exhaustion."""
    items, page = [], 1
    params = dict(params or {})
    params["per_page"] = 100
    url = f"{BASE}/wp-json/wp/v2/{endpoint}"
    while True:
        params["page"] = page
        try:
            batch, headers = fetch(url, params=params)
        except urllib.error.HTTPError as e:
            if page > 1 and e.code == 400:
                break
            raise
        if not isinstance(batch, list) or not batch:
            break
        items.extend(batch)
        total_pages = int(headers.get("x-wp-totalpages", "1"))
        print(f"  {endpoint} page {page}/{total_pages}: +{len(batch)} "
              f"(total {len(items)})")
        if page >= total_pages:
            break
        page += 1
    return items


def save(name: str, data) -> None:
    path = CONTENT / f"{name}.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    print(f"saved {path.relative_to(ROOT)} "
          f"({len(data) if isinstance(data, list) else 1} items)")


def download_media(media: list) -> None:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for i, m in enumerate(media, 1):
        url = m.get("source_url")
        if not url:
            continue
        fname = urllib.parse.unquote(url.rsplit("/", 1)[-1])
        dest = MEDIA_DIR / fname
        manifest[str(m["id"])] = fname
        if dest.exists() and dest.stat().st_size > 0:
            continue
        try:
            blob, _ = fetch(url, binary=True, tries=6, auth=False)
            dest.write_bytes(blob)
            print(f"  [{i}/{len(media)}] {fname} ({len(blob)//1024} KB)")
        except RuntimeError as e:
            print(f"  [{i}/{len(media)}] FAILED {fname}: {e}", file=sys.stderr)
    (CONTENT / "media_manifest.json").write_text(
        json.dumps(manifest, indent=1))


def main() -> None:
    CONTENT.mkdir(exist_ok=True)
    print("== pages ==")
    save("pages", fetch_all("pages", {"status": "publish"}))
    print("== posts ==")
    save("posts", fetch_all("posts", {"status": "publish"}))
    print("== categories ==")
    save("categories", fetch_all("categories"))
    print("== tags ==")
    save("tags", fetch_all("tags"))
    print("== media metadata ==")
    media = fetch_all("media")
    save("media", media)
    if "--media" in sys.argv:
        print("== media files ==")
        download_media(media)
    print("done.")


if __name__ == "__main__":
    main()
