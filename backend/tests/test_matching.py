import pytest

from app.services.matching import (
    CommentSpec,
    MatchMode,
    RuleSpec,
    SkipReason,
    TriggerType,
    evaluate,
    keyword_matches,
    normalize,
    render_dm,
    tokenize,
)

ACCOUNT = "17841400000000001"


def comment(text: str | None, commenter: str | None = "999", media: str = "m1") -> CommentSpec:
    return CommentSpec(ACCOUNT, media, "c1", commenter, text)


def kw_rule(*keywords: str, mode: MatchMode = MatchMode.WHOLE_WORD, enabled: bool = True) -> RuleSpec:
    return RuleSpec("m1", TriggerType.KEYWORD, mode, tuple(keywords), enabled)


class TestNormalize:
    def test_casefold_and_whitespace(self):
        assert normalize("  LiNk \n  PLEASE ") == "link please"

    def test_nfkc_fullwidth(self):
        assert normalize("ＬＩＮＫ") == "link"

    def test_german_casefold(self):
        assert normalize("STRASSE") == normalize("straße")

    def test_tokenize_punctuation_and_emoji(self):
        assert tokenize("Link!!! 🔥 please, price?") == ["link", "please", "price"]

    def test_telugu_combining_marks_stay_in_word(self):
        # "లింక్" contains vowel signs/virama (category M*) and must be a single token
        assert tokenize("లింక్ కావాలి") == ["లింక్", "కావాలి"]


class TestWholeWord:
    @pytest.mark.parametrize("text", ["link", "LINK", "Link please", "send me the link!", "#link", "link🔥"])
    def test_matches(self, text):
        assert keyword_matches(text, "LINK", MatchMode.WHOLE_WORD)

    @pytest.mark.parametrize("text", ["blink", "linked", "links", "unlink", "l i n k"])
    def test_does_not_match_substrings(self, text):
        assert not keyword_matches(text, "LINK", MatchMode.WHOLE_WORD)

    def test_multi_word_keyword(self):
        assert keyword_matches("pls send link now", "send link", MatchMode.WHOLE_WORD)
        assert not keyword_matches("send the link", "send link", MatchMode.WHOLE_WORD)

    def test_telugu_keyword(self):
        assert keyword_matches("దయచేసి లింక్ పంపండి", "లింక్", MatchMode.WHOLE_WORD)


class TestExactAndContains:
    def test_exact_ignores_case_and_punctuation(self):
        assert keyword_matches("Price?!", "price", MatchMode.EXACT)

    def test_exact_rejects_extra_words(self):
        assert not keyword_matches("price please", "price", MatchMode.EXACT)

    def test_contains_matches_substring(self):
        assert keyword_matches("BLINK", "link", MatchMode.CONTAINS)

    def test_empty_keyword_never_matches(self):
        for mode in MatchMode:
            assert not keyword_matches("anything", "  ", mode)
            assert not keyword_matches("anything", "!!!", mode)


class TestEvaluate:
    def test_keyword_match_returns_keyword(self):
        r = evaluate(kw_rule("LINK", "PRICE"), comment("what's the price?"))
        assert r.matched and r.keyword == "PRICE"

    def test_no_match(self):
        r = evaluate(kw_rule("LINK"), comment("nice reel"))
        assert not r.matched and r.reason is SkipReason.NO_KEYWORD_MATCH

    def test_disabled_rule(self):
        assert evaluate(kw_rule("LINK", enabled=False), comment("link")).reason is SkipReason.RULE_DISABLED

    def test_no_rule(self):
        assert evaluate(None, comment("link")).reason is SkipReason.NO_RULE

    def test_unknown_media(self):
        assert evaluate(kw_rule("LINK"), comment("link", media="other")).reason is SkipReason.MEDIA_MISMATCH

    def test_own_comment_is_skipped(self):
        r = evaluate(kw_rule("LINK"), comment("link", commenter=ACCOUNT))
        assert r.reason is SkipReason.SELF_COMMENT

    def test_any_comment_matches_everything_except_self(self):
        rule = RuleSpec("m1", TriggerType.ANY)
        assert evaluate(rule, comment("😍")).matched
        assert evaluate(rule, comment(None)).matched
        assert evaluate(rule, comment("hi", commenter=ACCOUNT)).reason is SkipReason.SELF_COMMENT

    def test_empty_text_for_keyword_rule(self):
        assert evaluate(kw_rule("LINK"), comment("   ")).reason is SkipReason.EMPTY_TEXT

    def test_no_keywords_configured(self):
        assert evaluate(kw_rule(), comment("link")).reason is SkipReason.NO_KEYWORDS_CONFIGURED


class TestRenderDm:
    def test_appends_link_with_label(self):
        assert render_dm("Thanks!", "https://x.co/a", "Product") == "Thanks!\n\nProduct: https://x.co/a"

    def test_does_not_duplicate_link(self):
        assert render_dm("Here: https://x.co/a", "https://x.co/a", None) == "Here: https://x.co/a"

    def test_no_link(self):
        assert render_dm("  hi  ", None, None) == "hi"
