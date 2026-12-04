from langgraph.graph import END, START, StateGraph

from app.graphs.plan_state import PlanState


def build_aftercare_plan_graph(service, llm=None):
    """编排事实收集、规则评估、结构化建议三个确定步骤。"""

    def collect_facts(state: PlanState):
        return {
            "facts": service.collect_facts(
                state["user_id"],
                state["user_text"],
                state.get("product_id")
            )
        }

    def generate_plan(state: PlanState):
        plan = service.compose_plan(state["facts"], state["user_text"], llm=llm)
        return {"plan": plan.model_dump(mode="json")}

    graph = StateGraph(PlanState)
    graph.add_node("collect_facts", collect_facts)
    graph.add_node("generate_plan", generate_plan)
    graph.add_edge(START, "collect_facts")
    graph.add_edge("collect_facts", "generate_plan")
    graph.add_edge("generate_plan", END)
    return graph.compile()
