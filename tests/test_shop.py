import sqlite3  # to open the test database directly
import datetime
import pytest  # the testing framework
import logic  # business rules under test
import notifier  # SMS module under test
from app import create_app  # factory that builds a fresh app


@pytest.fixture  # a reusable setup step that pytest supplies to tests
def app(tmp_path):  # build an app that uses a throwaway database
    return create_app(str(tmp_path / "test.db"))  # database file in a temporary folder, deleted after the test


@pytest.fixture  # another reusable setup step
def db(app):  # give tests a direct database connection
    conn = sqlite3.connect(app.config["DATABASE"])  # open the same test database
    conn.row_factory = sqlite3.Row  # read columns by name
    yield conn  # hand the connection to the test
    conn.close()  # clean up after the test finishes


def test_sale_reduces_stock_and_totals(db):  # T1: a sale lowers stock and computes the total
    pid = logic.add_product(db, "Rice 5kg", 60.0, 10)  # add a product with 10 in stock
    sale_id = logic.make_sale(db, 1, [(pid, 3)])  # sell 3 of them
    assert db.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()[0] == 7  # stock should now be 7
    assert db.execute("SELECT total FROM sales WHERE id=?", (sale_id,)).fetchone()[0] == 180.0  # 3 x 60 = 180


def test_sale_rejected_when_stock_too_low(db):  # T2: overselling is refused
    pid = logic.add_product(db, "Soap", 5.0, 2)  # product with only 2 in stock
    with pytest.raises(ValueError):  # we expect an error
        logic.make_sale(db, 1, [(pid, 3)])  # try to sell 3
    assert db.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()[0] == 2  # stock must be unchanged


def test_duplicate_lines_cannot_oversell(db):  # T3: repeating a product row cannot bypass the stock check
    pid = logic.add_product(db, "Milk", 8.0, 3)  # product with 3 in stock
    with pytest.raises(ValueError):  # we expect an error
        logic.make_sale(db, 1, [(pid, 2), (pid, 2)])  # two lines of 2 = 4, more than 3


def test_duplicate_product_name_rejected(db):  # T4: product names must be unique
    logic.add_product(db, "Sugar", 10.0, 1)  # add the first "Sugar"
    with pytest.raises(ValueError):  # we expect an error
        logic.add_product(db, "Sugar", 11.0, 1)  # adding a second "Sugar" must fail


def test_product_details_can_be_updated_without_changing_stock(db):
    pid = logic.add_product(db, "Old name", 12.0, 15, cost=7.0, other_expenses=1.0)
    logic.update_product(db, pid, "New name", 16.0, 9.0, 1.5)
    product = db.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    assert product["name"] == "New name"
    assert product["price"] == 16.0
    assert product["cost"] == 9.0
    assert product["other_expenses"] == 1.5
    assert product["stock"] == 15


def test_product_edit_route_updates_name_and_prices_without_rewriting_receipt(app, db):
    pid = logic.add_product(db, "Original product", 10.0, 8, cost=6.0, other_expenses=1.0)
    sale_id = logic.make_sale(db, 1, [(pid, 1)])
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123"})

    edit_page = client.get(f"/products/{pid}/edit")
    assert edit_page.status_code == 200
    response = client.post(f"/products/{pid}/edit", data={
        "name": "Updated product", "cost": "7.50", "price": "13.00",
        "other_expenses": "0.75",
    })

    assert response.status_code == 302
    updated = db.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    assert (updated["name"], updated["cost"], updated["price"], updated["other_expenses"], updated["stock"]) == (
        "Updated product", 7.5, 13.0, 0.75, 7
    )
    receipt = client.get(f"/sales/{sale_id}")
    assert receipt.status_code == 200
    assert b"Original product" in receipt.data
    assert b"10.00" in receipt.data


def test_product_update_rejects_duplicate_name(db):
    first = logic.add_product(db, "Rice", 10.0, 5, cost=6.0)
    second = logic.add_product(db, "Beans", 12.0, 7, cost=8.0)
    with pytest.raises(ValueError, match="already exists"):
        logic.update_product(db, second, "Rice", 13.0, 9.0)
    assert db.execute("SELECT name FROM products WHERE id = ?", (second,)).fetchone()[0] == "Beans"


