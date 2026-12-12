"""Modular NLP mood classifier for the 9 supported StrangerSpace moods."""

from __future__ import annotations

import math
import re
from services.validation_service import ALLOWED_MOODS

_TOKEN_RE = re.compile(r"[a-z']+")

_MOOD_LEXICONS: dict[str, dict[str, float]] = {
    "Kindness": {
        "kind": 2.4, "kindness": 2.8, "gentle": 2.2, "care": 1.8, "caring": 2.2,
        "compassion": 2.6, "help": 1.4, "helped": 1.5, "warm": 1.6, "warmth": 2.1,
        "mercy": 2.0, "forgive": 2.2, "soft": 1.4, "comfort": 1.9, "held": 1.3,
        "thank": 1.7, "grateful": 1.8, "empathy": 2.4, "tender": 1.9,
    },
    "Happiness": {
        "happy": 2.6, "happiness": 2.8, "joy": 2.6, "joyful": 2.6, "smile": 2.3,
        "smiled": 2.2, "sunshine": 2.4, "sunny": 2.0, "bright": 1.7, "delight": 2.2,
        "wonderful": 2.0, "blessed": 1.8, "celebrate": 2.2, "cheer": 2.0, "glad": 1.9,
        "peaceful": 1.7, "bloom": 1.8, "morning": 1.1,
    },
    "Motivation": {
        "keep": 1.3, "going": 1.1, "strong": 2.0, "strength": 2.3, "resilient": 2.5,
        "courage": 2.4, "brave": 2.2, "achieve": 2.2, "goal": 2.0, "goals": 2.0,
        "dream": 1.8, "rise": 2.0, "overcome": 2.4, "progress": 2.3, "forward": 1.8,
        "effort": 1.9, "persist": 2.4, "proud": 1.9, "believe": 2.0, "capable": 2.2,
    },
    "Friendship": {
        "friend": 2.8, "friends": 2.8, "friendship": 3.0, "companion": 2.3,
        "together": 1.8, "laugh": 1.7, "text": 1.4, "call": 1.2, "checked": 1.5,
        "loyalty": 2.4, "belong": 2.0, "company": 1.8, "beside": 1.7, "bond": 2.2,
        "sit": 1.2, "listen": 1.6, "buddy": 2.3,
    },
    "Humour": {
        "funny": 2.8, "humour": 2.8, "humor": 2.8, "joke": 2.6, "hilarious": 2.7,
        "lol": 2.4, "haha": 2.5, "cat": 1.5, "ghost": 1.6, "taxes": 1.8,
        "awkward": 2.1, "waving": 1.9, "fiction": 1.6, "absurd": 2.0, "ridiculous": 2.1,
        "coffee": 1.1, "sleep": 1.0, "onion": 1.5, "oops": 2.1,
    },
    "Loneliness": {
        "lonely": 2.9, "loneliness": 3.0, "alone": 2.5, "isolated": 2.6,
        "empty": 2.0, "silence": 1.8, "quiet": 1.3, "invisible": 2.3, "unseen": 2.3,
        "nobody": 2.0, "miss": 1.6, "solitude": 2.5, "apart": 1.8, "ache": 2.0,
        "stranger": 1.2, "midnight": 1.3,
    },
    "Life Advice": {
        "advice": 2.8, "remember": 1.5, "breath": 2.0, "breathe": 2.1, "water": 1.7,
        "lesson": 2.4, "wisdom": 2.5, "choice": 2.1, "choices": 2.1, "learn": 1.9,
        "learned": 1.8, "patience": 2.2, "respect": 1.8, "boundaries": 2.4,
        "habit": 2.0, "rest": 1.7, "shoulders": 1.8, "path": 1.8, "future": 1.6,
    },
    "Unspoken Feelings": {
        "wish": 2.0, "unspoken": 2.8, "unsaid": 2.8, "quietly": 1.9, "secret": 2.1,
        "secretly": 2.3, "regret": 2.4, "sorry": 2.0, "heart": 1.7, "feel": 1.5,
        "feelings": 2.1, "confess": 2.5, "never": 1.3, "told": 1.8, "afraid": 1.9,
        "burden": 2.1, "miss": 1.7, "goodbye": 2.0,
    },
    "Random Thoughts": {
        "wonder": 2.3, "curious": 2.2, "weird": 2.2, "weirdly": 2.3, "strange": 2.2,
        "universe": 1.7, "moon": 1.9, "stars": 1.7, "rain": 1.7, "clouds": 1.9,
        "brain": 2.0, "shower": 2.1, "ceiling": 2.0, "question": 1.9, "suddenly": 1.8,
        "imagine": 2.0, "theory": 2.2, "why": 1.3,
    },
}

_BIGRAM_HINTS: dict[str, tuple[str, float]] = {
    "keep going": ("Motivation", 2.5),
    "don't give": ("Motivation", 2.4),
    "never told": ("Unspoken Feelings", 2.6),
    "wish i": ("Unspoken Feelings", 2.3),
    "proud of": ("Kindness", 1.8),
    "glass of": ("Life Advice", 1.9),
    "take a": ("Life Advice", 1.5),
    "good friend": ("Friendship", 2.6),
    "best friend": ("Friendship", 2.8),
    "so lonely": ("Loneliness", 2.9),
    "feel alone": ("Loneliness", 2.9),
    "isn't it": ("Random Thoughts", 2.0),
    "ever notice": ("Random Thoughts", 2.2),
}


def classify_mood(text: str, confidence_threshold: float = 0.35) -> dict:
    """
    Classify message text into one of ALLOWED_MOODS without mutating original text.
    Returns predicted_mood=None when top confidence is below confidence_threshold.
    """
    if not isinstance(text, str) or not text.strip():
        return {
            "predicted_mood": None,
            "confidence": 0.0,
            "scores": {m: 0.0 for m in ALLOWED_MOODS},
            "method": "local_nlp",
        }

    lowered = text.lower()
    tokens = _TOKEN_RE.findall(lowered)
    raw_scores: dict[str, float] = {mood: 0.15 for mood in ALLOWED_MOODS}

    for tok in tokens:
        for mood, lex in _MOOD_LEXICONS.items():
            if tok in lex:
                raw_scores[mood] += lex[tok]
            else:
                # Simple stem prefix match for words >= 5 chars
                for word, weight in lex.items():
                    if len(word) >= 5 and tok.startswith(word[:5]):
                        raw_scores[mood] += weight * 0.65
                        break

    for bigram, (mood, weight) in _BIGRAM_HINTS.items():
        if bigram in lowered:
            raw_scores[mood] += weight

    # Softmax normalization
    max_raw = max(raw_scores.values())
    exps = {m: math.exp(val - max_raw) for m, val in raw_scores.items()}
    total_exp = sum(exps.values()) or 1.0
    probs = {m: round(exps[m] / total_exp, 4) for m in ALLOWED_MOODS}

    best_mood = max(probs, key=lambda m: probs[m])
    best_conf = probs[best_mood]

    # Require at least some lexicon signal beyond uniform prior
    has_signal = max(raw_scores.values()) > 0.6
    predicted = best_mood if (has_signal and best_conf >= confidence_threshold) else None

    return {
        "predicted_mood": predicted,
        "confidence": round(best_conf, 4),
        "scores": probs,
        "method": "local_nlp",
    }
