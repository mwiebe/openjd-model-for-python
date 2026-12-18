# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Entering an Environment with a Step's ``ENV_PARAMS`` values (RFC 0010).

``Session.enter_environment(parameters=...)`` takes the Step's
``environment_parameters`` entry for the Environment. Its values are bound
as ``Env.Param.<name>`` (a PATH value path-mapped) and
``Env.RawParam.<name>`` for the Environment's actions, and are kept until it
is exited.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

import pytest

from openjd import _openjd_rs
from openjd._openjd_rs import (
    ActionState,
    PathFormat,
    PathMappingRule,
    Session,
    SessionState,
    create_job,
    decode_job_template,
)

# The stub does not declare the exception classes the module registers.
SessionError: type[Exception] = getattr(_openjd_rs, "SessionError")

_EXTS = ["EXPR", "ENV_PARAMS"]


def _writer(out: Path, *fields: str) -> dict[str, Any]:
    """An action that appends ``fields``, joined by ``|``, as a line of ``out``."""
    code = "import sys; open(sys.argv[1], 'a').write('|'.join(sys.argv[2:]) + '\\n')"
    return {"command": sys.executable, "args": ["-c", code, str(out), *fields]}


def _settle(session: Session) -> None:
    deadline = time.monotonic() + 30
    while session.state == SessionState.RUNNING and time.monotonic() < deadline:
        time.sleep(0.05)
    assert session.state != SessionState.RUNNING, "action did not finish within 30s"


def _assert_succeeded(session: Session) -> None:
    status = session.action_status
    assert status is not None
    assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)


def _job(out: Path) -> Any:
    template = {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": _EXTS,
        "name": "J",
        "jobEnvironments": [
            {
                "name": "Lic",
                "envParameterDefinitions": [
                    {"name": "Seats", "type": "INT", "default": 1},
                    {"name": "Dir", "type": "PATH", "default": "/src/a"},
                ],
                "script": {
                    "actions": {
                        "onEnter": _writer(
                            out,
                            "enter",
                            "{{Env.Param.Seats}}",
                            "{{Env.Param.Dir}}",
                            "{{Env.RawParam.Dir}}",
                        ),
                        "onExit": _writer(out, "exit", "{{Env.Param.Seats}}"),
                    }
                },
            },
            {"name": "Other", "variables": {"A": "b"}},
        ],
        "steps": [
            {
                "name": "S",
                "dependencies": [{"environment": "Lic", "parameters": {"Seats": 4}}],
                "script": {"actions": {"onRun": {"command": sys.executable, "args": ["-c", ""]}}},
            }
        ],
    }
    return create_job(
        job_template=decode_job_template(template=template, supported_extensions=_EXTS),
        job_parameter_values={},
    )


def _session(tmp_path: Path) -> Session:
    return Session(
        session_id="s",
        job_parameter_values={},
        session_root_directory=str(tmp_path),
        path_mapping_rules=[
            PathMappingRule(
                source_path_format=PathFormat.POSIX, source_path="/src", destination_path="/dst"
            )
        ],
    )


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX source paths map to POSIX paths")
def test_the_values_are_bound_until_the_environment_is_exited(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    job = _job(out)
    step = job.steps[0]
    values = step.environment_parameters_for("Lic")
    assert values is not None
    session = _session(tmp_path)
    try:
        identifier = session.enter_environment(
            environment=job.job_environments[0], parameters=values
        )
        _settle(session)
        _assert_succeeded(session)
        assert session.environment_parameters(identifier) == values
        session.exit_environment(identifier=identifier)
        _settle(session)
        _assert_succeeded(session)
        assert session.environment_parameters(identifier) is None
        # The PATH value is path-mapped in Env.Param and not in Env.RawParam,
        # and onExit sees the values the Environment was entered with.
        assert out.read_text() == "enter|4|/dst/a|/src/a\nexit|4\n"
    finally:
        session.cleanup()


def test_without_values_an_environment_has_none(tmp_path: Path) -> None:
    job = _job(tmp_path / "out.txt")
    session = _session(tmp_path)
    try:
        identifier = session.enter_environment(environment=job.job_environments[1])
        _settle(session)
        _assert_succeeded(session)
        assert session.environment_parameters(identifier) is None
        assert session.environment_parameters("not-entered") is None
    finally:
        session.cleanup()


def test_values_for_another_environment_are_refused(tmp_path: Path) -> None:
    job = _job(tmp_path / "out.txt")
    values = job.steps[0].environment_parameters_for("Lic")
    session = _session(tmp_path)
    try:
        with pytest.raises(SessionError) as excinfo:
            session.enter_environment(environment=job.job_environments[1], parameters=values)
        assert str(excinfo.value) == (
            "Environment 'Other': invalid Environment parameter values: the values are for "
            "Environment 'Lic'."
        )
        assert session.environments_entered == []
    finally:
        session.cleanup()


def test_without_values_an_action_that_reads_one_fails(tmp_path: Path) -> None:
    job = _job(tmp_path / "out.txt")
    session = _session(tmp_path)
    try:
        session.enter_environment(environment=job.job_environments[0])
        _settle(session)
        status = session.action_status
        assert status is not None
        assert status.state == ActionState.FAILED
        assert status.fail_message == (
            "Failed to resolve argument: Undefined variable: 'Env.Param.Seats'.\n"
            "  Env.Param.Seats\n"
            "  ~~~~~~~~~~^~~~~"
        )
    finally:
        session.cleanup()
