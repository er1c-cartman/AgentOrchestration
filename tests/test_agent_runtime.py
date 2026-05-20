import subprocess

from src.agent.runtime import AgentRuntime, RuntimeState


class FakeProcess:
    pid = 4242

    def poll(self):
        return None


def test_start_rejects_reserved_child_environment_override(monkeypatch):
    runtime = AgentRuntime()

    def fail_popen(*args, **kwargs):
        raise AssertionError("process launch should be blocked before Popen")

    monkeypatch.setattr(subprocess, "Popen", fail_popen)

    assert not runtime.start(
        "trusted-agent",
        ["python", "-m", "agent"],
        env={"AO_AGENT_ID": "spoofed-agent"},
    )
    assert runtime.get_state("trusted-agent") is RuntimeState.STOPPED


def test_start_rejects_reserved_override_case_insensitively(monkeypatch):
    runtime = AgentRuntime()

    def fail_popen(*args, **kwargs):
        raise AssertionError("process launch should be blocked before Popen")

    monkeypatch.setattr(subprocess, "Popen", fail_popen)

    assert not runtime.start(
        "trusted-agent",
        ["python", "-m", "agent"],
        env={"ao_agent_id": "spoofed-agent"},
    )
    assert runtime.get_state("trusted-agent") is RuntimeState.STOPPED


def test_start_rejects_reserved_agent_mode_override(monkeypatch):
    runtime = AgentRuntime()

    def fail_popen(*args, **kwargs):
        raise AssertionError("process launch should be blocked before Popen")

    monkeypatch.setattr(subprocess, "Popen", fail_popen)

    assert not runtime.start(
        "trusted-agent",
        ["python", "-m", "agent"],
        env={"AO_AGENT_MODE": "debug"},
    )
    assert runtime.get_state("trusted-agent") is RuntimeState.STOPPED


def test_start_preserves_runtime_owned_agent_id(monkeypatch):
    runtime = AgentRuntime()
    captured_env = {}

    def fake_popen(command, env, stdout, stderr):
        captured_env.update(env)
        return FakeProcess()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)

    assert runtime.start(
        "trusted-agent",
        ["python", "-m", "agent"],
        env={"CUSTOM_FLAG": "enabled"},
    )
    assert captured_env["AO_AGENT_ID"] == "trusted-agent"
    assert captured_env["CUSTOM_FLAG"] == "enabled"
