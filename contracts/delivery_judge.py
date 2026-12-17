# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

import json
import re
from dataclasses import dataclass
from genlayer import *

# ---------------------------------------------------------------------------
# DeliveryJudge v2 — sale-specific delivery verdicts.
#
# v1 was rejected in review for a fair reason: a case was just a free-text
# claim plus an evidence URL, and validators agreed on a label with no
# sale-specific rules tying the page to the disputed transaction.
#
# v2 fixes that structurally:
#   1. A case MUST carry the transaction itself: order id, item, amount,
#      buyer, seller, recipient, destination, courier, tracking number,
#      ship/delivery deadlines, and a typed claim.
#   2. The evidence page is checked against THAT transaction first:
#      the exact tracking number must appear on the page, and for a
#      "delivered" status the recipient/destination must match the order.
#      A page about some other shipment can never win a case.
#   3. The LLM no longer judges. It only extracts structured facts
#      (status / delivery date) when deterministic keyword checks are
#      ambiguous. The verdict is then produced by the deterministic
#      rule table in apply_rules() below — same facts, same verdict,
#      on every validator.
# ---------------------------------------------------------------------------

CLAIM_TYPES = ("not_delivered", "delivered_late", "wrong_recipient", "never_shipped")

DELIVERED_WORDS = ("delivered", "terkirim", "diterima oleh", "paket diterima",
                   "sudah diterima", "delivery successful", "proof of delivery")
RETURNED_WORDS = ("returned to sender", "return to sender", "dikembalikan ke pengirim",
                  "retur ke penjual", "returned to seller", "rts")
CANCELLED_WORDS = ("shipment cancelled", "shipment canceled", "pengiriman dibatalkan",
                   "resi dibatalkan", "cancelled by seller")
OUT_WORDS = ("out for delivery", "sedang diantar", "kurir menuju", "on delivery")
TRANSIT_WORDS = ("in transit", "dalam perjalanan", "on process", "diproses",
                 "menuju kota tujuan", "departed", "arrived at", "tiba di")

# English + Indonesian month abbreviations.
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "mei": 5,
          "jun": 6, "jul": 7, "aug": 8, "agu": 8, "sep": 9, "oct": 10,
          "okt": 10, "nov": 11, "dec": 12, "des": 12}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _tokens(text: str) -> list:
    return [t for t in re.split(r"[^a-z0-9]+", text.lower()) if len(t) >= 3]


def _valid_date(s: str) -> bool:
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if not m:
        return False
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return 2020 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31


def _find_dates(text: str) -> list:
    """All dates on the page as ISO strings (YYYY-MM-DD)."""
    out = []
    for y, mo, d in re.findall(r"\b(20\d{2})-(\d{2})-(\d{2})\b", text):
        iso = f"{y}-{mo}-{d}"
        if _valid_date(iso):
            out.append(iso)
    for d, mon, y in re.findall(
            r"\b(\d{1,2})[ ]+(jan|feb|mar|apr|may|mei|jun|jul|aug|agu|sep|oct|okt|nov|dec|des)[a-z]*[ ]+(20\d{2})\b",
            text.lower()):
        iso = f"{y}-{MONTHS[mon]:02d}-{int(d):02d}"
        if _valid_date(iso):
            out.append(iso)
    for d, mo, y in re.findall(r"\b(\d{1,2})/(\d{1,2})/(20\d{2})\b", text):
        iso = f"{y}-{int(mo):02d}-{int(d):02d}"
        if _valid_date(iso):
            out.append(iso)
    return out


def extract_facts(page: str, tracking_number: str, courier: str,
                  recipient_name: str, destination: str) -> dict:
    """Deterministic fact extraction from the evidence page text."""
    low = page.lower()
    facts = {
        "tracking_found": _norm(tracking_number) in _norm(page),
        "courier_found": bool(_tokens(courier)) and all(
            t in low for t in _tokens(courier)),
        "recipient_found": False,
        "destination_found": False,
        "status": "unknown",
        "delivered_date": "",
        "latest_date": "",
    }
    rt = _tokens(recipient_name)
    if rt:
        hits = sum(1 for t in rt if t in low)
        facts["recipient_found"] = hits >= min(2, len(rt))
    dt = _tokens(destination)
    if dt:
        facts["destination_found"] = any(t in low for t in dt)

    def has(words):
        return any(w in low for w in words)

    if has(RETURNED_WORDS):
        facts["status"] = "returned"
    elif has(CANCELLED_WORDS):
        facts["status"] = "cancelled"
    elif has(DELIVERED_WORDS):
        facts["status"] = "delivered"
    elif has(OUT_WORDS):
        facts["status"] = "out_for_delivery"
    elif has(TRANSIT_WORDS):
        facts["status"] = "in_transit"

    dates = _find_dates(page)
    if dates:
        facts["latest_date"] = max(dates)
    if facts["status"] == "delivered" and dates:
        # Date nearest to a delivered keyword wins; fall back to the
        # latest date on the page (tracking pages list events in order).
        best, best_dist = "", None
        for w in DELIVERED_WORDS:
            for m in re.finditer(re.escape(w), low):
                for dm in re.finditer(r"\b20\d{2}-\d{2}-\d{2}\b", page):
                    dist = abs(dm.start() - m.start())
                    if best_dist is None or dist < best_dist:
                        best, best_dist = dm.group(0), dist
        facts["delivered_date"] = best if best and _valid_date(best) else max(dates)
    return facts


