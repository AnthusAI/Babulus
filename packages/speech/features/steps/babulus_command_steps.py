"""Behave steps for the babulus command."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

from behave import given, then, when

SPEECH_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SPEECH_DIR / "src"))


@given("the babulus-speech package metadata")
def step_metadata(context) -> None:
    context.pyproject = tomllib.loads(
        (SPEECH_DIR / "pyproject.toml").read_text(encoding="utf-8")
    )


@then('the "{command}" command runs "{target}"')
def step_command_target(context, command: str, target: str) -> None:
    assert context.pyproject["project"]["scripts"][command] == target


@when('I run the babulus command with "{arguments}"')
def step_run_babulus(context, arguments: str) -> None:
    context.completed = subprocess.run(
        [sys.executable, "-m", "babulus_speech.cli", *arguments.split()],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(SPEECH_DIR / "src"), "PATH": "/usr/bin:/bin"},
        check=False,
    )


@then("the command succeeds")
def step_command_succeeds(context) -> None:
    assert context.completed.returncode == 0, context.completed.stderr


@then('the command output lists "{word}"')
def step_command_lists(context, word: str) -> None:
    assert word in context.completed.stdout, context.completed.stdout


@given('the text "{text}"')
def step_request_text(context, text: str) -> None:
    context.request_text = text


@given('Kokoro runs on "{runtime}"')
def step_kokoro_runtime(context, runtime: str) -> None:
    from babulus_speech.tts.kokoro import KokoroBackend

    previous = KokoroBackend._is_mlx
    context.add_cleanup(setattr, KokoroBackend, "_is_mlx", previous)
    KokoroBackend._is_mlx = runtime == "mlx"


@when('the speech request key is computed for backend "{backend}" and voice "{voice}"')
def step_compute_request_key(context, backend: str, voice: str) -> None:
    from babulus_speech.speech import Voice, request_key

    context.request_key = request_key(context.request_text, Voice(backend, voice))


@then('the speech request key is "{key}"')
def step_request_key(context, key: str) -> None:
    assert context.request_key == key, context.request_key
