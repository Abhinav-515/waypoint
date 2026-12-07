import json

from mcp.server.fastmcp import FastMCP

from waypoint.data import CUSTOMERS, ORDERS

mcp = FastMCP("waypoint-tools")


@mcp.tool()
def lookup_order(order_id: str) -> str:
    """Look up an order by id. Returns JSON: {"found": bool, "order": {...}}."""
    order = ORDERS.get(order_id.strip().upper())
    if order is None:
        return json.dumps({"found": False})
    return json.dumps({"found": True, "order": order})


@mcp.tool()
def get_customer(customer_id: str) -> str:
    """Look up a customer by id. Returns JSON: {"found": bool, "customer": {...}}."""
    customer = CUSTOMERS.get(customer_id.strip().upper())
    if customer is None:
        return json.dumps({"found": False})
    return json.dumps({"found": True, "customer": customer})


@mcp.resource("schema://orders")
def orders_schema() -> str:
    """Describes the fields of an order record."""
    return (
        "orders: order_id (str), customer_id (str), item (str), "
        "amount (float, USD), status (delivered | shipped | refunded)"
    )


if __name__ == "__main__":
    mcp.run()
