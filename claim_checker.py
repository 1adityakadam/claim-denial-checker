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


def review_claim(claim_id):
    state = {"claim_id": claim_id, "claim": None, "found_rules": {}, "no_rule_found": [], "warnings": [],
             "fixes": [], "report": {}, "logs": [],
             "status": {"ClaimReader": "Pending", "RuleFinder": "Pending",
                        "InsurerCritic": "Pending", "FixWriter": "Pending"}}
    return checker_graph.invoke(state)


if __name__ == "__main__":
    import sys
    for cid in sys.argv[1:] or ["CLM-002", "CLM-008"]:
        print(cid, review_claim(cid)["report"])
