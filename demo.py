import json
import os
from genlayer_py import create_client, create_account, studionet
KEY=os.environ["GENLAYER_PRIVATE_KEY_FILE"]  # path to a local testnet key file
ADDR="0xfF8a67bcB835Cf791B7bc29f78B6EA72A00632A6"
acct=create_account(open(KEY).read().strip())
c=create_client(chain=studionet, account=acct)
print("SCHEMA", json.dumps(c.get_contract_schema(ADDR), default=str)[:800], flush=True)
print("TOTAL", c.read_contract(address=ADDR, function_name="total_cases", args=[]), flush=True)
def write(fn,args):
    est=c.estimate_transaction_fees_for_write(address=ADDR,function_name=fn,account=acct,args=args)
    fees={"distribution":est["distribution"],"feeValue":est["feeValue"]}
    tx=c.write_contract(address=ADDR,function_name=fn,account=acct,args=args,fees=fees)
    print(fn,"TX",tx,flush=True)
    r=c.wait_for_transaction_receipt(tx,wait_until="decided",interval=5000,retries=60)
    print(fn,"STATUS",r.get("status") if isinstance(r,dict) else getattr(r,"status",None),flush=True)
    return tx
write("open_case",["The seller promised this page describes GenLayer intelligent contracts, but I say it does not mention them at all.","https://docs.genlayer.com/"])
print("CASE1", c.read_contract(address=ADDR,function_name="get_case",args=["1"]),flush=True)
write("judge_case",["1"])
print("CASE1_JUDGED", c.read_contract(address=ADDR,function_name="get_case",args=["1"]),flush=True)
