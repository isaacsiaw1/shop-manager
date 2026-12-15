import os  # for reading environment variables and file paths
import sqlite3  # Python's built-in SQLite database library
import datetime  # date validation and report-period calculations
import calendar  # determine the final day of a selected month
from functools import wraps  # helps write decorators that keep the original function's name
from flask import (Flask, g, render_template, request, redirect, url_for,
                   session, flash, current_app)  # Flask tools: app, per-request storage, pages, form data, redirects, login session, messages
from werkzeug.security import generate_password_hash, check_password_hash  # safe password hashing and checking
import logic  # our business rules (sales, stock, report)
import notifier  # our SMS sender


def get_db():  # return the database connection for the current request
    if "db" not in g:  # no connection opened yet for this request
        g.db = sqlite3.connect(current_app.config["DATABASE"])  # open the database file
        g.db.row_factory = sqlite3.Row  # let us read columns by name, e.g. row["stock"]
    return g.db  # hand back the connection


def init_db(app):  # create tables and the first user if needed
    with sqlite3.connect(app.config["DATABASE"]) as db:  # open the database (auto-saves when the block ends)
        with open(os.path.join(os.path.dirname(__file__), "schema.sql")) as f:  # open schema.sql next to this file
            db.executescript(f.read())  # run all the CREATE TABLE statements
        migrations = (
            ("products", "cost", "REAL NOT NULL DEFAULT 0"),
            ("products", "other_expenses", "REAL NOT NULL DEFAULT 0"),
            ("products", "category", "TEXT NOT NULL DEFAULT 'General'"),
            ("products", "min_stock", "INTEGER NOT NULL DEFAULT 5"),
            ("products", "created_at", "TEXT NOT NULL DEFAULT ''"),
            ("products", "is_deleted", "INTEGER NOT NULL DEFAULT 0"),
            ("sale_items", "unit_cost", "REAL NOT NULL DEFAULT 0"),
            ("sale_items", "unit_other_expenses", "REAL NOT NULL DEFAULT 0"),
            ("sale_items", "unit_name", "TEXT NOT NULL DEFAULT ''"),
        )
        for table, col, definition in migrations:  # safely add newer columns to existing databases
            have = [r[1] for r in db.execute(f"PRAGMA table_info({table})")]  # names of the columns the table already has
            if col not in have:  # an older database file is missing this column
                db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")  # add it so old data keeps working
        # Older databases were created with products.name UNIQUE. That constraint
        # blocks recreating a soft-deleted product. Rebuild only that table, keeping
        # every product ID and all sale_items foreign-key references unchanged.
        unique_name_constraint = False
        for index in db.execute("PRAGMA index_list(products)").fetchall():
            if index[2]:
                cols = [r[2] for r in db.execute(f"PRAGMA index_info('{index[1]}')").fetchall()]
                if cols == ["name"]:
                    unique_name_constraint = True
                    break
        if unique_name_constraint:
            db.commit()  # PRAGMA foreign_keys can only be changed outside a transaction
            db.execute("PRAGMA foreign_keys = OFF")
            db.execute("""CREATE TABLE products_rebuild (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price REAL NOT NULL CHECK (price >= 0),
                cost REAL NOT NULL DEFAULT 0 CHECK (cost >= 0),
                other_expenses REAL NOT NULL DEFAULT 0 CHECK (other_expenses >= 0),
                stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
                category TEXT NOT NULL DEFAULT 'General',
                min_stock INTEGER NOT NULL DEFAULT 5 CHECK (min_stock >= 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                is_deleted INTEGER NOT NULL DEFAULT 0
            )""")
            db.execute("""INSERT INTO products_rebuild
                (id, name, price, cost, other_expenses, stock, category, min_stock, created_at, is_deleted)
                SELECT id, name, price, cost, other_expenses, stock, category, min_stock, created_at, is_deleted
                FROM products""")
            db.execute("DROP TABLE products")
            db.execute("ALTER TABLE products_rebuild RENAME TO products")
            db.commit()
            db.execute("PRAGMA foreign_keys = ON")
            violations = db.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise sqlite3.IntegrityError(f"Foreign-key validation failed during product migration: {violations}")
        db.execute("UPDATE products SET created_at = CURRENT_TIMESTAMP WHERE created_at = '' OR created_at IS NULL")
        # Preserve the product name currently associated with each historical sale line
        # before users begin renaming catalogue products.
        db.execute("""UPDATE sale_items
                      SET unit_name = (SELECT name FROM products WHERE products.id = sale_items.product_id)
                      WHERE unit_name = '' AND EXISTS
                      (SELECT 1 FROM products WHERE products.id = sale_items.product_id)""")
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:  # no users exist yet
            pw = os.environ.get("ADMIN_PASSWORD", "admin123")  # take the admin password from settings, or a default for demos
            db.execute("INSERT INTO users(username, password_hash) VALUES (?,?)",  # add the admin user
                       ("admin", generate_password_hash(pw)))  # store the hashed password, not the real one


