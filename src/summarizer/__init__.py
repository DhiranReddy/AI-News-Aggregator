"""Shared constants for summarizer backends."""

# Category taxonomy offered to the LLM for article classification. Kept in
# one place so the three backends (OpenAI, HuggingFace, NVIDIA) can't drift
# out of sync with each other.
CATEGORIES = [
    "ai",
    "tech",
    "science",
    "business",
    "startups",
    "programming",
    "security",
    "research",
    "tutorials",
    "reviews",
    "policy",
    "culture",
    "finance",
    "gadgets",
    "apple",
    "cloud",
    "devops",
    "data_science",
    "blockchain",
    "space",
    "health",
]

CATEGORIES_PROMPT_LIST = "[" + ", ".join(CATEGORIES) + "]"

# Below this much combined content+summary text, there isn't enough real
# material to summarize — calling the model would just prompt it to invent
# detail to fill the requested line count, so backends skip the call entirely
# and fall back to the raw title/summary instead.
MIN_MATERIAL_LENGTH = 80
