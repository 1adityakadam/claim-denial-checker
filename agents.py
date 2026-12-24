from llm import ask
from typing import TypedDict, List, Dict
from datetime import date
import json, os

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data")


def load(name):
    with open(os.path.join(DATA, name + ".json")) as f:
        return json.load(f)


CLAIMS = {c["claim_id"]: c for c in load("claims")}
PRIOR = load("prior_services")
RULES = load("rules")


class AgentState(TypedDict):
    claim_id: str
    claim: Dict
    found_rules: Dict       # line_no -> list of rules
    no_rule_found: List[int]
    warnings: List[Dict]
    fixes: List[Dict]
    report: Dict
    logs: List[str]
    status: Dict


# ---------------------------------------------------------------- rule checks (plain code, not a model)
def check_rule(rule, line, claim):
    """Returns a message if this claim line breaks the rule, else None."""
    p, kind = rule["params"], rule["kind"]
    code = line["procedure_code"]
    if kind == "diagnosis_required":
        if not set(p["diagnosis_codes"]) & set(line.get("diagnosis_codes", [])):
            return f"{code} needs one of {sorted(p['diagnosis_codes'])}; claim has {line.get('diagnosis_codes') or 'none'}"
    elif kind == "frequency":
        dos = date.fromisoformat(claim["date_of_service"])
        for s in PRIOR:
            if (s["patient_ref"] == claim["patient_ref"] and s["procedure_code"] == code
                    and 0 <= (dos - date.fromisoformat(s["date_of_service"])).days < p["days"]):
                return f"{code} already billed on {s['date_of_service']}, limit once per {p['days']} days"
    elif kind == "prior_auth":
        if not claim.get("prior_auth_number"):
            return f"{code} needs a prior authorization number"
    elif kind == "modifier_pair":
        billed = {l["procedure_code"] for l in claim["lines"]}
        if p["with_code"] in billed and p["modifier"] not in line.get("modifiers", []):
            return f"{code} billed with {p['with_code']} the same day needs modifier {p['modifier']}"
    elif kind == "min_age":
        if claim["patient_age"] < p["age"]:
            return f"{code} covered from age {p['age']}; patient is {claim['patient_age']}"
    return None


# ---------------------------------------------------------------- Agent 1
class ClaimReaderAgent:
    """Loads the claim."""

    def __call__(self, state: AgentState) -> AgentState:
        state["status"]["ClaimReader"] = "Running"
        claim = state.get("claim") or CLAIMS.get(state["claim_id"])   # a claim supplied by the user wins over the samples
        if claim is None or not claim.get("lines"):
            state["claim"] = None
            state["logs"].append("ClaimReader: claim not found or has no lines")
            state["status"]["ClaimReader"] = "Failed"
            return state
        state["claim"] = claim
        n = len(claim["lines"])
        state["logs"].append(f"ClaimReader: {n} line{'s' if n != 1 else ''} parsed")
        state["status"]["ClaimReader"] = "Done"
        return state


# ---------------------------------------------------------------- Agent 2
class RuleFinderAgent:
    """Finds the rules that name each line's procedure code. No rule found -> says so, never guesses."""

    def __call__(self, state: AgentState) -> AgentState:
        state["status"]["RuleFinder"] = "Running"
        state["found_rules"], state["no_rule_found"] = {}, []
        for line in (state["claim"] or {}).get("lines", []):
            hits = [r for r in RULES if line["procedure_code"] in r["procedure_codes"]]
            if hits:
                state["found_rules"][line["line_no"]] = hits
            else:
                state["no_rule_found"].append(line["line_no"])
        n_rules, n_gap = sum(len(v) for v in state["found_rules"].values()), len(state["no_rule_found"])
        state["logs"].append(f"RuleFinder: {n_rules} rule{'s' if n_rules != 1 else ''} matched"
                             + (f", {n_gap} line{'s' if n_gap != 1 else ''} without a rule" if n_gap else ""))
        state["status"]["RuleFinder"] = "Done"
        return state


# ---------------------------------------------------------------- Agent 3
class InsurerCriticAgent:
    """Acts like the insurer and tries to reject the claim."""

    def __call__(self, state: AgentState) -> AgentState:
        state["status"]["InsurerCritic"] = "Running"
        warnings = []
        for line in (state["claim"] or {}).get("lines", []):
            for rule in state["found_rules"].get(line["line_no"], []):
                msg = check_rule(rule, line, state["claim"])
                if msg:
                    warnings.append({"id": f"W{len(warnings) + 1}", "line_no": line["line_no"],
                                     "reason": msg, "rule_id": rule["rule_id"], "title": rule["title"]})
        state["warnings"] = warnings
        state["logs"].append(f"InsurerCritic: {len(warnings)} warning{'s' if len(warnings) != 1 else ''}")
        state["status"]["InsurerCritic"] = "Done"
        return state


# ---------------------------------------------------------------- Agent 4
class FixWriterAgent:
    """Suggests a fix for each warning and cites the same rule. Never edits the claim."""

    def __call__(self, state: AgentState) -> AgentState:
        state["status"]["FixWriter"] = "Running"
        rules = {r["rule_id"]: r for r in RULES}
        state["fixes"] = [{"warning_id": w["id"], "suggestion": rules[w["rule_id"]]["fix"],
                           "rule_id": w["rule_id"], "source": rules[w["rule_id"]]["source"]}
                          for w in state["warnings"]]
        # report: the billing worker makes the final call
        stop = None
        if state["claim"] is None:
            verdict, stop = "needs_billing_worker", "claim not found or empty"
        elif state["no_rule_found"]:
            verdict, stop = "needs_billing_worker", "no rule found for some lines"
        elif state["warnings"]:
            verdict = "fix_before_sending"
        else:
            verdict = "ready_to_send"
        state["report"] = {"claim_id": state["claim_id"], "verdict": verdict, "stop_reason": stop,
                           "warnings": state["warnings"], "fixes": state["fixes"],
                           "no_rule_found": state["no_rule_found"]}
        facts = f"Verdict: {verdict}. Stop reason: {stop}. Warnings: {[w['reason'] for w in state['warnings']]}. Fixes: {[f['suggestion'] for f in state['fixes']]}."
        state["report"]["ai_note"] = ask(facts, "You help a person who makes the final decision. In two plain sentences explain why this recommendation was reached. Use ONLY the facts given. Do not add numbers or names that are not given. Do not change the recommendation.")
        state["logs"].append(f"FixWriter: {verdict}")
        state["status"]["FixWriter"] = "Done"
        return state
