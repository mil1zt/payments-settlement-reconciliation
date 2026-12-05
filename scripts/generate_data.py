"""Generate one month of simulated data for a fictional D2C merchant and a fictional payment gateway.

Kaveri Home Goods Pvt Ltd (fictional) sells online; payments go through PayNest (a fictional gateway),
which settles daily batches to the merchant's bank account two days later, net of fees and GST on fees.
Known problems are planted so the reconciliation has something real to find. Seeded, so it is reproducible.
"""
import csv
import os
import random
from datetime import date, datetime, timedelta

random.seed(2611)
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
START, END = date(2026, 11, 1), date(2026, 11, 30)
CONTRACT_MDR = {"UPI": 0.0, "Card": 0.018, "NetBanking": 0.015, "Wallet": 0.019}
GST = 0.18
METHODS = (["UPI"] * 55) + (["Card"] * 28) + (["NetBanking"] * 10) + (["Wallet"] * 7)

orders, txns = [], []
tid = 0


def new_txn(order_id, ttype, ts, amount, status, method, rate=None):
    global tid
    tid += 1
    fee = gst = 0
    if ttype == "payment" and status == "captured":
        r = CONTRACT_MDR[method] if rate is None else rate
        fee = round(amount * r, 2)
        gst = round(fee * GST, 2)
    t = dict(txn_id=f"pnt_{tid:06d}", order_id=order_id, txn_type=ttype, created_at=ts, amount=amount,
             status=status, method=method, fee=fee, gst_on_fee=gst)
    txns.append(t)
    return t


n = 0
d = START
while d <= END:
    for _ in range(random.randint(42, 58)):
        n += 1
        oid = f"KHG-{26110000 + n}"
        ts = datetime(d.year, d.month, d.day, random.randint(7, 23), random.randint(0, 59), random.randint(0, 59))
        value = round(random.choice([random.uniform(399, 2500), random.uniform(2500, 7000), random.uniform(7000, 14999)]), 0)
        method = random.choice(METHODS)
        o = dict(order_id=oid, order_date=ts, customer_id=f"C{random.randint(10000, 99999)}", order_value=value,
                 payment_method=method, store_status="Paid", store_refund_amount=0.0)
        if random.random() < 0.05:                      # payment failed at checkout
            new_txn(oid, "payment", ts, value, "failed", method)
            if random.random() < 0.6:                   # customer retried and succeeded
                new_txn(oid, "payment", ts + timedelta(minutes=random.randint(1, 9)), value, "captured", method)
            else:
                o["store_status"] = "Failed"
        else:
            rate = 0.022 if (method == "Card" and date(2026, 11, 16) <= d <= date(2026, 11, 20)) else None   # planted: wrong card rate
            new_txn(oid, "payment", ts, value, "captured", method, rate)
        orders.append(o)
    d += timedelta(days=1)

paid = [o for o in orders if o["store_status"] == "Paid"]
captured = {t["order_id"]: t for t in txns if t["txn_type"] == "payment" and t["status"] == "captured"}

# Normal refunds: recorded in both systems
for o in random.sample([o for o in paid if o["order_date"].date() < date(2026, 11, 26)], 22):
    o["store_status"], o["store_refund_amount"] = "Refunded", o["order_value"]
    new_txn(o["order_id"], "refund", o["order_date"] + timedelta(days=random.randint(1, 4)), -o["order_value"], "processed", o["payment_method"])

pool = [o for o in paid if o["store_status"] == "Paid" and o["order_date"].date() < date(2026, 11, 26)]
random.shuffle(pool)
plant = {}
# A. Marked paid in store, but gateway capture never happened (only a failed attempt)
plant["A"] = pool[:4]
for o in plant["A"]:
    for t in [t for t in txns if t["order_id"] == o["order_id"]]:
        t.update(status="failed", fee=0, gst_on_fee=0)
# B. Customer charged twice for the same order
plant["B"] = pool[4:7]
for o in plant["B"]:
    first = captured[o["order_id"]]
    new_txn(o["order_id"], "payment", first["created_at"] + timedelta(minutes=random.randint(1, 4)), o["order_value"], "captured", o["payment_method"])
# C. Refund processed by the gateway, not recorded in the store
plant["C"] = pool[7:12]
for o in plant["C"]:
    new_txn(o["order_id"], "refund", o["order_date"] + timedelta(days=random.randint(1, 3)), -o["order_value"], "processed", o["payment_method"])
