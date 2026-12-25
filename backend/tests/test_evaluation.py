"""The evaluation is fair, keeps the answers secret and labels fake results."""

import sys
from pathlib import Path

import pytest
from openai import OpenAIError
from sqlalchemy import select

from app.models import EvalAnswer, EvalRun
from datagen.generate import generate
from evaluation import run


def run_evaluation(monkeypatch, *arguments) -> None:
    monkeypatch.setattr(sys, "argv", ["run", *arguments])
    run.main()


def test_all_methods_are_scored_and_marked_as_mock(
    owner_session, client, monkeypatch, capsys
):
    generate(owner_session)
    run_evaluation(monkeypatch, "--split", "dev")

    runs = {item.method: item for item in owner_session.scalars(select(EvalRun))}
    assert set(runs) == {"rules", "single_prompt", "agent"}
    assert all(item.case_count == 60 for item in runs.values())
    assert runs["agent"].is_mock and runs["single_prompt"].is_mock
    assert "Do not report" in capsys.readouterr().out

    # The rules must be right on every clear and every ambiguous case.
    answers = owner_session.scalars(select(EvalAnswer).filter_by(split="dev"))
    expected = sum(answer.difficulty != "tricky" for answer in answers)
    assert runs["rules"].correct_count == expected

    # The website shows real measurements only.
    shown = client.get("/api/evaluation").json()
    assert [item["method"] for item in shown] == ["rules"]


def test_final_cases_need_confirmation(owner_session, monkeypatch):
    generate(owner_session)
    with pytest.raises(SystemExit, match="confirm-final"):
        run_evaluation(monkeypatch, "--split", "test")


def test_a_limited_run_is_not_saved(owner_session, monkeypatch):
    generate(owner_session)
    run_evaluation(monkeypatch, "--split", "dev", "--limit", "3")
    assert owner_session.scalars(select(EvalRun)).all() == []


def test_agent_code_never_mentions_the_answers():
    folder = Path(__file__).parent.parent / "app" / "agent"
    for file in folder.glob("*.py"):
        source = file.read_text(encoding="utf-8")
        for secret in ("EvalAnswer", "eval.", "planted_type", "evaluation."):
            assert secret not in source, f"{file.name} mentions {secret}"


def test_a_busy_provider_is_tried_again(owner_session, monkeypatch, capsys):
    generate(owner_session)
    real_run_case, calls = run.run_case, []

    def fail_once(*args):
        calls.append(args)
        if len(calls) == 1:
            raise OpenAIError("busy")
        return real_run_case(*args)

    monkeypatch.setattr(run, "run_case", fail_once)
    monkeypatch.setattr(run.time, "sleep", lambda seconds: None)
    run_evaluation(monkeypatch, "--split", "dev", "--method", "agent", "--limit", "2")
    assert len(calls) == 3
    assert "2/2" in capsys.readouterr().out
