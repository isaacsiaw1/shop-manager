<!-- Project front page: what the app is, how to run and test it, and who is on the team. Keep the team table up to date. -->
# Shop Manager

A small web system for a neighbourhood shop in Ghana: track products and stock, record sales with receipts, get an SMS when stock runs low, and see a daily sales report.

**Stack:** Python 3, Flask, SQLite, Africa's Talking SMS sandbox, pytest.

## Run it
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # then edit values (optional: SMS keys)
export $(grep -v '^#' .env | xargs)   # Windows: set the variables by hand
python app.py               # open http://127.0.0.1:5000  (user: admin)
```
Without SMS keys, low-stock alerts are printed to the console, so the demo works offline.

## Test it
```bash
python -m pytest -v
```

## Features
1. Staff login  2. Product management with editable product names, cost prices and selling prices; stock tracking and restocking  3. Sales with receipts  4. Low-stock SMS alert  5. Sales reports with automatic Today, Week, Month, Year and Custom date-range filters; revenue, cost of goods sold, optional per-unit other product expenses, historical sale snapshots that remain unchanged after product edits, net product profit and tithe (10% of net product profit by default; change with `TITHE_PERCENT`)

## Docs
See `docs/`: SRS, design (with UML), test plan, risk register, sprint plans, demo script, reflection guide.

## Team
| Member | GitHub | Role history |
|---|---|---|
| (name) | (username) | |
