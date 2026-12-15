-- Table of staff who may log in
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,            -- unique number given to each user automatically
  username TEXT NOT NULL,                   -- login name; no two users may share one
  password_hash TEXT NOT NULL                      -- scrambled password (never store the real password)
);
-- Table of items the shop sells
CREATE TABLE IF NOT EXISTS products (
  id INTEGER PRIMARY KEY AUTOINCREMENT,            -- unique product number
  name TEXT NOT NULL,                       -- product name; must be unique
  price REAL NOT NULL CHECK (price >= 0),          -- selling price in GHS; database refuses negative prices
  cost REAL NOT NULL DEFAULT 0 CHECK (cost >= 0),  -- what the shop paid per unit; used to work out profit
  other_expenses REAL NOT NULL DEFAULT 0 CHECK (other_expenses >= 0), -- optional additional expense per unit
  stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0), -- units on hand; database refuses negative stock
  category TEXT NOT NULL DEFAULT 'General',
  min_stock INTEGER NOT NULL DEFAULT 5 CHECK (min_stock >= 0),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Table with one row per completed sale
CREATE TABLE IF NOT EXISTS sales (
  id INTEGER PRIMARY KEY AUTOINCREMENT,            -- unique sale (receipt) number
  created_at TEXT NOT NULL,                        -- date and time of the sale as text
  total REAL NOT NULL,                             -- total amount charged for the sale
  user_id INTEGER REFERENCES users(id)             -- which staff member recorded it
);
-- Table with one row per product line inside a sale
CREATE TABLE IF NOT EXISTS sale_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,            -- unique line number
  sale_id INTEGER NOT NULL REFERENCES sales(id),   -- the sale this line belongs to
  product_id INTEGER NOT NULL REFERENCES products(id), -- the product that was sold
  qty INTEGER NOT NULL CHECK (qty > 0),            -- how many units; must be at least 1
  unit_price REAL NOT NULL,                        -- price at the time of sale (so later price changes don't alter old receipts)
  unit_cost REAL NOT NULL DEFAULT 0,               -- cost at the time of sale (so later cost changes don't alter old profit)
  unit_other_expenses REAL NOT NULL DEFAULT 0,     -- additional per-unit expenses at sale time
  unit_name TEXT NOT NULL DEFAULT ''               -- product name at the time of sale
);
