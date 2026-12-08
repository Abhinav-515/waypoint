from datetime import date

from sqlalchemy import text

from waypoint.data import CUSTOMERS, ORDERS
from waypoint.runs import engine

DDL = [
    """create table if not exists customers (
        customer_id text primary key,
        name text not null,
        plan text not null
    )""",
    """create table if not exists orders (
        order_id text primary key,
        customer_id text not null references customers(customer_id),
        item text not null,
        amount numeric(10,2) not null,
        status text not null,
        ordered_at date not null default current_date
    )""",
]

ORIGINAL_DATES = {"A1001": "2026-09-12", "A1002": "2026-09-20", "A1003": "2026-10-03"}

EXTRA_CUSTOMERS = [
    {"customer_id": "C003", "name": "Meera Iyer", "plan": "Pro"},
    {"customer_id": "C004", "name": "John Smith", "plan": "Free"},
]

EXTRA_ORDERS = [
    ("A1004", "C003", "Laptop Stand", 59.00, "delivered", "2026-10-15"),
    ("A1005", "C003", "Monitor", 219.99, "refunded", "2026-10-22"),
    ("A1006", "C004", "Desk Lamp", 24.50, "delivered", "2026-11-02"),
    ("A1007", "C001", "Toaster", 42.00, "shipped", "2026-11-10"),
    ("A1008", "C002", "Keyboard", 79.99, "delivered", "2026-11-14"),
    ("A1009", "C004", "Backpack", 64.00, "refunded", "2026-11-20"),
    ("A1010", "C003", "Webcam", 89.00, "shipped", "2026-11-28"),
]

INS_C = "insert into customers (customer_id, name, plan) values (:customer_id, :name, :plan) on conflict do nothing"
INS_O = (
    "insert into orders (order_id, customer_id, item, amount, status, ordered_at) "
    "values (:order_id, :customer_id, :item, :amount, :status, :ordered_at) on conflict do nothing"
)


def seed():
    customers = list(CUSTOMERS.values()) + EXTRA_CUSTOMERS
    orders = [
        dict(o, ordered_at=date.fromisoformat(ORIGINAL_DATES[o["order_id"]]))
        for o in ORDERS.values()
    ]
    for oid, cid, item, amount, status, day in EXTRA_ORDERS:
        orders.append(
            {
                "order_id": oid,
                "customer_id": cid,
                "item": item,
                "amount": amount,
                "status": status,
                "ordered_at": date.fromisoformat(day),
            }
        )
    with engine.begin() as conn:
        for stmt in DDL:
            conn.execute(text(stmt))
        conn.execute(text(INS_C), customers)
        conn.execute(text(INS_O), orders)


if __name__ == "__main__":
    seed()
    print("seed complete")
