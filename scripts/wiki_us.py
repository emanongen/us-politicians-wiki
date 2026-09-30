"""Fetching notable people linked to the United States from Wikidata.

Keeping this script plain and repeatable is helping with long data runs. The
flow is querying in batches, grouping rows per person, resolving labels, and
appending clean records to a CSV output file.
"""

import requests
import pandas as pd
import time
import io
import os
import logging
import argparse
from collections import defaultdict
from typing import Optional

# Setting runtime configuration
BATCH_SIZE = 250
MAX_RETRIES = 8
RETRY_DELAY = 10
TIMEOUT = 300
YEAR_BUCKET = 10

WIKIDATA_URL = "https://query.wikidata.org/sparql"
HEADERS = {
    "Accept": "application/sparql-results+json",
    "User-Agent": "wiki_us (contact: soc.evgeniiatcoi@gmail.com)",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


# Running helper utilities

def query_data(query: str):
    """Querying Wikidata and returning a DataFrame or None on failure."""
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

        if resp.status_code in (403, 429, 504):
            # Applying exponential backoff and capping waits at 30s
            backoff_wait = min(RETRY_DELAY * (2 ** attempt), 30)
            # Reading retry-after when present and still capping at 30s
            server_wait = int(resp.headers.get("Retry-After", backoff_wait))
            wait = min(server_wait, 30)
            logger.warning(f"Rate limited ({resp.status_code}). Waiting {wait}s...")
            time.sleep(wait)
            continue

        if resp.status_code != 200:
            logger.error(f"Unexpected status {resp.status_code}: {resp.text[:200]}")
            return None

        try:
            result = pd.read_csv(io.StringIO(resp.text))
            time.sleep(0.1)  # Keeping small pauses to avoid hammering Wikidata
            return result
        except Exception:
            try:
                data = resp.json()
                rows = data.get("results", {}).get("bindings", [])
                time.sleep(0.1)  # Keeping small pauses to avoid hammering Wikidata
                return pd.DataFrame(rows)
            except Exception:
                logger.error("Failed to parse Wikidata response.")
                return None

    logger.error("Max retries reached.")
    return None


def parse_results(df: pd.DataFrame) -> pd.DataFrame:
    """Converting SPARQL-like bindings into plain values."""
    if df is None or df.empty:
        return pd.DataFrame()

    for col in df.columns:
        # Keeping the loop explicit for easier reading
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


def load_pointer(path="pointer.txt"):
    """Load the last processed birthdate and person URI from file."""
    if not os.path.exists(path):
        return None, None
    try:
        with open(path, "r") as f:
            content = f.read().strip()
        if not content:
            return None, None
        parts = content.split("|", 1)
        return parts[0], parts[1] if len(parts) > 1 else None
    except Exception:
        return None, None


def save_pointer(birthdate, person, path="pointer.txt"):
    """Save progress pointer atomically."""
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(f"{birthdate}|{person or ''}")
    os.replace(tmp, path)


def get_qid(uri: str) -> Optional[str]:
    """
    Extract QID from URIs like http://www.wikidata.org/entity/Q42, 'Q42' or 'wd:Q42'.
    """
    if not uri or not isinstance(uri, str):
        return None
    return uri.rsplit("/", 1)[-1]


def label_qid(qids: list, batch_size: int = 50, pause: float = 0.12) -> dict:
    """Fetching English labels for QIDs in batches."""
    # Building a unique list while keeping input order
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


# Running main fetch flow

def fetch_data(
    batch_size=BATCH_SIZE,
    year_bucket=YEAR_BUCKET,
    pointer_file="pointer.txt",
    out_csv="usa_wikipedia_notables.csv",
    start_year_forced=None,
    end_year_limit=2025,
):
    """Fetching labeled person data from Wikidata and saving to CSV."""
    last_date, last_id = load_pointer(pointer_file)

    # Determining the start year from pointer state
    if start_year_forced:
        year0 = start_year_forced
    elif last_date:
        dt = pd.to_datetime(last_date, utc=True, errors="coerce")
        year0 = (dt.year // year_bucket) * year_bucket if not pd.isna(dt) else 1701
    else:
        year0 = 1701

    batch_no = 0

    for start_year in range(year0, end_year_limit + 1, year_bucket):
        end_year = start_year + year_bucket - 1
        logger.info(f"Year bucket: {start_year}-{end_year}")

        while True:
            date_sql = (
                f'FILTER (?birthdate >= "{start_year}-01-01T00:00:00Z"^^xsd:dateTime && '
                f'?birthdate <= "{end_year}-12-31T23:59:59Z"^^xsd:dateTime)'
            )

            ptr_sql = ""
            if last_date and last_id:
                ptr_sql = (
                    f'FILTER((?birthdate > "{last_date}"^^xsd:dateTime) || '
                    f'(?birthdate = "{last_date}"^^xsd:dateTime && STR(?person) > "{last_id}"))'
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
                    {date_sql}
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
                    {ptr_sql}
                }}
                ORDER BY ?birthdate ?person
                LIMIT {batch_size}
            """

            df = query_data(query)
            if df is None:
                logger.error("Query failed. Saving pointer and stopping.")
                save_pointer(last_date, last_id, pointer_file)
                return
            if df.empty:
                break

            df = parse_results(df)
            last_date = df["birthdate"].iloc[-1]
            last_id = df["person"].iloc[-1]

            # Grouping rows by person and deduping occupations
            from collections import defaultdict

            grouped = defaultdict(lambda: {"birthdate": None, "birthplace": None, "gender": None, "englishPage": None, "germanPage": None, "occupations": set()})
            for _, row in df.iterrows():
                pid = row.get("person")
                if not pid:
                    continue
                g = grouped[pid]
                # Keeping first non-empty values in single-value fields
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

            # Building one aggregated row per person
            agg_rows = []
            for pid, vals in grouped.items():
                occ_list = sorted(list(vals["occupations"]))  # Keeping deterministic order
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
                save_pointer(last_date, last_id, pointer_file)
                break

            # Resolving labels for collected QIDs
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

            # Mapping occupation QIDs to labels
            occ_labels = []
            for occs in out_df.get("occupation", []):
                labels_list = []
                for o in (occs or []):
                    q = get_qid(o)
                    labels_list.append(labels.get(q))
                occ_labels.append(labels_list)
            out_df["occupationLabel"] = occ_labels
            out_df["genderLabel"] = [labels.get(get_qid(p)) for p in out_df.get("gender", [])]

            # Keeping only labeled fields and page links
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

            # Writing batch rows to CSV output
            write_header = not os.path.exists(out_csv)
            final.to_csv(out_csv, mode="a", index=False, header=write_header, encoding="utf-8")

            save_pointer(last_date, last_id, pointer_file)
            batch_no += 1
            logger.info(f"Saved batch {batch_no} ({len(df)} rows)")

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


# Keeping compatibility aliases used by other scripts.
query_wikidata = query_data
process_results = parse_results
qid_from_uri = get_qid
label_for_qid = label_qid
