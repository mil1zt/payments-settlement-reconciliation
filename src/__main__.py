"""python -m payrec --data data --config config.json --out output"""
import argparse
import os
from .load import load
from .recon import order_exceptions, settlement_check, fee_audit, bank_recon, journal
from .report import write, write_csvs


def run(data_dir, config, out):
    cfg, orders, txns, setl, bank, rates = load(data_dir, config)
    exc = order_exceptions(orders, txns)
    scheck = settlement_check(txns, setl)
    fees = fee_audit(txns, rates)
    brec, unmatched = bank_recon(setl, bank, cfg)
    J, pos = journal(orders, txns, setl, brec, unmatched, exc, fees, cfg)
    os.makedirs(out, exist_ok=True)
    write(os.path.join(out, "payments_reconciliation.xlsx"), cfg, orders, txns, setl, exc, scheck, fees, brec, unmatched, J, pos)
    write_csvs(out, exc, scheck, fees, brec)
    return dict(cfg=cfg, orders=orders, txns=txns, exc=exc, scheck=scheck, fees=fees, brec=brec, unmatched=unmatched, J=J, pos=pos)


def main():
    p = argparse.ArgumentParser(description="Orders vs gateway vs bank reconciliation")
    p.add_argument("--data", default="data")
    p.add_argument("--config", default="config.json")
    p.add_argument("--out", default="output")
    a = p.parse_args()
    res = run(a.data, a.config, a.out)
    print(f"Orders {len(res['orders'])} | gateway transactions {len(res['txns'])}")
    print("Order exceptions:")
    for issue, g in res["exc"].groupby("issue"):
        print(f"  {issue:<48} {len(g):>3}   {g.amount_at_stake.sum():>12,.2f}")
    f = res["fees"]
    print(f"Fees charged above contract: {f.excess_fee.sum():,.2f} + GST {f.excess_gst.sum():,.2f} on {(f.excess_fee > 0.005).sum()} transactions")
    print("Settlements vs bank:", res["brec"].status.value_counts().to_dict())
    print(f"Unidentified gateway credits: {res['unmatched'].amount.sum():,.2f}")
    print("Month-end PayNest receivable:", res["pos"])
    print(f"Pack written to {a.out}/")


if __name__ == "__main__":
    main()
