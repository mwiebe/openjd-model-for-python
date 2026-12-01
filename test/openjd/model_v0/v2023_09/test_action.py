# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.

from decimal import Decimal
from typing import Any, Optional

import pytest
from pydantic import ValidationError

from openjd.model import decode_environment_template, decode_job_template
from openjd.model._errors import DecodeValidationError
from openjd.model._format_strings import FormatString
from openjd.model._parse import _parse_model
from openjd.model.v2023_09 import (
    Action,
    CommandString,
    EnvironmentActions,
    ModelParsingContext,
    StepActions,
)


class TestAction:
    @pytest.mark.parametrize(
        "data",
        (
            pytest.param({"command": "1"}, id="command min len"),
            pytest.param({"command": "1" * (32 * 1024)}, id="command really long len"),
            pytest.param({"command": "{{ Job.Parameter.Foo }}"}, id="command format string"),
            pytest.param({"command": "foo", "args": [""]}, id="arg min item len"),
            pytest.param({"command": "foo", "args": ["1" * (32 * 1024)]}, id="arg really long len"),
            pytest.param({"command": "foo", "args": ["1"] * (32 * 64)}, id="arg many items"),
            pytest.param(
                {"command": "foo", "args": ["{{ Job.Parameter.Foo }}"]}, id="arg arg format string"
            ),
            pytest.param({"command": "foo", "timeout": 1}, id="timeout min value"),
            pytest.param({"command": "foo", "timeout": 600}, id="timeout max value"),
            pytest.param({"command": "foo", "timeout": "1"}, id="timeout intstring"),
            pytest.param(
                {"command": "foo", "cancelation": {"mode": "TERMINATE"}}, id="cancel terminate"
            ),
            pytest.param(
                {
                    "command": "foo",
                    "cancelation": {"mode": "NOTIFY_THEN_TERMINATE", "notifyPeriodInSeconds": 1},
                },
                id="cancel notify min value",
            ),
            pytest.param(
                {
                    "command": "foo",
                    "cancelation": {"mode": "NOTIFY_THEN_TERMINATE", "notifyPeriodInSeconds": "1"},
                },
                id="cancel notify as string",
            ),
        ),
    )
    def test_parse_success(self, data: dict[str, Any]) -> None:
        # Parsing tests of valid Open Job Description Actions
        # It is sufficient to check that parsing the input does not
        # raise an exception. We trust the Pydantic package's testing
        # so, if the input parses then our Action model is correctly
        # constructed for valid input.

        # WHEN
        _parse_model(model=Action, obj=data)

        # THEN
        # no exception was raised.

    @pytest.mark.parametrize(
        "data",
        (
            pytest.param({}, id="empty object"),
            pytest.param({"command": "foo", "extra": 12}, id="unknown key"),
            pytest.param({"command": ""}, id="command too short"),
            pytest.param(
                {"command": "{{ Job.Parameter.Foo "}, id="command malformed format string"
            ),
            pytest.param({"command": 1}, id="command not a string"),
            pytest.param({"command": "1", "args": []}, id="args no items"),
            pytest.param({"command": "1", "args": [12]}, id="args item not string"),
            pytest.param({"command": "1", "timeout": 0}, id="timeout too small"),
            pytest.param({"command": "1", "timeout": 601}, id="timeout too large"),
            pytest.param({"command": "1", "timeout": 0.5}, id="timeout not int"),
            pytest.param({"command": "1", "timeout": "0.5"}, id="timeout not intstring"),
            pytest.param({"command": "1", "cancelation": "TERMINATE"}, id="cancelation not obj"),
            pytest.param(
                {"command": "1", "cancelation": {"mode": "UNKNOWN"}}, id="cancelation unknown mode"
            ),
            pytest.param(
                {"command": "1", "cancelation": {"mode": "terminate"}},
                id="cancelation terminate lowercase",
            ),
            pytest.param(
                {"command": "1", "cancelation": {"mode": "notify_then_terminate"}},
                id="cancelation notify-terminate lowercase",
            ),
            pytest.param(
                {
                    "command": "1",
                    "cancelation": {"mode": "NOTIFY_THEN_TERMINATE", "notifyPeriodInSeconds": 0},
                },
                id="cancelation notify too small",
            ),
            pytest.param(
                {
                    "command": "1",
                    "cancelation": {"mode": "NOTIFY_THEN_TERMINATE", "notifyPeriodInSeconds": 0.5},
                },
                id="cancelation notify is float",
            ),
            pytest.param(
                {
                    "command": "1",
                    "cancelation": {
                        "mode": "NOTIFY_THEN_TERMINATE",
                        "notifyPeriodInSeconds": "0.5",
                    },
                },
                id="cancelation notify not intstring",
            ),
        ),
    )
    def test_parse_fails(self, data: dict[str, Any]) -> None:
        # Failure case testing for Open Job Description Actions.
        # - Constraint tests
        # - extra field test

        # WHEN
        with pytest.raises(ValidationError) as excinfo:
            _parse_model(model=StepActions, obj=data)

        # THEN
        assert len(excinfo.value.errors()) > 0


