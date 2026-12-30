"""One cited page per procedure. Build the small, read-only index once per process."""
from pathlib import Path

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
PASSAGES = BODY.fit_transform([
    g["terms"] + " " + g[field] for g in GUIDES for field in ("action", "check", "follow")
])
VECTORS = normalize(SVD.fit_transform(PASSAGES))


def retrieve(query):
    query = query.strip().lower()
    words = (WORD_INDEX @ WORDS.transform([query]).T).toarray().ravel()
    chars = (CHAR_INDEX @ CHARS.transform([query]).T).toarray().ravel()
    lexical = 0.7 * words + 0.3 * chars
    vector = normalize(SVD.transform(BODY.transform([query])))
    semantic = (VECTORS @ vector.T).reshape(len(GUIDES), 3).max(axis=1)
    scores = 0.85 * lexical + 0.15 * semantic
    first, second = scores.argsort()[-2:][::-1]
    if ((len(query.split()) == 1 and (words > 0).sum() > 1) or lexical[first] < 0.13
            or scores[first] - scores[second] < 0.035):
        return next(g.copy() for g in GUIDES if g["id"] == "UNKNOWN")
    return GUIDES[first].copy()
