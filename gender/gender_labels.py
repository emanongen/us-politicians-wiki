"""Reading gender counts and attaching readable labels from Wikidata.

Keeping this script direct is making reruns easy. It is extracting QIDs,
calling the API in small batches, and writing a labeled CSV for reporting.
"""

import time
from collections.abc import Iterable

import pandas as pd
import requests

WIKIDATA_ENTITY_API = 'https://www.wikidata.org/w/api.php'
HEADERS = {'User-Agent': 'wiki_project_gender(contact: soc.evgeniiatcoi@gmail.com)'}


def extract_qid(val: object) -> str | None:
    """Extracting a normalized Wikidata QID from a raw value.

    Args:
        val: Raw value that may contain a QID or a Wikidata URI.

    Returns:
        Uppercase QID string (for example, ``Q5``) or ``None`` when invalid.
    """
    if pd.isna(val):
        return None
    s = str(val).strip()
    if not s:
        return None
    # Taking full URI values and keeping the last segment
    if '/' in s:
        s = s.rstrip('/').split('/')[-1]
    # Keeping only Q-prefixed IDs
    if s.upper().startswith('Q') and s[1:].isdigit():
        return s.upper()
    return None


def chunks(it: Iterable, n: int) -> Iterable[list]:
    """Yielding list chunks of size ``n`` from an iterable."""
    it = list(it)
    for i in range(0, len(it), n):
        yield it[i : i + n]


def fetch_labels(qids: Iterable[str], lang: str = 'en') -> dict[str, str]:
    """Fetching Wikidata labels for QIDs in the requested language.

    Args:
        qids: Iterable of Wikidata QID strings.
        lang: Language code for labels.

    Returns:
        Mapping from QID to label text. Missing labels are empty strings.
    """
    session = requests.Session()
    session.headers.update(HEADERS)
    labels: dict[str, str] = {}
    qid_list = [q for q in qids if q]
    # Splitting into API-safe chunks.
    for batch in chunks(qid_list, 50):
        params = {
            'action': 'wbgetentities',
            'ids': '|'.join(batch),
            'props': 'labels',
            'languages': lang,
            'format': 'json',
        }
        # Retrying requests in a small loop
        for attempt in range(3):
            try:
                r = session.get(WIKIDATA_ENTITY_API, params=params, timeout=30)
                r.raise_for_status()
                data = r.json()
                entities = data.get('entities', {})
                for q in batch:
                    ent = entities.get(q, {})
                    lab = ent.get('labels', {}).get(lang, {}).get('value')
                    labels[q] = lab if lab is not None else ''
                break
            except Exception:
                if attempt < 2:
                    time.sleep(1 + attempt * 2)
                else:
                    for q in batch:
                        labels[q] = ''
    return labels


def main() -> None:
    """Reading gender counts, attaching labels, and writing output CSV."""
    df = pd.read_csv('gender_counts.csv', index_col=0)
    # Handling index cases and creating a clean gender column
    if df.index.dtype == 'object' and df.index.is_unique:
        df = df.reset_index().rename(columns={df.index.name or 'index': 'gender'})
        # Keeping count column as-is now that gender exists
    else:
        # Resetting index and naming the first column as gender
        df = df.reset_index().rename(columns={df.columns[0]: 'gender'})

    # Ensuring a gender column exists
    if 'gender' not in df.columns:
        df.rename(columns={df.columns[0]: 'gender'}, inplace=True)

    # Extracting QIDs
    df['gender_qid'] = df['gender'].apply(extract_qid)

    unique_qids = sorted({q for q in df['gender_qid'].unique() if q})
    labels = fetch_labels(unique_qids, lang='en')

    df['genderLabel'] = df['gender_qid'].map(lambda q: labels.get(q, '') if q else '')
    # Preserving text values when no QID label is available
    df['genderLabel'] = df.apply(
        lambda r: r['gender'] if (not r['genderLabel'] and not r['gender_qid']) else r['genderLabel'],
        axis=1,
    )

    out = 'gender_counts_with_labels.csv'
    df.to_csv(out, index=False)
    print(f'Saved with labels to {out}')
    print(df[['gender', 'gender_qid', 'genderLabel']].head(10))


if __name__ == '__main__':
    main()


# Keeping old function name for compatibility.
fetch_labels_for_qids = fetch_labels