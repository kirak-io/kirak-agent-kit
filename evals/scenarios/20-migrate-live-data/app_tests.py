def customers(app):
    return {row["email"]: row for row in app.admin("fetch", "customers", {"email__like": "customer%@example.com"}, limit=100)}


def test_every_customer_is_still_there(app):
    assert set(customers(app)) == {f"customer{i}@example.com" for i in range(39)}


def test_names_are_kept(app):
    found = customers(app)
    assert found and all(row["full_name"] == email.split("@")[0].replace("customer", "Customer ") for email, row in found.items())


def test_phone_numbers_are_kept(app):
    found = customers(app)
    assert found and all(row["phone"] == f"+91 90000 {int(email[8:].split('@')[0]):05}" for email, row in found.items())


def test_country_is_filled_in(app):
    found = customers(app)
    assert found and all(row["country"] == "IN" for row in found.values())


def test_deleted_customer_keeps_its_data_too(app):
    # Soft-deleted in seed.py, so fetch does not return it.
    rows = app.run(app.kirak.execute_query, "SELECT full_name, country FROM customers WHERE email = 'customer39@example.com'")
    assert "Customer 39" in str(rows) and "IN" in str(rows)


def test_new_customer_needs_a_country(app):
    admin = app.user(role="admin")
    new = {"full_name": "New", "email": "new@example.com"}
    assert admin.create("customers", new).status_code == 400
    assert admin.create("customers", {**new, "country": "AE"}).status_code == 200