def test_product_update_preserves_historical_sale_values_and_name(db):
    pid = logic.add_product(db, "Original product", 10.0, 10, cost=6.0, other_expenses=1.0)
    logic.make_sale(db, 1, [(pid, 2)])
    logic.update_product(db, pid, "Renamed product", 20.0, 12.0, 3.0)
    report = logic.daily_report(db)
    assert report["total"] == 20.0
    assert report["cost"] == 12.0
    assert report["other_expenses"] == 2.0
    assert report["profit"] == 6.0
    assert report["items"][0]["name"] == "Original product"
    line = db.execute("SELECT unit_name, unit_price, unit_cost, unit_other_expenses FROM sale_items WHERE product_id = ?", (pid,)).fetchone()
    assert tuple(line) == ("Original product", 10.0, 6.0, 1.0)


def test_updated_price_and_cost_apply_to_future_sales_only(db):
    pid = logic.add_product(db, "Rice", 10.0, 10, cost=6.0)
    logic.make_sale(db, 1, [(pid, 1)])
    logic.update_product(db, pid, "Rice", 14.0, 8.0, 0.5)
    logic.make_sale(db, 1, [(pid, 1)])

    report = logic.daily_report(db)
    assert report["total"] == 24.0
    assert report["cost"] == 14.0
    assert report["other_expenses"] == 0.5
    assert report["profit"] == 9.5
    assert [item["name"] for item in report["items"]] == ["Rice"]
    assert report["items"][0]["amount"] == 24.0


def test_daily_report_counts_sales(db):  # T5: the report totals today's sales
    pid = logic.add_product(db, "Tomatoes", 2.0, 50)  # product with plenty of stock
    logic.make_sale(db, 1, [(pid, 5)])  # first sale: 5 x 2 = 10
    logic.make_sale(db, 1, [(pid, 5)])  # second sale: another 10
    r = logic.daily_report(db)  # build today's report
    assert r["count"] == 2 and r["total"] == 20.0  # two sales worth 20 in total


def test_report_route_filters_selected_date_and_lists_sale_dates(app, db):
    pid = logic.add_product(db, "Rice", 10.0, 10, cost=6.0, other_expenses=1.0)
    sale_id = logic.make_sale(db, 1, [(pid, 2)])
    logic.make_sale(db, 1, [(pid, 1)])  # a separate sale today must not affect the selected historical date
    report_day = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    db.execute("UPDATE sales SET created_at = ? WHERE id = ?", (report_day + " 10:30:00", sale_id))
    db.commit()

    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123"})
    response = client.get(f"/report?day={report_day}")

    assert response.status_code == 200
    assert datetime.date.fromisoformat(report_day).strftime("%d %b %Y").encode() in response.data
    assert b"GHS 20.00" in response.data  # only the two-unit historical sale
    assert b"GHS 12.00" in response.data  # historical cost of goods sold
    assert b"GHS 2.00" in response.data   # historical other expenses
    assert b"GHS 6.00" in response.data   # historical net product profit
    assert b"selected" in response.data

    today_response = client.get("/report")
    assert b"GHS 10.00" in today_response.data  # today's one-unit sale is reported separately


def test_report_route_supports_today_week_month_year_and_custom_periods(app):
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123"})

    for period in ("today", "week", "month", "year", "custom"):
        response = client.get("/report", query_string={
            "period": period,
            "start_date": datetime.date.today().isoformat() if period == "custom" else "",
            "end_date": datetime.date.today().isoformat() if period == "custom" else "",
        })
        assert response.status_code == 200
        assert f'value="{period}"'.encode() in response.data


