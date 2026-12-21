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

import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from openjd import _openjd_rs
from openjd._openjd_rs import (
    ActionState,
    Document,
    EnvironmentParameterValues,
    PathFormat,
    PathMappingRule,
    SerializedSymbolTable,
    Session,
    SessionState,
    create_job,
    decode_job_template,
)

# The stub does not declare the exception classes the module registers.
SessionError: type[Exception] = getattr(_openjd_rs, "SessionError")

_EXTS = ["EXPR", "ENV_PARAMS"]
_JT = Document.job_template()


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
    values = step.environment_parameters_for(document=_JT, environment="Lic")
    assert values is not None
    session = _session(tmp_path)
    try:
        identifier = session.enter_environment(
            environment=job.job_environments[0], parameters=values
        )
        _settle(session)
        _assert_succeeded(session)
        assert session.environment_parameters(identifier=identifier) == values
        session.exit_environment(identifier=identifier)
        _settle(session)
        _assert_succeeded(session)
        assert session.environment_parameters(identifier=identifier) is None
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
        assert session.environment_parameters(identifier=identifier) is None
        assert session.environment_parameters(identifier="not-entered") is None
    finally:
        session.cleanup()


def test_values_for_another_environment_are_refused(tmp_path: Path) -> None:
    job = _job(tmp_path / "out.txt")
    values = job.steps[0].environment_parameters_for(document=_JT, environment="Lic")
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


_INVALID = "Environment 'Lic': invalid Environment parameter values: "
_LONG_PATH = "/src/" + "a" * 32_769
# A long parameter name is quoted shortened, as openjd-sessions quotes it.
_LONG_NAME = "N" * 120
_SHORT_NAME = "N" * 50 + "..." + "N" * 50


@pytest.mark.parametrize(
    "values, message",
    [
        pytest.param(
            {"name": "Seats", "type": "int", "value": "1"},
            _INVALID + "the values table is not a JSON array of entries.",
            id="not-an-array",
        ),
        pytest.param(
            [{"name": "A.B", "type": "int", "value": "1"}],
            _INVALID + "'A.B' is not a parameter name; each entry must be keyed by the bare name.",
            id="dotted-name",
        ),
        pytest.param(
            [
                {"name": "Seats", "type": "int", "value": "1"},
                {"name": "Seats", "type": "int", "value": "2"},
            ],
            _INVALID + "parameter 'Seats' appears more than once.",
            id="duplicate",
        ),
        pytest.param(
            [{"name": "Seats", "type": "int"}],
            _INVALID + "parameter 'Seats' has no 'value'.",
            id="no-value",
        ),
        pytest.param(
            [{"name": "Seats", "type": "bogus", "value": "1"}],
            _INVALID
            + "parameter 'Seats': type 'bogus' is not an expression type (Unknown type string: bogus).",
            id="not-an-expression-type",
        ),
        pytest.param(
            [{"name": "Seats", "type": "nulltype", "value": None}],
            _INVALID
            + "parameter 'Seats': type 'nulltype' is not the type of an Environment parameter.",
            id="not-an-environment-parameter-type",
        ),
        pytest.param(
            [{"name": "Seats", "type": "int", "value": "four"}],
            _INVALID
            + "parameter 'Seats': Cannot convert 'four' to int: invalid digit found in string.",
            id="value-not-of-its-type",
        ),
        pytest.param(
            [{"name": "Dir", "type": "path", "value": _LONG_PATH}],
            "Failed to apply path mapping to Env.Param.Dir: the path is 32774 bytes long, more "
            "than the limit of 32768 bytes",
            id="path-too-long",
        ),
        pytest.param(
            [5],
            _INVALID + "entry 0 has no string 'name'.",
            id="entry-not-an-object",
        ),
        pytest.param(
            [{"name": "Seats", "value": "1"}],
            _INVALID + "parameter 'Seats' has no string 'type'.",
            id="no-type",
        ),
        pytest.param(
            [{"name": "1abc", "type": "int", "value": "1"}],
            _INVALID + "'1abc' is not a parameter name; a name is a letter or '_' followed by "
            "letters, digits, or '_'.",
            id="not-an-identifier",
        ),
        pytest.param(
            [{"name": "Dir", "type": "path", "value": 5}],
            _INVALID + "parameter 'Dir': a path value must be a string.",
            id="path-not-a-string",
        ),
        pytest.param(
            [{"name": "Dir", "type": "list[path]", "value": "/src/a"}],
            _INVALID + "parameter 'Dir': a list[path] value must be a list of strings.",
            id="list-path-not-a-list",
        ),
        pytest.param(
            [
                {"name": _LONG_NAME, "type": "int", "value": "1"},
                {"name": _LONG_NAME, "type": "int", "value": "2"},
            ],
            _INVALID + f"parameter '{_SHORT_NAME}' appears more than once.",
            id="long-name-shortened",
        ),
        pytest.param(
            [{"name": _LONG_NAME, "type": "path", "value": _LONG_PATH}],
            f"Failed to apply path mapping to Env.Param.{_SHORT_NAME}: the path is 32774 bytes "
            "long, more than the limit of 32768 bytes",
            id="long-name-shortened-in-path-error",
        ),
        pytest.param(
            [{"name": "Dir", "type": "list[path]", "value": ["/src/a", _LONG_PATH]}],
            "Failed to apply path mapping to Env.Param.Dir: the path is 32774 bytes long, more "
            "than the limit of 32768 bytes",
            id="list-path-element-too-long",
        ),
    ],
)
def test_a_values_symbol_table_of_the_wrong_form_is_refused(
    tmp_path: Path, values: Any, message: str
) -> None:
    # openjd-sessions checks the form of the symbol table, not the values against
    # the parameter definitions, and refuses before anything is recorded.
    job = _job(tmp_path / "out.txt")
    parameters = EnvironmentParameterValues(
        document=_JT,
        environment="Lic",
        values=SerializedSymbolTable.from_json_str(json.dumps(values)),
    )
    session = _session(tmp_path)
    try:
        with pytest.raises(SessionError) as excinfo:
            session.enter_environment(environment=job.job_environments[0], parameters=parameters)
        assert str(excinfo.value) == message
        assert session.environments_entered == []
        assert session.state == SessionState.READY
    finally:
        session.cleanup()


