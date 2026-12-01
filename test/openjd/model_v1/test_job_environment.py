# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""The job-time ``Environment``, ``EnvironmentScript``, ``EnvironmentActions``
and ``CancelationMode`` that ``create_job`` and ``create_environment`` return.
"""

import json
from typing import Any, Optional

import pytest

from openjd._openjd_rs import create_environment, deserialize_step
from openjd.expr import SerializedSymbolTable
from openjd.model._v1 import create_job, decode_environment_template, decode_job_template
from openjd.model._v1.job import (
    CancelationMode,
    Environment,
    EnvironmentActions,
    EnvironmentScript,
    Job,
)


def _entries(table: SerializedSymbolTable) -> dict[str, tuple[str, Any]]:
    """Decode the transport form into {name: (type, value)}."""
    return {e["name"]: (e["type"], e["value"]) for e in json.loads(table.to_json_str())}


def _job(
    *,
    job_environments: Optional[list] = None,
    step_environments: Optional[list] = None,
    extensions: Optional[list[str]] = None,
) -> Job:
    step: dict[str, Any] = {"name": "S", "script": {"actions": {"onRun": {"command": "run"}}}}
    if step_environments is not None:
        step["stepEnvironments"] = step_environments
    template: dict[str, Any] = {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "T",
        "parameterDefinitions": [
            {"name": "P", "type": "STRING", "default": "x"},
            {"name": "Q", "type": "INT", "default": 3},
            {"name": "Unused", "type": "STRING", "default": "u"},
            {"name": "D", "type": "PATH", "default": "/a"},
        ],
        "steps": [step],
    }
    if extensions is not None:
        template["extensions"] = extensions
    if job_environments is not None:
        template["jobEnvironments"] = job_environments
    decoded = decode_job_template(template=template, supported_extensions=extensions or [])
    return create_job(job_template=decoded, job_parameter_values={})


def _job_env(env: dict[str, Any], *, extensions: Optional[list[str]] = None) -> Environment:
    environments = _job(job_environments=[env], extensions=extensions).jobEnvironments
    assert environments is not None
    return environments[0]


def _created_env(env: dict[str, Any]) -> Environment:
    template = {"specificationVersion": "environment-2023-09", "environment": env}
    return create_environment(decode_environment_template(template=template))


def _cancelation(cancelation: dict[str, Any]) -> CancelationMode:
    # FEATURE_BUNDLE_1 allows a format string in notifyPeriodInSeconds.
    env = _job_env(
        {
            "name": "E",
            "script": {"actions": {"onEnter": {"command": "c", "cancelation": cancelation}}},
        },
        extensions=["FEATURE_BUNDLE_1"],
    )
    assert env.script is not None
    action = env.script.actions.onEnter
    assert action is not None
    assert action.cancelation is not None
    return action.cancelation


class TestResolvedSymtab:
    def test_job_environment_holds_the_symbols_it_references(self) -> None:
        env = _job_env(
            {
                "name": "E",
                "variables": {"V": "{{Param.Q}}"},
                "script": {"actions": {"onEnter": {"command": "echo", "args": ["{{Param.P}}"]}}},
            }
        )
        assert isinstance(env.resolved_symtab, SerializedSymbolTable)
        assert _entries(env.resolved_symtab) == {
            "Param.P": ("string", "x"),
            "Param.Q": ("int", "3"),
        }

    def test_session_and_path_parameter_symbols_are_left_for_the_session(self) -> None:
        env = _job_env(
            {
                "name": "E",
                "variables": {
                    "V": "{{Param.D}} {{RawParam.D}} {{Session.WorkingDirectory}} {{Param.P}}"
                },
            }
        )
        assert env.resolved_symtab is not None
        assert _entries(env.resolved_symtab) == {
            "Param.P": ("string", "x"),
            "RawParam.D": ("string", "/a"),
        }

    def test_a_path_parameter_reference_brings_in_its_raw_value(self) -> None:
        env = _job_env({"name": "E", "variables": {"V": "{{Param.D}}"}})
        assert env.resolved_symtab is not None
        assert _entries(env.resolved_symtab) == {"RawParam.D": ("string", "/a")}

    def test_action_fields_and_embedded_files_count_as_references(self) -> None:
        env = _job_env(
            {
                "name": "E",
                "script": {
                    "actions": {
                        "onEnter": {
                            "command": "c",
                            "timeout": "{{Param.Q}}",
                            "cancelation": {
                                "mode": "NOTIFY_THEN_TERMINATE",
                                "notifyPeriodInSeconds": "{{Param.Q}}",
                            },
                        }
                    },
                    "embeddedFiles": [{"name": "f", "type": "TEXT", "data": "{{Job.Name}}"}],
                },
            },
            extensions=["EXPR", "FEATURE_BUNDLE_1"],
        )
        assert env.resolved_symtab is not None
        assert _entries(env.resolved_symtab) == {
            "Job.Name": ("string", "T"),
            "Param.Q": ("int", "3"),
        }

    def test_job_environment_with_expr_let_bindings(self) -> None:
        # The binding itself is evaluated when the session enters the
        # environment, so the table holds what it reads, not its result.
        env = _job_env(
            {
                "name": "E",
                "script": {
                    "let": ["y = Param.Q + 1"],
                    "actions": {"onEnter": {"command": "echo", "args": ["{{y}}"]}},
                },
            },
            extensions=["EXPR"],
        )
        assert env.resolved_symtab is not None
        assert _entries(env.resolved_symtab) == {"Param.Q": ("int", "3")}

    def test_job_environment_that_references_nothing_has_an_empty_table(self) -> None:
        env = _job_env({"name": "E", "script": {"actions": {"onEnter": {"command": "echo"}}}})
        assert env.resolved_symtab is not None
        assert _entries(env.resolved_symtab) == {}

    def test_step_environment_has_none_and_its_step_covers_it(self) -> None:
        job = _job(
            step_environments=[
                {"name": "SE", "script": {"actions": {"onEnter": {"command": "{{Param.P}}"}}}}
            ]
        )
        step = job.steps[0]
        assert step.stepEnvironments is not None
        assert step.stepEnvironments[0].resolved_symtab is None
        assert step.resolved_symtab is not None
        assert _entries(step.resolved_symtab) == {"Param.P": ("string", "x")}

    def test_step_table_leaves_task_session_and_path_symbols_for_the_session(self) -> None:
        step = {
            "name": "S",
            "script": {
                "actions": {
                    "onRun": {
                        "command": "echo",
                        "args": ["{{Param.D}} {{Session.WorkingDirectory}} {{Param.P}}"],
                    }
                }
            },
        }
        template: dict[str, Any] = {
            "specificationVersion": "jobtemplate-2023-09",
            "name": "T",
            "parameterDefinitions": [
                {"name": "P", "type": "STRING", "default": "x"},
                {"name": "D", "type": "PATH", "default": "/a"},
            ],
            "steps": [step],
        }
        created = create_job(
            job_template=decode_job_template(template=template), job_parameter_values={}
        )
        assert created.steps[0].resolved_symtab is not None
        assert _entries(created.steps[0].resolved_symtab) == {
            "Param.P": ("string", "x"),
            "RawParam.D": ("string", "/a"),
        }

    def test_deserialize_step_keeps_a_step_environment_table(self) -> None:
        table = _job_env({"name": "E", "variables": {"V": "{{Param.Q}}"}}).resolved_symtab
        assert table is not None
        step = deserialize_step(
            {
                "name": "S",
                "script": {"actions": {"onRun": {"command": "run"}}},
                "stepEnvironments": [
                    {"name": "SE", "resolvedSymTab": json.loads(table.to_json_str())}
                ],
            }
        )
        assert step.stepEnvironments is not None
        restored = step.stepEnvironments[0].resolved_symtab
        assert restored is not None
        assert _entries(restored) == {"Param.Q": ("int", "3")}

    def test_environment_from_create_environment_has_none(self) -> None:
        env = _created_env({"name": "Q", "script": {"actions": {"onEnter": {"command": "a"}}}})
        assert env.resolved_symtab is None


class TestReprs:
    def test_action(self) -> None:
        env = _job_env({"name": "E", "script": {"actions": {"onEnter": {"command": 'a"b'}}}})
        assert env.script is not None
        assert repr(env.script.actions.onEnter) == 'Action(command="a\\"b")'

    def test_job_environment_script_and_actions(self) -> None:
        env = _job_env(
            {
                "name": "E",
                "script": {
                    "let": ["y = Param.Q"],
                    "actions": {"onExit": {"command": "bye"}},
                    "embeddedFiles": [{"name": "f", "type": "TEXT", "data": "d"}],
                },
            },
            extensions=["EXPR"],
        )
        assert env.script is not None
        assert repr(env.script) == "EnvironmentScript(...)"
        assert repr(env.script.actions) == (
            'EnvironmentActions(on_enter=None, on_exit=Action(command="bye"), '
            "on_wrap_env_enter=None, on_wrap_task_run=None, on_wrap_env_exit=None)"
        )

    def test_environment_script(self) -> None:
        env = _created_env({"name": "Q", "script": {"actions": {"onEnter": {"command": "a"}}}})
        assert env.script is not None
        assert repr(env.script) == "EnvironmentScript(...)"

    def test_environment_actions_with_enter_and_exit(self) -> None:
        env = _created_env(
            {
                "name": "Q",
                "script": {
                    "actions": {
                        "onEnter": {"command": "{{Session.WorkingDirectory}}/a"},
                        "onExit": {"command": "bye"},
                    }
                },
            }
        )
        assert env.script is not None
        assert repr(env.script.actions) == (
            'EnvironmentActions(on_enter=Action(command="{{Session.WorkingDirectory}}/a"), '
            'on_exit=Action(command="bye"), on_wrap_env_enter=None, '
            "on_wrap_task_run=None, on_wrap_env_exit=None)"
        )

    def test_environment_actions_with_wrap_hooks(self) -> None:
        exts = ["WRAP_ACTIONS", "EXPR", "FEATURE_BUNDLE_1"]
        template = {
            "specificationVersion": "environment-2023-09",
            "extensions": exts,
            "environment": {
                "name": "W",
                "script": {
                    "actions": {
                        "onWrapEnvEnter": {"command": "enter"},
                        "onWrapTaskRun": {"command": "{{WrappedAction.Command}}"},
                        "onWrapEnvExit": {"command": "exit"},
                    }
                },
            },
        }
        env = create_environment(
            decode_environment_template(template=template, supported_extensions=exts)
        )
        assert env.script is not None
        assert repr(env.script.actions) == (
            "EnvironmentActions(on_enter=None, on_exit=None, "
            'on_wrap_env_enter=Action(command="enter"), '
            'on_wrap_task_run=Action(command="{{WrappedAction.Command}}"), '
            'on_wrap_env_exit=Action(command="exit"))'
        )


class TestNoConstructors:
    @pytest.mark.parametrize(
        "cls", [Environment, EnvironmentScript, EnvironmentActions], ids=lambda c: c.__name__
    )
    def test_refused(self, cls: type) -> None:
        with pytest.raises(TypeError) as excinfo:
            cls()
        assert (
            str(excinfo.value) == f"cannot create 'openjd.model._v1.job.{cls.__name__}' instances"
        )


class TestCancelationModeRepr:
    def test_terminate(self) -> None:
        assert repr(_cancelation({"mode": "TERMINATE"})) == "CancelationMode(mode='TERMINATE')"

    def test_notify_then_terminate(self) -> None:
        c = _cancelation({"mode": "NOTIFY_THEN_TERMINATE", "notifyPeriodInSeconds": 5})
        assert repr(c) == (
            "CancelationMode(mode='NOTIFY_THEN_TERMINATE', notify_period_in_seconds=\"5\")"
        )

    def test_notify_then_terminate_without_a_period(self) -> None:
        c = _cancelation({"mode": "NOTIFY_THEN_TERMINATE"})
        assert repr(c) == (
            "CancelationMode(mode='NOTIFY_THEN_TERMINATE', notify_period_in_seconds=None)"
        )

    def test_mode_from_an_expression(self) -> None:
        env = _job_env(
            {
                "name": "E",
                "script": {
                    "actions": {
                        "onEnter": {
                            "command": "c",
                            "cancelation": {
                                "mode": "{{ 'NOTIFY_THEN_' + 'TERMINATE' }}",
                                "notifyPeriodInSeconds": "7",
                            },
                        }
                    }
                },
            },
            extensions=["EXPR", "FEATURE_BUNDLE_1"],
        )
        assert env.script is not None
        action = env.script.actions.onEnter
        assert action is not None and action.cancelation is not None
        assert repr(action.cancelation) == (
            "CancelationMode(mode=\"{{ 'NOTIFY_THEN_' + 'TERMINATE' }}\", notify_period_in_seconds=\"7\")"
        )


class TestCancelationModeNotifyPeriod:
    def test_number_period_reads_as_its_string_in_both_spellings(self) -> None:
        c = _cancelation({"mode": "NOTIFY_THEN_TERMINATE", "notifyPeriodInSeconds": 5})
        assert c.mode == "NOTIFY_THEN_TERMINATE"
        assert c.notify_period_in_seconds == "5"
        assert c.notifyPeriodInSeconds == "5"

    def test_format_string_period_stays_unresolved(self) -> None:
        c = _cancelation({"mode": "NOTIFY_THEN_TERMINATE", "notifyPeriodInSeconds": "{{Param.Q}}"})
        assert c.notify_period_in_seconds == "{{Param.Q}}"
        assert c.notifyPeriodInSeconds == "{{Param.Q}}"

    def test_no_period_given(self) -> None:
        c = _cancelation({"mode": "NOTIFY_THEN_TERMINATE"})
        assert c.notify_period_in_seconds is None
        assert c.notifyPeriodInSeconds is None

    def test_terminate_has_none(self) -> None:
        c = _cancelation({"mode": "TERMINATE"})
        assert c.mode == "TERMINATE"
        assert c.notify_period_in_seconds is None
        assert c.notifyPeriodInSeconds is None
