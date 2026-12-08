import pytest

from waypoint import sql_agent


def test_validate_accepts_select():
    assert (
        sql_agent.validate_sql("select name from customers;")
        == "select name from customers"
    )


@pytest.mark.parametrize(
    "bad",
    [
        "delete from orders",
        "update customers set name = 'x'",
        "select 1; drop table orders",
        "select * from customers -- hi",
        "select * from workflow_runs",
        "with x as (delete from orders returning *) select * from x",
    ],
)
def test_validate_rejects_unsafe_sql(bad):
    with pytest.raises(ValueError):
        sql_agent.validate_sql(bad)


def test_dry_run_catches_bad_column():
    with pytest.raises(Exception) as exc:
        sql_agent.dry_run("select nme from customers")
    assert "nme" in str(exc.value)


def test_schema_lists_only_allowed_tables():
    schema = sql_agent.get_schema()
    assert "customers(" in schema and "orders(" in schema
    assert "workflow_runs" not in schema and "entity_memory" not in schema


def test_correction_loop_recovers_from_sql_error(monkeypatch):
    seen = []

    def fake_generate(question, previous=None, error=None):
        seen.append((previous, error))
        return (
            "select nme from customers"
            if previous is None
            else "select count(*) from customers"
        )

    monkeypatch.setattr(sql_agent, "generate_sql", fake_generate)
    r = sql_agent.answer_question("how many customers?")
    assert r["ok"] is True
    assert len(r["attempts"]) == 2
    assert r["attempts"][0]["error"] is not None
    assert seen[1][0] == "select nme from customers" and "nme" in seen[1][1]
    assert r["rows"] == [(4,)]


def test_correction_loop_gives_up_after_max_tries(monkeypatch):
    monkeypatch.setattr(
        sql_agent,
        "generate_sql",
        lambda q, previous=None, error=None: "delete from orders",
    )
    r = sql_agent.answer_question("remove everything", max_tries=3)
    assert r["ok"] is False
    assert len(r["attempts"]) == 3
    assert r["rows"] == []
