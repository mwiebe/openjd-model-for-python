# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""WRAP_ACTIONS (RFC 0008) hooks on the job-time ``EnvironmentActions``.

The v1 counterpart of ``model_v0/v2023_09/test_wrap_actions.py``
``TestWrapActionsCreateJob``: a wrap-defining environment decodes, goes
through ``create_job`` (or ``create_environment``), and the resulting
job-time actions expose each hook under its snake-case and camelCase name,
with its format strings unresolved.
"""

from typing import Any, Optional

import pytest

from openjd._openjd_rs import create_environment
from openjd.expr import FormatString
from openjd.model._v1 import create_job, decode_environment_template, decode_job_template
from openjd.model._v1.job import Action, EnvironmentActions

_EXTS = ["WRAP_ACTIONS", "EXPR", "FEATURE_BUNDLE_1"]

# (snake-case name, camelCase name, the argument its template gives it)
_HOOKS = [
    pytest.param(
        "on_wrap_env_enter", "onWrapEnvEnter", "enter {{WrappedEnv.Name}}", id="env-enter"
    ),
    pytest.param("on_wrap_task_run", "onWrapTaskRun", "task {{WrappedStep.Name}}", id="task-run"),
    pytest.param("on_wrap_env_exit", "onWrapEnvExit", "exit {{WrappedEnv.Name}}", id="env-exit"),
]
_WRAP_NAMES = [
    "on_wrap_env_enter",
    "onWrapEnvEnter",
    "on_wrap_task_run",
    "onWrapTaskRun",
    "on_wrap_env_exit",
    "onWrapEnvExit",
]


def _cmd(arg: str) -> dict[str, Any]:
    return {"command": "echo", "args": [arg]}


def _wrap_env(name: str, *, with_enter_exit: bool = False) -> dict[str, Any]:
    actions = {
        "onWrapEnvEnter": _cmd("enter {{WrappedEnv.Name}}"),
        "onWrapTaskRun": _cmd("task {{WrappedStep.Name}}"),
        "onWrapEnvExit": _cmd("exit {{WrappedEnv.Name}}"),
    }
    if with_enter_exit:
        actions["onEnter"] = _cmd("entered")
        actions["onExit"] = _cmd("exited")
    return {"name": name, "script": {"actions": actions}}


def _plain_step(name: str, *, step_environments: Optional[list] = None) -> dict[str, Any]:
    step: dict[str, Any] = {"name": name, "script": {"actions": {"onRun": _cmd("hi")}}}
    if step_environments is not None:
        step["stepEnvironments"] = step_environments
    return step


def _job(*, job_environments: Optional[list] = None, steps: Optional[list] = None) -> Any:
    template: dict[str, Any] = {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "T",
        "extensions": _EXTS,
        "steps": steps or [_plain_step("S")],
    }
    if job_environments is not None:
        template["jobEnvironments"] = job_environments
    decoded = decode_job_template(template=template, supported_extensions=_EXTS)
    return create_job(job_template=decoded, job_parameter_values={})


def _job_env_actions(env: dict[str, Any]) -> EnvironmentActions:
    environments = _job(job_environments=[env]).jobEnvironments
    assert environments is not None
    script = environments[0].script
    assert script is not None
    return script.actions


def _args(action: Optional[Action]) -> list[str]:
    assert isinstance(action, Action)
    assert str(action.command) == "echo"
    assert action.args is not None
    return [str(a) for a in action.args]


class TestWrapHooksOnCreatedJob:
    @pytest.mark.parametrize("snake, camel, arg", _HOOKS)
    def test_job_environment_hook_in_both_spellings(self, snake: str, camel: str, arg: str) -> None:
        actions = _job_env_actions(_wrap_env("W"))
        assert _args(getattr(actions, snake)) == [arg]
        assert _args(getattr(actions, camel)) == [arg]

    @pytest.mark.parametrize("snake, camel, arg", _HOOKS)
    def test_step_environment_hook_in_both_spellings(
        self, snake: str, camel: str, arg: str
    ) -> None:
        job = _job(steps=[_plain_step("S", step_environments=[_wrap_env("W")])])
        environments = job.steps[0].stepEnvironments
        assert environments is not None
        script = environments[0].script
        assert script is not None
        assert _args(getattr(script.actions, snake)) == [arg]
        assert _args(getattr(script.actions, camel)) == [arg]

    def test_wrap_hooks_alongside_enter_and_exit(self) -> None:
        actions = _job_env_actions(_wrap_env("W", with_enter_exit=True))
        assert _args(actions.on_enter) == ["entered"]
        assert _args(actions.on_exit) == ["exited"]
        assert _args(actions.onWrapEnvEnter) == ["enter {{WrappedEnv.Name}}"]
        assert _args(actions.onWrapTaskRun) == ["task {{WrappedStep.Name}}"]
        assert _args(actions.onWrapEnvExit) == ["exit {{WrappedEnv.Name}}"]

    def test_wrap_hooks_are_none_on_an_environment_without_them(self) -> None:
        actions = _job_env_actions({"name": "E", "script": {"actions": {"onEnter": _cmd("hi")}}})
        assert _args(actions.onEnter) == ["hi"]
        assert actions.on_exit is None
        for name in _WRAP_NAMES:
            assert getattr(actions, name) is None, name

    def test_enter_and_exit_are_none_on_a_wrap_only_environment(self) -> None:
        actions = _job_env_actions(_wrap_env("W"))
        for name in ["on_enter", "onEnter", "on_exit", "onExit"]:
            assert getattr(actions, name) is None, name

    def test_full_forwarding_hook_stays_unresolved(self) -> None:
        # The WrappedAction.* symbols exist only when a session runs the hook,
        # so create_job carries every field of the hook as written.
        hook = {
            "command": "{{WrappedAction.Command}}",
            "args": ["{{WrappedAction.Args}}"],
            "timeout": "{{WrappedAction.Timeout}}",
            "cancelation": {
                "mode": "{{WrappedAction.Cancelation.Mode}}",
                "notifyPeriodInSeconds": "{{WrappedAction.Cancelation.NotifyPeriodInSeconds}}",
            },
        }
        env = {
            "name": "W",
            "script": {
                "actions": {
                    "onWrapEnvEnter": dict(hook),
                    "onWrapTaskRun": dict(hook),
                    "onWrapEnvExit": dict(hook),
                }
            },
        }
        actions = _job_env_actions(env)
        for name in ["on_wrap_env_enter", "on_wrap_task_run", "on_wrap_env_exit"]:
            action = getattr(actions, name)
            assert action is not None, name
            assert isinstance(action.command, FormatString)
            assert str(action.command) == "{{WrappedAction.Command}}"
            assert action.args is not None
            assert [str(a) for a in action.args] == ["{{WrappedAction.Args}}"]
            assert action.timeout is not None
            assert str(action.timeout) == "{{WrappedAction.Timeout}}"
            assert action.cancelation is not None
            assert str(action.cancelation.mode) == "{{WrappedAction.Cancelation.Mode}}"
            assert (
                action.cancelation.notify_period_in_seconds
                == "{{WrappedAction.Cancelation.NotifyPeriodInSeconds}}"
            )
            assert (
                action.cancelation.notifyPeriodInSeconds
                == "{{WrappedAction.Cancelation.NotifyPeriodInSeconds}}"
            )


class TestWrapHooksOnCreatedEnvironment:
    """``create_environment`` turns an environment template, such as a queue
    environment, into the same job-time ``Environment``."""

    @staticmethod
    def _actions(env: dict[str, Any]) -> EnvironmentActions:
        template = {
            "specificationVersion": "environment-2023-09",
            "extensions": _EXTS,
            "environment": env,
        }
        decoded = decode_environment_template(template=template, supported_extensions=_EXTS)
        script = create_environment(decoded).script
        assert script is not None
        return script.actions

    @pytest.mark.parametrize("snake, camel, arg", _HOOKS)
    def test_hook_in_both_spellings(self, snake: str, camel: str, arg: str) -> None:
        actions = self._actions(_wrap_env("W"))
        assert _args(getattr(actions, snake)) == [arg]
        assert _args(getattr(actions, camel)) == [arg]

    def test_wrap_hooks_are_none_on_an_environment_without_them(self) -> None:
        actions = self._actions({"name": "E", "script": {"actions": {"onExit": _cmd("bye")}}})
        assert _args(actions.on_exit) == ["bye"]
        for name in _WRAP_NAMES:
            assert getattr(actions, name) is None, name

    def test_let_bindings_in_both_spellings(self) -> None:
        template = {
            "specificationVersion": "environment-2023-09",
            "extensions": ["EXPR"],
            "environment": {
                "name": "E",
                "script": {
                    "let": ["x = 1"],
                    "actions": {"onEnter": {"command": "echo", "args": ["{{x}}"]}},
                },
            },
        }
        decoded = decode_environment_template(template=template, supported_extensions=["EXPR"])
        script = create_environment(decoded).script
        assert script is not None
        assert script.let == ["x = 1"]
        assert script.let_bindings == ["x = 1"]
