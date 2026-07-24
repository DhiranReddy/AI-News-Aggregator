"""Tests for WebFetcher._parse_article's link/title guards."""

from bs4 import BeautifulSoup

from src.fetchers.web_fetcher import WebFetcher


def _fetcher() -> WebFetcher:
    return WebFetcher("Example Source", "https://example.com/")


def test_parse_article_raises_without_a_link():
    """An element with no per-article link must be dropped, not silently
    fall back to the source's homepage URL for every such element."""
    html = "<div class='card'><h2>A perfectly good headline</h2><p>Some text.</p></div>"
    element = BeautifulSoup(html, "html.parser").find("div")
    try:
        _fetcher()._parse_article(element)
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_parse_article_raises_on_short_title():
    html = '<article><h2>Tag</h2><a href="/tag">Tag</a></article>'
    element = BeautifulSoup(html, "html.parser").find("article")
    try:
        _fetcher()._parse_article(element)
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_parse_article_succeeds_with_real_title_and_link():
    html = """
    <article>
        <h2>A real headline about something interesting</h2>
        <a href="/articles/real-story">Read more</a>
        <p>A short description of the story.</p>
    </article>
    """
    element = BeautifulSoup(html, "html.parser").find("article")
    item = _fetcher()._parse_article(element)
    assert item.title == "A real headline about something interesting"
    assert item.url == "https://example.com/articles/real-story"
