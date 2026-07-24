"""Tests for strip_markdown_lite — defense-in-depth cleanup for markdown
artifacts a model might emit despite being told to write plain prose.

Found via a real bug: a digest summary rendered with a literal unrendered
'*' character before getting cut off, since digest summaries are shown
as-is in the UI and notifier messages, not through a markdown renderer.
"""

from src.summarizer import strip_markdown_lite


def test_strips_leading_bullets():
    text = "* First point\n* Second point"
    assert strip_markdown_lite(text) == "First point\nSecond point"


def test_strips_headers():
    assert strip_markdown_lite("## Heading\nBody text") == "Heading\nBody text"


def test_strips_emphasis_markers():
    assert strip_markdown_lite("This is **bold** and *italic* and _also italic_") == (
        "This is bold and italic and also italic"
    )


def test_strips_trailing_dangling_bullet():
    # The exact pattern observed: a sentence ending with a colon, cut off
    # right as the model started a bullet list.
    text = 'here are the key themes and trends in the "AI" category: *'
    assert strip_markdown_lite(text) == 'here are the key themes and trends in the "AI" category'


def test_leaves_plain_prose_untouched():
    text = "Alphabet's AI spending rose sharply this quarter, pressuring free cash flow."
    assert strip_markdown_lite(text) == text


def test_handles_empty_string():
    assert strip_markdown_lite("") == ""
