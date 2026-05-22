from io import StringIO

from src.cli.main import STATUS_INTERRUPT_EXIT_CODE, _run_status_watch, cli


def test_status_command_returns_success(capsys):
    exit_code = cli(["status"])

    assert exit_code == 0
    assert "Checking agent status..." in capsys.readouterr().out


def test_status_watch_handles_keyboard_interrupt():
    output = StringIO()
    calls = {"count": 0}

    def interrupting_sleep(interval):
        calls["count"] += 1
        raise KeyboardInterrupt

    exit_code = _run_status_watch(
        interval=0,
        sleep=interrupting_sleep,
        output=output,
    )

    assert exit_code == STATUS_INTERRUPT_EXIT_CODE
    assert calls["count"] == 1
    assert output.getvalue().splitlines() == [
        "Checking agent status...",
        "Status watch stopped.",
    ]


def test_unknown_command_returns_error_without_exiting():
    exit_code = cli([])

    assert exit_code == 1