def apply_rules(claim_type: str, delivery_deadline: str, facts: dict) -> tuple:
    """The sale-specific rule table. Pure and deterministic:
    same transaction + same facts -> same (verdict, reason_code)."""
    # Rule 0 — binding: evidence that does not show THIS shipment's
    # tracking number proves nothing about this transaction.
    if not facts["tracking_found"]:
        return ("inconclusive", "TRACKING_NOT_ON_PAGE")
    status = facts["status"]
    if status == "returned":
        return ("buyer", "RETURNED_TO_SELLER")
    if status == "cancelled":
        return ("buyer", "SHIPMENT_CANCELLED")
    if status == "delivered":
        # Delivered, but to whom? Recipient or destination must match
        # the order, otherwise this is a wrong-recipient delivery.
        if not facts["recipient_found"] and not facts["destination_found"]:
            return ("buyer", "DELIVERED_RECIPIENT_MISMATCH")
        if not facts["delivered_date"]:
            return ("inconclusive", "DELIVERED_DATE_MISSING")
        if facts["delivered_date"] > delivery_deadline:
            return ("buyer", "DELIVERED_LATE")
        return ("seller", "DELIVERED_ON_TIME_TO_RECIPIENT")
    if status in ("in_transit", "out_for_delivery"):
        if facts["latest_date"] and facts["latest_date"] > delivery_deadline:
            return ("buyer", "NOT_DELIVERED_BY_DEADLINE")
        return ("inconclusive", "STILL_IN_TRANSIT")
    return ("inconclusive", "STATUS_UNCLEAR")


@allow_storage
@dataclass
class Case:
    id: str
    opened_by: str
    # The transaction being disputed — all required, no free-floating claims.
    order_id: str
    item: str
    amount_idr: str
    buyer_name: str
    seller_name: str
    recipient_name: str
    destination: str
    courier: str
    tracking_number: str
    ship_deadline: str
    delivery_deadline: str
    claim_type: str
    claim: str
    evidence_url: str
    judged: bool
    verdict: str
    reason_code: str
    tracking_on_page: bool


