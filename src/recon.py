"""The three reconciliations and the month-end position.

1. Orders  <-> gateway transactions   (did every paid order get paid exactly once, and refunds agree?)
2. Gateway transactions <-> settlements, with a fee audit against the contract rates
3. Settlements <-> bank               (did the money arrive, in full?)
"""
import numpy as np
import pandas as pd

R2 = lambda x: float(np.round(x, 2))


# ------------------------------------------------------------------ 1. orders vs gateway
def order_exceptions(orders, txns):
    t = txns.copy()
    cap = t[(t.txn_type == "payment") & (t.status == "captured")]
    agg = pd.DataFrame({
        "captures": cap.groupby("order_id").size(),
        "captured_amount": cap.groupby("order_id")["amount"].sum(),
        "gateway_refund": -t[t.txn_type == "refund"].groupby("order_id")["amount"].sum(),
        "chargeback": -t[t.txn_type == "chargeback"].groupby("order_id")["amount"].sum(),
    }).fillna(0)
    df = orders.set_index("order_id").join(agg, how="outer").fillna({"captures": 0, "captured_amount": 0, "gateway_refund": 0, "chargeback": 0})
    rows = []

    def add(oid, r, issue, amount, action):
        rows.append(dict(order_id=oid, order_date=r.order_date, payment_method=r.payment_method, store_status=r.store_status,
                         order_value=r.order_value, captured_amount=r.captured_amount, issue=issue, amount_at_stake=R2(amount), action=action))

    for oid, r in df.iterrows():
        if pd.isna(r.store_status):
            add(oid, r, "Gateway payment with no order in the store", r.captured_amount, "Trace and refund or create order")
            continue
        paid_in_store = r.store_status in ("Paid", "Refunded")
        if paid_in_store and r.captures == 0:
            add(oid, r, "Marked paid in store, payment never captured", r.order_value, "Hold shipment / collect payment")
        if r.store_status == "Failed" and r.captures > 0:
            add(oid, r, "Payment captured on an order marked failed", r.captured_amount, "Fulfil or refund")
        if r.captures > 1:
            add(oid, r, "Customer charged more than once", r.captured_amount - r.captured_amount / r.captures, "Refund the extra charge")
        if r.captures == 1 and abs(r.captured_amount - r.order_value) > 0.5:
            add(oid, r, "Captured amount differs from order value", r.captured_amount - r.order_value, "Align store order with gateway")
        if r.gateway_refund > 0 and r.store_refund_amount == 0:
            add(oid, r, "Refund in gateway, not recorded in store", r.gateway_refund, "Record refund; reverse revenue")
        if r.store_refund_amount > 0 and r.gateway_refund == 0:
            add(oid, r, "Refund recorded in store, never processed", r.store_refund_amount, "Process refund with gateway")
        if r.chargeback > 0:
            add(oid, r, "Chargeback deducted, not known to store", r.chargeback, "Submit dispute evidence or write off")
    return pd.DataFrame(rows).sort_values(["issue", "order_date"]).reset_index(drop=True)


# ------------------------------------------------------------------ 2. gateway vs settlement report
def settlement_check(txns, setl):
    t = txns[txns.settlement_id.notna()].copy()
    calc = t.groupby("settlement_id").apply(lambda g: pd.Series({
        "calc_gross": g.loc[g.txn_type == "payment", "amount"].sum(),
        "calc_refunds": -g.loc[g.txn_type == "refund", "amount"].sum(),
        "calc_chargebacks": -g.loc[g.txn_type == "chargeback", "amount"].sum(),
        "calc_fees": g["fee"].sum(),
        "calc_gst": g["gst_on_fee"].sum(),
    }), include_groups=False).reset_index()
    calc["calc_net"] = calc.calc_gross - calc.calc_refunds - calc.calc_chargebacks - calc.calc_fees - calc.calc_gst
    df = setl.merge(calc, on="settlement_id", how="outer")
    df["difference"] = (df.net_amount - df.calc_net).round(2)
    return df


def fee_audit(txns, rates):
    cap = txns[(txns.txn_type == "payment") & (txns.status == "captured")].merge(rates, on="method", how="left")
    cap["expected_fee"] = (cap.amount * cap.mdr_rate).round(2)
    cap["expected_gst"] = (cap.expected_fee * cap.gst_rate).round(2)
    cap["charged_rate"] = np.where(cap.amount > 0, cap.fee / cap.amount, 0)
    # Gateways round half-up and we round half-even, so allow one paisa before calling it an overcharge.
    diff = (cap.fee - cap.expected_fee).round(2)
    flag = diff.abs() > 0.011
    cap["excess_fee"] = np.where(flag, diff, 0.0)
    cap["excess_gst"] = np.where(flag, (cap.gst_on_fee - cap.expected_gst).round(2), 0.0)
    return cap


