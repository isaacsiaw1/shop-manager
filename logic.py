"""Business rules, kept separate from Flask so they are easy to test."""  # module description
import datetime  # standard library module for dates and times
import math  # validate that entered monetary values are finite numbers


def now():  # helper that returns the current time as text
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # format as "2026-12-13 14:30:00"


def add_product(db, name, price, stock, cost=0.0, other_expenses=0.0, category="General", min_stock=5):  # create a new product in the database
    name = name.strip()  # remove spaces at the start and end of the name
    if not name:  # an empty name is not allowed
        raise ValueError("Product name is required.")  # signal the error to the caller
    if price < 0 or stock < 0 or cost < 0 or other_expenses < 0 or min_stock < 0:
        raise ValueError("Prices, expenses, stock and minimum stock cannot be negative.")
    category = (category or "General").strip() or "General"
    duplicate = db.execute(
        "SELECT id FROM products WHERE lower(trim(name)) = lower(trim(?)) AND COALESCE(is_deleted, 0) = 0",
        (name,)
    ).fetchone()
    if duplicate:
        raise ValueError(f"An active product named '{name}' already exists.")
    cur = db.execute("""INSERT INTO products
        (name, price, cost, other_expenses, stock, category, min_stock)
        VALUES (?,?,?,?,?,?,?)""",
        (name, price, cost, other_expenses, stock, category, min_stock))
    db.commit()  # save the change permanently
    return cur.lastrowid  # return the id of the new product


def update_product(db, product_id, name, price, cost, other_expenses=0.0, category=None, min_stock=None):
    """Update a catalogue product without changing its stock or past sales."""
    name = name.strip()
    if not name:
        raise ValueError("Product name is required.")
    amounts = (price, cost, other_expenses)
    if any(not isinstance(value, (int, float)) or not math.isfinite(value)
           for value in amounts):
        raise ValueError("Cost, selling price and other expenses must be valid numbers.")
    if price < 0 or cost < 0 or other_expenses < 0:
        raise ValueError("Selling price, cost and other expenses cannot be negative.")
    existing = db.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
    if existing is None:
        raise ValueError("Product not found.")
    duplicate = db.execute("SELECT id FROM products WHERE lower(trim(name)) = lower(trim(?)) AND id <> ? AND COALESCE(is_deleted, 0) = 0", (name, product_id)).fetchone()
    if duplicate:
        raise ValueError(f"Product '{name}' already exists.")
    current = db.execute("SELECT category, min_stock FROM products WHERE id = ?", (product_id,)).fetchone()
    category = (category if category is not None else current["category"]) or "General"
    category = category.strip() or "General"
    min_stock = int(min_stock if min_stock is not None else current["min_stock"])
    if min_stock < 0:
        raise ValueError("Minimum stock level cannot be negative.")
    db.execute("""UPDATE products
                  SET name = ?, price = ?, cost = ?, other_expenses = ?, category = ?, min_stock = ?
                  WHERE id = ?""",
               (name, float(price), float(cost), float(other_expenses), category, min_stock, product_id))
    db.commit()


def restock(db, product_id, qty):  # add more units to an existing product
    if qty <= 0:  # restocking zero or negative units is invalid
        raise ValueError("Restock quantity must be positive.")  # signal the error to the caller
    db.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (qty, product_id))  # increase stock by qty
    db.commit()  # save the change permanently


def make_sale(db, user_id, items):  # record a sale; items is a list of (product_id, qty)
    """items: iterable of (product_id, qty). Returns the new sale id."""  # short description of inputs and output
    wanted = {}  # dictionary mapping product id to total quantity requested
    for pid, qty in items:  # go through each requested line
        pid, qty = int(pid), int(qty)  # make sure both values are whole numbers
        if qty > 0:  # ignore lines where nothing was requested
            wanted[pid] = wanted.get(pid, 0) + qty  # add to any earlier line for the same product (stops overselling by repeating a row)
    if not wanted:  # nothing was selected at all
        raise ValueError("Select at least one item.")  # signal the error to the caller
    rows, total = [], 0.0  # rows holds (product, qty) pairs; total is the running amount
    for pid, qty in wanted.items():  # check every requested product
        p = db.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()  # look the product up
        if p is None:  # no product with that id
            raise ValueError("Unknown product.")  # signal the error to the caller
        if p["stock"] < qty:  # not enough units on the shelf
            raise ValueError(f"Not enough stock for {p['name']} (only {p['stock']} left).")  # tell the user which product and how many remain
        rows.append((p, qty))  # remember this line for saving later
        total += p["price"] * qty  # add the line cost to the total
    cur = db.execute("INSERT INTO sales(created_at, total, user_id) VALUES (?,?,?)",  # create the sale record
                     (now(), round(total, 2), user_id))  # current time, total rounded to 2 decimals, and the staff member
    sale_id = cur.lastrowid  # id of the sale just created
    for p, qty in rows:  # save each line of the sale
        db.execute("""INSERT INTO sale_items
                      (sale_id, product_id, qty, unit_price, unit_cost, unit_other_expenses, unit_name)
                      VALUES (?,?,?,?,?,?,?)""",
                   (sale_id, p["id"], qty, p["price"], p["cost"], p["other_expenses"], p["name"]))
        db.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (qty, p["id"]))  # reduce stock by the quantity sold
    db.commit()  # save the sale, its lines and the stock changes together
    return sale_id  # give the caller the receipt number


