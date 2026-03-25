"""Working with Wikipedia dump files and extracting links for a known page list.

Keeping this script simple is helping when rerunning long jobs. The script is
reading page text, collecting wiki links, and writing rows in small buffered
chunks so partial progress is still useful if a run stops early.
"""

import bz2
import argparse
import csv
import json
import os
import re
from collections.abc import Iterable
from urllib.parse import unquote
import mwxml


# Normalizing titles for reliable matching

def clean_title(title: str) -> str:
    """Normalizing wiki titles for matching."""
    if not title:
        return ''
    title = title.split('#')[0]
    title = title.split('?')[0]
    title = unquote(title.replace('_', ' ')).strip()
    return title


def extract_title(url_or_title: str) -> str:
    """Returning plain page title from URL or raw title."""
    if not url_or_title:
        return ''
    if 'wikipedia.org/wiki/' in url_or_title:
        # cheap parse without urllib
        part = url_or_title.split('/wiki/', 1)[-1]
    else:
        part = url_or_title
    part = part.split('#', 1)[0].split('?', 1)[0]
    return clean_title(part)


def load_titles(path: str, columns: str | list[str] | None = None) -> list[str]:
    """Loading target titles from txt or CSV while keeping stable order."""
    if not os.path.exists(path):
        raise FileNotFoundError(f'targets file not found: {path}')

    # Reading plain text with one title per line
    if path.lower().endswith('.txt'):
        with open(path, 'r', encoding='utf-8') as f:
            titles = [clean_title(line.strip()) for line in f if line.strip()]
        return list(dict.fromkeys(titles))


    titles: list[str] = []
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError('CSV file has no header row')
        if columns is None:
            picks = [reader.fieldnames[0]]
        elif isinstance(columns, str):
            picks = [c.strip() for c in columns.split(',') if c.strip()]
        else:
            picks = list(columns)

        for pick in picks:
            if pick not in reader.fieldnames:
                raise ValueError(f"column '{pick}' not found in {path}")
        for row in reader:
            for pick in picks:
                val = row.get(pick, '')
                if isinstance(val, str) and val.strip():
                    titles.append(extract_title(val))
    return list(dict.fromkeys(titles))


def save_prog(progress_path: str | None, lang: str, pages_seen: int, edges_written: int) -> None:
    """Saving progress so reruns can continue with context."""
    if not progress_path:
        return
    tmp = progress_path + '.tmp'
    payload = {
        'lang': lang,
        'pages_seen': pages_seen,
        'edges_written': edges_written,
    }
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, progress_path)


def link_targets(text: str) -> list[str]:
    """Extracting raw wiki link targets from page text.

    Args:
        text: Wikitext content from a page revision.

    Returns:
        List of link targets as they appear before normalization.
    """
    # Reading simple [[...]] links directly from raw text.
    targets: list[str] = []
    for match in re.finditer(r'\[\[([^\[\]]+)\]\]', text):
        inner = match.group(1)
        target = inner.split('|', 1)[0].strip()
        if target:
            targets.append(target)
    return targets


# Extracting links from a Wikipedia dump
def extract_links(
    dump_path: str,
    target_titles: Iterable[str],
    out_csv: str,
    lang: str,
    buffer_limit: int = 5000,
    progress_path: str | None = None,
)-> None:

    # Building a clean title set once for fast membership checks.
    title_set = {clean_title(t) for t in target_titles if isinstance(t, str) and t.strip()}
    total_targets = len(title_set)
    found_pages: set[str] = set()
    edges_written = 0

    print(f"[{lang}] Loaded {total_targets:,} target titles.")

    with bz2.open(dump_path, 'rb') as f, open(out_csv, 'w', newline='', encoding='utf-8') as outf:
        writer = csv.writer(outf)
        writer.writerow(['lang', 'source_page', 'target_page'])

        dump = mwxml.Dump.from_file(f)
        buffer: list[list[str]] = []

        for page in dump:
            if page.namespace != 0:
                continue

            title = clean_title(page.title)
            if title not in title_set:
                continue

            text = ''
            for rev in page:
                text = rev.text or ''
            if not text:
                continue

            for raw_target in link_targets(text):
                if ':' in raw_target:
                    continue
                buffer.append([lang, title, clean_title(raw_target)])

            if len(buffer) >= buffer_limit:
                writer.writerows(buffer)
                edges_written += len(buffer)
                buffer.clear()
                outf.flush()
                os.fsync(outf.fileno())
                save_prog(progress_path, lang, len(found_pages), edges_written)

            found_pages.add(title)

            if len(found_pages) == total_targets:
                print(f"[{lang}] All {total_targets:,} target pages found. Stopping early.")
                break

        if buffer:
            writer.writerows(buffer)
            edges_written += len(buffer)
            outf.flush()
            os.fsync(outf.fileno())
            save_prog(progress_path, lang, len(found_pages), edges_written)

    print(f"[{lang}] Finished. Pages found: {len(found_pages):,} / {total_targets:,}.")
    print(f"[{lang}] Edges written: {edges_written:,} -> {out_csv}")


def main() -> None:
    """Parsing CLI args and running link extraction."""
    parser = argparse.ArgumentParser(description='Extract wiki links between a target list of pages.')
    parser.add_argument('--dump-path', required=True, help='Path to enwiki-*-pages-articles.xml.bz2')
    parser.add_argument('--targets-file', default='political_cleaned.csv', help='Text/CSV file with target titles')
    parser.add_argument('--out-csv', default='extracted_links.csv', help='Where to write links')
    parser.add_argument('--lang', default='EN', help='Language tag to store in output')
    args = parser.parse_args()

    titles = load_titles(args.targets_file, 'englishPage,germanPage')
    extract_links(
        dump_path=args.dump_path,
        target_titles=titles,
        out_csv=args.out_csv,
        lang=args.lang,
    )


if __name__ == '__main__':
    main()


# Keeping backward-compatible names for older calls.
write_progress = save_prog
extract_wikilink_targets = link_targets