class TestStepActions:
    @pytest.mark.parametrize(
        "data", (pytest.param({"onRun": {"command": "foo"}}, id="has required"),)
    )
    def test_parse_success(self, data: dict[str, Any]) -> None:
        # Parsing tests of valid Open Job Description StepActions
        # It is sufficient to check that parsing the input does not
        # raise an exception. We trust the Pydantic package's testing
        # so, if the input parses then our StepActions model is correctly
        # constructed for valid input.

        # WHEN
        _parse_model(model=StepActions, obj=data)

        # THEN
        # no exception was raised.

    @pytest.mark.parametrize(
        "data",
        (
            pytest.param({}, id="empty object"),
            pytest.param({"onRun": {"command": "foo"}, "onUnknown": "blah"}, id="unknown field"),
        ),
    )
    def test_parse_fails(self, data: dict[str, Any]) -> None:
        # Failure case testing for Open Job Description StepActions.

        # WHEN
        with pytest.raises(ValidationError) as excinfo:
            _parse_model(model=Action, obj=data)

        # THEN
        assert len(excinfo.value.errors()) > 0


class TestEnvironmentActions:
    @pytest.mark.parametrize(
        "data",
        (
            pytest.param({"onEnter": {"command": "foo"}}, id="has onEnter"),
            pytest.param({"onExit": {"command": "foo"}}, id="has onExit"),
            # For making sure our pre-validator logic is correct
            pytest.param(
                {
                    "onEnter": {"command": "foo"},
                    "onExit": {"command": "foo"},
                },
                id="has both",
            ),
        ),
    )
    def test_parse_success(self, data: dict[str, Any]) -> None:
        # Parsing tests of valid Open Job Description StepActions
        # It is sufficient to check that parsing the input does not
        # raise an exception. We trust the Pydantic package's testing
        # so, if the input parses then our StepActions model is correctly
        # constructed for valid input.

        # WHEN
        _parse_model(model=EnvironmentActions, obj=data)

        # THEN
        # no exception was raised.

    @pytest.mark.parametrize(
        "supported_extensions",
        (
            pytest.param([], id="no extensions"),
            pytest.param(["EXPR", "WRAP_ACTIONS"], id="EXPR and WRAP_ACTIONS"),
        ),
    )
    def test_parse_onexit_only(self, supported_extensions: list[str]) -> None:
        # An environment may define onExit without onEnter; either ordinary
        # action alone satisfies the one-of requirement, with or without an
        # extension being declared.

        # GIVEN
        context = ModelParsingContext(supported_extensions=supported_extensions)

        # WHEN
        actions = _parse_model(
            model=EnvironmentActions, obj={"onExit": {"command": "foo"}}, context=context
        )

        # THEN
        assert actions.onEnter is None
        assert actions.onExit is not None
        assert actions.onExit.command == "foo"

    @pytest.mark.parametrize(
        "data",
        (
            pytest.param({}, id="empty object"),
            pytest.param({"onEnter": {"command": "foo"}, "onUnknown": "blah"}, id="unknown field"),
        ),
    )
    def test_parse_fails(self, data: dict[str, Any]) -> None:
        # Failure case testing for Open Job Description StepActions.

        # WHEN
        with pytest.raises(ValidationError) as excinfo:
            _parse_model(model=EnvironmentActions, obj=data)

        # THEN
        assert len(excinfo.value.errors()) > 0

    def test_parse_fails_no_actions_message(self) -> None:
        # An actions object with neither ordinary action must be rejected with
        # the one-of message; this is the only remaining constraint on which
        # ordinary actions an environment defines.

        # WHEN
        with pytest.raises(ValidationError) as excinfo:
            _parse_model(model=EnvironmentActions, obj={})

        # THEN
        assert "Must define one of: onEnter or onExit" in str(excinfo.value)


