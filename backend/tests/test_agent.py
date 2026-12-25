"""The agent solves tricky cases, admits doubt, and respects its limits."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy import select

from app.agent import llm as llm_module
from app.agent.llm import Pacer, RealLLM, cost_of
from app.agent.runner import RunRefused, start_run
from app.agent.tools import run_lookup, tool_definitions
from app.config import settings
from app.database import agent_engine
from app.models import AgentRun, AgentStep
from datagen.scenarios import ERROR_MIX
from tests.helpers import ScriptedLLM, add_broken_order, investigate


@pytest.mark.parametrize("planted_type", ERROR_MIX)
def test_tricky_case_is_solved(session, planted_type):
    case = add_broken_order(session, planted_type, "tricky")
    proposal = investigate(session, case)
    assert proposal.source == "agent"
    assert proposal.cause == planted_type
    assert proposal.evidence_ids
    assert case.status == "awaiting_approval"


@pytest.mark.parametrize("planted_type", ERROR_MIX)
def test_weak_evidence_gives_not_sure(session, planted_type):
    case = add_broken_order(session, planted_type, "ambiguous")
    proposal = investigate(session, case)
    assert proposal.cause == "unknown"
    assert proposal.action == "manual_review"
    assert proposal.needs_review
    assert case.status == "needs_manual_review"


def test_trace_is_saved_in_order(session):
    case = add_broken_order(session, "duplicate_payment", "tricky")
    investigate(session, case)
    steps = session.scalars(select(AgentStep).order_by(AgentStep.step_number)).all()
    names = [step.name for step in steps]
    assert [step.step_number for step in steps] == list(range(1, len(steps) + 1))
    assert names[:3] == ["ask_model", "get_order", "get_gateway_transactions"]
    assert names[-2:] == ["submit_finding", "check_answer"]


def test_step_limit_stops_a_model_that_never_answers(session):
    case = add_broken_order(session, "duplicate_payment", "tricky")
    llm = ScriptedLLM([("get_order", {"id": case.order_ref})])
    proposal = investigate(session, case, llm)
    assert llm.calls == settings.run_max_llm_calls
    assert proposal.cause == "unknown"
    assert "step limit" in proposal.explanation


def test_cost_limit_stops_an_expensive_run(session):
    case = add_broken_order(session, "duplicate_payment", "tricky")
    llm = ScriptedLLM(
        [("get_order", {"id": case.order_ref})], cost=settings.run_max_cost
    )
    proposal = investigate(session, case, llm)
    assert llm.calls == 1
    assert "cost limit" in proposal.explanation


def test_daily_budget_blocks_new_runs(session):
    first = add_broken_order(session, "duplicate_payment", "tricky")
    second = add_broken_order(session, "late_settlement", "tricky")
    investigate(session, first)
    run = session.scalars(select(AgentRun)).one()
    run.cost_micro_usd = settings.daily_max_cost
    session.commit()
    with pytest.raises(RunRefused, match="budget"):
        start_run(session, second.id, "test")


def test_failed_model_call_reopens_the_case(session):
    class BrokenLLM(ScriptedLLM):
        def chat(self, messages, tools, must_submit):
            raise TimeoutError("the model did not answer")

    case = add_broken_order(session, "duplicate_payment", "tricky")
    assert investigate(session, case, BrokenLLM([])) is None
    run = session.scalars(select(AgentRun)).one()
    assert run.status == "failed"
    assert case.status == "open"


def test_cost_is_rounded_up(monkeypatch):
    monkeypatch.setattr(settings, "llm_input_price", 300_000)
    monkeypatch.setattr(settings, "llm_output_price", 2_500_000)
    assert cost_of(1_000, 100) == 550
    assert cost_of(1, 0) == 1


@pytest.mark.parametrize(
    ("planted_type", "difficulty", "is_soon"),
    [("duplicate_payment", "clear", True), ("duplicate_payment", "ambiguous", False)],
)
def test_code_works_out_the_time_gap(session, planted_type, difficulty, is_soon):
    case = add_broken_order(session, planted_type, difficulty)
    with agent_engine.connect() as connection:
        result = run_lookup(
            connection, "get_gateway_transactions", case.order_ref, [case.order_ref]
        )
    assert (result["minutes_between_payments"] <= 10) == is_soon


@pytest.mark.parametrize(
    ("difficulty", "same_amount"), [("tricky", False), ("ambiguous", True)]
)
def test_code_compares_the_amounts(session, difficulty, same_amount):
    case = add_broken_order(session, "missing_order", difficulty)
    with agent_engine.connect() as connection:
        payments = run_lookup(
            connection, "get_gateway_transactions", case.order_ref, [case.order_ref]
        )
        customer = payments["records"][0]["customer_id"]
        orders = run_lookup(connection, "find_customer_orders", customer, [customer])
    found = [
        order["same_amount_as_payment_without_order"] for order in orders["records"]
    ]
    assert payments["minutes_between_payments"] is None
    assert found == [same_amount]


def test_requests_are_spread_out(monkeypatch):
    pauses = []
    monkeypatch.setattr(settings, "llm_requests_per_minute", 10)
    monkeypatch.setattr(llm_module.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(llm_module.time, "sleep", pauses.append)
    pacer = Pacer()
    for _ in range(3):
        pacer.wait()
    assert pauses == [0, 6, 12]
    assert pacer.total_waited == 18


def test_real_client_speaks_the_openai_format(monkeypatch):
    """Send a request to a tiny local server that acts like a provider."""
    received = []

    class FakeProvider(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append(json.loads(body))
            if len(received) == 1:  # fail once, to test the retry
                self.send_response(500)
                self.end_headers()
                return
            reply = {
                "id": "1",
                "object": "chat.completion",
                "created": 1,
                "model": "test-model",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "tool_calls",
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "get_order",
                                        "arguments": '{"id": "ord_1"}',
                                    },
                                }
                            ],
                        },
                    }
                ],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 20,
                    "total_tokens": 120,
                },
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

        def log_message(self, *args):
            """Keep the test output quiet."""

    server = HTTPServer(("127.0.0.1", 0), FakeProvider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(
        settings, "llm_base_url", f"http://127.0.0.1:{server.server_port}/v1"
    )
    monkeypatch.setattr(settings, "llm_api_key", "test")
    monkeypatch.setattr(settings, "llm_model", "test-model")

    messages = [{"role": "user", "content": "Hello"}]
    reply = RealLLM().chat(messages, tool_definitions(), must_submit=False)
    server.shutdown()

    assert len(received) == 2
    assert received[1]["model"] == "test-model"
    assert len(received[1]["tools"]) == 6
    assert reply.tokens == 120
    assert reply.message["tool_calls"][0]["function"]["name"] == "get_order"
