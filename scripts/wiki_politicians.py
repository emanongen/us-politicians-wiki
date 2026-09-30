"""Fetching people with position statements and exporting position-focused rows.

Keeping this script focused is helping with downstream filtering. The logic is
querying people, grouping statements per person, resolving labels, and then
exploding position data so each row is easier to inspect.
"""

import os
import time
import pandas as pd
from collections import defaultdict
import json

# Reusing shared query and utility helpers
from scripts.wiki_us import (
    query_wikidata,
    process_results,
    label_for_qid,
    qid_from_uri,
    logger,z
    load_pointer,
    save_pointer,
    BATCH_SIZE,
    YEAR_BUCKET,
    MAX_RETRIES,
    RETRY_DELAY,
)


def explode_positions(df: pd.DataFrame) -> pd.DataFrame:
    """Expanding the positions JSON column into multiple rows."""
    def parse_pos(val):
        if not val:
            return []
        if isinstance(val, str):
            try:
                parsed = json.loads(val)
                return parsed if isinstance(parsed, list) else []
            except Exception:
                return []
        if isinstance(val, list):
            return val
        return []

    rows = []
    for _, row in df.iterrows():
        pos_list = parse_pos(row.get("positions"))
        if not pos_list:
            new = row.to_dict()
            new["position_label"] = None
            new["position_start"] = None
            new["position_end"] = None
            rows.append(new)
            continue

        for item in pos_list:
            label, start, end = None, None, None
            if isinstance(item, dict):
                label = item.get("label")
                start = item.get("start")
                end = item.get("end")
            elif isinstance(item, (list, tuple)):
                if len(item) >= 1:
                    label = item[0]
                if len(item) >= 2:
                    start = item[1]
                if len(item) >= 3:
                    end = item[2]
            else:
                label = str(item)

            new = row.to_dict()
            new["position_label"] = label
            new["position_start"] = start
            new["position_end"] = end
            rows.append(new)

    return pd.DataFrame(rows)


