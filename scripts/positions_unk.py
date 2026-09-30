"""Expanding unknown positions into short Wikidata hierarchy context.

Keeping this pass lightweight is helping with review speed. The script is
reading people from a CSV, collecting their held positions, following a short
set of related properties, and writing one clear row per position.
"""

import os
import time
import argparse
import json
import pandas as pd
from collections import deque
from typing import Dict, Optional

from scripts.wiki_us import (
    query_data as query_wikidata,
    parse_results as process_results,
    get_qid as qid_from_uri,
    label_qid,
    logger,
    load_pointer,
    save_pointer,
    MAX_RETRIES,
    RETRY_DELAY,
)

# Setting local config
IN_CSV = "position_unknown.csv"
OUT_CSV = "positions.csv"
PTR_FILE = "pointer_positions_unk.txt"
CACHE_FILE = "position_cache.json"

MAX_DEPTH = 2

# Applying structural priority: P361 -> P749 -> P279
PART_OF = "P361"      # part_of
PARENT_OF = "P749"     # parent_organization
SUBCLASS = "P279"     # subclass_of
DIR_BY = "P2389"     # organization_directed_by_position

EDGE_CACHE: Dict[str, pd.DataFrame] = {}
LABEL_CACHE: Dict[str, str] = {}


def load_persons() -> list[str]:
    """Loading person URIs from input CSV."""
    df = pd.read_csv(IN_CSV)
    return df["person"].dropna().unique().tolist()


def query_positions(person_qid: str) -> list[str]:
    query = f"""
    PREFIX wd: <http://www.wikidata.org/entity/>
    PREFIX wdt: <http://www.wikidata.org/prop/direct/>

    SELECT ?position WHERE {{
      wd:{person_qid} wdt:P39 ?position .
    }}
    """
    for attempt in range(MAX_RETRIES):
        df = query_wikidata(query)
        if df is None:
            time.sleep(RETRY_DELAY * (2 ** attempt))
            continue
        
        if df.empty or "position" not in df.columns:
            return []
        
        df = process_results(df)
        if "position" not in df.columns:
            return []
        return [qid_from_uri(x) for x in df["position"].dropna()]
    return []


def query_edges(qids: list[str]) -> pd.DataFrame:
    """Fetch selected relationships for a batch of position QIDs."""
    values = " ".join(f"wd:{q}" for q in qids)

    query = f"""
    PREFIX wd: <http://www.wikidata.org/entity/>
    PREFIX wdt: <http://www.wikidata.org/prop/direct/>

    SELECT ?source ?prop ?target WHERE {{
      VALUES ?source {{ {values} }}
      VALUES ?prop {{ wdt:P361 wdt:P749 wdt:P279 wdt:P2389 }}
      ?source ?prop ?target .
    }}
    """

    for attempt in range(MAX_RETRIES):
        df = query_wikidata(query)
        if df is not None:
            return process_results(df)
        time.sleep(RETRY_DELAY * (2 ** attempt))

    return pd.DataFrame()


def get_edges(qid: str) -> pd.DataFrame:
    """Cached edges for one QID."""
    if qid in EDGE_CACHE:
        return EDGE_CACHE[qid]
    df = query_edges([qid])
    EDGE_CACHE[qid] = df if df is not None else pd.DataFrame()
    return EDGE_CACHE[qid]


def get_labels(qids: list[str]) -> Dict[str, str]:
    """Fetch labels with cache fallback to QID."""
    missing = [q for q in qids if q not in LABEL_CACHE]
    if missing:
        try:
            fetched = label_qid(missing)
            if isinstance(fetched, dict):
                LABEL_CACHE.update(fetched)
        except Exception:
            pass
    return {q: LABEL_CACHE.get(q, q) for q in qids}


def load_cache() -> Dict[str, dict]:
    """Load persistent position cache."""
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_cache(cache: Dict[str, dict]):
    """Save persistent position cache."""
    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


