"""Enrich EN/DE Wikipedia links with lightweight page metadata.

Input columns:
- person (Wikidata QID or QID URL)
- englishPage or EnglishWikipedia (optional)
- germanPage or GermanWikipedia (optional)

Output columns:
- person
- en_wikipedia_link
- en_language_count
- en_page_creation_date
- en_cumulative_pageviews
- en_total_edits
- en_article_length_bytes
- de_language_count
- de_page_creation_date
- de_cumulative_pageviews
- de_total_edits
- de_article_length_bytes
- en_page_exists
- de_page_exists

Notes:
- Uses only stdlib + requests.
- Designed for long runs with retry/backoff and checkpoint resume.
- Fast defaults: edit scanning is capped by default.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import logging
import os
import threading
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, unquote, urlparse

import requests


# Runtime config
UA = "us-politicians-meta/2.0 (contact: soc.evgeniiatcoi@gmail.com)"
RETRIES = 4
RETRY_BASE = 2
TIMEOUT = 20
CHECKPOINT_EVERY = 100
MIN_REQUEST_GAP = 0.03
PAGEVIEWS_START = "2015070100"

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger(__name__)

_last_request_ts = 0.0
_rate_lock = threading.Lock()
_thread_local = threading.local()
_meta_cache_lock = threading.Lock()
_meta_cache: dict[tuple[str, int | None, int | None], Meta] = {}


def get_session() -> requests.Session:
    """Return one requests session per thread for safe reuse."""
    s = getattr(_thread_local, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": UA})
        _thread_local.session = s
    return s


@dataclass
class Meta:
    present: bool = False
    exists: bool = False
    page_id: int | None = None
    bytes_len: int | None = None
    lang_count: int | None = None
    created: str | None = None
    views_total: int | None = None
    edits_total: int | None = None


def fetch_json(url: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """GET JSON with retries, backoff, and gentle pacing."""
    global _last_request_ts

    for i in range(RETRIES):
        try:
            with _rate_lock:
                elapsed = time.monotonic() - _last_request_ts
                if elapsed < MIN_REQUEST_GAP:
                    time.sleep(MIN_REQUEST_GAP - elapsed)
                _last_request_ts = time.monotonic()

            r = get_session().get(url, params=params, timeout=TIMEOUT)

            if r.status_code in (404, 400, 401, 403):
                # Hard failures should not be retried.
                return None

            if r.status_code in (429, 503, 504):
                retry_after = r.headers.get("Retry-After")
                wait = int(retry_after) if retry_after and retry_after.isdigit() else RETRY_BASE * (2**i)
                log.warning("Rate limited (%s). Waiting %ss", r.status_code, wait)
                time.sleep(wait)
                continue

            if 500 <= r.status_code < 600:
                wait = RETRY_BASE * (2**i)
                log.warning("Server error (%s). Retry in %ss", r.status_code, wait)
                time.sleep(wait)
                continue

            r.raise_for_status()
            return r.json()
        except requests.RequestException as exc:
            wait = RETRY_BASE * (2**i)
            log.warning("Request failed (%s). Retry in %ss", exc, wait)
            time.sleep(wait)

    return None


def wiki_api(lang: str) -> str:
    return f"https://{lang}.wikipedia.org/w/api.php"


def parse_wiki_url(url: str) -> tuple[str | None, str | None]:
    """Parse Wikipedia URL -> (lang, title)."""
    if not isinstance(url, str) or not url.strip():
        return None, None

    try:
        parsed = urlparse(url.strip())
        host = parsed.netloc.lower()
        if host == "en.wikipedia.org":
            lang = "en"
        elif host == "de.wikipedia.org":
            lang = "de"
        else:
            return None, None

        raw_title = parsed.path.rsplit("/", 1)[-1] if parsed.path else ""
        if not raw_title:
            return None, None

        return lang, unquote(raw_title)
    except Exception:
        return None, None


def page_info(lang: str, title: str) -> tuple[bool, int | None, int | None]:
    """Return (exists, page_id, article_length_bytes)."""
    data = fetch_json(
        wiki_api(lang),
        {
            "action": "query",
            "format": "json",
            "prop": "info",
            "titles": title,
            "formatversion": 2,
        },
    )
    if not data:
        return False, None, None

    pages = data.get("query", {}).get("pages", [])
    if not pages:
        return False, None, None

    page = pages[0]
    if page.get("missing"):
        return False, None, None

    return True, page.get("pageid"), page.get("length")


def creation_date(lang: str, title: str) -> str | None:
    """Return first revision timestamp."""
    data = fetch_json(
        wiki_api(lang),
        {
            "action": "query",
            "format": "json",
            "prop": "revisions",
            "titles": title,
            "rvlimit": 1,
            "rvdir": "newer",
            "rvprop": "timestamp",
            "formatversion": 2,
        },
    )
    if not data:
        return None

    pages = data.get("query", {}).get("pages", [])
    if not pages:
        return None

    revs = pages[0].get("revisions", [])
    if not revs:
        return None

    return revs[0].get("timestamp")


def language_count(lang: str, title: str) -> int | None:
    """Count linked language editions + current language."""
    base_params = {
        "action": "query",
        "format": "json",
        "prop": "langlinks",
        "titles": title,
        "lllimit": "max",
        "formatversion": 2,
    }

    langs: set[str] = set()
    cont: dict[str, Any] = {}

    while True:
        data = fetch_json(wiki_api(lang), {**base_params, **cont})
        if not data:
            return None

        pages = data.get("query", {}).get("pages", [])
        if not pages:
            break

        for item in pages[0].get("langlinks", []):
            code = item.get("lang")
            if code:
                langs.add(code)

        if "continue" not in data:
            break
        cont = data["continue"]

    return (len(langs) + 1) if langs else 1


def pageviews_window(months_back: int | None) -> tuple[str, str]:
    """Build pageviews window (YYYYMMDD00 timestamps)."""
    end_month = dt.date.today().replace(day=1)

    if months_back is None:
        start = PAGEVIEWS_START
    else:
        m = end_month
        for _ in range(max(months_back - 1, 0)):
            if m.month == 1:
                m = dt.date(m.year - 1, 12, 1)
            else:
                m = dt.date(m.year, m.month - 1, 1)
        start = f"{m.year:04d}{m.month:02d}0100"

    end = f"{end_month.year:04d}{end_month.month:02d}0100"
    return start, end


def pageviews_total(lang: str, title: str, months_back: int | None) -> int:
    """Fetch cumulative monthly pageviews for the window."""
    start, end = pageviews_window(months_back)
    encoded = quote(title.replace(" ", "_"), safe="")
    url = (
        "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
        f"{lang}.wikipedia/all-access/all-agents/{encoded}/monthly/{start}/{end}"
    )

    data = fetch_json(url)
    if not data:
        return 0

    total = 0
    for item in data.get("items", []):
        total += int(item.get("views", 0) or 0)
    return total


def edit_count(lang: str, title: str, cap: int | None) -> int | None:
    """Count revisions up to cap; None cap means all history (slow)."""
    if cap is not None and cap <= 0:
        return None

    total = 0
    cont: dict[str, Any] = {}

    while True:
        data = fetch_json(
            wiki_api(lang),
            {
                "action": "query",
                "format": "json",
                "prop": "revisions",
                "titles": title,
                "rvprop": "ids",
                "rvlimit": "max",
                "formatversion": 2,
                **cont,
            },
        )
        if not data:
            return None

        pages = data.get("query", {}).get("pages", [])
        if not pages:
            break

        revs = pages[0].get("revisions", [])
        total += len(revs)

        if cap is not None and total >= cap:
            return cap

        if "continue" not in data:
            break
        cont = data["continue"]

    return total


def collect_meta(page_url: str, months_back: int | None, edit_cap: int | None) -> Meta:
    """Collect metadata for one EN/DE page URL."""
    cache_key = (page_url or "", months_back, edit_cap)
    with _meta_cache_lock:
        cached = _meta_cache.get(cache_key)
    if cached is not None:
        return Meta(**vars(cached))

    lang, title = parse_wiki_url(page_url)
    out = Meta(present=bool(page_url))

    if not lang or not title:
        return out

    exists, page_id, bytes_len = page_info(lang, title)
    out.exists = exists
    out.page_id = page_id
    out.bytes_len = bytes_len

    if not exists:
        with _meta_cache_lock:
            _meta_cache[cache_key] = out
        return out

    out.lang_count = language_count(lang, title)
    out.created = creation_date(lang, title)
    out.views_total = pageviews_total(lang, title, months_back)
    out.edits_total = edit_count(lang, title, edit_cap)
    with _meta_cache_lock:
        _meta_cache[cache_key] = out
    return out


def normalize_columns(fieldnames: list[str]) -> tuple[str, str | None, str | None]:
    """Resolve input column names in a forgiving way."""
    lookup = {c.lower().strip(): c for c in fieldnames}

    person_col = lookup.get("person")
    en_col = lookup.get("englishpage") or lookup.get("englishwikipedia")
    de_col = lookup.get("germanpage") or lookup.get("germanwikipedia")

    if not person_col:
        raise ValueError("Missing required column: person")

    if not en_col and not de_col:
        raise ValueError("Need at least one of englishPage/EnglishWikipedia or germanPage/GermanWikipedia")

    return person_col, en_col, de_col


def load_unique_rows(input_csv: str, person_col: str) -> list[dict[str, str]]:
    """Read once, keep first row per unique person."""
    rows: list[dict[str, str]] = []
    seen: set[str] = set()

    with open(input_csv, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            person = (row.get(person_col) or "").strip()
            if not person or person in seen:
                continue
            seen.add(person)
            rows.append(row)

    return rows


def read_checkpoint(path: str) -> tuple[list[dict[str, Any]], set[str]]:
    """Load prior outputs and processed person IDs."""
    if not os.path.exists(path):
        return [], set()

    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    processed = {(r.get("person") or "").strip() for r in rows if (r.get("person") or "").strip()}
    return rows, processed


def write_rows(path: str, rows: list[dict[str, Any]]) -> None:
    """Write result rows with stable column order."""
    fields = [
        "person",
        "en_wikipedia_link",
        "en_language_count",
        "en_page_creation_date",
        "en_cumulative_pageviews",
        "en_total_edits",
        "en_article_length_bytes",
        "de_language_count",
        "de_page_creation_date",
        "de_cumulative_pageviews",
        "de_total_edits",
        "de_article_length_bytes",
        "en_page_exists",
        "de_page_exists",
    ]

    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def enrich_csv(
    input_csv: str,
    output_csv: str,
    checkpoint_csv: str,
    months_back: int | None,
    edit_cap: int | None,
    sleep_s: float,
    workers: int,
) -> None:
    """Run enrichment with checkpoint resume."""
    with open(input_csv, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("Input CSV has no header")
        person_col, en_col, de_col = normalize_columns(reader.fieldnames)

    unique_rows = load_unique_rows(input_csv, person_col)
    out_rows, processed = read_checkpoint(checkpoint_csv)

    log.info("Unique persons: %s", len(unique_rows))
    log.info("Already processed (checkpoint): %s", len(processed))

    def build_output_row(i: int, row: dict[str, str]) -> dict[str, Any] | None:
        person = (row.get(person_col) or "").strip()
        if not person or person in processed:
            return None

        en_url = (row.get(en_col) or "").strip() if en_col else ""
        de_url = (row.get(de_col) or "").strip() if de_col else ""

        log.info("Processing %s/%s | person=%s", i, len(unique_rows), person)

        en = collect_meta(en_url, months_back, edit_cap)
        de = collect_meta(de_url, months_back, edit_cap)

        return {
            "person": person,
            "en_wikipedia_link": en_url,
            "en_language_count": en.lang_count,
            "en_page_creation_date": en.created,
            "en_cumulative_pageviews": en.views_total,
            "en_total_edits": en.edits_total,
            "en_article_length_bytes": en.bytes_len,
            "de_language_count": de.lang_count,
            "de_page_creation_date": de.created,
            "de_cumulative_pageviews": de.views_total,
            "de_total_edits": de.edits_total,
            "de_article_length_bytes": de.bytes_len,
            "en_page_exists": en.exists,
            "de_page_exists": de.exists,
        }

    if workers <= 1:
        for i, row in enumerate(unique_rows, start=1):
            row_out = build_output_row(i, row)
            if row_out is None:
                continue

            out_rows.append(row_out)
            processed.add((row_out.get("person") or "").strip())

            if len(out_rows) % CHECKPOINT_EVERY == 0:
                write_rows(checkpoint_csv, out_rows)
                log.info("Checkpoint saved: %s rows", len(out_rows))

            if sleep_s > 0:
                time.sleep(sleep_s)
    else:
        todo = [(i, row) for i, row in enumerate(unique_rows, start=1) if (row.get(person_col) or "").strip() not in processed]
        log.info("Parallel mode enabled: %s workers, %s rows queued", workers, len(todo))

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(build_output_row, i, row) for i, row in todo]
            for future in concurrent.futures.as_completed(futures):
                try:
                    row_out = future.result()
                except Exception as exc:
                    log.warning("Worker failed: %s", exc)
                    continue

                if row_out is None:
                    continue

                out_rows.append(row_out)
                processed.add((row_out.get("person") or "").strip())

                if len(out_rows) % CHECKPOINT_EVERY == 0:
                    write_rows(checkpoint_csv, out_rows)
                    log.info("Checkpoint saved: %s rows", len(out_rows))

    write_rows(output_csv, out_rows)
    log.info("Done: %s", output_csv)


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich EN/DE Wikipedia pages")
    parser.add_argument("--input", default="meta.csv", help="Input CSV (default: meta.csv)")
    parser.add_argument("--output", default="meta_enriched.csv", help="Output CSV (default: meta_enriched.csv)")
    parser.add_argument("--checkpoint", default="wiki_meta_checkpoint.csv", help="Checkpoint CSV")
    parser.add_argument(
        "--months-back",
        type=int,
        default=None,
        help="Recent months for pageviews; default uses all available history since 2015-07",
    )
    parser.add_argument(
        "--edit-cap",
        type=int,
        default=500,
        help="Max revisions to scan per page (default: 500, set 0 to skip, use -1 for all history)",
    )
    parser.add_argument("--sleep", type=float, default=0.05, help="Sleep between rows in seconds")
    parser.add_argument("--workers", type=int, default=8, help="Number of parallel workers (default: 8)")

    args = parser.parse_args()

    edit_cap: int | None
    if args.edit_cap < 0:
        edit_cap = None
    else:
        edit_cap = args.edit_cap

    enrich_csv(
        input_csv=args.input,
        output_csv=args.output,
        checkpoint_csv=args.checkpoint,
        months_back=max(args.months_back, 1) if args.months_back is not None else None,
        edit_cap=edit_cap,
        sleep_s=max(args.sleep, 0),
        workers=max(args.workers, 1),
    )


if __name__ == "__main__":
    main()