def fetch(
    batch_size: int = BATCH_SIZE,
    year_bucket: int = YEAR_BUCKET,
    pointer_file: str = "pointer_politicians.txt",
    out_csv: str = "politicians_data.csv",
    start_year_forced: int | None = None,
    end_year_limit: int = 2025,
):
    """Fetching Wikidata data for U.S. nationals and processing positions."""
    last_date, last_id = load_pointer(pointer_file)

    year0 = start_year_forced or (
        (pd.to_datetime(last_date, utc=True, errors="coerce").year // year_bucket) * year_bucket
        if last_date else 1701
    )

    for start_year in range(year0, end_year_limit + 1, year_bucket):
        end = start_year + year_bucket - 1
        logger.info(f"Fetching {start_year}-{end}")

        while True:
            pointer_filter = ""
            if last_date and last_id:
                pointer_filter = (
                    f'FILTER((?birthdate > "{last_date}"^^xsd:dateTime) || '
                    f'(?birthdate = "{last_date}"^^xsd:dateTime && STR(?person) > "{last_id}"))'
                )

            query = f"""
            PREFIX schema: <http://schema.org/>
            PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
            PREFIX wd: <http://www.wikidata.org/entity/>
            PREFIX wdt: <http://www.wikidata.org/prop/direct/>
            PREFIX p: <http://www.wikidata.org/prop/>
            PREFIX ps: <http://www.wikidata.org/prop/statement/>
            PREFIX pq: <http://www.wikidata.org/prop/qualifier/>

            SELECT ?person ?birthdate ?birthplace ?birthplaceCoord ?deathplace ?deathplaceCoord ?gender
                   ?position ?positionStart ?positionEnd
                   ?party ?partyStart ?partyEnd
                   ?education ?educationStart ?educationEnd
                   ?academicDegree ?ethnicGroup ?englishPage ?germanPage
            WHERE {{
              ?person wdt:P27 wd:Q30 .
              ?person wdt:P569 ?birthdate .
              FILTER (?birthdate >= "{start_year}-01-01T00:00:00Z"^^xsd:dateTime &&
                      ?birthdate <= "{end}-12-31T23:59:59Z"^^xsd:dateTime)
              {pointer_filter}

              OPTIONAL {{ ?person wdt:P19 ?birthplace . OPTIONAL {{ ?birthplace wdt:P625 ?birthplaceCoord . }} }}
              OPTIONAL {{ ?person wdt:P20 ?deathplace . OPTIONAL {{ ?deathplace wdt:P625 ?deathplaceCoord . }} }}
              OPTIONAL {{ ?person wdt:P21 ?gender . }}

              OPTIONAL {{
                ?person p:P39 ?posStmt .
                ?posStmt ps:P39 ?position .
                OPTIONAL {{ ?posStmt pq:P580 ?positionStart . }}
                OPTIONAL {{ ?posStmt pq:P582 ?positionEnd . }}
              }}

              OPTIONAL {{
                ?person p:P102 ?partyStmt .
                ?partyStmt ps:P102 ?party .
                OPTIONAL {{ ?partyStmt pq:P580 ?partyStart . }}
                OPTIONAL {{ ?partyStmt pq:P582 ?partyEnd . }}
              }}

              OPTIONAL {{
                ?person p:P69 ?eduStmt .
                ?eduStmt ps:P69 ?education .
                OPTIONAL {{ ?eduStmt pq:P580 ?educationStart . }}
                OPTIONAL {{ ?eduStmt pq:P582 ?educationEnd . }}
              }}

              OPTIONAL {{ ?person wdt:P512 ?academicDegree . }}
              OPTIONAL {{ ?person wdt:P172 ?ethnicGroup . }}

              ?englishPage schema:about ?person ;
                           schema:inLanguage "en" ;
                           schema:isPartOf <https://en.wikipedia.org/> .

              OPTIONAL {{
                ?germanPage schema:about ?person ;
                            schema:inLanguage "de" ;
                            schema:isPartOf <https://de.wikipedia.org/> .
              }}
            }}
            ORDER BY ?birthdate ?person
            LIMIT {batch_size}
            """

            df = None
            for attempt in range(MAX_RETRIES):
                df = query_wikidata(query)
                if df is not None:
                    break
                time.sleep(RETRY_DELAY * (2 ** attempt))

            if df is None or df.empty:
                save_pointer(last_date, last_id, pointer_file)
                break

            df = process_results(df)

            last_date = df["birthdate"].iloc[-1]
            last_id = df["person"].iloc[-1]

            # Grouping rows per person and collecting repeated statements
            grouped = defaultdict(lambda: defaultdict(list))
            for _, row in df.iterrows():
                pid = row.get("person")
                if not pid:
                    continue
                g = grouped[pid]
                # Keeping first values for single-value fields
                for col in ["birthdate", "gender", "englishPage", "germanPage", "birthplace", "birthplaceCoord", "deathplace", "deathplaceCoord"]:
                    if row.get(col) and not g.get(col):
                        g[col] = row.get(col)
                # Collecting multi-value statements
                if row.get("position"):
                    entry = (row.get("position"), row.get("positionStart"), row.get("positionEnd"))
                    if entry not in g["positions"]:
                        g["positions"].append(entry)
                if row.get("party"):
                    entry = (row.get("party"), row.get("partyStart"), row.get("partyEnd"))
                    if entry not in g["parties"]:
                        g["parties"].append(entry)
                if row.get("education"):
                    entry = (row.get("education"), row.get("educationStart"), row.get("educationEnd"))
                    if entry not in g["education"]:
                        g["education"].append(entry)
                if row.get("academicDegree") and row.get("academicDegree") not in g["academicDegree"]:
                    g["academicDegree"].append(row.get("academicDegree"))
                if row.get("ethnicGroup") and row.get("ethnicGroup") not in g["ethnicGroup"]:
                    g["ethnicGroup"].append(row.get("ethnicGroup"))

            agg_rows = []
            for pid, d in grouped.items():
                agg_rows.append({
                    "person": pid,
                    "birthdate": d.get("birthdate"),
                    "birthplace": d.get("birthplace"),
                    "birthplaceCoord": d.get("birthplaceCoord"),
                    "deathplace": d.get("deathplace"),
                    "deathplaceCoord": d.get("deathplaceCoord"),
                    "gender": d.get("gender"),
                    "positions": d.get("positions", []),
                    "parties": d.get("parties", []),
                    "education": d.get("education", []),
                    "academicDegree": d.get("academicDegree", []),
                    "ethnicGroup": d.get("ethnicGroup", []),
                    "englishPage": d.get("englishPage"),
                    "germanPage": d.get("germanPage"),
                })

            agg = pd.DataFrame(agg_rows)
            if agg.empty:
                save_pointer(last_date, last_id, pointer_file)
                if len(df) < batch_size:
                    break
                continue

            # Resolving labels for all QIDs seen in this batch
            all_qids = []
            for col in ["person", "birthplace", "deathplace", "gender"]:
                if col in agg.columns:
                    for v in agg[col].tolist():
                        q = qid_from_uri(v)
                        if q:
                            all_qids.append(q)
            for col in ["positions", "parties", "education"]:
                if col in agg.columns:
                    for cell in agg[col].tolist():
                        for entry in (cell or []):
                            qid = entry[0] if isinstance(entry, (list, tuple)) and entry else entry
                            q = qid_from_uri(qid)
                            if q:
                                all_qids.append(q)
            for col in ["academicDegree", "ethnicGroup"]:
                if col in agg.columns:
                    for cell in agg[col].tolist():
                        for qid in (cell or []):
                            q = qid_from_uri(qid)
                            if q:
                                all_qids.append(q)

            all_qids = list(dict.fromkeys(all_qids))
            labels = label_for_qid(all_qids) if all_qids else {}

            def _label_for(x):
                if not x:
                    return None
                q = qid_from_uri(x)
                return labels.get(q) if q else None

            # Building label JSON payloads and keeping original QIDs
            rows_out = []
            for _, row in agg.iterrows():
                out = row.to_dict()
                out["personLabel"] = _label_for(out.get("person"))
                out["birthplaceLabel"] = _label_for(out.get("birthplace"))
                out["deathplaceLabel"] = _label_for(out.get("deathplace"))
                out["genderLabel"] = _label_for(out.get("gender"))

                pos_labels = []
                for entry in out.get("positions") or []:
                    qid = entry[0] if isinstance(entry, (list, tuple)) and entry else entry
                    label = _label_for(qid)
                    start = entry[1] if isinstance(entry, (list, tuple)) and len(entry) > 1 else None
                    end = entry[2] if isinstance(entry, (list, tuple)) and len(entry) > 2 else None
                    pos_labels.append({"label": label, "start": start, "end": end})
                out["positionsLabelsJSON"] = json.dumps(pos_labels, ensure_ascii=False)
                out["positionsQIDs"] = out.get("positions")

                party_labels = []
                for entry in out.get("parties") or []:
                    qid = entry[0] if isinstance(entry, (list, tuple)) and entry else entry
                    label = _label_for(qid)
                    start = entry[1] if isinstance(entry, (list, tuple)) and len(entry) > 1 else None
                    end = entry[2] if isinstance(entry, (list, tuple)) and len(entry) > 2 else None
                    party_labels.append({"label": label, "start": start, "end": end})
                out["partiesLabelsJSON"] = json.dumps(party_labels, ensure_ascii=False)
                out["partiesQIDs"] = out.get("parties")

                edu_labels = []
                for entry in out.get("education") or []:
                    qid = entry[0] if isinstance(entry, (list, tuple)) and entry else entry
                    edu_labels.append(_label_for(qid))
                out["educationLabelsJSON"] = json.dumps(edu_labels, ensure_ascii=False)
                out["educationQIDs"] = out.get("education")

                out["academicDegreeLabelsJSON"] = json.dumps([_label_for(q) for q in (out.get("academicDegree") or [])], ensure_ascii=False)
                out["academicDegreeQIDs"] = out.get("academicDegree")
                out["ethnicGroupLabelsJSON"] = json.dumps([_label_for(q) for q in (out.get("ethnicGroup") or [])], ensure_ascii=False)
                out["ethnicGroupQIDs"] = out.get("ethnicGroup")

                rows_out.append(out)

            final = pd.DataFrame(rows_out)

            # Preparing positions labels before exploding rows
            final["positions"] = final["positionsLabelsJSON"].fillna("[]").astype(str)

            # Exploding positions into separate rows
            final = explode_positions(final)

            write_header = not os.path.exists(out_csv)
            with open(out_csv, "a", encoding="utf-8", newline="") as f:
                final.to_csv(f, index=False, header=write_header)

            # Saving pointer after each write for safer restarts.
            save_pointer(last_date, last_id, pointer_file)
            if len(df) < batch_size:
                break


if __name__ == "__main__":
    fetch()