# ------------------------------------------------------------------ 3. settlements vs bank
def bank_recon(setl, bank, cfg):
    pe = cfg["period_end"]
    gw = bank[bank.description.str.upper().str.contains(cfg["bank_gateway_keyword"])].copy()
    gw["utr"] = gw.description.str.extract(r"(PNST\d{8})")
    df = setl.merge(gw[["utr", "txn_date", "amount", "description"]], on="utr", how="left")
    df["bank_amount"] = df["amount"]
    df["difference"] = (df.bank_amount - df.net_amount).round(2)

    def status(r):
        if pd.isna(r.bank_amount):
            return "In transit at month end" if r.settlement_date > pe else "Not received - chase gateway"
        if abs(r.difference) > 0.5:
            return "Short credit - claim from gateway" if r.difference < 0 else "Excess credit - confirm with gateway"
        return "Received in full"

    df["status"] = df.apply(status, axis=1)
    unmatched = gw[gw.utr.isna() | ~gw.utr.isin(setl.utr)]
    return df.drop(columns=["amount"]), unmatched


# ------------------------------------------------------------------ month-end position and entries
def journal(orders, txns, setl, bank_rec, unmatched_bank, exceptions, fees, cfg):
    g = cfg["gst_rate_on_sales"]
    cap = txns[(txns.txn_type == "payment") & (txns.status == "captured")]
    first = cap.sort_values("created_at").groupby("order_id").head(1)
    dup = cap.drop(first.index)
    sales_gross = R2(first.amount.sum())
    dup_total = R2(dup.amount.sum())
    refunds = R2(-txns.loc[txns.txn_type == "refund", "amount"].sum())
    chargebacks = R2(-txns.loc[txns.txn_type == "chargeback", "amount"].sum())
    fee, fee_gst = R2(cap.fee.sum()), R2(cap.gst_on_fee.sum())
    received = R2(bank_rec.bank_amount.sum())
    other = R2(unmatched_bank.amount.sum())
    rev = lambda x: R2(x / (1 + g))
    J = [
        ("GW-1", "Card/UPI sales captured by gateway", [("PayNest receivable", sales_gross + dup_total, 0), ("Revenue from operations", 0, rev(sales_gross)),
                                                        ("Output GST", 0, R2(sales_gross - rev(sales_gross))), ("Customer refunds payable (double charges)", 0, dup_total)]),
        ("GW-2", "Refunds processed by gateway", [("Revenue from operations", rev(refunds), 0), ("Output GST", R2(refunds - rev(refunds)), 0), ("PayNest receivable", 0, refunds)]),
        ("GW-3", "Chargebacks deducted", [("Chargebacks under dispute", chargebacks, 0), ("PayNest receivable", 0, chargebacks)]),
        ("GW-4", "Gateway fees and GST on fees", [("Payment gateway charges", fee, 0), ("Input GST", fee_gst, 0), ("PayNest receivable", 0, R2(fee + fee_gst))]),
        ("GW-5", "Settlements received in bank", [("Bank", received, 0), ("PayNest receivable", 0, received)]),
    ]
    if other:
        J.append(("GW-6", "Unidentified PayNest credit (suspense until explained)", [("Bank", other, 0), ("Suspense - gateway adjustments", 0, other)]))
    excess = R2(fees.excess_fee.sum()); excess_gst = R2(fees.excess_gst.sum())
    if excess:
        J.append(("GW-7", "Claim for fees charged above contract rate", [("PayNest receivable (fee claim)", R2(excess + excess_gst), 0),
                                                                           ("Payment gateway charges", 0, excess), ("Input GST", 0, excess_gst)]))
    receivable = R2(sum(dr - cr for _, _, lines in J for a, dr, cr in lines if a == "PayNest receivable"))
    in_transit = R2(bank_rec.loc[bank_rec.status == "In transit at month end", "net_amount"].sum())
    short = R2(-bank_rec.loc[bank_rec.status.str.startswith("Short"), "difference"].sum())
    position = dict(receivable_per_ledger=receivable, in_transit=in_transit, short_credit_claim=short,
                    explained=R2(in_transit + short), difference=R2(receivable - in_transit - short))
    return J, position
