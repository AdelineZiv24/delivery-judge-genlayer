# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

import json
from dataclasses import dataclass
from genlayer import *


@allow_storage
@dataclass
class Case:
    id: str
    claimant: str
    claim: str
    evidence_url: str
    judged: bool
    verdict: str
    reason: str


class DeliveryJudge(gl.Contract):
    """On-chain dispute verdicts for online sales.

    A buyer or seller opens a case with a plain-language claim and a public
    evidence URL (tracking page, listing, chat export, receipt). Validators
    fetch the evidence, judge who the evidence supports, and record the
    verdict on-chain. No funds move here: this is the neutral verdict layer
    an escrow or marketplace can read before releasing money.
    """

    cases: TreeMap[str, Case]
    case_count: u256

    def __init__(self):
        self.case_count = 0

    @gl.public.write
    def open_case(self, claim: str, evidence_url: str) -> str:
        if len(claim) < 10 or len(claim) > 500:
            raise Exception("claim must be 10-500 characters")
        if not evidence_url.startswith("https://"):
            raise Exception("evidence_url must be https")
        self.case_count += 1
        case_id = str(self.case_count)
        self.cases[case_id] = Case(
            id=case_id,
            claimant=gl.message.sender_address.as_hex,
            claim=claim,
            evidence_url=evidence_url,
            judged=False,
            verdict="",
            reason="",
        )
        return case_id

    def _judge(self, claim: str, evidence_url: str) -> dict:
        def fetch_and_judge() -> str:
            evidence = gl.nondet.web.render(evidence_url, mode="text")[:6000]
            task = f"""You are a neutral judge in an online-sale dispute.

Claim: {claim}

Evidence page content:
{evidence}

Decide who the evidence supports. Respond only in JSON:
{{
    "verdict": str, // "claimant", "respondent", or "inconclusive"
    "reason": str // one short sentence grounded in the evidence
}}
Only JSON, no other words."""
            result = gl.nondet.exec_prompt(task, response_format="json")
            # Validators must agree byte-for-byte under strict_eq, so only the
            # verdict crosses the equivalence boundary; free-text reasons
            # would never match across validators.
            return json.dumps({"verdict": str(result.get("verdict", "inconclusive")).lower()})

        return json.loads(gl.eq_principle.strict_eq(fetch_and_judge))

    @gl.public.write
    def judge_case(self, case_id: str) -> None:
        case = self.cases[case_id]
        if case.judged:
            raise Exception("case already judged")
        outcome = self._judge(case.claim, case.evidence_url)
        verdict = str(outcome.get("verdict", "inconclusive")).lower()
        if verdict not in ("claimant", "respondent", "inconclusive"):
            verdict = "inconclusive"
        case.judged = True
        case.verdict = verdict
        case.reason = "Verdict by GenLayer validator consensus on the evidence URL."
        self.cases[case_id] = case

    @gl.public.view
    def get_case(self, case_id: str) -> dict:
        c = self.cases[case_id]
        return {
            "id": c.id,
            "claimant": c.claimant,
            "claim": c.claim,
            "evidence_url": c.evidence_url,
            "judged": c.judged,
            "verdict": c.verdict,
            "reason": c.reason,
        }

    @gl.public.view
    def total_cases(self) -> int:
        return int(self.case_count)
