"""This script fetches notable US persons from Wikidata, processes the data,and saves it into a csv file
The data inculdes birthdate. birthplace, gender, occupation, and Wikipedia page links.
"""

import requests
import pandas as pd
import time
import io
import os
import logging
import argparse
from collections import defaultdict

# Configuration
BATCH_SIZE = 250
MAX_RETRIES = 8
RETRY_DELAY = 10
TIMEOUT = 300
YEAR_BUCKET = 10

WIKIDATA_URL = "https://query.wikidata.org/sparql"
HEADERS = {
    "Accept": "application/sparql-results+json",
    "User-Agent": "wiki_us/1.0 (contact: soc.evgeniiatcoi@gmail.com)",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


# Utilities

def query_data(query: str):
    """
    Inputs:
      - query: SPARQL query string
    Output:
      - pandas.DataFrame parsed from CSV / JSON response, or None on failure

    How it works:
      - Posts to Wikidata SPARQL endpoint with retries, attempts CSV parse then JSON fallback.
    """
    for attempt in range(MAX_RETRIES):
        try:
            resp = SESSION.post(
                WIKIDATA_URL,
                data={"query": query},
                headers={"Accept": "text/csv"},
                timeout=TIMEOUT,
            )
        except requests.RequestException as e:
            logger.warning(f"Request error: {e}. Retrying...")
            time.sleep(RETRY_DELAY * (2 ** attempt))
            continue

        if resp.status_code in (429, 504):
            wait = int(resp.headers.get("Retry-After", RETRY_DELAY * (2 ** attempt)))
            logger.warning(f"Rate limited ({resp.status_code}). Waiting {wait}s...")
            time.sleep(wait)
            continue

        if resp.status_code != 200:
            logger.error(f"Unexpected status {resp.status_code}")
            return None

        try:
            return pd.read_csv(io.StringIO(resp.text))
        except Exception:
            try:
                data = resp.json()
                rows = data.get("results", {}).get("bindings", [])
                return pd.DataFrame(rows)
            except Exception:
                logger.error("Failed to parse Wikidata response.")
                return None

    logger.error("Max retries reached.")
    return None


def parse_results(df: pd.DataFrame) -> pd.DataFrame:
    """
    Inputs:
      - df: DataFrame from SPARQL bindings or CSV
    Output:
      - normalized DataFrame with plain values and parsed birthdate column

    How it works:
      - Converts dict bindings to their .value entries and adds birthdate_dt parsed column.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    for col in df.columns:
        # explicit loop for clarity (avoid compact comprehensions)
        new_vals = []
        for x in df[col]:
            if isinstance(x, dict):
                new_vals.append(x.get("value"))
            else:
                new_vals.append(x)
        df[col] = new_vals

    if "birthdate" in df.columns:
        df["birthdate_dt"] = pd.to_datetime(df["birthdate"], utc=True, errors="coerce")
    return df


def load_pointer(filename="pointer.txt"):
    """Load the last processed birthdate and person URI from file."""
    if not os.path.exists(filename):
        return None, None
    try:
        with open(filename, "r") as f:
            content = f.read().strip()
        if not content:
            return None, None
        parts = content.split("|", 1)
        return parts[0], parts[1] if len(parts) > 1 else None
    except Exception:
        return None, None


def save_pointer(birthdate, person, filename="pointer.txt"):
    """Save progress pointer atomically."""
    tmp = filename + ".tmp"
    with open(tmp, "w") as f:
        f.write(f"{birthdate}|{person or ''}")
    os.replace(tmp, filename)


def get_qid(uri: str) -> Optional[str]:
    """
    Extract QID from URIs like http://www.wikidata.org/entity/Q42, 'Q42' or 'wd:Q42'.
    """
    if not uri or not isinstance(uri, str):
        return None
    return uri.rsplit("/", 1)[-1]


def label_qid(qids: list, batch_size: int = 50, pause: float = 0.12) -> dict:
    """
    Inputs:
      - qids: list of QIDs (may contain duplicates)
    Output:
      - dict mapping qid -> English label (or None)

    How it works:
      - Uses wbgetentities to fetch labels in batches with simple retry logic.
    """
    # make unique list explicitly
    unique_qids = []
    seen = set()
    for q in qids:
        if not q:
            continue
        if q not in seen:
            seen.add(q)
            unique_qids.append(q)

    labels = {}
    endpoint = "https://www.wikidata.org/w/api.php"
    i = 0
    while i < len(unique_qids):
        batch = unique_qids[i:i + batch_size]
        i += batch_size
        params = {
            "action": "wbgetentities",
            "ids": "|".join(batch),
            "props": "labels",
            "languages": "en",
            "format": "json",
        }
        for attempt in range(3):
            try:
                r = SESSION.get(endpoint, params=params, timeout=30)
            except requests.RequestException as e:
                logger.warning(f"Label fetch error: {e}. attempt {attempt + 1}/3")
                time.sleep(RETRY_DELAY * (2 ** attempt))
                continue

            if r.status_code in (429, 503, 504):
                wait = int(r.headers.get("Retry-After", RETRY_DELAY * (2 ** attempt)))
                logger.warning(f"Rate limited when fetching labels ({r.status_code}). Waiting {wait}s...")
                time.sleep(wait)
                continue

            if r.status_code != 200:
                logger.warning(f"Unexpected status {r.status_code} when fetching labels.")
                time.sleep(1)
                continue

            try:
                data = r.json()
                entities = data.get("entities", {})
                for qid, ent in entities.items():
                    lbl = ent.get("labels", {}).get("en", {}).get("value")
                    labels[qid] = lbl
            except Exception:
                logger.warning("Failed to parse label response; skipping this batch.")
            break

        time.sleep(pause)
    return labels


# Main fetch

def fetch_data(
    batch_size=BATCH_SIZE,
    year_bucket=YEAR_BUCKET,
    pointer_file="pointer.txt",
    out_csv="usa_wikipedia_notables.csv",
    start_year_forced=None,
    end_year_limit=2025,
):
    """Fetch labeled person data from Wikidata (US citizens) and save to CSV."""
    last_birthdate, last_person = load_pointer(pointer_file)

    # Determine starting year
    if start_year_forced:
        start_year0 = start_year_forced
    elif last_birthdate:
        dt = pd.to_datetime(last_birthdate, utc=True, errors="coerce")
        start_year0 = (dt.year // year_bucket) * year_bucket if not pd.isna(dt) else 1701
    else:
        start_year0 = 1701

    batch_number = 0

    for start_year in range(start_year0, end_year_limit + 1, year_bucket):
        end_year = start_year + year_bucket - 1
        logger.info(f"Year bucket: {start_year}-{end_year}")

        while True:
            date_filter = (
                f'FILTER (?birthdate >= "{start_year}-01-01T00:00:00Z"^^xsd:dateTime && '
                f'?birthdate <= "{end_year}-12-31T23:59:59Z"^^xsd:dateTime)'
            )

            pointer_filter = ""
            if last_birthdate and last_person:
                pointer_filter = (
                    f'FILTER((?birthdate > "{last_birthdate}"^^xsd:dateTime) || '
                    f'(?birthdate = "{last_birthdate}"^^xsd:dateTime && STR(?person) > "{last_person}"))'
                )

            query = f"""
                PREFIX schema: <http://schema.org/>
                PREFIX wd: <http://www.wikidata.org/entity/>
                PREFIX wdt: <http://www.wikidata.org/prop/direct/>
                PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

                SELECT ?person ?birthdate ?birthplace ?gender ?occupation ?englishPage ?germanPage
                WHERE {{
                    ?person wdt:P27 wd:Q30 .
                    ?person wdt:P21 ?gender .
                    ?person wdt:P569 ?birthdate .
                    {date_filter}
                    OPTIONAL {{ ?person wdt:P19 ?birthplace. }}
                    OPTIONAL {{ ?person wdt:P106 ?occupation. }}
                    ?englishPage schema:about ?person ;
                                 schema:inLanguage "en" ;
                                 schema:isPartOf <https://en.wikipedia.org/> .
                    OPTIONAL {{
                        ?germanPage schema:about ?person ;
                                    schema:inLanguage "de" ;
                                    schema:isPartOf <https://de.wikipedia.org/> .
                    }}
                    {pointer_filter}
                }}
                ORDER BY ?birthdate ?person
                LIMIT {batch_size}
            """

            df = query_data(query)
            if df is None:
                logger.error("Query failed. Saving pointer and stopping.")
                save_pointer(last_birthdate, last_person, pointer_file)
                return
            if df.empty:
                break

            df = parse_results(df)
            last_birthdate = df["birthdate"].iloc[-1]
            last_person = df["person"].iloc[-1]

            # Aggregate rows by person and dedupe occupations into a set
            from collections import defaultdict

            grouped = defaultdict(lambda: {"birthdate": None, "birthplace": None, "gender": None, "englishPage": None, "germanPage": None, "occupations": set()})
            for _, row in df.iterrows():
                pid = row.get("person")
                if not pid:
                    continue
                g = grouped[pid]
                # single value fields: keep first non-empty
                if not g["birthdate"] and row.get("birthdate"):
                    g["birthdate"] = row.get("birthdate")
                if not g["birthplace"] and row.get("birthplace"):
                    g["birthplace"] = row.get("birthplace")
                if not g["gender"] and row.get("gender"):
                    g["gender"] = row.get("gender")
                if not g["englishPage"] and row.get("englishPage"):
                    g["englishPage"] = row.get("englishPage")
                if not g["germanPage"] and row.get("germanPage"):
                    g["germanPage"] = row.get("germanPage")

                occ = row.get("occupation")
                if occ:
                    g["occupations"].add(occ)

            # Build aggregated dataframe (one row per person)
            agg_rows = []
            for pid, vals in grouped.items():
                occ_list = sorted(list(vals["occupations"]))  # deterministic order
                agg_rows.append({
                    "person": pid,
                    "birthdate": vals.get("birthdate"),
                    "birthplace": vals.get("birthplace"),
                    "gender": vals.get("gender"),
                    "occupation": occ_list,
                    "englishPage": vals.get("englishPage"),
                    "germanPage": vals.get("germanPage"),
                })

            out_df = pd.DataFrame(agg_rows)
            if out_df.empty:
                save_pointer(last_birthdate, last_person, pointer_file)
                break

            # Resolve labels for aggregated QIDs
            all_qids = []
            all_qids += [get_qid(x) for x in out_df.get("person", []) if x]
            all_qids += [get_qid(x) for x in out_df.get("birthplace", []) if x]
            for occs in out_df.get("occupation", []):
                for o in (occs or []):
                    q = get_qid(o)
                    if q:
                        all_qids.append(q)
            all_qids += [get_qid(x) for x in out_df.get("gender", []) if x]

            all_qids = list(dict.fromkeys([q for q in all_qids if q]))
            labels = label_qid(all_qids)

            out_df["personLabel"] = [labels.get(get_qid(p)) for p in out_df.get("person", [])]
            out_df["birthplaceLabel"] = [labels.get(get_qid(p)) for p in out_df.get("birthplace", [])]

            # Map occupation QIDs to labels (list per person)
            occ_labels = []
            for occs in out_df.get("occupation", []):
                labels_list = []
                for o in (occs or []):
                    q = get_qid(o)
                    labels_list.append(labels.get(q))
                occ_labels.append(labels_list)
            out_df["occupationLabel"] = occ_labels
            out_df["genderLabel"] = [labels.get(get_qid(p)) for p in out_df.get("gender", [])]

            # Keep only labeled fields + Wikipedia pages
            keep_cols = [
                "person",
                "personLabel",
                "birthdate",
                "birthplaceLabel",
                "genderLabel",
                "occupationLabel",
                "englishPage",
                "germanPage",
            ]
            final = out_df[[c for c in keep_cols if c in out_df.columns]]

            # Write results (one row per person, occupations deduped)
            write_header = not os.path.exists(out_csv)
            final.to_csv(out_csv, mode="a", index=False, header=write_header, encoding="utf-8")

            save_pointer(last_birthdate, last_person, pointer_file)
            batch_number += 1
            logger.info(f"Saved batch {batch_number} ({len(df)} rows)")

            if len(df) < batch_size:
                break


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--year-bucket", type=int, default=YEAR_BUCKET)
    parser.add_argument("--pointer-file", type=str, default="pointer.txt")
    parser.add_argument("--out", type=str, default="usa_wikipedia_notables.csv")
    parser.add_argument("--start-year", type=int, default=None)
    parser.add_argument("--end-year", type=int, default=2025)
    args = parser.parse_args()

    fetch_data(
        batch_size=args.batch_size,
        year_bucket=args.year_bucket,
        pointer_file=args.pointer_file,
        out_csv=args.out,
        start_year_forced=args.start_year,
        end_year_limit=args.end_year,
    )
