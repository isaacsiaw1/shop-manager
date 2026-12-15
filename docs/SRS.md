<!-- Software Requirements Specification: what the system must do (functional) and how well (non-functional). Owner: documentation lead. Requirement IDs (FR/NFR) are referenced by the test plan. -->
# Software Requirements Specification: Shop Manager
Version 1.0

## 1. Introduction
**Purpose.** Small shops often track stock and sales in an exercise book. This causes stock-outs, arithmetic errors and no clear daily totals. Shop Manager replaces the book with a simple web app.
**Scope.** A single-shop system used by the owner and staff on a laptop or phone browser.
**Users.** Shop owner/attendant (all features share one staff login in v1).
**Definitions.** SKU: a product line. Low stock: stock at or below the configured level (default 5).

## 2. Overall description
- Runs on any machine with Python 3; data stored in a local SQLite file.
- Must keep working without internet; only the SMS alert needs a connection.
- Assumes the owner has a mobile number for alerts.
- Constraints: free tools only; team of 4-5; delivery in Week 10.

## 3. Functional requirements
| ID | Requirement | Priority |
|---|---|---|
| FR1 | Staff shall log in with a username and password; pages other than login require it. | Must |
| FR2 | The system shall let staff add products (name, cost price per unit, optional other expenses per unit, selling price and stock) and reject duplicate names and negative values. | Must |
| FR3 | The system shall let staff add stock to an existing product. | Must |
| FR4 | The system shall record a sale of one or more products, compute the total, and reduce stock. | Must |
| FR5 | The system shall reject a sale if any line exceeds available stock, leaving stock unchanged. | Must |
| FR6 | The system shall show a receipt for each sale. | Should |
| FR7 | After a sale, the system shall send an SMS to the owner for each sold product at or below the low-stock level. | Must |
| FR8 | The system shall show today's number of sales, revenue and quantity sold per product. | Should |
| FR9 | The daily report shall show cost of goods sold, optional other product expenses, net product profit (revenue minus cost of goods sold and other product expenses) and the tithe, a configurable percentage (default 10%) of positive net product profit. Historical sale calculations shall use the cost and other-expense values saved when each sale was recorded. | Should |

## 4. Non-functional requirements
| ID | Requirement |
|---|---|
| NFR1 | Usability: a new attendant can complete a sale within 1 minute after a 5-minute demo. |
| NFR2 | Performance: pages respond in under 1 second for up to 1,000 products. |
| NFR3 | Reliability: an SMS failure shall never block or undo a sale. |
| NFR4 | Security: passwords are stored hashed; secrets are kept in environment variables, not Git. |
| NFR5 | Portability: runs on Windows, macOS and Linux; works on a phone browser. |
| NFR6 | Data integrity: stock can never go negative (enforced in code and by a database CHECK). |

## 5. Use cases
- **UC1 Log in** (FR1)
- **UC2 Manage products and stock** (FR2, FR3)
- **UC3 Record a sale** (FR4, FR5, FR6, FR7)
- **UC4 View daily report** (FR8)

**UC3 main flow:** attendant opens New sale, enters quantities, submits; system checks stock, saves sale and items, reduces stock, sends low-stock SMS if needed, shows receipt.
**Alternate flow:** stock too low, system shows an error and saves nothing.

## 6. Out of scope (v1)
Multiple roles, mobile-money payments, barcode scanning, multi-shop support, returns and refunds, recording general operating expenses that are not allocated to products (such as rent, salaries and utilities). The tithe is calculated on net product profit after cost of goods sold and optional per-unit other product expenses.
