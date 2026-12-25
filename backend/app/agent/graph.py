"""The investigation as a LangGraph graph.

    think ──> look_up ──> think ──> ... ──> look_up ──> check ──> end

- think:   ask the model what to do next
- look_up: run the lookups it asked for, or accept its answer
- check:   compare the answer with the database

LangGraph saves the state after every node. After a crash, the graph continues
from the last saved node, so a node that was interrupted runs again. That is
safe here because no node changes any business record.
"""

import json
import operator
import time
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from app.agent.llm import LLM
from app.agent.output import Finding, check_finding, not_sure
from app.agent.prompts import AGENT_INSTRUCTIONS, SYSTEM_PROMPT, case_message
from app.agent.tools import collect_ids, run_lookup, tool_definitions
from app.config import settings
from app.database import agent_engine

MAX_CALLS_PER_TURN = 8


class AgentState(TypedDict):
    order_ref: str
    # operator.add means: append new items instead of replacing the list.
    messages: Annotated[list[dict[str, Any]], operator.add]
    steps: Annotated[list[dict[str, Any]], operator.add]
    known_ids: Annotated[list[str], operator.add]
    llm_calls: Annotated[int, operator.add]
    tokens: Annotated[int, operator.add]
    cost_micro_usd: Annotated[int, operator.add]
    duration_ms: Annotated[int, operator.add]
    finding: dict[str, Any] | None


def first_state(order_ref: str, gateway_ref: str | None) -> AgentState:
    return {
        "order_ref": order_ref,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT + AGENT_INSTRUCTIONS},
            {"role": "user", "content": case_message(order_ref, gateway_ref)},
        ],
        "steps": [],
        "known_ids": [order_ref] + ([gateway_ref] if gateway_ref else []),
        "llm_calls": 0,
        "tokens": 0,
        "cost_micro_usd": 0,
        "duration_ms": 0,
        "finding": None,
    }


def limit_reached(state: AgentState) -> str | None:
    """Explain which limit was reached, if any."""
    if state["llm_calls"] >= settings.run_max_llm_calls:
        return "The agent reached its step limit without an answer."
    if state["cost_micro_usd"] >= settings.run_max_cost:
        return "The agent reached its cost limit without an answer."
    if state["duration_ms"] >= settings.run_max_seconds * 1000:
        return "The agent reached its time limit without an answer."
    return None


def step(name: str, step_input: dict, step_output: dict, started: float) -> dict:
    """One line of the trace shown on the case page."""
    return {
        "name": name,
        "input": step_input,
        "output": step_output,
        "duration_ms": round((time.monotonic() - started) * 1000),
    }


def read_arguments(call: dict[str, Any]) -> dict[str, Any]:
    """The model writes its arguments as JSON text, which can be broken."""
    try:
        arguments = json.loads(call["function"]["arguments"])
    except json.JSONDecodeError:
        return {}
    return arguments if isinstance(arguments, dict) else {}


def build_graph(llm: LLM, checkpointer: BaseCheckpointSaver | None = None):
    def think(state: AgentState) -> dict[str, Any]:
        started = time.monotonic()
        reason = limit_reached(state)
        if reason:
            done = step("stop", {}, {"reason": reason}, started)
            return {"finding": not_sure(reason).model_dump(), "steps": [done]}

        # On its last turn the model has to give an answer.
        last_turn = state["llm_calls"] + 1 == settings.run_max_llm_calls
        reply = llm.chat(state["messages"], tool_definitions(), must_submit=last_turn)
        calls = reply.message.get("tool_calls", [])
        done = step(
            "ask_model",
            {"turn": state["llm_calls"] + 1},
            {
                "chosen_tools": [call["function"]["name"] for call in calls],
                "tokens": reply.tokens,
            },
            started,
        )
        return {
            "messages": [reply.message],
            "steps": [done],
            "llm_calls": 1,
            "tokens": reply.tokens,
            "cost_micro_usd": reply.cost_micro_usd,
            "duration_ms": done["duration_ms"],
        }

    def look_up(state: AgentState) -> dict[str, Any]:
        calls = state["messages"][-1].get("tool_calls", [])
        if not calls:
            reminder = "Use a lookup tool, or call submit_finding with your answer."
            return {"messages": [{"role": "user", "content": reminder}]}

        messages, steps, new_ids = [], [], []
        finding = None
        with agent_engine.connect() as connection:
            for number, call in enumerate(calls):
                started = time.monotonic()
                name = call["function"]["name"]
                arguments = read_arguments(call)

                if number >= MAX_CALLS_PER_TURN:
                    result = {"tool": name, "error": "Too many calls in one turn."}
                elif name == "submit_finding":
                    try:
                        finding = Finding.model_validate(arguments).model_dump()
                        result = {"tool": name, "accepted": True}
                    except ValidationError as error:
                        result = {"tool": name, "error": str(error)[:500]}
                else:
                    result = run_lookup(
                        connection, name, arguments.get("id"), state["known_ids"]
                    )
                    new_ids += collect_ids(result)

                steps.append(step(name, arguments, result, started))
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(result),
                    }
                )
        return {
            "messages": messages,
            "steps": steps,
            "known_ids": new_ids,
            "duration_ms": sum(item["duration_ms"] for item in steps),
            "finding": finding,
        }

    def check(state: AgentState) -> dict[str, Any]:
        started = time.monotonic()
        finding = Finding.model_validate(state["finding"])
        with agent_engine.connect() as connection:
            checked = check_finding(
                connection, state["order_ref"], finding, state["known_ids"]
            )
        result = {"cause": checked.cause, "changed": checked.cause != finding.cause}
        done = step("check_answer", {"cause": finding.cause}, result, started)
        return {"finding": checked.model_dump(), "steps": [done]}

    graph = StateGraph(AgentState)
    graph.add_node("think", think)
    graph.add_node("look_up", look_up)
    graph.add_node("check", check)
    graph.add_edge(START, "think")
    graph.add_conditional_edges(
        "think", lambda state: "check" if state["finding"] else "look_up"
    )
    graph.add_conditional_edges(
        "look_up", lambda state: "check" if state["finding"] else "think"
    )
    graph.add_edge("check", END)
    return graph.compile(checkpointer=checkpointer)
