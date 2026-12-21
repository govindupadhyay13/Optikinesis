from __future__ import annotations

from collections import defaultdict

# High-frequency English + assistive communication vocabulary (ordered roughly by frequency)
_COMMON_WORDS: tuple[str, ...] = (
    "the", "be", "to", "of", "and", "a", "in", "that", "have", "I",
    "it", "for", "not", "on", "with", "he", "as", "you", "do", "at",
    "this", "but", "his", "by", "from", "they", "we", "say", "her", "she",
    "or", "an", "will", "my", "one", "all", "would", "there", "their", "what",
    "so", "up", "out", "if", "about", "who", "get", "which", "go", "me",
    "when", "make", "can", "like", "time", "no", "just", "him", "know", "take",
    "people", "into", "year", "your", "good", "some", "could", "them", "see", "other",
    "than", "then", "now", "look", "only", "come", "its", "over", "think", "also",
    "back", "after", "use", "two", "how", "our", "work", "first", "well", "way",
    "even", "new", "want", "because", "any", "these", "give", "day", "most", "us",
    "am", "is", "are", "was", "were", "been", "being", "has", "had", "did",
    "does", "doing", "hello", "hi", "hey", "please", "thank", "thanks", "sorry", "yes",
    "okay", "ok", "help", "need", "water", "food", "tired", "pain", "comfortable", "cold",
    "hot", "warm", "sit", "stand", "sleep", "rest", "call", "message", "send", "read",
    "write", "open", "close", "start", "stop", "next", "previous", "home", "search", "find",
    "email", "phone", "family", "friend", "doctor", "nurse", "today", "tomorrow", "yesterday",
    "morning", "afternoon", "evening", "night", "here", "where", "why", "who", "what", "which",
    "application", "applications", "applicator", "applicators", "apply", "app", "apple",
    "computer", "screen", "keyboard", "mouse", "cursor", "scroll", "click", "type", "typing",
    "because", "before", "between", "both", "cannot", "change", "check", "choose", "clear",
    "continue", "could", "create", "done", "down", "during", "each", "easy", "enough",
    "every", "everything", "everyone", "feel", "feeling", "feelings", "fine", "great", "happy",
    "hard", "hear", "helping", "important", "include", "inside", "keep", "kind", "later",
    "learn", "leave", "left", "right", "let", "life", "little", "long", "love", "made",
    "many", "may", "maybe", "mean", "might", "minute", "minutes", "more", "move", "much",
    "must", "name", "near", "never", "nothing", "number", "often", "once", "only", "order",
    "outside", "own", "part", "person", "place", "play", "point", "possible", "problem",
    "put", "question", "quick", "quickly", "quiet", "really", "reason", "remember", "return",
    "room", "same", "save", "school", "seem", "several", "should", "show", "side", "since",
    "slow", "slowly", "small", "something", "sometimes", "soon", "speak", "still", "study",
    "such", "sure", "system", "talk", "tell", "thankful", "things", "though", "through",
    "together", "told", "took", "toward", "try", "trying", "turn", "under", "understand",
    "until", "very", "video", "voice", "wait", "waiting", "walk", "watch", "week", "while",
    "without", "word", "words", "world", "wrong", "young",
)

_NEXT_WORD_BIGRAMS: dict[str, tuple[str, ...]] = {
    "i": ("am", "need", "want", "have", "would", "feel", "think", "can"),
    "im": ("good", "tired", "fine", "ready", "here", "sorry"),
    "i'm": ("good", "tired", "fine", "ready", "here", "sorry"),
    "how": ("are", "is", "do", "to", "much", "long"),
    "are": ("you", "we", "they", "there"),
    "thank": ("you", "you!", "god", "everyone"),
    "thanks": ("for", "a", "so", "everyone"),
    "please": ("help", "wait", "call", "open", "send", "give"),
    "can": ("you", "i", "we", "someone"),
    "could": ("you", "i", "we"),
    "would": ("you", "like", "be"),
    "do": ("you", "not", "this", "it"),
    "want": ("to", "some", "water", "help"),
    "need": ("to", "help", "water", "some", "rest"),
    "good": ("morning", "afternoon", "evening", "night", "job"),
    "what": ("is", "are", "do", "time", "about"),
    "where": ("is", "are", "did"),
    "see": ("you", "it", "the"),
    "talk": ("to", "later", "soon"),
    "call": ("me", "my", "the"),
    "open": ("the", "this", "my"),
    "in": ("the", "a", "my", "this"),
    "on": ("the", "my", "this"),
    "to": ("the", "be", "do", "see", "get", "go"),
    "for": ("the", "you", "me", "a"),
    "my": ("name", "phone", "family", "computer", "head"),
    "the": ("best", "next", "first", "same", "computer"),
}

_DEFAULT_STARTERS: tuple[str, ...] = ("I", "Hello", "Please", "Thank", "Can", "How", "Yes", "No")


class WordPredictor:
    """Fast offline prefix completion and next-word prediction for assistive typing."""

    def __init__(self) -> None:
        self._words: list[str] = list(_COMMON_WORDS)
        self._word_freq: dict[str, int] = {
            w.lower(): len(_COMMON_WORDS) - i for i, w in enumerate(_COMMON_WORDS)
        }
        self._bigrams: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for prev, nexts in _NEXT_WORD_BIGRAMS.items():
            for idx, nxt in enumerate(nexts):
                self._bigrams[prev][nxt] = len(nexts) - idx

    def suggest(self, prefix: str, prev_word: str = "", limit: int = 4) -> list[str]:
        """Returns up to `limit` completions for `prefix`, or next-word predictions if `prefix` is empty."""
        clean_prefix = prefix.strip()
        if not clean_prefix:
            prev = prev_word.strip().lower()
            if prev and prev in self._bigrams:
                ranked = sorted(self._bigrams[prev].items(), key=lambda kv: -kv[1])
                return [w for w, _ in ranked[:limit]]
            return list(_DEFAULT_STARTERS[:limit])

        low = clean_prefix.lower()
        matches = [
            w for w in self._words
            if w.lower().startswith(low) and w.lower() != low
        ]
        # Deduplicate preserving case-insensitive order and sort by frequency then shortest length
        seen: set[str] = set()
        unique: list[str] = []
        for w in matches:
            wl = w.lower()
            if wl not in seen:
                seen.add(wl)
                unique.append(w)
        unique.sort(key=lambda w: (-self._word_freq.get(w.lower(), 0), len(w)))

        # Preserve capitalization if user started typing uppercase
        if clean_prefix[0].isupper():
            unique = [w[0].upper() + w[1:] if len(w) > 1 else w.upper() for w in unique]

        out = [clean_prefix] + unique[: max(0, limit - 1)]
        return out[:limit]

    def learn(self, word: str, prev_word: str = "") -> None:
        w = word.strip()
        if not w or len(w) < 2:
            return
        wl = w.lower()
        if wl not in self._word_freq:
            self._words.append(w)
        self._word_freq[wl] = self._word_freq.get(wl, 0) + 10
        pw = prev_word.strip().lower()
        if pw:
            self._bigrams[pw][w] += 5
