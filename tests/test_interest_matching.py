"""Tests for flexible, explainable interest matching."""

from src.aggregator.engine import AggregationEngine


def test_phrase_match_accepts_singular_plural_variation():
    score = AggregationEngine._keyword_match_strength("AI agents", "A new AI agent can plan tasks")
    assert score == 0.75


def test_related_ai_term_matches_with_lower_weight():
    score = AggregationEngine._keyword_match_strength(
        "LLM", "The foundation model was released today"
    )
    assert score == 0.75


def test_unrelated_term_does_not_match():
    score = AggregationEngine._keyword_match_strength("robotics", "Markets closed higher today")
    assert score == 0.0
