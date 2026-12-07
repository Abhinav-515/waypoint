from waypoint.graph import graph, route_quality


def test_refund_routes_to_refund_path():
    result = graph.invoke({"request": "I want a refund", "amount": 49.99, "attempts": 0})
    assert result["intent"] == "refund"
    assert "Refund" in result["draft"]
    assert result["attempts"] == 2


def test_support_routes_to_support_path():
    result = graph.invoke({"request": "How do I reset my password?", "amount": 0.0, "attempts": 0})
    assert result["intent"] == "support"
    assert result["attempts"] == 0
    assert "support answer" in result["draft"]


def test_loop_stops_at_three_attempts():
    assert route_quality({"draft": "no reason", "attempts": 1}) == "retry"
    assert route_quality({"draft": "no reason", "attempts": 3}) == "done"