_INT64_MAX = 9223372036854775807


def _action_template(
    action_fields: dict[str, Any], *, extensions: Optional[list[str]] = None
) -> dict[str, Any]:
    template: dict[str, Any] = {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "Job",
        "parameterDefinitions": [{"name": "Mode", "type": "STRING", "default": "TERMINATE"}],
        "steps": [
            {
                "name": "Step",
                "script": {"actions": {"onRun": {"command": "foo", **action_fields}}},
            }
        ],
    }
    if extensions is not None:
        template["extensions"] = extensions
    return template


def _simple_action_template(action_fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": ["FEATURE_BUNDLE_1"],
        "name": "Job",
        "steps": [{"name": "Step", "python": {"script": "print()", **action_fields}}],
    }


def _decode(template: dict[str, Any]) -> Any:
    return decode_job_template(template=template, supported_extensions=["FEATURE_BUNDLE_1"])


class _StrSubclass(str):
    pass


_NO_EXTENSIONS = pytest.param(None, id="base")
_FEATURE_BUNDLE_1 = pytest.param(["FEATURE_BUNDLE_1"], id="FEATURE_BUNDLE_1")


class TestActionTimeoutValue:
    """An Action's timeout is a <posinteger> or <posintstring> (Template Schemas
    §5 and §7.5), at most 2^63-1, read the same with and without
    FEATURE_BUNDLE_1."""

    @pytest.mark.parametrize("extensions", (_NO_EXTENSIONS, _FEATURE_BUNDLE_1))
    @pytest.mark.parametrize(
        "value,expected",
        (
            pytest.param(300, 300, id="int"),
            pytest.param("300", 300, id="intstring"),
            pytest.param(" 300 ", 300, id="intstring with white space"),
            pytest.param("\u3000300\u2028", 300, id="intstring with unicode white space"),
            pytest.param("\x85\xa0300\xa0", 300, id="intstring with U+0085 and U+00A0"),
            pytest.param("+300", 300, id="intstring with plus sign"),
            pytest.param("0300", 300, id="intstring with leading zero"),
            pytest.param(30.0, 30, id="integral float"),
            pytest.param(_INT64_MAX, _INT64_MAX, id="int64 max"),
            pytest.param(str(_INT64_MAX), _INT64_MAX, id="int64 max intstring"),
            pytest.param("0" * 5000 + "5", 5, id="5000 leading zeros"),
            pytest.param(b" 30 ", 30, id="bytes"),
        ),
    )
    def test_accepted(self, extensions: Optional[list[str]], value: Any, expected: int) -> None:
        # WHEN
        template = _decode(_action_template({"timeout": value}, extensions=extensions))

        # THEN
        timeout = template.steps[0].script.actions.onRun.timeout
        assert type(timeout) is int
        assert timeout == expected

    @pytest.mark.parametrize("extensions", (_NO_EXTENSIONS, _FEATURE_BUNDLE_1))
    @pytest.mark.parametrize(
        "value,message",
        (
            pytest.param(True, "timeout must be a positive integer", id="true"),
            pytest.param(False, "timeout must be a positive integer", id="false"),
            pytest.param("3_0", "timeout must be a positive integer", id="digit separator"),
            pytest.param("\u0663\u0660", "timeout must be a positive integer", id="arabic digits"),
            pytest.param("\x1c30", "timeout must be a positive integer", id="U+001C is not space"),
            pytest.param("\u200b30", "timeout must be a positive integer", id="zero width space"),
            pytest.param(
                "\ufeff30", "timeout must be a positive integer", id="U+FEFF is not space"
            ),
            pytest.param(
                "-" + "1" * 5000, "timeout must be a positive integer", id="5000 digit negative"
            ),
            pytest.param("1 000", "timeout must be a positive integer", id="inner space"),
            pytest.param("", "timeout must be a positive integer", id="empty string"),
            pytest.param(" ", "timeout must be a positive integer", id="white space only"),
            pytest.param("30.0", "timeout must be a positive integer", id="float string"),
            pytest.param("abc", "timeout must be a positive integer", id="not a number"),
            pytest.param("+", "timeout must be a positive integer", id="sign only"),
            pytest.param("--5", "timeout must be a positive integer", id="two signs"),
            pytest.param("-0", "timeout must be a positive integer", id="negative zero"),
            pytest.param("3}}", "timeout must be a positive integer", id="closing braces only"),
            pytest.param(b"3_0", "timeout must be a positive integer", id="bytes digit separator"),
            pytest.param(b"\xff", "timeout must be a positive integer", id="bytes not UTF-8"),
            pytest.param(
                "0" * 200_000 + "x", "timeout must be a positive integer", id="200000 zeros then x"
            ),
            pytest.param(0, "timeout must be a positive integer", id="zero"),
            pytest.param("0", "timeout must be a positive integer", id="zero intstring"),
            pytest.param("-5", "timeout must be a positive integer", id="negative intstring"),
            pytest.param(
                _INT64_MAX + 1, "timeout must not exceed 9223372036854775807", id="above int64 max"
            ),
            pytest.param(
                str(_INT64_MAX + 1),
                "timeout must not exceed 9223372036854775807",
                id="above int64 max intstring",
            ),
            pytest.param(
                1e19, "timeout must not exceed 9223372036854775807", id="integral float too large"
            ),
            pytest.param(
                "9" * 5000, "timeout must not exceed 9223372036854775807", id="5000 digits"
            ),
        ),
    )
    def test_refused(self, extensions: Optional[list[str]], value: Any, message: str) -> None:
        # WHEN
        with pytest.raises(DecodeValidationError) as excinfo:
            _decode(_action_template({"timeout": value}, extensions=extensions))

        # THEN
        assert str(excinfo.value) == (
            "1 validation errors for JobTemplate\n"
            f"steps[0] -> script -> actions -> onRun -> timeout:\n\t{message}"
        )

    @pytest.mark.parametrize(
        "value,expected",
        (
            pytest.param(Decimal("30"), 30, id="integral Decimal"),
            pytest.param(Decimal("30.0"), 30, id="integral Decimal with fraction digits"),
        ),
    )
    def test_decimal_accepted(self, value: Decimal, expected: int) -> None:
        # WHEN
        action = _parse_model(model=Action, obj={"command": "foo", "timeout": value})

        # THEN
        assert type(action.timeout) is int
        assert action.timeout == expected

    @pytest.mark.parametrize(
        "value,message",
        (
            pytest.param(
                Decimal(_INT64_MAX + 1),
                "timeout must not exceed 9223372036854775807",
                id="above int64 max",
            ),
            pytest.param(
                Decimal("1E+3000000"),
                "timeout must not exceed 9223372036854775807",
                id="huge exponent",
            ),
            pytest.param(
                Decimal("-1E+3000000"), "timeout must be a positive integer", id="huge negative"
            ),
            pytest.param(
                Decimal("0E+100"), "timeout must be a positive integer", id="zero, huge exponent"
            ),
            pytest.param(
                Decimal("-0E+100"),
                "timeout must be a positive integer",
                id="negative zero, huge exponent",
            ),
        ),
    )
    def test_decimal_refused(self, value: Decimal, message: str) -> None:
        # WHEN
        with pytest.raises(ValidationError) as excinfo:
            _parse_model(model=Action, obj={"command": "foo", "timeout": value})

        # THEN
        assert [e["msg"] for e in excinfo.value.errors()] == [f"Value error, {message}"]

    def test_without_parsing_context(self) -> None:
        # A plain str needs a parsing context, as for every format string field;
        # a FormatString built with one is read as a <posintstring>.

        # GIVEN
        context = ModelParsingContext()
        command = CommandString("foo", context=context)

        # WHEN
        with pytest.raises(ValidationError) as excinfo:
            Action(command=command, timeout="30")  # type: ignore[arg-type]
        with pytest.raises(ValidationError) as subclass_excinfo:
            Action(command=command, timeout=_StrSubclass("30"))  # type: ignore[arg-type]
        action = Action(command=command, timeout=FormatString(" 30 ", context=context))
        with pytest.raises(ValidationError) as separator_excinfo:
            Action(command=command, timeout=FormatString("3_0", context=context))

        # THEN
        assert [e["msg"] for e in excinfo.value.errors()] == [
            "Value error, Internal parsing error: No parsing context was provided during"
            " model validation for the FormatString."
        ]
        assert [e["msg"] for e in subclass_excinfo.value.errors()] == [
            "Value error, Value must be an integer or a string containing an integer."
        ]
        assert action.timeout == 30
        assert [e["msg"] for e in separator_excinfo.value.errors()] == [
            "Value error, timeout must be a positive integer"
        ]

    def test_environment_action(self) -> None:
        # An Environment's onEnter and onExit are Actions too.

        # GIVEN
        template: dict[str, Any] = {
            "specificationVersion": "environment-2023-09",
            "environment": {
                "name": "Env",
                "script": {
                    "actions": {
                        "onEnter": {"command": "foo", "timeout": " 30 "},
                        "onExit": {"command": "foo", "timeout": True},
                    }
                },
            },
        }

        # WHEN
        with pytest.raises(DecodeValidationError) as excinfo:
            decode_environment_template(template=template)

        # THEN
        assert str(excinfo.value) == (
            "1 validation errors for EnvironmentTemplate\n"
            "environment -> script -> actions -> onExit -> timeout:\n"
            "\ttimeout must be a positive integer"
        )

    def test_format_string_without_extension_refused(self) -> None:
        # WHEN
        with pytest.raises(DecodeValidationError) as excinfo:
            _decode(_action_template({"timeout": "{{ Param.Mode }}"}))

        # THEN
        assert str(excinfo.value) == (
            "1 validation errors for JobTemplate\n"
            "steps[0] -> script -> actions -> onRun -> timeout:\n"
            "\ttimeout as a format string requires the FEATURE_BUNDLE_1 extension."
        )

    def test_format_string_with_extension_accepted(self) -> None:
        # WHEN
        template = _decode(
            _action_template({"timeout": "{{ Param.Mode }}"}, extensions=["FEATURE_BUNDLE_1"])
        )

        # THEN
        assert str(template.steps[0].script.actions.onRun.timeout) == "{{ Param.Mode }}"


