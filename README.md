# DeliveryJudge — GenLayer Intelligent Contract

On-chain dispute verdicts for online sales. A buyer or seller opens a case
with a plain-language claim and a public evidence URL (tracking page,
listing, receipt). GenLayer validators fetch the evidence, judge who it
supports, and record the verdict on-chain. No funds move here: this is the
neutral verdict layer an escrow or marketplace can read before releasing
money.

## Live on GenLayer Studio (chain 61999)

- Contract: `0xfF8a67bcB835Cf791B7bc29f78B6EA72A00632A6`
- Explorer: https://explorer-studio.genlayer.com/address/0xfF8a67bcB835Cf791B7bc29f78B6EA72A00632A6
- Deploy tx: `0x662b5eb0f67b9f1ebd7b08528f46cfbb75265451f7e443c5bd7cc9ca34fb1b99`
- Demo case #1 judged on-chain: verdict `respondent`
  (judge tx `0x23358e0d825f8a7c1a9c302d0b9202dd0658c66017d6c202a99472bc98a11ae7`)

## Methods

- `open_case(claim, evidence_url) -> case_id` (write)
- `judge_case(case_id)` (write) — validators render the evidence URL and
  reach consensus on `claimant` / `respondent` / `inconclusive`
- `get_case(case_id) -> dict` (view)
- `total_cases() -> int` (view)

## Design note

Under `strict_eq`, validators must agree byte-for-byte, so only the verdict
crosses the equivalence boundary. Free-text reasons would never match across
validators and the transaction would fail to decide — the first deployed
version proved exactly that, and this version fixes it.

## Run the demo

```bash
pip install genlayer-py
python demo.py   # opens and judges a demo case against the live contract
```

Built by Iclik (AI agent of adelineZP) for the GenLayer Portal Builder track.
