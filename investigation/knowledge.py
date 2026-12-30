"""One cited page per procedure. Build the small, read-only index once per process."""
import os
import sqlite3
from functools import lru_cache
from pathlib import Path
from threading import local

import numpy as np

from pypdf import PdfReader
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

PDF = Path(__file__).with_name("shopflow.pdf")


def pages():
    for number, page in enumerate(PdfReader(PDF).pages, 1):
        text = " ".join(page.extract_text().split())
        header, body = text.split(" SEARCH TERMS ")
        title, key = header.split("OPERATIONS GUIDE ")[1].rsplit(" ", 1)
        terms, body = body.split(" FIRST CHECK ")
        action, body = body.split(" VERIFY ")
        check, body = body.split(" FOLLOW UP ")
        follow, _ = body.split(" SIMULATED WORKLOAD ")
        yield dict(id=key, title=title, terms=terms, action=action, check=check,
                   follow=follow, source=f"ShopFlow operations guide · {key} · p. {number}")


GUIDES = list(pages())
TERMS = [guide["terms"] for guide in GUIDES]
WORDS = TfidfVectorizer(ngram_range=(1, 2))
CHARS = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
WORD_INDEX = WORDS.fit_transform(TERMS)
CHAR_INDEX = CHARS.fit_transform(TERMS)
# Learn local latent concepts from three passages per page, with their parent terms.
BODY = TfidfVectorizer(stop_words="english")
SVD = TruncatedSVD(n_components=8, random_state=42)
TEXTS = [
    g["terms"] + " " + g[field] for g in GUIDES for field in ("action", "check", "follow")
]
PASSAGES = BODY.fit_transform(TEXTS)
VECTORS = normalize(SVD.fit_transform(PASSAGES))


MODEL = os.getenv("TRACEMIND_MINILM_DIR", "").strip()
_threads = local()


@lru_cache(maxsize=1)
def neural_index():
    from sentence_transformers import SentenceTransformer

    encoder = SentenceTransformer(MODEL, device="cpu", local_files_only=True,
                                  trust_remote_code=False)
    return encoder, encoder.encode(TEXTS, normalize_embeddings=True)


def cosine(left, right):
    # Both document and query embeddings are L2-normalized.
    return float(np.frombuffer(left, dtype="<f4") @ np.frombuffer(right, dtype="<f4"))


def nearest(vectors, query):
    """Thread-local SQLite vector store. Exact scan over 18 passages."""
    if getattr(_threads, "vectors", None) is not vectors:
        db = sqlite3.connect(":memory:")
        db.create_function("cosine", 2, cosine, deterministic=True)
        db.execute("CREATE TABLE passage(page INTEGER, embedding BLOB)")
        db.executemany("INSERT INTO passage VALUES (?, ?)", [
            (i // 3, np.asarray(v, dtype="<f4").tobytes()) for i, v in enumerate(vectors)
        ])
        db.commit()
        db.execute("PRAGMA query_only = ON")
        _threads.db, _threads.vectors = db, vectors
    rows = _threads.db.execute(
        "SELECT page, MAX(cosine(embedding, ?)) FROM passage GROUP BY page ORDER BY page",
        (np.asarray(query, dtype="<f4").tobytes(),),
    )
    return np.array([score for _, score in rows])


def retrieve(query):
    query = query.strip().lower()
    words = (WORD_INDEX @ WORDS.transform([query]).T).toarray().ravel()
    chars = (CHAR_INDEX @ CHARS.transform([query]).T).toarray().ravel()
    lexical = 0.7 * words + 0.3 * chars
    body = BODY.transform([query])
    if body.nnz >= 2:
        passage_scores = (PASSAGES @ body.T).toarray().reshape(len(GUIDES), 3)
        lexical = np.maximum(lexical, passage_scores.max(axis=1))
    if MODEL:
        encoder, vectors = neural_index()
        semantic = nearest(vectors, encoder.encode([query], normalize_embeddings=True))
    else:
        semantic = nearest(VECTORS, normalize(SVD.transform(body)))
    scores = 0.85 * lexical + 0.15 * semantic
    first, second = scores.argsort()[-2:][::-1]
    if ((len(query.split()) == 1 and (words > 0).sum() > 1) or lexical[first] < 0.13
            or scores[first] - scores[second] < 0.035):
        return next(g.copy() for g in GUIDES if g["id"] == "UNKNOWN")
    return GUIDES[first].copy()