class TestSimpleActionTimeoutValue:
    """A SimpleAction's timeout reads like an Action's (Template Schemas §8)."""

    @pytest.mark.parametrize(
        "value,expected",
        (
            pytest.param(60, 60, id="int"),
            pytest.param(" 60 ", 60, id="intstring with white space"),
            pytest.param(60.0, 60, id="integral float"),
            pytest.param(_INT64_MAX, _INT64_MAX, id="int64 max"),
        ),
    )
    def test_accepted(self, value: Any, expected: int) -> None:
        # WHEN
        template = _decode(_simple_action_template({"timeout": value}))

        # THEN
        timeout = template.steps[0].python.timeout
        assert type(timeout) is int
        assert timeout == expected

    @pytest.mark.parametrize(
        "value,message",
        (
            pytest.param(True, "timeout must be a positive integer", id="true"),
            pytest.param("3_0", "timeout must be a positive integer", id="digit separator"),
            pytest.param("0", "timeout must be a positive integer", id="zero intstring"),
            pytest.param(
                _INT64_MAX + 1, "timeout must not exceed 9223372036854775807", id="above int64 max"
            ),
            pytest.param(
                str(_INT64_MAX + 1),
                "timeout must not exceed 9223372036854775807",
                id="above int64 max intstring",
            ),
        ),
    )
    def test_refused(self, value: Any, message: str) -> None:
        # WHEN
        with pytest.raises(DecodeValidationError) as excinfo:
            _decode(_simple_action_template({"timeout": value}))

        # THEN
        assert str(excinfo.value) == (
            f"1 validation errors for JobTemplate\nsteps[0] -> python -> timeout:\n\t{message}"
        )


