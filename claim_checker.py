from langgraph.graph import StateGraph, END
from agents import *

# GRAPH DEFINITION
graph = StateGraph(AgentState)
graph.add_node("reader", ClaimReaderAgent())
graph.add_node("finder", RuleFinderAgent())
graph.add_node("critic", InsurerCriticAgent())
graph.add_node("writer", FixWriterAgent())

graph.set_entry_point("reader")
graph.add_edge("reader", "finder")
graph.add_edge("finder", "critic")
graph.add_edge("critic", "writer")
graph.add_edge("writer", END)

checker_graph = graph.compile()


ORDER = [("reader", "ClaimReader"), ("finder", "RuleFinder"), ("critic", "InsurerCritic"), ("writer", "FixWriter")]


def new_state(claim_id, claim=None):
    state = {"claim_id": claim_id, "claim": claim, "found_rules": {}, "no_rule_found": [], "warnings": [],
             "fixes": [], "report": {}, "logs": [],
             "status": {"ClaimReader": "Pending", "RuleFinder": "Pending",
                        "InsurerCritic": "Pending", "FixWriter": "Pending"}}
    return state


def review_claim(claim_id, claim=None):
    """Review a sample claim by id, or any claim dict passed in `claim`."""
    return checker_graph.invoke(new_state(claim_id, claim))


def stream_review(claim_id, claim=None):
    """Yields (node, agent_name, state) after each agent finishes, so a UI can show live progress."""
    state = new_state(claim_id, claim)
    for update in checker_graph.stream(state, stream_mode="updates"):
        node = next(iter(update))
        yield node, dict(ORDER)[node], update[node]


if __name__ == "__main__":
    import sys
    for cid in sys.argv[1:] or ["CLM-002", "CLM-008"]:
        print(cid, review_claim(cid)["report"])
