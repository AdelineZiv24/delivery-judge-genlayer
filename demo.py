"""DeliveryJudge v2 demo: three cases, one evidence page, three verdicts.

Same tracking page for all three — the verdict changes only because the
TRANSACTION data changes, which is exactly the binding v1 lacked:
  case 1  resi matches, delivered 2026-12-16, deadline 2026-12-17
          -> seller / DELIVERED_ON_TIME_TO_RECIPIENT
  case 2  resi matches, delivered 2026-12-16, deadline 2026-12-15
          -> buyer / DELIVERED_LATE
  case 3  resi does NOT appear on the page
          -> inconclusive / TRACKING_NOT_ON_PAGE
"""
import json
import os
from genlayer_py import create_client, create_account, studionet

KEY = os.environ["GENLAYER_PRIVATE_KEY_FILE"]  # path to a local testnet key file
ADDR = "0xCA61F9b19ce11C6B48aDE800e489E12c014ABAA0"
EVIDENCE = ("https://raw.githubusercontent.com/AdelineZiv24/"
            "delivery-judge-genlayer/main/demo-evidence/tracking-JNE202612150001.md")

acct = create_account(open(KEY).read().strip())
c = create_client(chain=studionet, account=acct)
print("TOTAL_BEFORE", c.read_contract(address=ADDR, function_name="total_cases", args=[]), flush=True)


def write(fn, args):
    est = c.estimate_transaction_fees_for_write(
        address=ADDR, function_name=fn, account=acct, args=args)
    fees = {"distribution": est["distribution"], "feeValue": est["feeValue"]}
    tx = c.write_contract(address=ADDR, function_name=fn, account=acct,
                          args=args, fees=fees)
    print(fn, "TX", tx, flush=True)
    r = c.wait_for_transaction_receipt(tx, wait_until="decided",
                                       interval=5000, retries=60)
    print(fn, "STATUS", r.get("status") if isinstance(r, dict) else getattr(r, "status", None), flush=True)
    return tx


BASE = ["ORD-2026-1215-001", "Wireless earbuds", "250000",
        "Peler Adeline", "Toko Berkah Jaya", "Peler Adeline",
        "Jakarta Selatan 12730", "JNE", "JNE202612150001",
        "2026-12-15", "2026-12-17", "not_delivered",
        "Buyer claims the earbuds never arrived and asks escrow to refund.",
        EVIDENCE]

cases = []
# case 1: as-is
cases.append(BASE)
# case 2: tighter delivery deadline -> delivered late
late = list(BASE)
late[0] = "ORD-2026-1215-002"
late[10] = "2026-12-15"
late[11] = "delivered_late"
late[12] = "Buyer claims delivery missed the promised 2026-12-15 deadline."
cases.append(late)
# case 3: tracking number that is not on the evidence page
mismatch = list(BASE)
mismatch[0] = "ORD-2026-1215-003"
mismatch[8] = "JNE999999999999"
mismatch[12] = "Buyer claims this shipment never arrived; page shows another resi."
cases.append(mismatch)

start = int(c.read_contract(address=ADDR, function_name="total_cases", args=[]))
for i, args in enumerate(cases):
    cid = str(start + i + 1)
    write("open_case", args)
    print(f"CASE{cid}_OPEN", json.dumps(
        c.read_contract(address=ADDR, function_name="get_case", args=[cid]),
        default=str), flush=True)
    write("judge_case", [cid])
    print(f"CASE{cid}_JUDGED", json.dumps(
        c.read_contract(address=ADDR, function_name="get_case", args=[cid]),
        default=str), flush=True)
print("TOTAL_AFTER", c.read_contract(address=ADDR, function_name="total_cases", args=[]), flush=True)
