"""The simple baseline: all records in one prompt, one answer, no tools."""

import json

from app.agent.graph import read_arguments
from app.agent.llm import LLM
from app.agent.output import Finding, check_finding, not_sure
from app.agent.prompts import SINGLE_PROMPT_INSTRUCTIONS, SYSTEM_PROMPT
from app.agent.tools import SUBMIT_TOOL, collect_ids, run_lookup
from app.database import agent_engine


def investigate(llm: LLM, order_ref: str) -> tuple[Finding, int]:
    """Return the finding and its cost in micro-dollars."""
    known_ids = [order_ref]
    results = []
    with agent_engine.connect() as connection:

        def look_up(name: str, record_id: str) -> None:
            result = run_lookup(connection, name, record_id, known_ids)
            known_ids.extend(collect_ids(result))
            results.append(result)

        look_up("get_order", order_ref)
        look_up("get_gateway_transactions", order_ref)
        for record in results[1]["records"]:
            look_up("get_settlements", record["id"])
        for customer_id in {row["customer_id"] for row in results[1]["records"]}:
            look_up("find_customer_orders", customer_id)

        reply = llm.chat(
            [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT + SINGLE_PROMPT_INSTRUCTIONS,
                },
                {"role": "user", "content": json.dumps(results)},
            ],
            [SUBMIT_TOOL],
            must_submit=True,
        )
        calls = reply.message.get("tool_calls", [])
        try:
            finding = Finding.model_validate(read_arguments(calls[0]))
            finding = check_finding(connection, order_ref, finding, known_ids)
        except (IndexError, ValueError):
            finding = not_sure("The model did not return a valid answer.")
    return finding, reply.cost_micro_usd
