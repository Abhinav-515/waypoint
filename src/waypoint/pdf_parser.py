import io

import pdfplumber
from google.genai import errors, types

from waypoint.config import MODEL_FAST
from waypoint.llm import _get_client
from waypoint.memory import add_document

CHART_PROMPT = (
    "This image is a chart from a business report. Give its title, the axis labels, "
    "and every data value as 'label: value'. Be exact and add nothing else."
)


def table_to_text(table):
    return "\n".join(" | ".join((cell or "").strip() for cell in row) for row in table)


def describe_image(png_bytes):
    """Ask Gemini vision to read a chart. Returns text, or a note if it fails."""
    try:
        res = _get_client().models.generate_content(
            model=MODEL_FAST,
            contents=[
                types.Part.from_bytes(data=png_bytes, mime_type="image/png"),
                CHART_PROMPT,
            ],
        )
        return (res.text or "").strip() or "Chart could not be read."
    except (errors.APIError, RuntimeError) as exc:
        return "Chart could not be read (" + type(exc).__name__ + ")."


def parse_pdf(path, describe=describe_image):
    """Return a list of {page, kind, text} pieces: text, table and chart."""
    pieces = []
    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pieces.append({"page": number, "kind": "text", "text": text})
            for table in page.extract_tables():
                pieces.append(
                    {"page": number, "kind": "table", "text": table_to_text(table)}
                )
            for img in page.images:
                box = (img["x0"], img["top"], img["x1"], img["bottom"])
                buf = io.BytesIO()
                page.crop(box).to_image(resolution=150).original.save(buf, format="PNG")
                pieces.append(
                    {"page": number, "kind": "chart", "text": describe(buf.getvalue())}
                )
    return pieces


def ingest_pdf(path, source, describe=describe_image):
    pieces = parse_pdf(path, describe)
    body = "\n\n".join(
        f"[{p['kind']} on page {p['page']}]\n{p['text']}" for p in pieces
    )
    return add_document(source, body, size=400)
