# Payments Settlement Reconciliation (Python + SQL)

The month-end job of a payments or finance-operations analyst at any online business: proving that every order was paid exactly once, that the payment gateway paid out what it owed, at the rates in the contract, and that the money reached the bank.

One month (November 2026) for a fictional D2C merchant, Kaveri Home Goods, selling through a fictional gateway, PayNest: 1,451 orders, 1,531 gateway transactions, 31 daily settlements. The reconciliation runs three ways: orders ↔ gateway ↔ bank.

![Summary](images/summary.png)

## What it found

| Finding | Count | ₹ at stake | Action |
|---|---|---|---|
| Orders marked paid in the store, payment never captured | 4 | 25,781 | Hold shipment, collect payment |
| Customers charged twice for one order | 3 | 14,810 | Refund the extra charge |
| Refunds processed by the gateway, not recorded in the store | 5 | 46,421 | Record refund, reverse revenue |
| Refunds recorded in the store, never processed | 2 | 13,966 | Process with the gateway |
| Captured amount differs from order value | 2 | 500 | Align order with gateway (coupon applied at checkout only) |
| Chargebacks deducted, unknown to the store | 3 | 10,592 | Dispute or write off |
| Card fees charged at 2.2% instead of the contracted 1.8% (16–20 Nov) | 62 | 1,686 incl. GST | Claim from gateway |
| Settlement credited short in the bank (14 Nov batch) | 1 | 2,360 | Claim from gateway |
| Gateway credit in bank with no settlement behind it | 1 | 1,840 | Hold in suspense, ask gateway |

At month end, the PayNest receivable left in the books (₹4,68,881) is fully explained: ₹4,66,521 of settlements in transit, which reached the bank in December, plus the ₹2,360 short credit.

![Order exceptions](images/order_exceptions.png)

## How it works

1. **Orders vs gateway** (`recon.order_exceptions`): gateway transactions are aggregated per order (captures, captured amount, refunds, chargebacks) and compared with the store's status and refund. Each mismatch becomes a typed exception with an amount and an action.
2. **Gateway vs settlement report** (`recon.settlement_check`): every daily batch is recomputed from its own transactions (gross − refunds − chargebacks − fees − GST on fees) and compared with the gateway's settlement report.
3. **Fee audit** (`recon.fee_audit`): each captured payment's fee is compared with the contracted MDR for its method. One paisa is allowed for rounding, because gateways round half-up.
4. **Settlement vs bank** (`recon.bank_recon`): settlements are matched to bank credits on the UTR, then classed as received in full, short, in transit at month end, or missing.
5. **Month-end entries** (`recon.journal`): summary entries for sales, refunds, chargebacks, fees and settlements, plus proposed corrections. A check proves the gateway receivable equals in-transit settlements plus open claims.

The same four reconciliations are written in SQL (`sql/`) and run on an in-memory SQLite database. The test suite checks that SQL and Python give identical answers.

## Run it

```bash
pip install -r requirements.txt
python scripts/generate_data.py           # optional: regenerate the simulated data (seeded, reproducible)
PYTHONPATH=src python -m payrec           # writes output/payments_reconciliation.xlsx + CSVs
PYTHONPATH=src python -m payrec.sql_checks
# Windows PowerShell: $env:PYTHONPATH="src"; python -m payrec; python -m payrec.sql_checks
python -m pytest -q tests                 # 7 tests, incl. SQL = Python
```

## Files

```
data/                    orders, gateway transactions, settlement report, bank statement, contract rates (CSV)
scripts/generate_data.py the simulation, with the planted problems documented in code
src/payrec/              load, recon, report, sql_checks, style
sql/01 … 04_*.sql        order exceptions, settlement recompute, fee overcharges, settlement vs bank
tests/test_payrec.py     pytest suite
output/                  payments_reconciliation.xlsx and CSV extracts
```

*Kaveri Home Goods and PayNest are fictional, and all data is simulated. Contract rates are illustrative.*

## Related projects

- [Automated Bank Reconciliation Engine (Python)](https://github.com/mil1zt/bank-reconciliation-engine)
- [Finance Data Mart in SQL](https://github.com/mil1zt/finance-data-mart-sql)
- [MIS Dashboard in Power BI](https://github.com/mil1zt/power-bi-mis-dashboard)
- [Accounting portfolio: close, GST/TDS and audit working papers in Excel](https://github.com/mil1zt/accounting-portfolio)