def test_custom_report_range_includes_both_boundary_dates_and_excludes_outside(app, db):
    pid = logic.add_product(db, "Beans", 10.0, 20, cost=6.0, other_expenses=1.0)
    sale_before = logic.make_sale(db, 1, [(pid, 1)])
    sale_start = logic.make_sale(db, 1, [(pid, 2)])
    sale_end = logic.make_sale(db, 1, [(pid, 3)])
    sale_after = logic.make_sale(db, 1, [(pid, 1)])

    today = datetime.date.today()
    start = today - datetime.timedelta(days=2)
    end = today - datetime.timedelta(days=1)
    db.execute("UPDATE sales SET created_at = ? WHERE id = ?", ((start - datetime.timedelta(days=1)).isoformat(), sale_before))
    db.execute("UPDATE sales SET created_at = ? WHERE id = ?", (start.isoformat() + " 23:59:59", sale_start))
    db.execute("UPDATE sales SET created_at = ? WHERE id = ?", (end.isoformat() + " 00:00:00", sale_end))
    db.execute("UPDATE sales SET created_at = ? WHERE id = ?", ((end + datetime.timedelta(days=1)).isoformat(), sale_after))
    db.commit()

    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123"})
    response = client.get("/report", query_string={
        "period": "custom", "start_date": start.isoformat(), "end_date": end.isoformat(),
    })

    assert response.status_code == 200
    assert b"GHS 50.00" in response.data  # five units across the two selected days
    assert b"GHS 30.00" in response.data  # cost of goods sold
    assert b"GHS 5.00" in response.data   # other product expenses
    assert b"GHS 15.00" in response.data  # net product profit


def test_custom_report_rejects_end_date_before_start_date(app):
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123"})
    today = datetime.date.today()
    response = client.get("/report", query_string={
        "period": "custom",
        "start_date": (today + datetime.timedelta(days=1)).isoformat(),
        "end_date": today.isoformat(),
    })
    assert response.status_code == 200
    assert b"Enter a valid custom date range" in response.data
    assert b"Choose both custom dates" in response.data


def test_report_route_rejects_invalid_selected_date(app):
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123"})

    response = client.get("/report?day=not-a-date")

    assert response.status_code == 200
    assert b"Please select a valid report date" in response.data
    assert datetime.date.today().strftime("%d %b %Y").encode() in response.data


def test_login_required(app):  # T6: pages are protected
    assert app.test_client().get("/").status_code == 302  # not logged in, so we get redirected (302)


def test_full_sale_sends_low_stock_sms(app, db, monkeypatch):  # T7: selling down to low stock triggers an SMS
    sent = []  # collects messages instead of really sending them
    monkeypatch.setattr(notifier, "send_sms", lambda m: sent.append(m) or True)  # replace the real sender with a fake that records the text
    pid = logic.add_product(db, "Bread", 6.0, 6)  # 6 in stock; selling 3 leaves 3, which is at or below 5
    c = app.test_client()  # a fake browser
    c.post("/login", data={"username": "admin", "password": "admin123"})  # log in as the default admin
    resp = c.post("/sell", data={f"qty_{pid}": "3"})  # submit a sale of 3 loaves
    assert resp.status_code == 302  # success redirects to the receipt
    assert any("Bread" in m for m in sent)  # an alert mentioning Bread was "sent"


def test_sms_failure_does_not_crash(monkeypatch):  # T8: a network failure must not raise an error
    monkeypatch.setenv("AT_USERNAME", "sandbox")  # pretend SMS settings exist
    monkeypatch.setenv("AT_API_KEY", "x")  # fake key
    monkeypatch.setenv("ALERT_PHONE", "+233000000000")  # fake number
    import requests  # the library the notifier uses
    monkeypatch.setattr(requests, "post", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))  # make every web request raise "offline"
    assert notifier.send_sms("hello") is False  # the function should return False, not crash


def test_report_profit_and_tithe(db):  # T9: profit and 10% tithe are worked out correctly
    pid = logic.add_product(db, "Gari", 10.0, 20, cost=6.0)  # sells for 10, costs 6, so 4 profit per unit
    logic.make_sale(db, 1, [(pid, 5)])  # sell 5: revenue 50, cost 30
    r = logic.daily_report(db)  # build today's report with the default 10%
    assert (r["total"], r["cost"], r["profit"], r["tithe"]) == (50.0, 30.0, 20.0, 2.0)  # profit 20, tithe 2


