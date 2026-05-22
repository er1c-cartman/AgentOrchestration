import io
import subprocess
import sys
import time

from src.agent.runtime import AgentRuntime


class FakeProcess:
    pid = 123

    def __init__(self):
        self.stdout = io.BytesIO(b"stdout line\n")
        self.stderr = io.BytesIO(b"stderr line\n")
        self._returncode = None

    def poll(self):
        return self._returncode

    def send_signal(self, signal_number):
        self._returncode = 0

    def wait(self, timeout=None):
        self._returncode = 0
        return 0


def test_runtime_starts_stdout_and_stderr_drainers(monkeypatch):
    fake = FakeProcess()
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: fake)

    runtime = AgentRuntime()
    assert runtime.start("agent-1", ["agent-command"])

    drainers = runtime._drainers["agent-1"]
    assert len(drainers) == 2
    for thread in drainers:
        thread.join(timeout=1)
        assert not thread.is_alive()


def test_runtime_stop_joins_pipe_drainers(monkeypatch):
    fake = FakeProcess()
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: fake)

    runtime = AgentRuntime()
    assert runtime.start("agent-1", ["agent-command"])
    assert runtime.stop("agent-1")

    assert "agent-1" not in runtime._drainers


def test_runtime_large_output_process_exits_without_pipe_deadlock():
    runtime = AgentRuntime()
    command = [
        sys.executable,
        "-c",
        (
            "import sys;"
            "[sys.stdout.write('x' * 8192 + '\\n') for _ in range(128)];"
            "[sys.stderr.write('y' * 8192 + '\\n') for _ in range(128)]"
        ),
    ]

    assert runtime.start("agent-large-output", command)
    proc = runtime._processes["agent-large-output"]
    deadline = time.time() + 5
    while proc.poll() is None and time.time() < deadline:
        time.sleep(0.05)

    assert proc.poll() == 0
    runtime._join_pipe_drainers("agent-large-output")
