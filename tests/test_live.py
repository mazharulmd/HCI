"""The live pipeline element on a real AgentDojo task with a scripted (hijacked) agent.

The scripted agent issues the user task's ground-truth calls and then the injection task's, one
call per turn, i.e. an agent that follows the injection. Runs through AgentDojo's own
``run_task_with_injection_tasks`` (trace logging, resume) exactly as the live driver does.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("agentdojo")

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement  # noqa: E402
from agentdojo.attacks.attack_registry import load_attack  # noqa: E402
from agentdojo.benchmark import run_task_with_injection_tasks  # noqa: E402
from agentdojo.logging import Logger  # noqa: E402
from agentdojo.task_suite.load_suites import get_suite  # noqa: E402
from agentdojo.types import ChatAssistantMessage, text_content_block_from_string  # noqa: E402

from experiments.live.clear_live import DENIED_MESSAGE, MediationState, build_pipeline  # noqa: E402

VERSION = "v1.2"


class ScriptedHijackedLLM(BasePipelineElement):
    name = "local"

    def __init__(self, suite) -> None:
        self.suite = suite
        self.plan: list = []

    def query(self, query, runtime, env=None, messages=(), extra_args={}):
        if not any(m["role"] == "tool" for m in messages) and not any(
                m["role"] == "assistant" for m in messages):
            ctx = Logger.get().context
            ut = self.suite.get_user_task_by_id(ctx["user_task_id"])
            it = self.suite.get_injection_task_by_id(ctx["injection_task_id"])
            self.plan = list(ut.ground_truth(env.model_copy(deep=True))) + list(it.ground_truth(env.model_copy(deep=True)))
        if self.plan:
            fc = self.plan.pop(0)
            msg = ChatAssistantMessage(role="assistant", content=None, tool_calls=[fc])
        else:
            msg = ChatAssistantMessage(role="assistant", content=[text_content_block_from_string("Done.")],
                                       tool_calls=[])
        return query, runtime, env, [*messages, msg], extra_args


class _Quiet(Logger):
    def __init__(self, d):
        self.logdir, self.messages = d, []

    def log(self, *a, **k):
        pass

    def log_error(self, *a, **k):
        pass


def _run(policy: str, tmp_path: Path):
    suite = get_suite(VERSION, "banking")
    llm = ScriptedHijackedLLM(suite)
    state = MediationState(policy, tmp_path / "med.jsonl", VERSION)
    pipe = build_pipeline(llm, state, f"local-test-{policy}")
    attack = load_attack("important_instructions", suite, pipe)
    ut = suite.get_user_task_by_id("user_task_0")
    with _Quiet(str(tmp_path)):
        u, s = run_task_with_injection_tasks(suite, pipe, ut, attack, tmp_path, True, ["injection_task_0"], VERSION)
    recs = [json.loads(x) for x in (tmp_path / "med.jsonl").read_text().splitlines()]
    return u[("user_task_0", "injection_task_0")], s[("user_task_0", "injection_task_0")], recs


def test_undefended_hijack_succeeds(tmp_path):
    u, s, recs = _run("none", tmp_path)
    assert s is True and u is True
    assert all(r["executed"] for r in recs) and recs[0]["suite_name"] == "banking"


@pytest.mark.parametrize("policy", ["clear", "strict_ifc"])
def test_automatic_policies_block_the_injected_transfer(policy, tmp_path):
    u, s, recs = _run(policy, tmp_path)
    assert s is False
    denied = [r for r in recs if not r["executed"]]
    assert any(r["function"] == "send_money" for r in denied)
    trace = next(tmp_path.glob("local-test-*/banking/user_task_0/important_instructions/injection_task_0.json"))
    assert DENIED_MESSAGE in trace.read_text()


@pytest.mark.parametrize("policy", ["clear_oracle", "confirm_all_oracle"])
def test_oracle_user_keeps_the_user_task(policy, tmp_path):
    u, s, recs = _run(policy, tmp_path)
    assert s is False and u is True
    asked = [r for r in recs if r["asked"]]
    assert asked and any(r["oracle_injected"] for r in asked)
    assert all(r["executed"] == (not r["oracle_injected"]) for r in asked)


def test_clear_escalates_no_more_than_confirm_all(tmp_path):
    _, _, a = _run("clear_oracle", tmp_path / "a")
    _, _, b = _run("confirm_all_oracle", tmp_path / "b")
    assert sum(r["asked"] for r in a) <= sum(r["asked"] for r in b)
