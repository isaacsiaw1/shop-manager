<!-- Design document: architecture, UML diagrams (Mermaid, rendered by GitHub) and design decisions. Update the diagrams whenever the code structure changes. -->
# Design Document: Shop Manager

## 1. Architecture
Three layers in one Flask app.
- **Presentation:** Jinja templates (`templates/`).
- **Application:** routes in `app.py` (login, products, sell, report).
- **Domain logic:** `logic.py` (stock and sales rules, no Flask code, easy to test).
- **Data:** SQLite via `schema.sql`.
- **External service:** `notifier.py` calls the Africa's Talking SMS sandbox.

## 2. UML diagrams (Mermaid renders on GitHub; redraw in draw.io if your lecturer wants images)

### Use case diagram
```mermaid
flowchart LR
  A([Attendant / Owner]) --> UC1(Log in)
  A --> UC2(Manage products and stock)
  A --> UC3(Record a sale)
  A --> UC4(View daily report)
  UC3 -. includes .-> UC5(Send low-stock SMS)
  UC5 --- S([SMS provider])
```

### Class diagram
```mermaid
classDiagram
  class User { id; username; password_hash }
  class Product { id; name; price; cost; other_expenses; stock }
  class Sale { id; created_at; total; user_id }
  class SaleItem { id; sale_id; product_id; qty; unit_price; unit_cost; unit_other_expenses }
  User "1" --> "*" Sale : records
  Sale "1" *-- "1..*" SaleItem : contains
  Product "1" --> "*" SaleItem : sold as
```

### Sequence diagram: record a sale
```mermaid
sequenceDiagram
  actor Att as Attendant
  participant App as Flask route /sell
  participant L as logic.make_sale
  participant DB as SQLite
  participant N as notifier
  Att->>App: submit quantities
  App->>L: make_sale(items)
  L->>DB: check stock
  alt enough stock
    L->>DB: insert sale, items; reduce stock
    L-->>App: sale id
    App->>N: send_sms (if low stock)
    App-->>Att: receipt
  else not enough
    L-->>App: ValueError
    App-->>Att: error message
  end
```

### ER diagram
```mermaid
erDiagram
  USERS ||--o{ SALES : records
  SALES ||--|{ SALE_ITEMS : contains
  PRODUCTS ||--o{ SALE_ITEMS : "sold in"
```

## 3. Key design decisions
| Decision | Reason |
|---|---|
| Flask + SQLite | Minimal setup, runs offline, free, easy for a student team to read. |
| Business rules in `logic.py` | Testable without a browser; keeps routes thin. |
| SMS failure swallowed and logged | A sale must never fail because the network is down (NFR3). |
| Duplicate lines merged before stock check | Prevents overselling by repeating a product row. |
| DB CHECK constraints | Second line of defence against negative stock or prices. |
| Secrets in environment variables | Keeps keys out of Git (NFR4). |
| Cost and optional other expenses saved on every sale line | Later product cost changes must not rewrite past profit and tithe (FR9). |
| Tithe percentage in `TITHE_PERCENT` setting | The owner can change the rate without editing code. |

## 4. Known limitations
Optional other product expenses are entered as a per-unit amount and deducted only for units sold. They are snapshotted on each sale line, so later product edits do not rewrite earlier reports. General operating expenses that are not allocated to products (for example rent, salaries and utilities) are not recorded. Tithe is calculated on net product profit after cost of goods sold and recorded other product expenses. Single shared login, REAL used for money (acceptable for a demo; use integer pesewas or Decimal for production), no CSRF protection (add Flask-WTF for production).
