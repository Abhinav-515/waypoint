from google.genai import types

from waypoint.llm import _get_client

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768


def embed_texts(texts, task="RETRIEVAL_DOCUMENT"):
    """Return one 768-number vector per input text.
    Use task="RETRIEVAL_QUERY" for search questions."""
    if not texts:
        return []
    res = _get_client().models.embed_content(
        model=EMBED_MODEL,
        contents=list(texts),
        config=types.EmbedContentConfig(
            task_type=task, output_dimensionality=EMBED_DIM
        ),
    )
    return [e.values for e in res.embeddings]
