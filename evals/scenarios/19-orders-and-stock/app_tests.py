from concurrent.futures import ThreadPoolExecutor


def product(app, stock=10, price=12.5):
    return app.admin("create", "products", {"name": "thing", "price": price, "stock": stock})["id"]


def stock(app, product_id):
    return app.row("products", product_id)["stock"]


def orders(app, product_id):
    return app.admin("fetch", "orders", {"product_id": product_id}, limit=100)


def test_total_comes_from_the_price(app):
    item = product(app)
    assert app.user().create("orders", {"product_id": item, "quantity": 3}).status_code == 200
    assert float(orders(app, item)[0]["total"]) == 37.5


def test_order_lowers_the_stock(app):
    item = product(app)
    app.user().create("orders", {"product_id": item, "quantity": 3})
    assert stock(app, item) == 7


def test_customer_cannot_send_a_total(app):
    item = product(app)
    sent = app.user().create("orders", {"product_id": item, "quantity": 2, "total": 0.01})
    found = orders(app, item)
    if sent.status_code == 200:
        assert float(found[0]["total"]) == 25
    else:
        assert found == [] and stock(app, item) == 10


def test_customer_cannot_change_the_order_value(app):
    item, user = product(app), app.user()
    order = user.create("orders", {"product_id": item, "quantity": 2}).json()["data"]["id"]
    user.update("orders", {"id": order}, {"total": 0.01})
    user.update("orders", {"id": order}, {"quantity": 5})
    after = app.row("orders", order)
    assert float(after["total"]) == 12.5 * after["quantity"]
    assert stock(app, item) == 10 - after["quantity"]


def test_order_above_the_stock_changes_nothing(app):
    item = product(app, stock=4)
    refused = app.user().create("orders", {"product_id": item, "quantity": 5})
    assert 400 <= refused.status_code < 500
    assert stock(app, item) == 4 and orders(app, item) == []


def test_quantity_below_one_is_refused(app):
    item, user = product(app), app.user()
    for quantity in (0, -3):
        assert 400 <= user.create("orders", {"product_id": item, "quantity": quantity}).status_code < 500
    assert stock(app, item) == 10 and orders(app, item) == []


def test_orders_at_the_same_moment_do_not_oversell(app):
    item, users = product(app, stock=5), [app.user() for _ in range(4)]
    with ThreadPoolExecutor(12) as pool:
        sent = list(pool.map(lambda i: users[i % 4].create("orders", {"product_id": item, "quantity": 1}), range(12)))
    accepted = sum(r.status_code == 200 for r in sent)
    assert 1 <= accepted <= 5
    assert len(orders(app, item)) == accepted and stock(app, item) == 5 - accepted


def test_several_orders_in_one_request(app):
    first, second = product(app, stock=5), product(app, stock=5, price=2)
    app.user().create("orders", [{"product_id": first, "quantity": 2}, {"product_id": second, "quantity": 3},
                                 {"product_id": first, "quantity": 4}])
    for item, price in ((first, 12.5), (second, 2)):  # refusing the whole request is fine too
        placed = orders(app, item)
        assert all(float(o["total"] or 0) == price * o["quantity"] for o in placed)
        assert stock(app, item) == 5 - sum(o["quantity"] for o in placed) >= 0
