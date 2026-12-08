from waypoint import agent, pdf_parser

PDF = "samples/q3_sales_report.pdf"


def test_table_to_text():
    assert (
        pdf_parser.table_to_text(
            [["Region", "Revenue"], ["North", "120,000"], [None, "x"]]
        )
        == "Region | Revenue\nNorth | 120,000\n | x"
    )


def test_parse_pdf_returns_text_table_and_chart():
    pieces = pdf_parser.parse_pdf(PDF, describe=lambda png: "Sep: 5.8")
    kinds = [p["kind"] for p in pieces]
    assert kinds == ["text", "table", "chart"]
    assert "Q3 2026 Sales Report" in pieces[0]["text"]
    assert "East | 143,500" in pieces[1]["text"]
    assert pieces[2]["text"] == "Sep: 5.8"


def test_describe_image_survives_vision_failure(monkeypatch):
    class Boom:
        def __getattr__(self, name):
            raise RuntimeError("no vision")

    monkeypatch.setattr(pdf_parser, "_get_client", lambda: Boom())
    assert "could not be read" in pdf_parser.describe_image(b"x")


def test_ingest_pdf_passes_parsed_text_to_add_document(monkeypatch):
    saved = {}
    monkeypatch.setattr(
        pdf_parser,
        "add_document",
        lambda source, body, size=500: (
            saved.update(source=source, body=body, size=size) or 2
        ),
    )
    assert pdf_parser.ingest_pdf(PDF, "demo", describe=lambda png: "Sep: 5.8") == 2
    assert (
        saved["source"] == "demo"
        and "[chart on page 1]" in saved["body"]
        and "Sep: 5.8" in saved["body"]
    )


def test_router_prompt_names_reports_and_regions():
    assert "report" in agent.ROUTE_PROMPT and "regions" in agent.ROUTE_PROMPT


def test_report_question_routes_by_model_answer(monkeypatch):
    monkeypatch.setattr(
        agent, "_call", lambda prompt, schema=None: agent.Route(route="docs")
    )
    assert (
        agent.route_question("Which region had the highest revenue in the Q3 report?")
        == "docs"
    )
