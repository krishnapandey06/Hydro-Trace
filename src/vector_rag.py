from dataclasses import dataclass
import math
import os
import re
import numpy as np
import pandas as pd


# --------------------------------------------------
# PATH CONFIGURATION
# --------------------------------------------------

SCRIPT_DIR = os.path.dirname(
    os.path.abspath(__file__)
)

BASE_DIR = os.path.dirname(SCRIPT_DIR)

DATA_DIR = os.path.join(
    BASE_DIR,
    "data"
)

CSV_PATH = os.path.join(
    DATA_DIR,
    "INGRES_Step1_Cleaned_Dataset.csv"
)


@dataclass
class Document:
    """Lightweight document container compatible with retrieval callers."""

    page_content: str
    metadata: dict
    search_text: str = ""


_INDEX_CACHE = None


def _tokenize(text: str):
    """Extract lowercase alphanumeric tokens for TF-IDF indexing."""
    return re.findall(r"[a-z0-9]+", str(text).lower())


def _build_search_text(row) -> str:
    """Build searchable text from actual field values so template labels don't skew TF-IDF."""
    parts = [
        str(row["STATE"]),
        str(row["DISTRICT"]),
        str(row["ASSESSMENT_UNIT"]),
        str(row["Extraction_Category"]),
    ]

    stage = float(row["Stage_of_Ground_Water_Extraction_pct"])
    if stage >= 100:
        parts.append("very high groundwater extraction over exploited")
    elif stage >= 70:
        parts.append("high groundwater extraction semi critical")

    rainfall = float(row["Rainfall_mm"])
    if rainfall >= 2000:
        parts.append("very high rainfall heavy rain")
    elif rainfall >= 1200:
        parts.append("high rainfall")

    for col in ("Major_Quality_Parameters", "Other_Quality_Parameters"):
        val = str(row[col]).strip()
        if val and val.lower() not in {"none", "none reported", "nil", "nan", "[]"}:
            parts.append(f"groundwater quality problem issue {val}")

    return " ".join(parts)


def _build_documents(df: pd.DataFrame):
    """Create formatted groundwater profiles and metadata from the dataset."""
    documents = []

    for idx, row in df.iterrows():
        text_profile = (
            f"State: {row['STATE']}\n"
            f"District: {row['DISTRICT']}\n"
            f"Assessment Unit: "
            f"{row['ASSESSMENT_UNIT']}\n"
            f"Groundwater Status: "
            f"{row['Extraction_Category']} "
            f"(Stage of Extraction: "
            f"{row['Stage_of_Ground_Water_Extraction_pct']}%)\n"
            f"Annual Recharge: "
            f"{row['Annual_Ground_Water_Recharge_ham']} ham\n"
            f"Total Extraction: "
            f"{row['Total_Ground_Water_Extraction_ham']} ham "
            f"(Irrigation: "
            f"{row['Extraction_Irrigation_ham']} ham, "
            f"Domestic: "
            f"{row['Extraction_Domestic_ham']} ham, "
            f"Industrial: "
            f"{row['Extraction_Industrial_ham']} ham)\n"
            f"Major Quality Parameters: "
            f"{row['Major_Quality_Parameters']}\n"
            f"Other Quality Parameters: "
            f"{row['Other_Quality_Parameters']}\n"
            f"Rainfall: "
            f"{row['Rainfall_mm']} mm"
        )

        metadata = {
            "state": str(row["STATE"]).lower(),
            "district": str(row["DISTRICT"]).lower(),
            "category": str(row["Extraction_Category"]),
            "stage_pct": float(row["Stage_of_Ground_Water_Extraction_pct"]),
            "row_id": int(idx)
        }

        documents.append(
            Document(
                page_content=text_profile,
                metadata=metadata,
                search_text=_build_search_text(row)
            )
        )

    return documents


def build_vector_store():
    """Build and cache an in-memory TF-IDF retrieval index from the CSV dataset."""
    global _INDEX_CACHE

    if not os.path.exists(CSV_PATH):
        raise FileNotFoundError(f"Missing source file: {CSV_PATH}")

    df = pd.read_csv(CSV_PATH)
    documents = _build_documents(df)

    tokenized_docs = [_tokenize(doc.search_text or doc.page_content) for doc in documents]
    vocab = {}
    doc_freq = {}

    for tokens in tokenized_docs:
        for token in set(tokens):
            if token not in vocab:
                vocab[token] = len(vocab)
            doc_freq[token] = doc_freq.get(token, 0) + 1

    num_docs = len(documents)
    num_terms = len(vocab)
    idf = np.zeros(num_terms, dtype=np.float32)

    for token, idx in vocab.items():
        idf[idx] = math.log((1.0 + num_docs) / (1.0 + doc_freq[token])) + 1.0

    matrix = np.zeros((num_docs, num_terms), dtype=np.float32)
    for row_idx, tokens in enumerate(tokenized_docs):
        if not tokens:
            continue
        counts = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        doc_len = float(len(tokens))
        for token, count in counts.items():
            col_idx = vocab[token]
            matrix[row_idx, col_idx] = (count / doc_len) * idf[col_idx]

    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    matrix = matrix / norms

    _INDEX_CACHE = {
        "documents": documents,
        "vocab": vocab,
        "idf": idf,
        "matrix": matrix
    }

    return _INDEX_CACHE


def _get_index():
    """Return the cached TF-IDF index, building it lazily on first access."""
    if _INDEX_CACHE is None:
        return build_vector_store()
    return _INDEX_CACHE


def query_vector_store(
    query_text: str,
    top_k: int = 3
):
    """Return the top-k matching groundwater Document records for a query."""
    index = _get_index()
    documents = index["documents"]
    if not documents or top_k <= 0:
        return []

    tokens = _tokenize(query_text)
    if not tokens:
        return documents[:top_k]

    vocab = index["vocab"]
    idf = index["idf"]
    query_vec = np.zeros(len(vocab), dtype=np.float32)

    for token in tokens:
        if token in vocab:
            query_vec[vocab[token]] += idf[vocab[token]]

    query_norm = float(np.linalg.norm(query_vec))
    if query_norm == 0.0:
        return documents[:top_k]

    query_vec = query_vec / query_norm
    scores = index["matrix"] @ query_vec
    ranked = np.argsort(scores)[::-1]
    positive_indices = [int(i) for i in ranked if scores[i] > 0.0][:top_k]

    if positive_indices:
        return [documents[i] for i in positive_indices]

    return [documents[int(i)] for i in ranked[:top_k]]


if __name__ == "__main__":
    build_vector_store()

    test_queries = [
        "districts with very high groundwater extraction",
        "districts receiving very high rainfall",
        "districts with groundwater quality problems"
    ]

    for query in test_queries:
        print("\n==============================================")
        print("Semantic Search Query:")
        print(query)
        print("==============================================")

        results = query_vector_store(query, top_k=5)
        for i, doc in enumerate(results, 1):
            print(f"\n--- Result {i} ---")
            print(doc.page_content)