# D. Refund recorded in the store, never sent to the gateway
plant["D"] = pool[12:14]
for o in plant["D"]:
    o["store_status"], o["store_refund_amount"] = "Refunded", o["order_value"]
# E. Captured amount differs from the order value (coupon applied at gateway, not in store)
plant["E"] = pool[14:16]
for o in plant["E"]:
    t = captured[o["order_id"]]
    t["amount"] = round(t["amount"] - 250, 2)
    r = CONTRACT_MDR[t["method"]]
    t["fee"] = round(t["amount"] * r, 2)
    t["gst_on_fee"] = round(t["fee"] * GST, 2)
# F. Chargebacks raised by card issuers, unknown to the store
cards = [o for o in pool[16:] if o["payment_method"] == "Card" and o["order_date"].date() < date(2026, 11, 12)]
plant["F"] = cards[:3]
for o in plant["F"]:
    new_txn(o["order_id"], "chargeback", o["order_date"] + timedelta(days=random.randint(9, 14)), -o["order_value"], "processed", "Card")

# Settlement batches: every processed movement created on day D settles on D + 2
batches = {}
for t in txns:
    if t["status"] not in ("captured", "processed"):
        continue
    day = t["created_at"].date()
    sid = f"setl_{day:%Y%m%d}"
    t["settlement_id"] = sid
    b = batches.setdefault(sid, dict(settlement_id=sid, batch_date=day, settlement_date=day + timedelta(days=2),
                                     gross_payments=0, refunds=0, chargebacks=0, fees=0, gst_on_fees=0))
    if t["txn_type"] == "payment":
        b["gross_payments"] += t["amount"]
        b["fees"] += t["fee"]
        b["gst_on_fees"] += t["gst_on_fee"]
    elif t["txn_type"] == "refund":
        b["refunds"] += -t["amount"]
    else:
        b["chargebacks"] += -t["amount"]
settlements = sorted(batches.values(), key=lambda b: b["batch_date"])
for i, b in enumerate(settlements):
    for k in ("gross_payments", "refunds", "chargebacks", "fees", "gst_on_fees"):
        b[k] = round(b[k], 2)
    b["net_amount"] = round(b["gross_payments"] - b["refunds"] - b["chargebacks"] - b["fees"] - b["gst_on_fees"], 2)
    b["utr"] = f"PNST{26110000 + i * 37:08d}"

# Bank statement for November: settlements credited on their settlement date
bank = []
for b in settlements:
    if b["settlement_date"] > END:
        continue                                        # in transit at month end
    amt = b["net_amount"]
    if b["settlement_id"] == "setl_20261114":
        amt = round(amt - 2360, 2)                      # planted: short credit
    bank.append(dict(txn_date=b["settlement_date"], description=f"NEFT CR-PAYNEST PAYMENTS-{b['utr']}", amount=amt))
bank.append(dict(txn_date=date(2026, 11, 7), description="NEFT DR-ROYAL LOGISTICS", amount=-84600))
bank.append(dict(txn_date=date(2026, 11, 25), description="NEFT CR-PAYNEST PAYMENTS-ADJ-OCT", amount=1840))   # unexplained credit
bank.sort(key=lambda x: x["txn_date"])


def dump(name, rows, cols):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat() if isinstance(v, date) else v) for k, v in r.items()})


dump("orders.csv", orders, ["order_id", "order_date", "customer_id", "order_value", "payment_method", "store_status", "store_refund_amount"])
dump("gateway_transactions.csv", sorted(txns, key=lambda t: t["created_at"]),
     ["txn_id", "order_id", "txn_type", "created_at", "amount", "status", "method", "fee", "gst_on_fee", "settlement_id"])
dump("gateway_settlements.csv", settlements, ["settlement_id", "batch_date", "settlement_date", "gross_payments", "refunds", "chargebacks", "fees", "gst_on_fees", "net_amount", "utr"])
dump("bank_statement.csv", bank, ["txn_date", "description", "amount"])
with open(os.path.join(OUT, "contract_rates.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["method", "mdr_rate", "gst_rate"])
    for m, r in CONTRACT_MDR.items():
        w.writerow([m, r, GST])
print(f"orders {len(orders)}, gateway txns {len(txns)}, settlements {len(settlements)}, bank lines {len(bank)}")
print({k: [o['order_id'] for o in v] for k, v in plant.items()})