class TestNotifyPeriodValue:
    """notifyPeriodInSeconds is a <posinteger> or <posintstring> from 1 to 600
    (Template Schemas §5.2), for both the NOTIFY_THEN_TERMINATE cancelation and
    one whose mode is a format string."""

    @staticmethod
    def _template(cancelation_mode: str, value: Any, extensions: Optional[list[str]]) -> Any:
        return _action_template(
            {"cancelation": {"mode": cancelation_mode, "notifyPeriodInSeconds": value}},
            extensions=extensions,
        )

    @pytest.mark.parametrize(
        "mode,extensions,path",
        (
            pytest.param("NOTIFY_THEN_TERMINATE", None, "notify_then_terminate", id="base"),
            pytest.param(
                "NOTIFY_THEN_TERMINATE",
                ["FEATURE_BUNDLE_1"],
                "notify_then_terminate",
                id="FEATURE_BUNDLE_1",
            ),
            pytest.param("{{ Param.Mode }}", ["FEATURE_BUNDLE_1"], "deferred", id="deferred mode"),
        ),
    )
    @pytest.mark.parametrize(
        "value,expected",
        (
            pytest.param(30, 30, id="int"),
            pytest.param(" 30 ", 30, id="intstring with white space"),
            pytest.param(30.0, 30, id="integral float"),
            pytest.param("600", 600, id="max intstring"),
        ),
    )
    def test_accepted(
        self,
        mode: str,
        extensions: Optional[list[str]],
        path: str,
        value: Any,
        expected: int,
    ) -> None:
        # WHEN
        template = _decode(self._template(mode, value, extensions))

        # THEN
        period = template.steps[0].script.actions.onRun.cancelation.notifyPeriodInSeconds
        assert type(period) is int
        assert period == expected

    @pytest.mark.parametrize(
        "mode,extensions,path",
        (
            pytest.param("NOTIFY_THEN_TERMINATE", None, "notify_then_terminate", id="base"),
            pytest.param(
                "NOTIFY_THEN_TERMINATE",
                ["FEATURE_BUNDLE_1"],
                "notify_then_terminate",
                id="FEATURE_BUNDLE_1",
            ),
            pytest.param("{{ Param.Mode }}", ["FEATURE_BUNDLE_1"], "deferred", id="deferred mode"),
        ),
    )
    @pytest.mark.parametrize(
        "value,message",
        (
            pytest.param(True, "notifyPeriodInSeconds must be a positive integer", id="true"),
            pytest.param(
                "3_0", "notifyPeriodInSeconds must be a positive integer", id="digit separator"
            ),
            pytest.param("", "notifyPeriodInSeconds must be a positive integer", id="empty"),
            pytest.param("0", "notifyPeriodInSeconds must be between 1 and 600", id="zero"),
            pytest.param("601", "notifyPeriodInSeconds must be between 1 and 600", id="too large"),
            pytest.param(
                601.0, "notifyPeriodInSeconds must be between 1 and 600", id="float too large"
            ),
        ),
    )
    def test_refused(
        self,
        mode: str,
        extensions: Optional[list[str]],
        path: str,
        value: Any,
        message: str,
    ) -> None:
        # WHEN
        with pytest.raises(DecodeValidationError) as excinfo:
            _decode(self._template(mode, value, extensions))

        # THEN
        assert str(excinfo.value) == (
            "1 validation errors for JobTemplate\n"
            f"steps[0] -> script -> actions -> onRun -> cancelation -> {path} -> "
            f"notifyPeriodInSeconds:\n\t{message}"
        )