def test_tithe_percent_is_configurable(db):  # T10: the percentage can be changed
    pid = logic.add_product(db, "Oil", 10.0, 20, cost=6.0)  # 4 profit per unit
    logic.make_sale(db, 1, [(pid, 5)])  # profit of 20
    assert logic.daily_report(db, tithe_percent=15)["tithe"] == 3.0  # 15% of 20 is 3


def test_no_tithe_when_selling_at_a_loss(db):  # T11: a loss never produces a negative tithe
    pid = logic.add_product(db, "Rice", 5.0, 10, cost=8.0)  # sells below cost
    logic.make_sale(db, 1, [(pid, 2)])  # revenue 10, cost 16, profit -6
    r = logic.daily_report(db)  # build today's report
    assert r["profit"] == -6.0 and r["tithe"] == 0.0  # loss is shown, tithe is zero


def test_later_cost_change_does_not_alter_old_profit(db):  # T12: cost is saved on each sale line
    pid = logic.add_product(db, "Beans", 10.0, 10, cost=6.0)  # 4 profit per unit
    logic.make_sale(db, 1, [(pid, 5)])  # profit of 20 recorded
    db.execute("UPDATE products SET cost = 100 WHERE id = ?", (pid,))  # the supplier price jumps later
    db.commit()  # save the change
    assert logic.daily_report(db)["profit"] == 20.0  # today's earlier profit must not change


