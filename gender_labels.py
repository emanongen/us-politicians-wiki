import time
import requests
import pandas as pd
from typing import Iterable, Dict

WIKIDATA_ENTITY_API = "https://www.wikidata.org/w/api.php"
HEADERS = {"User-Agent": "wiki_project_labeler/1.0 (contact: you@example.com)"}


def extract_qid(val: object) -> str | None:
    if pd.isna(val):
        return None
    s = str(val).strip()
    if not s:
        return None
    # full URI -> last segment
    if "/" in s:
        s = s.rstrip("/").split("/")[-1]
    # keep only Q-prefixed ids
    if s.upper().startswith("Q") and s[1:].isdigit():
        return s.upper()
    return None


def chunks(it: Iterable, n: int):
    it = list(it)
    for i in range(0, len(it), n):
        yield it[i : i + n]


def fetch_labels_for_qids(qids: Iterable[str], lang: str = "en") -> Dict[str, str]:
    session = requests.Session()
    session.headers.update(HEADERS)
    labels = {}
    qid_list = [q for q in qids if q]
    for batch in chunks(qid_list, 50):
        params = {
            "action": "wbgetentities",
            "ids": "|".join(batch),
            "props": "labels",
            "languages": lang,
            "format": "json",
        }
        # simple retry
        for attempt in range(3):
            try:
                r = session.get(WIKIDATA_ENTITY_API, params=params, timeout=30)
                r.raise_for_status()
                data = r.json()
                entities = data.get("entities", {})
                for q in batch:
                    ent = entities.get(q, {})
                    lab = ent.get("labels", {}).get(lang, {}).get("value")
                    labels[q] = lab if lab is not None else ""
                break
            except Exception:
                if attempt < 2:
                    time.sleep(1 + attempt * 2)
                else:
                    for q in batch:
                        labels[q] = ""
    return labels


def main():
    df = pd.read_csv("gender_counts.csv", index_col=0)
    # if the index is unnamed and pandas created a column, try fallback
    if df.index.dtype == "object" and df.index.is_unique:
        gender_values = df.index.tolist()
        df = df.reset_index().rename(columns={df.index.name or "index": "gender"})
        # keep counts column as-is in df (now has a 'gender' column)
    else:
        # Reset so we have a column named 'gender' for clarity
        df = df.reset_index().rename(columns={df.columns[0]: "gender"})

    # ensure we have a 'gender' column
    if "gender" not in df.columns:
        df.rename(columns={df.columns[0]: "gender"}, inplace=True)

    # Extract QIDs
    df["gender_qid"] = df["gender"].apply(extract_qid)

    unique_qids = sorted({q for q in df["gender_qid"].unique() if q})
    labels = fetch_labels_for_qids(unique_qids, lang="en")

    df["genderLabel"] = df["gender_qid"].map(lambda q: labels.get(q, "") if q else "")
    # If gender column already contained textual labels (not QIDs), preserve them when label is empty
    df["genderLabel"] = df.apply(
        lambda r: r["gender"] if (not r["genderLabel"] and not r["gender_qid"]) else r["genderLabel"],
        axis=1,
    )

    out = "gender_counts_with_labels.csv"
    df.to_csv(out, index=False)
    print(f"Saved with labels to {out}")
    print(df[["gender", "gender_qid", "genderLabel"]].head(10))


if __name__ == "__main__":
    main()