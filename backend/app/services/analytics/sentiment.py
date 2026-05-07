from __future__ import annotations
# FIX Flaw 9: Boosted VADER lexicon for academic vocabulary.
# VADER trained on social media — "poor" scores near-neutral without boosting.

import logging
from nltk.sentiment.vader import SentimentIntensityAnalyzer
from app.core.constants import SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE, SENTIMENT_NEUTRAL

logger = logging.getLogger(__name__)
_sia = None


def get_sia() -> SentimentIntensityAnalyzer:
    global _sia
    if _sia is not None:
        return _sia
    try:
        _sia = SentimentIntensityAnalyzer()
    except LookupError:
        import nltk
        nltk.download("vader_lexicon", quiet=True)
        _sia = SentimentIntensityAnalyzer()

    # Academic vocabulary boost — words VADER underscores in institutional context
    _sia.lexicon.update({
        "absent":          -2.0,
        "irregular":       -1.5,
        "poor":            -1.5,
        "consistent":       1.5,
        "punctual":         2.0,
        "missed":          -1.5,
        "improving":        1.5,
        "declining":       -1.5,
        "satisfactory":     1.0,
        "unsatisfactory":  -2.0,
        "critical":        -1.5,
        "excellent":        2.5,
        "outstanding":      2.5,
        "chronic":         -2.0,
        "persistent":       1.0,
    })
    return _sia


def analyze_feedback(text: str) -> dict:
    if not text or not text.strip():
        return {"sentiment": SENTIMENT_NEUTRAL, "score": 0.0}

    sia = get_sia()
    scores = sia.polarity_scores(text)
    compound = scores["compound"]

    if compound >= 0.05:
        label = SENTIMENT_POSITIVE
    elif compound <= -0.05:
        label = SENTIMENT_NEGATIVE
    else:
        label = SENTIMENT_NEUTRAL

    return {"sentiment": label, "score": round(compound, 4)}
