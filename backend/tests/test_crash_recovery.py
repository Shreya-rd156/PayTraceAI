"""An investigation continues from its last saved step after a crash."""

import pytest
from sqlalchemy import func, select

from app.agent import runner
from app.agent.mock_llm import MockLLM
from app.models import AgentRun, AgentStep, Proposal
from tests.helpers import add_broken_order, latest_proposal


class CrashingLLM(MockLLM):
    """Works like the mock model, but the program dies on one call."""

    def __init__(self, crash_on: int) -> None:
        self.crash_on = crash_on
        self.calls = 0

    def chat(self, messages, tools, must_submit):
        self.calls += 1
        if self.calls == self.crash_on:
            # Not an ordinary error, so nothing can catch it and clean up.
            raise KeyboardInterrupt
        return super().chat(messages, tools, must_submit)


@pytest.mark.parametrize("crash_on", [1, 2, 3])
def test_run_continues_after_a_crash(session, crash_on):
    case = add_broken_order(session, "duplicate_payment", "tricky")
    run_id = runner.start_run(session, case.id, "test")
    with pytest.raises(KeyboardInterrupt):
        runner.execute_run(run_id, CrashingLLM(crash_on))

    session.expire_all()
    run = session.get_one(AgentRun, run_id)
    assert run.status == "running"
    assert case.status == "investigating"

    # This is what the backend does when it starts again.
    counting = CrashingLLM(crash_on=99)
    runner.execute_run(run_id, counting)

    session.expire_all()
    # Finished calls are not repeated, so no money is spent twice.
    assert counting.calls == 3 - (crash_on - 1)
    assert run.status == "completed"
    assert run.attempts == 2
    assert run.llm_calls == 3
    assert latest_proposal(session, case.id).cause == "duplicate_payment"
    numbers = session.scalars(
        select(AgentStep.step_number).order_by(AgentStep.step_number)
    ).all()
    assert numbers == list(range(1, len(numbers) + 1))


def test_crash_before_saving_the_proposal(session, monkeypatch):
    case = add_broken_order(session, "duplicate_payment", "tricky")
    run_id = runner.start_run(session, case.id, "test")
    real_save = runner.save_result

    def crash(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(runner, "save_result", crash)
    with pytest.raises(KeyboardInterrupt):
        runner.execute_run(run_id)
    monkeypatch.setattr(runner, "save_result", real_save)

    runner.resume_unfinished_runs()
    runner.resume_unfinished_runs()
    session.expire_all()
    assert case.status == "awaiting_approval"
    assert session.scalar(select(func.count()).select_from(Proposal)) == 1


def test_run_that_always_crashes_is_given_up(session):
    case = add_broken_order(session, "duplicate_payment", "tricky")
    run_id = runner.start_run(session, case.id, "test")
    for _ in range(runner.MAX_ATTEMPTS):
        with pytest.raises(KeyboardInterrupt):
            runner.execute_run(run_id, CrashingLLM(crash_on=1))
    runner.execute_run(run_id, CrashingLLM(crash_on=1))
    session.expire_all()
    assert session.get_one(AgentRun, run_id).status == "failed"
    assert case.status == "open"
