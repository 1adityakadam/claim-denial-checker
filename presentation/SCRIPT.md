# Claim Denial Checker: rehearsal script (about 3 minutes)

Slides in `claim-denial-checker.pptx` follow this script in order.

## Slide 1: Title (15 sec)
"Hi everyone. This is Claim Denial Checker. Catches avoidable insurance denials before a claim is sent. It is a team of four AI agents, and a person always makes the final decision."

## Slide 2: The problem (30 sec)
"Clinics send medical claims to insurers, and many get denied for avoidable reasons: a missing diagnosis, a service repeated too soon, or no prior authorization. Every denial costs time and money to rework. We want to catch the problem before the claim goes out."

## Slide 3: How it works (60 sec)
"The system has four agents. Each has one job and passes shared state to the next through a LangGraph pipeline."
1. "The Claim Reader. Loads the claim and its lines."
2. "The Rule Finder. Finds the coverage rules for each line. No rule found means it says so, never guesses."
3. "The Insurer Critic. Acts like the insurer and tries to reject the claim using plain-code checks."
4. "The Fix Writer. Suggests a fix that cites the same rule as the warning."
"Plain code does the math and the rule checks, so a model never decides whether a rule is broken. An LLM only adds a short plain-language note at the end."

## Slide 4: Sample run (45 sec)
"Claim CLM-002 bills a knee scan, but the diagnosis on the claim is unrelated. Rule R-001 needs a knee diagnosis, so the verdict is fix before sending, with the fix text from that same rule. Claim CLM-008 has a procedure with no matching rule. The system doesn't guess. It sends the claim to a billing worker."

## Slide 5: The human decision (15 sec)
"A billing worker makes the final call. The agents never give medical advice. The system only recommends."

## Slide 6: What's next (15 sec)
"Next we can add: real coverage rules and search, approval tokens before sending, tests and retrieval scoring. Thank you. Any questions?"

## Likely questions
- **Who decides if a rule is broken?** Plain code does. The agents only choose which rules to apply and explain the result.
- **What if no rule matches?** It says so and hands the claim to a billing worker. It never guesses.
- **Is the data real?** No, all claims and rules are synthetic.

## Live demo
```bash
cd ~/Downloads/claim-denial-checker
python claim_checker.py CLM-002 CLM-008
streamlit run streamlit_dashboard.py
```
