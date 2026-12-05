"""Run the SQL versions of the reconciliation on an in-memory SQLite database built from the CSVs."""
import glob
import os
import sqlite3
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run_sql(data_dir=os.path.join(ROOT, "data")):
    con = sqlite3.connect(":memory:")
    for name in ("orders", "gateway_transactions", "gateway_settlements", "bank_statement", "contract_rates"):
        pd.read_csv(os.path.join(data_dir, f"{name}.csv")).to_sql(name, con, index=False)
    out = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "sql", "*.sql"))):
        with open(path) as f:
            out[os.path.splitext(os.path.basename(path))[0]] = pd.read_sql(f.read(), con)
    return out


if __name__ == "__main__":
    for k, v in run_sql().items():
        print(f"== {k}: {len(v)} rows")
        print(v.head(8).to_string(index=False))