class DeliveryJudge(gl.Contract):
    """Sale-specific delivery verdicts for online-sale escrow.

    A buyer opens a case with the full transaction (order, item, amount,
    parties, recipient, destination, courier, tracking number, deadlines)
    plus the courier tracking-page URL. Validators fetch that page, verify
    it is about THIS shipment (exact tracking number, recipient/destination
    match), extract the delivery status/date, and the contract's rule table
    decides: buyer / seller / inconclusive, with a machine-readable
    reason_code an escrow can act on. No funds move here.
    """

    cases: TreeMap[str, Case]
    case_count: u256

    def __init__(self):
        self.case_count = 0

    @gl.public.write
    def open_case(self, order_id: str, item: str, amount_idr: str,
                  buyer_name: str, seller_name: str, recipient_name: str,
                  destination: str, courier: str, tracking_number: str,
                  ship_deadline: str, delivery_deadline: str,
                  claim_type: str, claim: str, evidence_url: str) -> str:
        for name, val, lo, hi in (
                ("order_id", order_id, 3, 64), ("item", item, 3, 120),
                ("buyer_name", buyer_name, 3, 80),
                ("seller_name", seller_name, 3, 80),
                ("recipient_name", recipient_name, 3, 80),
                ("destination", destination, 3, 120),
                ("courier", courier, 2, 40),
                ("tracking_number", tracking_number, 6, 40),
                ("claim", claim, 10, 500)):
            if not (lo <= len(val) <= hi):
                raise Exception(f"{name} must be {lo}-{hi} characters")
        if not amount_idr.isdigit() or int(amount_idr) <= 0:
            raise Exception("amount_idr must be a positive integer string")
        if not re.fullmatch(r"[A-Za-z0-9\-]+", tracking_number):
            raise Exception("tracking_number must be alphanumeric/dashes")
        if claim_type not in CLAIM_TYPES:
            raise Exception("claim_type must be one of " + ", ".join(CLAIM_TYPES))
        if not _valid_date(ship_deadline) or not _valid_date(delivery_deadline):
            raise Exception("deadlines must be YYYY-MM-DD")
        if delivery_deadline < ship_deadline:
            raise Exception("delivery_deadline before ship_deadline")
        if not evidence_url.startswith("https://") or len(evidence_url) > 500:
            raise Exception("evidence_url must be https, max 500 chars")
        self.case_count += 1
        case_id = str(self.case_count)
        self.cases[case_id] = Case(
            id=case_id, opened_by=gl.message.sender_address.as_hex,
            order_id=order_id, item=item, amount_idr=amount_idr,
            buyer_name=buyer_name, seller_name=seller_name,
            recipient_name=recipient_name, destination=destination,
            courier=courier, tracking_number=tracking_number,
            ship_deadline=ship_deadline, delivery_deadline=delivery_deadline,
            claim_type=claim_type, claim=claim, evidence_url=evidence_url,
            judged=False, verdict="", reason_code="", tracking_on_page=False)
        return case_id

    def _judge(self, case: Case) -> dict:
        def fetch_and_apply() -> str:
            page = gl.nondet.web.render(case.evidence_url, mode="text")[:9000]
            facts = extract_facts(page, case.tracking_number, case.courier,
                                  case.recipient_name, case.destination)
            # LLM fallback ONLY as a fact extractor when deterministic
            # checks cannot settle status/date. It never picks the verdict.
            if facts["tracking_found"] and (
                    facts["status"] == "unknown"
                    or (facts["status"] == "delivered" and not facts["delivered_date"])):
                task = f"""Extract delivery facts from this courier tracking page.
Tracking number that must match: {case.tracking_number}
Recipient on the order: {case.recipient_name}, destination: {case.destination}

Page content:
{page}

Respond only in JSON:
{{
    "status": str, // "delivered", "in_transit", "out_for_delivery", "returned", "cancelled", or "unknown"
    "delivered_date": str, // YYYY-MM-DD if delivered, else ""
    "recipient_shown": bool // true if the page names the order recipient or destination
}}
Only JSON, no other words."""
                try:
                    got = gl.nondet.exec_prompt(task, response_format="json")
                    if facts["status"] == "unknown" and str(got.get("status", "")) in (
                            "delivered", "in_transit", "out_for_delivery",
                            "returned", "cancelled"):
                        facts["status"] = str(got["status"])
                    dd = str(got.get("delivered_date", ""))
                    if not facts["delivered_date"] and _valid_date(dd):
                        facts["delivered_date"] = dd
                    if got.get("recipient_shown") is True:
                        facts["recipient_found"] = True
                except Exception:
                    pass  # deterministic facts stand; rules still decide
            verdict, reason_code = apply_rules(
                case.claim_type, case.delivery_deadline, facts)
            # Only verdict + reason_code cross strict_eq: both are pure
            # functions of the transaction and the extracted facts.
            return json.dumps({"verdict": verdict, "reason_code": reason_code})

        return json.loads(gl.eq_principle.strict_eq(fetch_and_apply))

    @gl.public.write
    def judge_case(self, case_id: str) -> None:
        case = self.cases[case_id]
        if case.judged:
            raise Exception("case already judged")
        outcome = self._judge(case)
        verdict = str(outcome.get("verdict", "inconclusive"))
        reason_code = str(outcome.get("reason_code", "STATUS_UNCLEAR"))
        if verdict not in ("buyer", "seller", "inconclusive"):
            verdict, reason_code = "inconclusive", "STATUS_UNCLEAR"
        case.judged = True
        case.verdict = verdict
        case.reason_code = reason_code
        case.tracking_on_page = reason_code != "TRACKING_NOT_ON_PAGE"
        self.cases[case_id] = case

    @gl.public.view
    def get_case(self, case_id: str) -> dict:
        c = self.cases[case_id]
        return {
            "id": c.id, "opened_by": c.opened_by, "order_id": c.order_id,
            "item": c.item, "amount_idr": c.amount_idr,
            "buyer_name": c.buyer_name, "seller_name": c.seller_name,
            "recipient_name": c.recipient_name, "destination": c.destination,
            "courier": c.courier, "tracking_number": c.tracking_number,
            "ship_deadline": c.ship_deadline,
            "delivery_deadline": c.delivery_deadline,
            "claim_type": c.claim_type, "claim": c.claim,
            "evidence_url": c.evidence_url, "judged": c.judged,
            "verdict": c.verdict, "reason_code": c.reason_code,
            "tracking_on_page": c.tracking_on_page,
        }

    @gl.public.view
    def total_cases(self) -> int:
        return int(self.case_count)