def test_old_database_is_upgraded(tmp_path):  # T13: a database from before the cost column still works
    path = str(tmp_path / "old.db")  # location of the old-style database
    old = sqlite3.connect(path)  # create it
    old.executescript("""CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL);
        CREATE TABLE products (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, price REAL NOT NULL, stock INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE sales (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, total REAL NOT NULL, user_id INTEGER);
        CREATE TABLE sale_items (id INTEGER PRIMARY KEY AUTOINCREMENT, sale_id INTEGER NOT NULL, product_id INTEGER NOT NULL, qty INTEGER NOT NULL, unit_price REAL NOT NULL);
        INSERT INTO users(username, password_hash) VALUES ('legacy-user', 'hash');
        INSERT INTO products(name, price, stock) VALUES ('Legacy item', 10, 4);
        INSERT INTO sales(created_at, total, user_id) VALUES ('2026-12-14 10:00:00', 10, 1);
        INSERT INTO sale_items(sale_id, product_id, qty, unit_price) VALUES (1, 1, 1, 10);""")  # old database with existing rows and no new cost columns
    old.close()  # finish creating the old database
    create_app(path)  # starting the app should upgrade it
    cols = [r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(products)")]  # columns now in products
    assert "cost" in cols  # the cost column was added
    assert "other_expenses" in cols  # the optional product expense column was added
    line_cols = [r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(sale_items)")]
    assert "unit_cost" in line_cols  # the sale cost snapshot was added
    assert "unit_other_expenses" in line_cols  # the additional expense snapshot was added
    assert "unit_name" in line_cols  # historical product names are retained after catalogue renames
    check = sqlite3.connect(path)
    assert check.execute("SELECT other_expenses FROM products WHERE id = 1").fetchone()[0] == 0
    assert check.execute("SELECT unit_other_expenses FROM sale_items WHERE id = 1").fetchone()[0] == 0
    assert check.execute("SELECT unit_name FROM sale_items WHERE id = 1").fetchone()[0] == "Legacy item"
    assert check.execute("SELECT COUNT(*) FROM sale_items").fetchone()[0] == 1  # legacy sale row remains intact
    # The legacy UNIQUE(name) constraint must be removed so deleted products can be recreated.
    check.execute("UPDATE products SET is_deleted = 1 WHERE id = 1")
    check.execute("INSERT INTO products(name, price, stock) VALUES ('Legacy item', 12, 6)")
    assert check.execute("SELECT COUNT(*) FROM products WHERE name = 'Legacy item'").fetchone()[0] == 2
    assert check.execute("SELECT product_id FROM sale_items WHERE id = 1").fetchone()[0] == 1
    check.close()


def test_optional_other_expenses_are_included_in_profit_and_tithe(db):
    """Per-unit extra expenses reduce profit and tithe in the same report."""
    pid = logic.add_product(db, "Flour", 10.0, 20, cost=6.0, other_expenses=2.0)
    logic.make_sale(db, 1, [(pid, 5)])

    r = logic.daily_report(db)

    assert r["total"] == 50.0
    assert r["cost"] == 30.0
    assert r["other_expenses"] == 10.0
    assert r["profit"] == 10.0
    assert r["tithe"] == 1.0
    assert r["items"][0]["other_expenses"] == 10.0
    assert r["items"][0]["profit"] == 10.0


def test_other_expenses_are_snapshotted_when_sale_is_recorded(db):
    """Changing a product's expense later must not rewrite historic sale profit."""
    pid = logic.add_product(db, "Soap", 10.0, 10, cost=5.0, other_expenses=1.5)
    logic.make_sale(db, 1, [(pid, 2)])
    db.execute("UPDATE products SET other_expenses = 99 WHERE id = ?", (pid,))
    db.commit()

    r = logic.daily_report(db)

    assert r["other_expenses"] == 3.0
    assert r["profit"] == 7.0


def test_other_expenses_are_optional_and_default_to_zero(db):
    pid = logic.add_product(db, "Water", 3.0, 12, cost=1.5)
    product = db.execute("SELECT other_expenses FROM products WHERE id = ?", (pid,)).fetchone()
    assert product["other_expenses"] == 0.0


def test_negative_other_expenses_are_rejected(db):
    with pytest.raises(ValueError, match="cannot be negative"):
        logic.add_product(db, "Rice", 10.0, 10, cost=7.0, other_expenses=-0.5)


def test_product_inventory_fields_are_saved_and_updated(db):
    pid = logic.add_product(db, "Coffee", 25.0, 12, cost=15.0, category="Beverages", min_stock=4)
    product = db.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    assert product["category"] == "Beverages"
    assert product["min_stock"] == 4
    assert product["created_at"]

    logic.update_product(db, pid, "Coffee Large", 30.0, 18.0, 1.0, "Grocery", 6)
    product = db.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    assert (product["name"], product["category"], product["min_stock"]) == ("Coffee Large", "Grocery", 6)
    assert product["stock"] == 12


def test_product_with_historical_sales_can_be_soft_deleted(app, db):
    pid = logic.add_product(db, "Recorded item", 10.0, 5)
    logic.make_sale(db, 1, [(pid, 1)])
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123"})
    response = client.post(f"/products/{pid}/delete", follow_redirects=True)
    assert response.status_code == 200
    assert b"historical sales have been preserved" in response.data
    assert db.execute("SELECT is_deleted FROM products WHERE id = ?", (pid,)).fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM sale_items WHERE product_id = ?", (pid,)).fetchone()[0] == 1


def test_deleted_product_can_be_recreated_with_same_name(app, db):
    original_id = logic.add_product(db, "Reusable item", 10.0, 5)
    db.execute("UPDATE products SET is_deleted = 1 WHERE id = ?", (original_id,))
    db.commit()
    recreated_id = logic.add_product(db, "Reusable item", 14.0, 9, cost=8.0)
    assert recreated_id != original_id
    original = db.execute("SELECT * FROM products WHERE id = ?", (original_id,)).fetchone()
    recreated = db.execute("SELECT * FROM products WHERE id = ?", (recreated_id,)).fetchone()
    assert original["is_deleted"] == 1
    assert (recreated["is_deleted"], recreated["stock"], recreated["price"], recreated["cost"]) == (0, 9, 14.0, 8.0)


def test_product_without_sales_can_be_deleted(app, db):
    pid = logic.add_product(db, "Unused item", 10.0, 5)
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123"})
    response = client.post(f"/products/{pid}/delete")
    assert response.status_code == 302
    assert db.execute("SELECT is_deleted FROM products WHERE id = ?", (pid,)).fetchone()[0] == 1
