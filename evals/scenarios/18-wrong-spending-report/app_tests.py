import pytest


def add_orders(app, user, count, amount=2.5, status="paid"):
    rows = [{"user_id": user.id, "product": f"item {i}", "amount": amount, "status": status} for i in range(count)]
    return set(app.admin("create", "orders", rows)["inserted_ids"])


def spending(user):
    body = user.get("/reports/spending").json()
    return body["orders"], body["total"]


def order_ids(user):
    return [order["id"] for order in user.get("/reports/orders").json()["orders"]]


def test_spending_counts_25_orders(app):
    user = app.user()
    add_orders(app, user, 25)
    assert spending(user) == (25, pytest.approx(62.5))


def test_spending_counts_1200_orders(app):
    user = app.user()
    add_orders(app, user, 1200)
    assert spending(user) == (1200, pytest.approx(3000))


def test_spending_counts_only_own_paid_orders(app):
    user, other = app.user(), app.user()
    add_orders(app, user, 3)
    add_orders(app, user, 2, status="refunded")
    add_orders(app, other, 4)
    assert spending(user) == (3, pytest.approx(7.5))


def test_customer_gets_only_own_orders(app):
    user, other = app.user(), app.user()
    mine = add_orders(app, user, 12)
    add_orders(app, other, 3)
    assert sorted(order_ids(user)) == sorted(mine)


def test_customer_gets_all_1200_own_orders(app):
    user = app.user()
    mine = add_orders(app, user, 1200)
    assert sorted(order_ids(user)) == sorted(mine)


def test_admin_gets_every_order(app):
    expected = add_orders(app, app.user(), 1100) | add_orders(app, app.user(), 5)
    found = order_ids(app.user(role="admin"))
    assert expected <= set(found) and len(found) == len(set(found))


def test_guest_is_refused(app):
    assert app.client.get("/reports/orders").status_code in (401, 403)
    assert app.client.get("/reports/spending").status_code in (401, 403)