def login_required(view):  # decorator that protects a page so only logged-in staff can open it
    @wraps(view)  # keep the original function's name and docs
    def wrapped(*a, **kw):  # runs instead of the page function
        if "user_id" not in session:  # nobody is logged in
            return redirect(url_for("login"))  # send them to the login page
        return view(*a, **kw)  # logged in, so run the real page
    return wrapped  # give back the protected version of the page


def create_app(db_path=None):  # build and configure the app (a function so tests can make fresh copies)
    app = Flask(__name__)  # create the Flask application
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-change-me")  # key used to sign the login cookie
    app.config["DATABASE"] = db_path or os.environ.get("DATABASE", "shop.db")  # which database file to use
    app.config["LOW_STOCK_LEVEL"] = int(os.environ.get("LOW_STOCK_LEVEL", "5"))  # stock at or below this counts as low
    app.config["TITHE_PERCENT"] = float(os.environ.get("TITHE_PERCENT", "10"))  # percentage of profit set aside as tithe
    init_db(app)  # make sure tables and the admin user exist

    @app.teardown_appcontext  # run this after every request
    def close_db(_):  # close the database connection if one was opened
        db = g.pop("db", None)  # remove the connection from request storage (None if absent)
        if db is not None:  # a connection was opened
            db.close()  # release it

    @app.route("/login", methods=["GET", "POST"])  # login page; GET shows the form, POST submits it
    def login():  # handle login
        if request.method == "POST":  # the form was submitted
            u = get_db().execute("SELECT * FROM users WHERE username=?",  # look the user up by name
                                 (request.form["username"],)).fetchone()  # name typed into the form
            if u and check_password_hash(u["password_hash"], request.form["password"]):  # user exists and password matches
                session["user_id"] = u["id"]  # remember who is logged in
                return redirect(url_for("products"))  # go to the products page
            flash("Wrong username or password.")  # show an error message
        return render_template("login.html")  # show the login form

    @app.route("/logout")  # logout address
    def logout():  # handle logout
        session.clear()  # forget the logged-in user
        return redirect(url_for("login"))  # return to the login page

    @app.route("/")  # home page lists products
    @login_required  # staff only
    def products():  # show products and stock
        rows = get_db().execute("SELECT * FROM products WHERE COALESCE(is_deleted, 0) = 0 ORDER BY name").fetchall()
        return render_template("products.html", products=rows)

    @app.route("/products/add", methods=["POST"])  # receives the add-product form
    @login_required  # staff only
    def add_product():  # add a new product
        try:  # the logic may reject bad input
            logic.add_product(get_db(), request.form.get("name", ""),
                              float(request.form.get("price", "")), int(request.form.get("stock", "")),
                              float(request.form.get("cost", "0") or 0),
                              float(request.form.get("other_expenses", "0") or 0),
                              request.form.get("category", "General"),
                              int(request.form.get("min_stock", "5") or 5))
        except ValueError as e:  # bad number or rule broken
            flash(str(e))  # show the problem to the user
        return redirect(url_for("products"))  # go back to the product list

    @app.route("/products/<int:pid>/edit", methods=["GET", "POST"])
    @login_required
    def edit_product(pid):
        db = get_db()
        product = db.execute("SELECT * FROM products WHERE id = ? AND COALESCE(is_deleted, 0) = 0", (pid,)).fetchone()
        if product is None:
            return "Product not found", 404
        if request.method == "POST":
            try:
                logic.update_product(
                    db,
                    pid,
                    request.form.get("name", ""),
                    float(request.form.get("price", "")),
                    float(request.form.get("cost", "")),
                    float(request.form.get("other_expenses", "") or 0),
                    request.form.get("category", product["category"]),
                    int(request.form.get("min_stock", product["min_stock"])),
                )
            except (ValueError, TypeError) as e:
                flash(str(e))
            else:
                flash("Product details updated. Changes apply to future sales; historical sales remain unchanged.")
                return redirect(url_for("products"))
            product = db.execute("SELECT * FROM products WHERE id = ? AND COALESCE(is_deleted, 0) = 0", (pid,)).fetchone()
        return render_template("edit_product.html", product=product)

    @app.route("/products/<int:pid>/view")
    @login_required
    def view_product(pid):
        product = get_db().execute("SELECT * FROM products WHERE id = ? AND COALESCE(is_deleted, 0) = 0", (pid,)).fetchone()
        if product is None:
            return "Product not found", 404
        return render_template("view_product.html", product=product)

    @app.route("/products/<int:pid>/delete", methods=["POST"])
    @login_required
    def delete_product(pid):
        db = get_db()
        product = db.execute("SELECT id, name FROM products WHERE id = ? AND COALESCE(is_deleted, 0) = 0", (pid,)).fetchone()
        if product is None:
            flash("Product not found.")
            return redirect(url_for("products"))
        # Soft-delete the catalogue entry. Historical sale lines retain their product
        # relationship and snapshots, so receipts and financial reports remain intact.
        db.execute("UPDATE products SET is_deleted = 1 WHERE id = ?", (pid,))
        db.commit()
        flash(f"Product '{product['name']}' deleted from active inventory. Historical sales have been preserved.")
        return redirect(url_for("products"))

    @app.route("/products/<int:pid>/restock", methods=["POST"])  # receives the restock form for product pid
    @login_required  # staff only
    def restock(pid):  # add stock to product pid
        try:  # the logic may reject bad input
            logic.restock(get_db(), pid, int(request.form["qty"]))  # add the quantity typed in the form
        except ValueError as e:  # bad number or rule broken
            flash(str(e))  # show the problem to the user
        return redirect(url_for("products"))  # go back to the product list

    @app.route("/sell", methods=["GET", "POST"])  # sale page; GET shows the form, POST records the sale
    @login_required  # staff only
    def sell():  # handle a sale
        db = get_db()  # open the database
        rows = db.execute("SELECT * FROM products WHERE stock > 0 AND COALESCE(is_deleted, 0) = 0 ORDER BY name").fetchall()  # only products that are in stock
        if request.method == "POST":  # the form was submitted
            items = []  # will hold (product id, quantity) pairs
            for p in rows:  # check the quantity box of each product
                raw = request.form.get(f"qty_{p['id']}", "0") or "0"  # text typed in the box (0 if missing or blank)
                try:  # convert the text to a whole number
                    items.append((p["id"], int(raw)))  # save the pair
                except ValueError:  # the text was not a whole number
                    flash("Quantities must be whole numbers.")  # show the problem
                    return redirect(url_for("sell"))  # reload the sale page
            try:  # the logic may reject the sale
                sale_id = logic.make_sale(db, session["user_id"], items)  # save the sale and reduce stock
            except ValueError as e:  # e.g. not enough stock
                flash(str(e))  # show the reason
                return redirect(url_for("sell"))  # reload the sale page
            sold = [pid for pid, q in items if q > 0]  # ids of products that were actually sold
            for p in logic.low_stock_among(db, sold, current_app.config["LOW_STOCK_LEVEL"]):  # sold products now at low stock
                notifier.send_sms(f"Low stock: {p['name']} has {p['stock']} left.")  # text the owner about each one
            return redirect(url_for("receipt", sale_id=sale_id))  # show the receipt
        return render_template("sell.html", products=rows)  # show the empty sale form

    @app.route("/sales/<int:sale_id>")  # receipt page for one sale
    @login_required  # staff only
    def receipt(sale_id):  # show a receipt
        db = get_db()  # open the database
        sale = db.execute("SELECT * FROM sales WHERE id=?", (sale_id,)).fetchone()  # find the sale
        if sale is None:  # no such sale
            return "Sale not found", 404  # reply with a "not found" error
        items = db.execute("""SELECT COALESCE(NULLIF(si.unit_name, ''), p.name) AS name,
                                     si.qty, si.unit_price
                              FROM sale_items si JOIN products p ON p.id = si.product_id
                              WHERE si.sale_id=?""", (sale_id,)).fetchall()  # historical product names and prices
        return render_template("receipt.html", sale=sale, items=items)  # show the receipt

    @app.route("/report")
    @login_required
    def report():
        """Show an automatically selected today, week, month, year or custom report."""
        db = get_db()
        today = datetime.date.today()
        today_text = today.isoformat()

        # Keep compatibility with previously shared /report?day=YYYY-MM-DD links.
        requested_period = request.args.get("period")
        legacy_day = request.args.get("day") if requested_period is None else None
        if legacy_day:
            try:
                selected_day = datetime.date.fromisoformat(legacy_day)
                if selected_day.isoformat() != legacy_day:
                    raise ValueError
            except (TypeError, ValueError):
                flash("Please select a valid report date. Today's report is shown instead.")
                requested_period = "today"
            else:
                requested_period = "custom"
                legacy_day = selected_day.isoformat()

        period = (requested_period or "today").strip().lower()
        if period not in {"today", "week", "month", "year", "custom"}:
            flash("Please select a valid report period. Today's report is shown instead.")
            period = "today"

        custom_start = request.args.get("start_date", "").strip()
        custom_end = request.args.get("end_date", "").strip()
        custom_pending = False

        if period == "today":
            start_date = end_date = today
            report_label = f"Today — {today.strftime('%d %b %Y')}"
        elif period == "week":
            start_date = today - datetime.timedelta(days=today.weekday())
            end_date = start_date + datetime.timedelta(days=6)
            report_label = (
                f"This week — {start_date.strftime('%d %b %Y')} to "
                f"{end_date.strftime('%d %b %Y')}"
            )
        elif period == "month":
            start_date = today.replace(day=1)
            end_date = today.replace(day=calendar.monthrange(today.year, today.month)[1])
            report_label = f"This month — {today.strftime('%B %Y')}"
        elif period == "year":
            start_date = today.replace(month=1, day=1)
            end_date = today.replace(month=12, day=31)
            report_label = f"This year — {today.year}"
        else:
            # A legacy single-day URL is treated as a one-day custom report.
            if legacy_day:
                custom_start = custom_end = legacy_day

            custom_pending = not (custom_start and custom_end)
            if not custom_pending:
                try:
                    start_date = datetime.date.fromisoformat(custom_start)
                    end_date = datetime.date.fromisoformat(custom_end)
                    if (start_date.isoformat() != custom_start or
                            end_date.isoformat() != custom_end):
                        raise ValueError
                    if start_date > end_date:
                        raise ValueError
                except (TypeError, ValueError):
                    flash("Enter a valid custom date range. The start date must not be after the end date.")
                    custom_pending = True
            if custom_pending:
                # Do not misleadingly show today's totals while the user is choosing
                # a custom range; show an empty report until both dates are selected.
                start_date = end_date = today
                report_label = "Choose a custom start and end date"
            else:
                report_label = (
                    f"Custom range — {start_date.strftime('%d %b %Y')} to "
                    f"{end_date.strftime('%d %b %Y')}"
                )

        if custom_pending:
            r = {
                "day": report_label, "count": 0, "total": 0.0, "cost": 0.0,
                "other_expenses": 0.0, "profit": 0.0,
                "tithe": 0.0, "tithe_percent": current_app.config["TITHE_PERCENT"],
                "items": [],
            }
        else:
            r = logic.daily_report(
                db,
                tithe_percent=current_app.config["TITHE_PERCENT"],
                start_date=start_date.isoformat(),
                end_date=end_date.isoformat(),
            )
            r["day"] = report_label

        return render_template(
            "report.html",
            r=r,
            selected_period=period,
            custom_start=custom_start,
            custom_end=custom_end,
            custom_pending=custom_pending,
        )

    return app  # give back the configured app


if __name__ == "__main__":  # true only when this file is run directly (python app.py)
    create_app().run(debug=True)  # start the development server with helpful error pages
