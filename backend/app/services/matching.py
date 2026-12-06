"""Pure, deterministic comment-matching engine (no I/O, no ORM).

Semantics (see docs/architecture.md#rule-semantics):
- Text is Unicode NFKC-normalized, casefolded, trimmed and whitespace-collapsed.
- Tokens are maximal runs of letters (L*), combining marks (M*) and numbers (N*).
  Combining marks are part of words, so Telugu/Devanagari words are not split
  at vowel signs (Python's `\\w` would split them).
- exact      : the comment's token sequence equals the keyword's token sequence
               (ignores case, surrounding whitespace, punctuation and emoji).
- whole_word : the keyword's token sequence appears contiguously in the comment.
               "link" matches "Link please!" but NOT "blink".
- contains   : plain substring of the normalized text ("link" matches "blink").
- any        : every comment matches (still excludes self-comments / missing identity).
"""

import unicodedata
from dataclasses import dataclass, field
from enum import StrEnum

MAX_KEYWORDS = 20
MAX_KEYWORD_LENGTH = 100


class TriggerType(StrEnum):
    KEYWORD = "keyword"
    ANY = "any"


class MatchMode(StrEnum):
    EXACT = "exact"
    WHOLE_WORD = "whole_word"
    CONTAINS = "contains"


class SkipReason(StrEnum):
    RULE_DISABLED = "rule_disabled"
    NO_RULE = "no_active_rule"
    MEDIA_MISMATCH = "media_mismatch"
    SELF_COMMENT = "self_comment"
    EMPTY_TEXT = "empty_text"
    NO_KEYWORD_MATCH = "no_keyword_match"
    NO_KEYWORDS_CONFIGURED = "no_keywords_configured"


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(text.split())


def _is_word_char(ch: str) -> bool:
    return unicodedata.category(ch)[0] in ("L", "M", "N")


def tokenize(text: str) -> list[str]:
    """Split normalized text into word tokens."""
    tokens: list[str] = []
    current: list[str] = []
    for ch in normalize(text):
        if _is_word_char(ch):
            current.append(ch)
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tokens


def normalize_keyword(keyword: str) -> str:
    """Canonical stored form of a keyword (used for uniqueness + matching)."""
    return normalize(keyword)


def _contains_sequence(haystack: list[str], needle: list[str]) -> bool:
    n = len(needle)
    if n == 0 or n > len(haystack):
        return False
    return any(haystack[i : i + n] == needle for i in range(len(haystack) - n + 1))


def keyword_matches(comment_text: str, keyword: str, mode: MatchMode) -> bool:
    if mode is MatchMode.CONTAINS:
        kw = normalize(keyword)
        return bool(kw) and kw in normalize(comment_text)
    kw_tokens = tokenize(keyword)
    if not kw_tokens:
        return False
    comment_tokens = tokenize(comment_text)
    if mode is MatchMode.EXACT:
        return comment_tokens == kw_tokens
    return _contains_sequence(comment_tokens, kw_tokens)


@dataclass(frozen=True)
class RuleSpec:
    media_id: str
    trigger_type: TriggerType
    match_mode: MatchMode = MatchMode.WHOLE_WORD
    keywords: tuple[str, ...] = field(default_factory=tuple)
    enabled: bool = True


@dataclass(frozen=True)
class CommentSpec:
    account_ig_user_id: str
    media_id: str
    comment_id: str
    commenter_id: str | None
    text: str | None


@dataclass(frozen=True)
class MatchResult:
    matched: bool
    reason: SkipReason | None = None
    keyword: str | None = None

    @classmethod
    def skip(cls, reason: SkipReason) -> "MatchResult":
        return cls(matched=False, reason=reason)


def evaluate(rule: RuleSpec | None, comment: CommentSpec) -> MatchResult:
    """Decide whether a comment should trigger the rule. Never performs I/O."""
    if rule is None:
        return MatchResult.skip(SkipReason.NO_RULE)
    if not rule.enabled:
        return MatchResult.skip(SkipReason.RULE_DISABLED)
    if rule.media_id != comment.media_id:
        return MatchResult.skip(SkipReason.MEDIA_MISMATCH)
    # Our own replies arrive as comment webhooks too; never answer ourselves.
    if comment.commenter_id and comment.commenter_id == comment.account_ig_user_id:
        return MatchResult.skip(SkipReason.SELF_COMMENT)
    if rule.trigger_type is TriggerType.ANY:
        return MatchResult(matched=True)
    if not comment.text or not comment.text.strip():
        return MatchResult.skip(SkipReason.EMPTY_TEXT)
    if not rule.keywords:
        return MatchResult.skip(SkipReason.NO_KEYWORDS_CONFIGURED)
    for kw in rule.keywords:
        if keyword_matches(comment.text, kw, rule.match_mode):
            return MatchResult(matched=True, keyword=kw)
    return MatchResult.skip(SkipReason.NO_KEYWORD_MATCH)


def render_dm(message: str, link_url: str | None, link_label: str | None) -> str:
    """Compose the private reply text. Link is appended on its own line if not already present."""
    text = message.strip()
    if link_url and link_url not in text:
        label = (link_label or "").strip()
        text = f"{text}\n\n{label + ': ' if label else ''}{link_url}"
    return text
