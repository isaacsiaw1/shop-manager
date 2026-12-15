<!-- Test plan and results: links each automated and manual test to a requirement. Owner: tester. Re-run pytest and update the Result column before submission. -->
# Test Plan and Results

## Scope and approach
Automated unit and integration tests with pytest (`tests/test_shop.py`), plus manual tests of the browser flow. Run: `python -m pytest -v`.

## Automated tests
| ID | Requirement | Test | Expected | Result |
|---|---|---|---|---|
| T1 | FR4 | `test_sale_reduces_stock_and_totals` | Stock 10 to 7, total 180 | Pass |
| T2 | FR5 | `test_sale_rejected_when_stock_too_low` | Error, stock unchanged | Pass |
| T3 | FR5 | `test_duplicate_lines_cannot_oversell` | Error | Pass |
| T4 | FR2 | `test_duplicate_product_name_rejected` | Error | Pass |
| T5 | FR8 | `test_daily_report_counts_sales` | 2 sales, total 20 | Pass |
| T6 | FR1 | `test_login_required` | Redirect to login | Pass |
| T7 | FR7 | `test_full_sale_sends_low_stock_sms` | SMS sent mentioning product | Pass |
| T8 | NFR3 | `test_sms_failure_does_not_crash` | Returns False, no exception | Pass |
| T9 | FR9 | `test_report_profit_and_tithe` | Revenue 50, cost 30, profit 20, tithe 2 | Pass |
| T10 | FR9 | `test_tithe_percent_is_configurable` | 15% of 20 = 3 | Pass |
| T11 | FR9 | `test_no_tithe_when_selling_at_a_loss` | Profit -6, tithe 0 | Pass |
| T12 | FR9 | `test_later_cost_change_does_not_alter_old_profit` | Profit stays 20 | Pass |
| T13 | NFR5 | `test_old_database_is_upgraded` | Cost and other-expense columns added without dropping existing data | Not rerun |
| T14 | FR9 | `test_optional_other_expenses_are_included_in_profit_and_tithe` | Revenue 50, cost 30, other expenses 10, net profit 10, tithe 1 | Not rerun |
| T15 | FR9 | `test_other_expenses_are_snapshotted_when_sale_is_recorded` | Later product expense changes do not alter past profit | Not rerun |
| T16 | FR2 | `test_other_expenses_are_optional_and_default_to_zero` | Blank/omitted other expense is stored as 0 | Not rerun |
| T17 | FR2 | `test_negative_other_expenses_are_rejected` | Negative other expense rejected | Not rerun |

Automated suite not rerun after this change. Run `python -m pytest -v` in an environment with the requirements installed; update results only after an actual run.

## Manual tests (tester fills in)
| ID | Steps | Expected | Result | Tester/date |
|---|---|---|---|---|
| M1 | Log in with wrong password | Error shown | | |
| M2 | Add product with negative price | Rejected | | |
| M3 | Restock a product | Stock increases | | |
| M4 | Sell more than in stock | Error, no change | | |
| M5 | Sell and view receipt | Correct lines and total | | |
| M6 | Sell until stock <= 5 | Alert in console or SMS | | |
| M7 | Open Daily report | Matches sales made | | |
| M8 | Open app on a phone browser | Usable layout | | |
| M9 | Add a product with cost 6, price 10 and no other expenses; sell 5; open Daily report | Net product profit 20 and tithe 2.00 shown | | |
| M10 | Add a product with cost 6, other expenses 2, price 10; sell 5; open Daily report | Other expenses 10, net product profit 10 and tithe 1.00 shown | | |

## Defects log
| ID | Description | Severity | Status |
|---|---|---|---|
| | | | |
