import json
import os
import pandas as pd


def load(data_dir, config_path):
    with open(config_path) as f:
        cfg = json.load(f)
    cfg["period_start"] = pd.Timestamp(cfg["period_start"])
    cfg["period_end"] = pd.Timestamp(cfg["period_end"])
    p = lambda f: os.path.join(data_dir, f)
    orders = pd.read_csv(p("orders.csv"), parse_dates=["order_date"])
    txns = pd.read_csv(p("gateway_transactions.csv"), parse_dates=["created_at"])
    setl = pd.read_csv(p("gateway_settlements.csv"), parse_dates=["batch_date", "settlement_date"])
    bank = pd.read_csv(p("bank_statement.csv"), parse_dates=["txn_date"])
    rates = pd.read_csv(p("contract_rates.csv"))
    return cfg, orders, txns, setl, bank, rates