def low_stock_among(db, product_ids, level):  # find which of the given products are at or below the low-stock level
    if not product_ids:  # nothing to check
        return []  # return an empty list
    marks = ",".join("?" * len(product_ids))  # build "?,?,?" with one placeholder per id
    return db.execute(  # run the query and return all matching rows
        f"SELECT * FROM products WHERE id IN ({marks}) AND stock <= COALESCE(min_stock, ?) ORDER BY stock",
        (*product_ids, level)).fetchall()  # fill the placeholders with the ids followed by the level


def daily_report(db, day=None, tithe_percent=10.0, start_date=None, end_date=None):
    """Summarise sales for one day or an inclusive date range.

    ``day`` remains supported for compatibility with older callers and tests.
    Date boundaries are applied to the stored ISO-formatted created_at values.
    """
    if start_date is None and end_date is None:
        selected_day = day or datetime.date.today().isoformat()
        start_date = end_date = selected_day
    elif start_date is None:
        start_date = end_date
    elif end_date is None:
        end_date = start_date

    try:
        start = datetime.date.fromisoformat(start_date)
        end = datetime.date.fromisoformat(end_date)
    except (TypeError, ValueError):
        raise ValueError("Report dates must be valid ISO dates.")
    if start.isoformat() != start_date or end.isoformat() != end_date:
        raise ValueError("Report dates must be valid ISO dates.")
    if start > end:
        raise ValueError("The report start date cannot be after the end date.")

    # All supported stored timestamps use an ISO date prefix. Comparing that
    # prefix includes every time on both boundary dates, including legacy rows
    # that stored only YYYY-MM-DD rather than a full timestamp.
    date_filter = "substr(created_at, 1, 10) >= ? AND substr(created_at, 1, 10) <= ?"
    params = (start.isoformat(), end.isoformat())

    s = db.execute(
        f"SELECT COUNT(*) n, COALESCE(SUM(total),0) t FROM sales WHERE {date_filter}",
        params,
    ).fetchone()
    c = db.execute(
        """SELECT COALESCE(SUM(si.qty * si.unit_cost), 0) FROM sale_items si
           JOIN sales s ON s.id = si.sale_id
           WHERE substr(s.created_at, 1, 10) >= ? AND substr(s.created_at, 1, 10) <= ?""", params
    ).fetchone()[0]
    other = db.execute(
        """SELECT COALESCE(SUM(si.qty * si.unit_other_expenses), 0) FROM sale_items si
           JOIN sales s ON s.id = si.sale_id
           WHERE substr(s.created_at, 1, 10) >= ? AND substr(s.created_at, 1, 10) <= ?""", params
    ).fetchone()[0]
    items = db.execute(
        """SELECT COALESCE(NULLIF(si.unit_name, ''), p.name) AS name,
                  SUM(si.qty) qty, SUM(si.qty*si.unit_price) amount,
                  SUM(si.qty*si.unit_cost) cost,
                  SUM(si.qty*si.unit_other_expenses) other_expenses,
                  SUM(si.qty*(si.unit_price - si.unit_cost - si.unit_other_expenses)) profit
           FROM sale_items si JOIN sales s ON s.id = si.sale_id
           JOIN products p ON p.id = si.product_id
           WHERE substr(s.created_at, 1, 10) >= ? AND substr(s.created_at, 1, 10) <= ?
           GROUP BY si.product_id, COALESCE(NULLIF(si.unit_name, ''), p.name)
           ORDER BY qty DESC""", params
    ).fetchall()

    revenue = round(s["t"], 2)
    cost = round(c, 2)
    other_expenses = round(other, 2)
    profit = round(revenue - cost - other_expenses, 2)
    tithe = round(max(profit, 0) * tithe_percent / 100, 2)
    day_label = start.isoformat() if start == end else f"{start.isoformat()} to {end.isoformat()}"
    return {"day": day_label, "start_date": start.isoformat(), "end_date": end.isoformat(),
            "count": s["n"], "total": revenue, "cost": cost,
            "other_expenses": other_expenses, "profit": profit,
            "tithe": tithe, "tithe_percent": tithe_percent, "items": items}
