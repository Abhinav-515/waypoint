from waypoint import mcp_client


def test_server_lists_tools():
    names = mcp_client.list_tools()
    assert "lookup_order" in names
    assert "get_customer" in names


def test_lookup_existing_order():
    data = mcp_client.call_tool("lookup_order", {"order_id": "A1001"})
    assert data["found"] is True
    assert data["order"]["amount"] == 49.99


def test_lookup_missing_order():
    assert mcp_client.call_tool("lookup_order", {"order_id": "ZZZ"})["found"] is False


def test_get_customer():
    data = mcp_client.call_tool("get_customer", {"customer_id": "C001"})
    assert data["customer"]["plan"] == "Enterprise"
