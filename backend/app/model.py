"""The reader's own small model. It trains from scratch in a few seconds, on an ordinary laptop,
from made-up messages in three languages and real shopping reviews.

It looks at short runs of letters as well as whole words, which copes with Hinglish,
where one word has many spellings. Two classifiers share the same features: one for the
reason and one for what the customer wants.
"""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_union

from .training import messages, real

# One correction from a manager counts as much as this many practice messages.
CORRECTION_WEIGHT = 5
REAL_WEIGHT = 5  # the same for a real review


class Model:
    def __init__(self, corrections: list[tuple[str, str]] = (), reviews=None):
        rows = messages()
        reviews = real() if reviews is None else reviews
        extra = [*reviews, *corrections]
        weight = [REAL_WEIGHT] * len(reviews) + [CORRECTION_WEIGHT] * len(corrections)
        text = [r[0].lower() for r in rows]
        self.features = make_union(
            TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True, max_features=40000),
            TfidfVectorizer(token_pattern=r"[^\s.,!?।]+", ngram_range=(1, 2), min_df=2, sublinear_tf=True),
        ).fit(text + [e[0].lower() for e in extra])
        fit = lambda t, y, w: LogisticRegression(alpha=1, max_iter=400).fit(self.features.transform(t), y, w)
        self.reason = fit(text + [e[0].lower() for e in extra], [r[1] for r in rows] + [e[1] for e in extra], np.array([1] * len(rows) + weight, float))
        self.wish = fit(text, [r[2] for r in rows], None)

    def read(self, text: str) -> dict:
        x = self.features.transform([text.lower()])
        p = self.reason.predict_proba(x)[0]
        wish = self.wish.predict(x)[0]
        return {"reason": str(self.reason.classes_[p.argmax()]), "sure": round(float(p.max()), 2), "wants": None if wish == "none" else str(wish), "by": "model"}
