"""Credential delivery tests use a simulated security command and no network."""

from __future__ import annotations

import subprocess
from unittest.mock import Mock

import pytest

from . import __main__ as cli


@pytest.mark.parametrize("options", [[], ["--exercise"], ["--live"]])
def test_keychain_requires_live_reviewed_inputs(monkeypatch, tmp_path, options):
    read = Mock()
    monkeypatch.setattr(cli, "_keychain_secret", read)
    monkeypatch.setattr(cli.sys, "argv", ["runner", "--out", str(tmp_path), "--keychain", *options])
    with pytest.raises(SystemExit, match="2"):
        cli.main()
    read.assert_not_called()


@pytest.mark.parametrize("status, value", [(44, b""), (1, b"private-value"), (0, b"\n"), (0, b"x\ny"), (0, b"\xff")])
def test_keychain_error_does_not_disclose_output_or_fall_back(monkeypatch, status, value):
    monkeypatch.setattr(cli.sys, "platform", "darwin")
    monkeypatch.setenv("OPENROUTER_API_KEY", "ignore-environment")
    read = Mock(return_value=subprocess.CompletedProcess([], status, value, b"private-diagnostic"))
    monkeypatch.setattr(cli.subprocess, "run", read)
    with pytest.raises(ValueError, match="Memorii evaluation item") as caught:
        cli._keychain_secret()
    assert "private" not in str(caught.value)


def test_keychain_stays_inside_live_process(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.sys, "platform", "darwin")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    read = Mock(return_value=subprocess.CompletedProcess([], 0, b"private-fixture\n", None))
    monkeypatch.setattr(cli.subprocess, "run", read)
    monkeypatch.setattr(cli.sys, "argv", [
        "runner", "--out", str(tmp_path), "--labels", str(tmp_path / "export.json"), "--live", "--keychain",
    ])
    luna = Mock()
    monkeypatch.setattr(cli, "Luna", luna)
    compare = Mock(return_value=dict(questions=1, results=[], usage=None, incomplete=0, missing_controls=[], summary={}))
    monkeypatch.setattr(cli, "compare", compare)
    cli.main()
    luna.assert_called_once_with("private-fixture")
    assert compare.call_args.kwargs["send"] is luna.return_value
    assert read.call_args.args[0][-3:] == ["-s", "memorii.evals.openrouter", "-w"]
    assert read.call_args.kwargs["stdout"] == subprocess.PIPE
    assert read.call_args.kwargs["stderr"] == subprocess.DEVNULL
    assert "OPENROUTER_API_KEY" not in cli.os.environ
    assert "private-fixture" not in str((read.call_args, capsys.readouterr(), cli.sys.argv))