def test_values_are_not_checked_against_the_definitions(tmp_path: Path) -> None:
    # A STRING for an INT definition, and values for an Environment that
    # declares no parameters, are entered as given: openjd-sessions does not
    # check values against the definitions, and job creation computes them.
    out = tmp_path / "out.txt"
    job = _job(out)
    cases = [
        (0, [("Seats", "string", "many"), ("Dir", "path", "/src/a")]),
        (1, [("X", "int", "1")]),
    ]
    for environment, entries in cases:
        env = job.job_environments[environment]
        parameters = EnvironmentParameterValues(
            document=_JT,
            environment=env.name,
            values=SerializedSymbolTable.from_json_str(
                json.dumps([{"name": n, "type": t, "value": v} for n, t, v in entries])
            ),
        )
        session_root = tmp_path / env.name
        session_root.mkdir()
        session = _session(session_root)
        try:
            identifier = session.enter_environment(environment=env, parameters=parameters)
            _settle(session)
            _assert_succeeded(session)
            assert session.environment_parameters(identifier=identifier) == parameters
        finally:
            session.cleanup()
    assert out.read_text() == "enter|many|/dst/a|/src/a\n"


def test_parameters_must_be_environment_parameter_values(tmp_path: Path) -> None:
    job = _job(tmp_path / "out.txt")
    session = _session(tmp_path)
    try:
        with pytest.raises(TypeError) as excinfo:
            session.enter_environment(
                environment=job.job_environments[0],
                parameters={"environment": "Lic"},  # type: ignore[arg-type]
            )
        assert str(excinfo.value) == (
            "'dict' object is not an instance of 'EnvironmentParameterValues'"
        )
        assert session.environments_entered == []
    finally:
        session.cleanup()