def fetch(max_depth: int = MAX_DEPTH):
    """Expand each person's positions with short hierarchy chains."""
    persons = load_persons()
    last_person, _ = load_pointer(PTR_FILE)

    pos_cache = load_cache()
    logger.info(f"Loaded position cache with {len(pos_cache)} entries")

    start_idx = 0
    if last_person:
        try:
            start_idx = persons.index(last_person)
        except ValueError:
            pass

    buffer = []
    cache_dirty = False

    for i in range(start_idx, len(persons)):
        person_uri = persons[i]
        person_qid = qid_from_uri(person_uri)

        logger.info(f"Processing {person_qid} ({i+1}/{len(persons)})")

        positions = query_positions(person_qid)
        
        if not positions:
            logger.info(f"No positions found, skipping")
            save_pointer(person_uri, None, PTR_FILE)
            continue

        for position_qid in positions:
            if position_qid in pos_cache:
                logger.info(f"{position_qid} (cached, skipping hierarchy lookup)")
                cached = pos_cache[position_qid]
                buffer.append({
                    "person": person_qid,
                    "position_qid": position_qid,
                    "position_label": cached.get("position_label"),
                    "part_of_chain": cached.get("part_of_chain"),
                    "parent_org_chain": cached.get("parent_org_chain"),
                    "subclass_chain": cached.get("subclass_chain"),
                    "organization_directed_by": cached.get("organization_directed_by"),
                })
                continue
            
            logger.info(f"{position_qid} (not cached, fetching hierarchy)")

            frontier = {position_qid}
            visited = {position_qid}
            all_qids = {position_qid}

            part_of_chain = []
            parent_org_chain = []
            subclass_chain = []
            directed_by = []
            has_path = False

            for depth in range(1, max_depth + 1):
                if not frontier:
                    break

                # Querying all frontier QIDs at this depth in one call
                df = query_edges(list(frontier))
                if df.empty:
                    break

                next_frontier = set()

                for _, row in df.iterrows():
                    src = qid_from_uri(row["source"])
                    tgt = qid_from_uri(row["target"])
                    prop = row["prop"].rsplit("/", 1)[-1]

                    if not tgt or tgt in visited:
                        continue

                    visited.add(tgt)
                    all_qids.add(tgt)

                    if prop == DIR_BY:
                        directed_by.append(tgt)
                        continue

                    if prop == PART_OF:
                        has_path = True
                        part_of_chain.append(tgt)
                        next_frontier.add(tgt)

                    elif prop == PARENT_OF and not has_path:
                        has_path = True
                        parent_org_chain.append(tgt)
                        next_frontier.add(tgt)

                    elif prop == SUBCLASS and not has_path:
                        subclass_chain.append(tgt)
                        next_frontier.add(tgt)

                frontier = next_frontier

            labels = get_labels(list(all_qids))

            result = {
                "person": person_qid,
                "position_qid": position_qid,
                "position_label": labels.get(position_qid, position_qid),
                "part_of_chain": " -> ".join(labels.get(q, q) or q for q in part_of_chain) if part_of_chain else None,
                "parent_org_chain": " -> ".join(labels.get(q, q) or q for q in parent_org_chain) if parent_org_chain else None,
                "subclass_chain": " -> ".join(labels.get(q, q) or q for q in subclass_chain) if subclass_chain else None,
                "organization_directed_by": ", ".join(labels.get(q, q) or q for q in directed_by) if directed_by else None,
            }
            buffer.append(result)

            pos_cache[position_qid] = {
                "position_label": result["position_label"],
                "part_of_chain": result["part_of_chain"],
                "parent_org_chain": result["parent_org_chain"],
                "subclass_chain": result["subclass_chain"],
                "organization_directed_by": result["organization_directed_by"],
            }
            cache_dirty = True

        if buffer:
            out_df = pd.DataFrame(buffer)
            write_header = not os.path.exists(OUT_CSV)
            out_df.to_csv(OUT_CSV, mode="a", index=False, header=write_header)
            buffer.clear()

        if cache_dirty and (i + 1) % 10 == 0:
            save_cache(pos_cache)
            logger.info(f"Saved position cache ({len(pos_cache)} unique positions)")
            cache_dirty = False

        save_pointer(person_uri, None, PTR_FILE)

    if cache_dirty:
        save_cache(pos_cache)
        logger.info(f"Final position cache saved ({len(pos_cache)} unique positions)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Expand position hierarchies for unknown positions.")
    parser.add_argument(
        "--max-depth",
        type=int,
        choices=[2, 3],
        default=MAX_DEPTH,
        help="Maximum hierarchy depth to traverse (2 or 3)."
    )
    args = parser.parse_args()

    fetch(max_depth=args.max_depth)
