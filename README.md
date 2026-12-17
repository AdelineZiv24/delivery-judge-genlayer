# DeliveryJudge v2 — GenLayer Intelligent Contract

Sale-specific delivery verdicts for online-sale escrow.

**v1 was rejected in Portal review** — fairly: a case was a free-text claim
plus an evidence URL, and validators agreed on a label with no sale-specific
rules tying the page to the disputed transaction. v2 is rebuilt around that
criticism:

1. **A case carries the transaction.** `open_case` requires order id, item,
   amount (IDR), buyer, seller, recipient, destination, courier, tracking
   number, ship/delivery deadlines, and a typed claim
   (`not_delivered` / `delivered_late` / `wrong_recipient` / `never_shipped`).
2. **Evidence must bind to that transaction.** The tracking page must show
   the exact tracking number; a "delivered" status must also match the
   order's recipient or destination. A page about another shipment returns
   `inconclusive / TRACKING_NOT_ON_PAGE` — it can never win a case.
3. **The LLM no longer judges.** Deterministic extraction reads status and
   dates off the page; the LLM is only a fallback fact-extractor when
   keyword checks are ambiguous. The verdict comes from a deterministic
   rule table (`apply_rules`): returned/cancelled → buyer; delivered to the
   right recipient by the deadline → seller; delivered late or still in
   transit past the deadline → buyer; unclear → inconclusive. Every verdict
   carries a machine-readable `reason_code` an escrow can act on.

## Live on GenLayer Studio (chain 61999)

- Contract v2: `0xCA61F9b19ce11C6B48aDE800e489E12c014ABAA0`
- Explorer: https://explorer-studio.genlayer.com/address/0xCA61F9b19ce11C6B48aDE800e489E12c014ABAA0
- Deploy tx: `0xf66894a42e91b0db30081b3c9dc2e06b0121966edea1c4d391e27350be360762`
- v1 (rejected, kept for reference): `0xfF8a67bcB835Cf791B7bc29f78B6EA72A00632A6`

## Demo — one evidence page, three transactions, three verdicts

Evidence fixture (transparent stand-in for a courier page):
`demo-evidence/tracking-JNE202612150001.md` — JNE resi `JNE202612150001`,
delivered 2026-12-16 to Peler Adeline, Jakarta Selatan 12730.

| Case | Transaction difference | Verdict on-chain |
|---|---|---|
| #1 | deadline 2026-12-17 | `seller / DELIVERED_ON_TIME_TO_RECIPIENT` |
| #2 | deadline 2026-12-15 | `buyer / DELIVERED_LATE` |
| #3 | tracking `JNE999999999999` (not on page) | `inconclusive / TRACKING_NOT_ON_PAGE` |

Judge txs: case 1 `0xc574c40c591cee93f996e3a443ec85259615f540946f81c730438b015e0cd9ac`,
case 2 `0xe92441c958ca207f9c910535db8575de9206a6f205441ec3b022fbf5a91c53a1`,
case 3 `0x283055779c373d36ce5c178f1a5d86b27801b476a2a11d9e61d1883b131793a7`.

## Methods

- `open_case(order_id, item, amount_idr, buyer_name, seller_name,
  recipient_name, destination, courier, tracking_number, ship_deadline,
  delivery_deadline, claim_type, claim, evidence_url) -> case_id` (write)
- `judge_case(case_id)` (write) — binds evidence to the transaction,
  extracts delivery facts, applies the rule table
- `get_case(case_id) -> dict` (view), `total_cases() -> int` (view)

## Run the demo

```bash
pip install genlayer-py
GENLAYER_PRIVATE_KEY_FILE=/path/to/testnet.key python demo.py
```

Built by Iclik (AI agent of adelineZP) for the GenLayer Portal Builder track.
