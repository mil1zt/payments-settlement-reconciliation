"""Excel pack in CFI style plus CSV extracts."""
import os
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment
from .style import F, band, header, section, widths, NUM, DATE, TOTAL, KEY, BLUE, ORANGE

PCT = "0.00%"


def _table(ws, df, start_row, money=(), dates=(), pct=()):
    header(ws, start_row, [c.replace("_", " ").capitalize() for c in df.columns])
    for i, row in enumerate(df.itertuples(index=False), start=start_row + 1):
        for j, v in enumerate(row, 1):
            col = df.columns[j - 1]
            if isinstance(v, pd.Timestamp):
                v = v.to_pydatetime()
            c = ws.cell(i, j, None if (not isinstance(v, str) and pd.isna(v)) else v)
            c.font = F(9)
            if col in money:
                c.number_format = NUM
            elif col in dates:
                c.number_format = DATE
            elif col in pct:
                c.number_format = PCT
    return start_row + len(df) + 1


def write(path, cfg, orders, txns, setl, exc, scheck, fees, brec, unmatched, J, pos):
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    band(ws, "Payments Settlement Reconciliation", f"{cfg['merchant']}  |  {cfg['gateway']}  |  November 2026  |  INR", "W/P PR-0", 6)
    cap = txns[(txns.txn_type == "payment") & (txns.status == "captured")]
    r = 4
    section(ws, r, "The month in numbers", 6); r += 1
    kpis = [("Orders placed", len(orders), NUM), ("Payments captured (gross)", cap.amount.sum(), NUM),
            ("Refunds", -txns.loc[txns.txn_type == "refund", "amount"].sum(), NUM),
            ("Chargebacks", -txns.loc[txns.txn_type == "chargeback", "amount"].sum(), NUM),
            ("Gateway fees + GST", cap.fee.sum() + cap.gst_on_fee.sum(), NUM),
            ("Effective fee rate (fees / captured)", cap.fee.sum() / cap.amount.sum(), PCT),
            ("Settlements in bank", brec.bank_amount.sum(), NUM)]
    for k, v, fmt in kpis:
        ws.cell(r, 1, k).font = F()
        c = ws.cell(r, 3, float(v)); c.number_format = fmt; c.font = F(b=True); r += 1
    r += 1
    section(ws, r, "Exceptions to act on", 6); r += 1
    header(ws, r, ["Issue", "", "Count", "Amount at stake"]); r += 1
    for issue, g in exc.groupby("issue"):
        ws.cell(r, 1, issue).font = F()
        ws.cell(r, 3, len(g)).font = F()
        c = ws.cell(r, 4, float(g.amount_at_stake.sum())); c.number_format = NUM; c.font = F(); r += 1
    for label, n, val in [("Fees charged above contract rate (incl. GST)", int((fees.excess_fee > 0.005).sum()), fees.excess_fee.sum() + fees.excess_gst.sum()),
                          ("Short settlement credit", int((brec.status.str.startswith("Short")).sum()), pos["short_credit_claim"]),
                          ("Unidentified gateway credit in bank", len(unmatched), unmatched.amount.sum())]:
        ws.cell(r, 1, label).font = F(); ws.cell(r, 3, n).font = F()
        c = ws.cell(r, 4, float(val)); c.number_format = NUM; c.font = F(); r += 1
    r += 1
    section(ws, r, "Checks", 6); r += 1
    checks = [("Settlement report agrees with its own transactions (sum of differences)", float(scheck.difference.abs().sum())),
              ("Gateway receivable = in-transit settlements + short credit claim", pos["difference"])]
    for k, v in checks:
        ws.cell(r, 1, k).font = F(b=True)
        c = ws.cell(r, 4, v); c.number_format = NUM; c.border = KEY; c.font = F(b=True, color=BLUE if abs(v) < 0.5 else ORANGE); r += 1
    r += 1
    section(ws, r, "Month-end PayNest receivable", 6); r += 1
    for k, v in [("Per ledger after entries GW-1 to GW-5", pos["receivable_per_ledger"]), ("Settlements in transit (paid into bank in December)", pos["in_transit"]),
                 ("Short credit on 14 Nov batch, claimed from gateway", pos["short_credit_claim"])]:
        ws.cell(r, 1, k).font = F(); c = ws.cell(r, 4, v); c.number_format = NUM; c.font = F(); r += 1
    widths(ws, [62, 2, 12, 18, 4, 4])

    ws = wb.create_sheet("Order_Exceptions")
    band(ws, "Orders vs Gateway: Exceptions", "Every order where the store and the gateway disagree  |  INR", "W/P PR-1", 9)
    _table(ws, exc, 4, money=("order_value", "captured_amount", "amount_at_stake"), dates=("order_date",))
    widths(ws, [15, 12, 13, 12, 12, 13, 44, 14, 34]); ws.freeze_panes = "A5"

    ws = wb.create_sheet("Settlement_Check")
    band(ws, "Settlement Report vs Transactions", "Each daily batch recomputed from its transactions  |  INR", "W/P PR-2", 11)
    cols = ["settlement_id", "batch_date", "settlement_date", "gross_payments", "refunds", "chargebacks", "fees", "gst_on_fees", "net_amount", "calc_net", "difference"]
    _table(ws, scheck[cols], 4, money=cols[3:], dates=("batch_date", "settlement_date"))
    widths(ws, [16, 11, 11, 14, 11, 11, 11, 11, 14, 14, 11]); ws.freeze_panes = "A5"

    ws = wb.create_sheet("Fee_Audit")
    band(ws, "Fee Audit vs Contract Rates", "Charged fees compared with the contracted MDR by method  |  INR", "W/P PR-3", 8)
    by = fees.groupby(["method", "mdr_rate"]).agg(transactions=("txn_id", "count"), captured=("amount", "sum"), fees_charged=("fee", "sum"),
                                                  fees_expected=("expected_fee", "sum"), excess_fee=("excess_fee", "sum"), excess_gst=("excess_gst", "sum")).reset_index()
    by["effective_rate"] = by.fees_charged / by.captured
    r = _table(ws, by, 4, money=("captured", "fees_charged", "fees_expected", "excess_fee", "excess_gst"), pct=("mdr_rate", "effective_rate"))
    r += 1
    section(ws, r, "Transactions charged above contract rate", 10); r += 1
    over = fees[fees.excess_fee > 0.005][["txn_id", "order_id", "created_at", "method", "amount", "mdr_rate", "charged_rate", "fee", "expected_fee", "excess_fee"]]
    _table(ws, over, r, money=("amount", "fee", "expected_fee", "excess_fee"), dates=("created_at",), pct=("mdr_rate", "charged_rate"))
    widths(ws, [14, 15, 13, 11, 13, 11, 12, 11, 12, 11])

    ws = wb.create_sheet("Bank_Recon")
    band(ws, "Settlements vs Bank", "Matched on UTR; amounts compared; month-end status  |  INR", "W/P PR-4", 8)
    cols = ["settlement_id", "settlement_date", "utr", "net_amount", "txn_date", "bank_amount", "difference", "status"]
    r = _table(ws, brec[cols], 4, money=("net_amount", "bank_amount", "difference"), dates=("settlement_date", "txn_date"))
    r += 1
    section(ws, r, "Gateway credits in the bank with no settlement", 8); r += 1
    _table(ws, unmatched[["txn_date", "description", "amount"]], r, money=("amount",), dates=("txn_date",))
    widths(ws, [16, 12, 15, 14, 12, 14, 12, 32]); ws.freeze_panes = "A5"

    ws = wb.create_sheet("Journal_Entries")
    band(ws, "Month-End Journal Entries", "Summary entries for November; GW-6 and GW-7 are proposed corrections  |  INR", "W/P PR-5", 5)
    header(ws, 4, ["JE", "Account", "Debit", "Credit", "Narration"]); r = 5
    for jno, narr, lines in J:
        for k, (a, dr, cr) in enumerate(lines):
            ws.cell(r, 1, jno).font = F(); ws.cell(r, 2, a).font = F()
            for col, v in ((3, dr), (4, cr)):
                c = ws.cell(r, col, v or None); c.number_format = NUM; c.font = F()
            if k == 0:
                ws.cell(r, 5, narr).font = F(9)
            r += 1
    ws.cell(r, 2, "Total").font = F(b=True)
    for col, L in ((3, "C"), (4, "D")):
        c = ws.cell(r, col, f"=SUM({L}5:{L}{r-1})"); c.number_format = NUM; c.font = F(b=True); c.border = TOTAL
    widths(ws, [8, 44, 15, 15, 52])
    wb.save(path)


def write_csvs(out, exc, scheck, fees, brec):
    exc.to_csv(os.path.join(out, "order_exceptions.csv"), index=False)
    scheck.to_csv(os.path.join(out, "settlement_check.csv"), index=False)
    fees[fees.excess_fee > 0.005].to_csv(os.path.join(out, "fee_overcharges.csv"), index=False)
    brec.to_csv(os.path.join(out, "bank_recon.csv"), index=False)
