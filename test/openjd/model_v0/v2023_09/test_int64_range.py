# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""An INT value is a 64-bit signed integer (Expression Language §1.2.1). These
tests pin that an INT value outside that range is refused, with a validation
error, everywhere it enters the model: INT job parameter values, defaults,
minValue, maxValue and allowedValues; LIST[INT] and LIST[LIST[INT]] items and
item constraints; INT and CHUNK[INT] task parameter range items; and the
integers of a range expression. Each end of the range is accepted."""

import json
from pathlib import Path
from typing import Any, Sequence

import pytest

from openjd.model import (
    DecodeValidationError,
    IntRangeExpr,
    create_job,
    create_job_with_symbol_tables,
    decode_environment_template,
    decode_job_template,
    preprocess_job_parameters,
)
from openjd.model._errors import ExpressionError
from openjd.model.v2023_09 import RangeListTaskParameterDefinition, TaskParameterType
from openjd.model.v2023_09._model import _check_int64_range_items
from pydantic import ValidationError

INT64_MIN = -9223372036854775808
INT64_MAX = 9223372036854775807
RANGE_TEXT = "the 64-bit signed integer range, -9223372036854775808 to 9223372036854775807"
OUT_OF_RANGE = [INT64_MIN - 1, INT64_MAX + 1, 2**64, -(2**64)]


def _template(
    param_defs: Sequence[dict[str, Any]] = (), *, parameter_space: Any = None, extensions=("EXPR",)
) -> dict[str, Any]:
    step: dict[str, Any] = {
        "name": "S",
        "script": {"actions": {"onRun": {"command": "echo", "args": ["hi"]}}},
    }
    if parameter_space is not None:
        step["parameterSpace"] = parameter_space
    t: dict[str, Any] = {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "T",
        "steps": [step],
    }
    if param_defs:
        t["parameterDefinitions"] = list(param_defs)
    if extensions:
        t["extensions"] = list(extensions)
    return t


def _decode(t: dict[str, Any]):
    return decode_job_template(template=t, supported_extensions=["EXPR", "TASK_CHUNKING"])


def _decode_error(t: dict[str, Any]) -> str:
    with pytest.raises(DecodeValidationError) as excinfo:
        _decode(t)
    return str(excinfo.value)


def _preprocess(t: dict[str, Any], values: dict[str, str]):
    return preprocess_job_parameters(
        job_template=_decode(t),
        job_parameter_values=values,
        job_template_dir=Path.cwd(),
        current_working_dir=Path.cwd(),
    )


def _preprocess_error(t: dict[str, Any], values: dict[str, str]) -> str:
    with pytest.raises(ValueError) as excinfo:
        _preprocess(t, values)
    return str(excinfo.value)


def _task_space(param: dict[str, Any]) -> dict[str, Any]:
    return {"taskParameterDefinitions": [param]}


class TestIntJobParameterDefinition:
    @pytest.mark.parametrize("field", ["default", "minValue", "maxValue"])
    @pytest.mark.parametrize("value", OUT_OF_RANGE)
    @pytest.mark.parametrize("as_string", [False, True])
    def test_field_out_of_range(self, field: str, value: int, as_string: bool) -> None:
        written: Any = str(value) if as_string else value
        message = _decode_error(_template([{"name": "I", "type": "INT", field: written}]))
        assert message == (
            "1 validation errors for JobTemplate\n"
            f"parameterDefinitions[0] -> INT -> {field}:\n"
            f"\tValue {value} is outside {RANGE_TEXT}."
        )

    @pytest.mark.parametrize("value", OUT_OF_RANGE)
    @pytest.mark.parametrize("as_string", [False, True])
    def test_allowed_values_item_out_of_range(self, value: int, as_string: bool) -> None:
        written: Any = str(value) if as_string else value
        message = _decode_error(
            _template([{"name": "I", "type": "INT", "allowedValues": [1, written]}])
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> INT -> allowedValues[1]:\n"
            f"\tValue {value} is outside {RANGE_TEXT}."
        )

    def test_without_expr(self) -> None:
        # The range applies to INT whether or not the EXPR extension is used.
        message = _decode_error(
            _template([{"name": "I", "type": "INT", "default": INT64_MAX + 1}], extensions=())
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> INT -> default:\n"
            f"\tValue {INT64_MAX + 1} is outside {RANGE_TEXT}."
        )

    def test_environment_template(self) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            decode_environment_template(
                template={
                    "specificationVersion": "environment-2023-09",
                    "parameterDefinitions": [
                        {"name": "I", "type": "INT", "minValue": INT64_MIN - 1}
                    ],
                    "environment": {"name": "E", "variables": {"A": "1"}},
                }
            )
        assert str(excinfo.value) == (
            "1 validation errors for EnvironmentTemplate\n"
            "parameterDefinitions[0] -> INT -> minValue:\n"
            f"\tValue {INT64_MIN - 1} is outside {RANGE_TEXT}."
        )

    def test_ends_accepted(self) -> None:
        _decode(
            _template(
                [
                    {
                        "name": "I",
                        "type": "INT",
                        "minValue": INT64_MIN,
                        "maxValue": INT64_MAX,
                        "allowedValues": [INT64_MIN, INT64_MAX],
                        "default": str(INT64_MAX),
                    }
                ]
            )
        )

    @pytest.mark.parametrize("value", OUT_OF_RANGE)
    @pytest.mark.parametrize("extensions", [("EXPR",), ()])
    def test_value_out_of_range(self, value: int, extensions: tuple[str, ...]) -> None:
        message = _preprocess_error(
            _template([{"name": "I", "type": "INT"}], extensions=extensions), {"I": str(value)}
        )
        assert message == (f"Value ({value}) for parameter I is outside {RANGE_TEXT}.")

    def test_value_checked_before_constraints(self) -> None:
        message = _preprocess_error(
            _template([{"name": "I", "type": "INT", "minValue": 5}]), {"I": str(INT64_MIN - 1)}
        )
        assert message == (f"Value ({INT64_MIN - 1}) for parameter I is outside {RANGE_TEXT}.")

    @pytest.mark.parametrize("value", [INT64_MIN, INT64_MAX])
    def test_value_ends_create_a_job(self, value: int) -> None:
        t = _template([{"name": "I", "type": "INT"}])
        values = _preprocess(t, {"I": str(value)})
        assert values["I"].value == str(value)
        # The symbol tables are built in the expression engine, whose int is
        # 64 bits wide.
        create_job_with_symbol_tables(job_template=_decode(t), job_parameter_values=values)


class TestListIntJobParameterDefinition:
    @pytest.mark.parametrize("value", OUT_OF_RANGE)
    def test_list_int_default_item(self, value: int) -> None:
        message = _decode_error(
            _template([{"name": "L", "type": "LIST[INT]", "default": [1, value]}])
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> LIST[INT]:\n"
            f"\tParameter L: item {value} is outside {RANGE_TEXT}."
        )

    @pytest.mark.parametrize("value", OUT_OF_RANGE)
    def test_list_list_int_default_item(self, value: int) -> None:
        message = _decode_error(
            _template([{"name": "L", "type": "LIST[LIST[INT]]", "default": [[1], [2, value]]}])
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> LIST[LIST[INT]]:\n"
            f"\tParameter L: item {value} is outside {RANGE_TEXT}."
        )

    @pytest.mark.parametrize("field", ["minValue", "maxValue"])
    @pytest.mark.parametrize("value", [INT64_MIN - 1, INT64_MAX + 1])
    def test_item_bound_out_of_range(self, field: str, value: int) -> None:
        message = _decode_error(
            _template([{"name": "L", "type": "LIST[INT]", "item": {field: value}}])
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            f"parameterDefinitions[0] -> LIST[INT] -> item -> {field}:\n"
            f"\tValue {value} is outside {RANGE_TEXT}."
        )

    @pytest.mark.parametrize("value", [INT64_MIN - 1, INT64_MAX + 1])
    def test_item_allowed_values_out_of_range(self, value: int) -> None:
        message = _decode_error(
            _template([{"name": "L", "type": "LIST[INT]", "item": {"allowedValues": [value, 1]}}])
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> LIST[INT] -> item -> allowedValues[0]:\n"
            f"\tValue {value} is outside {RANGE_TEXT}."
        )

    def test_list_list_int_inner_item_bound_out_of_range(self) -> None:
        message = _decode_error(
            _template(
                [
                    {
                        "name": "L",
                        "type": "LIST[LIST[INT]]",
                        "item": {"item": {"maxValue": INT64_MAX + 1}},
                    }
                ]
            )
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> LIST[LIST[INT]] -> item -> item -> maxValue:\n"
            f"\tValue {INT64_MAX + 1} is outside {RANGE_TEXT}."
        )

    @pytest.mark.parametrize("value", OUT_OF_RANGE)
    def test_list_int_value_item(self, value: int) -> None:
        message = _preprocess_error(
            _template([{"name": "L", "type": "LIST[INT]"}]), {"L": json.dumps([1, value])}
        )
        assert message == f"Parameter L: item {value} is outside {RANGE_TEXT}."

    @pytest.mark.parametrize("value", OUT_OF_RANGE)
    def test_list_list_int_value_item(self, value: int) -> None:
        message = _preprocess_error(
            _template([{"name": "L", "type": "LIST[LIST[INT]]"}]),
            {"L": json.dumps([[1], [2, value]])},
        )
        assert message == f"Parameter L: item {value} is outside {RANGE_TEXT}."

    def test_value_checked_before_item_constraints(self) -> None:
        message = _preprocess_error(
            _template([{"name": "L", "type": "LIST[INT]", "item": {"minValue": 0}}]),
            {"L": json.dumps([INT64_MIN - 1])},
        )
        assert message == f"Parameter L: item {INT64_MIN - 1} is outside {RANGE_TEXT}."

    def test_ends_accepted_and_create_a_job(self) -> None:
        t = _template(
            [
                {
                    "name": "L",
                    "type": "LIST[INT]",
                    "item": {
                        "minValue": INT64_MIN,
                        "maxValue": INT64_MAX,
                        "allowedValues": [INT64_MIN, INT64_MAX],
                    },
                },
                {"name": "LL", "type": "LIST[LIST[INT]]", "default": [[INT64_MIN, INT64_MAX]]},
            ]
        )
        values = _preprocess(t, {"L": json.dumps([INT64_MIN, INT64_MAX])})
        assert values["L"].value == [INT64_MIN, INT64_MAX]
        assert values["LL"].value == [[INT64_MIN, INT64_MAX]]
        create_job_with_symbol_tables(job_template=_decode(t), job_parameter_values=values)


class TestTaskParameterRange:
    @pytest.mark.parametrize("task_type", ["INT", "CHUNK[INT]"])
    @pytest.mark.parametrize("value", OUT_OF_RANGE)
    @pytest.mark.parametrize("as_string", [False, True])
    def test_range_list_item(self, task_type: str, value: int, as_string: bool) -> None:
        param: dict[str, Any] = {
            "name": "P",
            "type": task_type,
            "range": [1, str(value) if as_string else value],
        }
        if task_type == "CHUNK[INT]":
            param["chunks"] = {"defaultTaskCount": 1, "rangeConstraint": "NONCONTIGUOUS"}
        message = _decode_error(
            _template(parameter_space=_task_space(param), extensions=("EXPR", "TASK_CHUNKING"))
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            f"steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> {task_type} -> range:\n"
            f"\tRange item {value} is outside {RANGE_TEXT}."
        )

    def test_range_list_padded_string_item(self) -> None:
        message = _decode_error(
            _template(
                parameter_space=_task_space(
                    {"name": "P", "type": "INT", "range": [1, " 9223372036854775808 "]}
                )
            )
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> INT -> range:\n"
            f"\tRange item 9223372036854775808 is outside {RANGE_TEXT}."
        )

    def test_range_list_non_ascii_leading_zeros_accepted(self) -> None:
        # Leading zeros are not significant digits, whatever script they are in.
        t = _template(
            parameter_space=_task_space(
                {"name": "P", "type": "INT", "range": [1, "\u0660" * 20 + "5", "\uff10" * 20 + "7"]}
            )
        )
        job = create_job(job_template=_decode(t), job_parameter_values={})
        assert job.steps[0].parameterSpace is not None
        assert job.steps[0].parameterSpace.taskParameterDefinitions["P"].range == [1, 5, 7]

    def test_range_list_non_ascii_digit_item(self) -> None:
        # int() reads non-ASCII digits, so the item is checked as the integer.
        item = "\u0665" * 25
        message = _decode_error(
            _template(parameter_space=_task_space({"name": "P", "type": "INT", "range": [1, item]}))
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> INT -> range:\n"
            f"\tRange item {item} is outside {RANGE_TEXT}."
        )

    @pytest.mark.parametrize(
        "range_expr,written",
        [
            ("9223372036854775808", "9223372036854775808"),
            ("-9223372036854775809", "-9223372036854775809"),
            ("1-9223372036854775808", "9223372036854775808"),
            ("-9223372036854775809-1", "-9223372036854775809"),
            ("1-10:9223372036854775808", "9223372036854775808"),
            ("1,00009223372036854775808", "00009223372036854775808"),
        ],
    )
    @pytest.mark.parametrize("task_type", ["INT", "CHUNK[INT]"])
    def test_range_expression_integer(self, range_expr: str, written: str, task_type: str) -> None:
        param: dict[str, Any] = {"name": "P", "type": task_type, "range": range_expr}
        if task_type == "CHUNK[INT]":
            param["chunks"] = {"defaultTaskCount": 1, "rangeConstraint": "NONCONTIGUOUS"}
        message = _decode_error(
            _template(parameter_space=_task_space(param), extensions=("EXPR", "TASK_CHUNKING"))
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            f"steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> {task_type} -> range:\n"
            f"\tInvalid integer '{written}' in '{range_expr}'"
        )

    @pytest.mark.parametrize(
        "range_expr", ["0-9223372036854775807", "-9223372036854775808-9223372036854775807"]
    )
    def test_range_expression_too_many_values(self, range_expr: str) -> None:
        message = _decode_error(
            _template(
                parameter_space=_task_space({"name": "P", "type": "INT", "range": range_expr})
            )
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> INT -> range:\n"
            "\tRange expression has too many values; the maximum is 9223372036854775807"
        )

    @pytest.mark.parametrize("extensions", [("EXPR",), ()])
    @pytest.mark.parametrize("value", [str(INT64_MIN - 1), str(INT64_MAX + 1)])
    def test_resolved_range_list_item(self, extensions: tuple[str, ...], value: str) -> None:
        # The item is a format string, so it is checked once job creation has
        # resolved it.
        t = _template(
            [{"name": "S", "type": "STRING"}],
            parameter_space=_task_space({"name": "P", "type": "INT", "range": [1, "{{Param.S}}"]}),
            extensions=extensions,
        )
        values = _preprocess(t, {"S": value})
        with pytest.raises(DecodeValidationError) as excinfo:
            create_job(job_template=_decode(t), job_parameter_values=values)
        assert str(excinfo.value) == (
            "1 validation errors for JobTemplate\n"
            "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> range:\n"
            f"\tRange item {value} is outside {RANGE_TEXT}."
        )

    @pytest.mark.parametrize("task_type", ["INT", "CHUNK[INT]"])
    @pytest.mark.parametrize(
        "value,reason",
        [
            pytest.param(
                str(INT64_MAX + 1), f"{INT64_MAX + 1} is outside {RANGE_TEXT}", id="above"
            ),
            pytest.param(
                " " + str(INT64_MIN - 1), f"{INT64_MIN - 1} is outside {RANGE_TEXT}", id="below"
            ),
            pytest.param("2" * 2000, f"{'2' * 2000} is outside {RANGE_TEXT}", id="2000-digits"),
            # More digits than int() converts, so job creation reads it as a float.
            pytest.param("1" * 5000, "inf is a float, not an integer", id="5000-digits"),
            pytest.param("-" + "9" * 5000, "-inf is a float, not an integer", id="-5000-digits"),
            # Text longer than a string item is read as a float.
            pytest.param(
                " " * 1100 + "2.5", "2.5 is a float, not an integer", id="long-float-text"
            ),
            # Text longer than a string item that int() and float() refuse is
            # read as a Decimal, which reads non-ASCII digits.
            pytest.param(
                "\u0665" * 1100,
                f"{'5' * 1100} is a Decimal, not an integer",
                id="long-arabic-indic",
            ),
            pytest.param(
                "\uff15" + " " * 1100, "5 is a Decimal, not an integer", id="long-fullwidth-digit"
            ),
            pytest.param(
                " " * 1100 + "\u0665.\u0665",
                "5.5 is a Decimal, not an integer",
                id="long-decimal-fraction",
            ),
            pytest.param(
                " " * 1100 + "\u0661E100000",
                "1E+100000 is a Decimal, not an integer",
                id="long-exponent",
            ),
        ],
    )
    def test_resolved_range_list_item_types(self, task_type: str, value: str, reason: str) -> None:
        param: dict[str, Any] = {"name": "P", "type": task_type, "range": [1, "{{Param.S}}"]}
        if task_type == "CHUNK[INT]":
            param["chunks"] = {"defaultTaskCount": 1, "rangeConstraint": "NONCONTIGUOUS"}
        t = _template(
            [{"name": "S", "type": "STRING"}],
            parameter_space=_task_space(param),
            extensions=("TASK_CHUNKING",),
        )
        values = _preprocess(t, {"S": value})
        with pytest.raises(DecodeValidationError) as excinfo:
            create_job(job_template=_decode(t), job_parameter_values=values)
        assert str(excinfo.value) == (
            "1 validation errors for JobTemplate\n"
            "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> range:\n"
            f"\tRange item {reason}."
        )

    @pytest.mark.parametrize(
        "item,reason",
        [
            pytest.param("0" * 1030 + "1e400", "inf is a float, not an integer", id="inf"),
            pytest.param("0" * 1030 + "5.5", "5.5 is a float, not an integer", id="fraction"),
            pytest.param(INT64_MAX + 1, f"{INT64_MAX + 1} is outside {RANGE_TEXT}", id="above"),
        ],
    )
    def test_job_model_range_items(self, item: Any, reason: str) -> None:
        # The job model checks its range when it is built directly, too.
        with pytest.raises(ValidationError) as excinfo:
            RangeListTaskParameterDefinition(type=TaskParameterType.INT, range=[1, item])
        assert [e["msg"] for e in excinfo.value.errors()] == [f"Value error, Range item {reason}."]

    @pytest.mark.parametrize(
        "range_text,value,reason",
        [
            pytest.param(
                "1-{{Param.S}}",
                "9223372036854775808",
                "Invalid integer '9223372036854775808' in '1-9223372036854775808'",
                id="endpoint",
            ),
            pytest.param(
                "0-{{Param.S}}",
                "9223372036854775807",
                "Range expression has too many values; the maximum is 9223372036854775807",
                id="too-many-values",
            ),
        ],
    )
    def test_resolved_range_expression(self, range_text: str, value: str, reason: str) -> None:
        t = _template(
            [{"name": "S", "type": "STRING"}],
            parameter_space=_task_space({"name": "P", "type": "INT", "range": range_text}),
            extensions=(),
        )
        values = _preprocess(t, {"S": value})
        with pytest.raises(DecodeValidationError) as excinfo:
            create_job(job_template=_decode(t), job_parameter_values=values)
        assert str(excinfo.value) == (
            "1 validation errors for JobTemplate\n"
            "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> range:\n"
            f"\t{reason}"
        )

    @pytest.mark.parametrize(
        "value,expected",
        [
            pytest.param(str(INT64_MIN), INT64_MIN, id="min"),
            pytest.param(str(INT64_MAX), INT64_MAX, id="max"),
            pytest.param("0" * 2000 + str(INT64_MAX), INT64_MAX, id="long-leading-zeros"),
        ],
    )
    def test_resolved_range_list_item_ends_accepted(self, value: str, expected: int) -> None:
        t = _template(
            [{"name": "S", "type": "STRING"}],
            parameter_space=_task_space({"name": "P", "type": "INT", "range": [1, "{{Param.S}}"]}),
            extensions=(),
        )
        job = create_job(job_template=_decode(t), job_parameter_values=_preprocess(t, {"S": value}))
        assert job.steps[0].parameterSpace is not None
        assert job.steps[0].parameterSpace.taskParameterDefinitions["P"].range == [1, expected]

    def test_ends_accepted(self) -> None:
        _decode(
            _template(
                parameter_space={
                    "taskParameterDefinitions": [
                        {"name": "P", "type": "INT", "range": [INT64_MIN, str(INT64_MAX)]},
                        {
                            "name": "Q",
                            "type": "INT",
                            "range": "-9223372036854775808,9223372036854775806-9223372036854775807",
                        },
                    ]
                }
            )
        )


class TestIntegersTooLongForText:
    """A Python int given through the API can have more digits than CPython
    converts to text (4300 by default); the message describes its size."""

    HUGE = 10**5000

    def test_template_field(self) -> None:
        message = _decode_error(_template([{"name": "I", "type": "INT", "default": -self.HUGE}]))
        assert message == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> INT -> default:\n"
            f"\tValue <negative 16610-bit integer> is outside {RANGE_TEXT}."
        )

    def test_list_value_item(self) -> None:
        definition = _decode(_template([{"name": "L", "type": "LIST[INT]"}])).parameterDefinitions[
            0
        ]
        with pytest.raises(ValueError) as excinfo:
            definition._check_constraints([1, self.HUGE])
        assert (
            str(excinfo.value) == f"Parameter L: item <16610-bit integer> is outside {RANGE_TEXT}."
        )

    def test_range_list_item(self) -> None:
        with pytest.raises(ValueError) as excinfo:
            _check_int64_range_items([1, self.HUGE])
        assert str(excinfo.value) == f"Range item <16610-bit integer> is outside {RANGE_TEXT}."

    def test_range_expr_from_list(self) -> None:
        with pytest.raises(ExpressionError) as excinfo:
            IntRangeExpr.from_list([1, -self.HUGE])
        assert str(excinfo.value) == (
            f"Integer <negative 16610-bit integer> is outside {RANGE_TEXT}."
        )

    def test_int_value(self) -> None:
        definition = _decode(_template([{"name": "I", "type": "INT"}])).parameterDefinitions[0]
        with pytest.raises(ValueError) as excinfo:
            definition._check_constraints(-self.HUGE)
        assert str(excinfo.value) == (
            f"Value (<negative 16610-bit integer>) for parameter I is outside {RANGE_TEXT}."
        )

    def test_list_default_item(self) -> None:
        message = _decode_error(
            _template([{"name": "L", "type": "LIST[INT]", "default": [self.HUGE]}])
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> LIST[INT]:\n"
            f"\tParameter L: item <16610-bit integer> is outside {RANGE_TEXT}."
        )


class TestRangeExpr:
    @pytest.mark.parametrize(
        "values,shown",
        [
            ([1, INT64_MAX + 1], str(INT64_MAX + 1)),
            ([str(INT64_MIN - 1)], str(INT64_MIN - 1)),
            ([INT64_MIN - 1, 0, INT64_MAX + 1], str(INT64_MIN - 1)),
        ],
    )
    def test_from_list_out_of_range(self, values: list, shown: str) -> None:
        with pytest.raises(ExpressionError) as excinfo:
            IntRangeExpr.from_list(values)
        assert str(excinfo.value) == f"Integer {shown} is outside {RANGE_TEXT}."

    def test_from_list_ends_accepted(self) -> None:
        assert list(IntRangeExpr.from_list([INT64_MAX, INT64_MIN])) == [INT64_MIN, INT64_MAX]
        assert list(IntRangeExpr.from_list([str(INT64_MAX)])) == [INT64_MAX]

    @pytest.mark.parametrize(
        "range_expr,count",
        [
            ("1-9223372036854775807", 9223372036854775807),
            ("-9223372036854775808--2", 9223372036854775807),
            ("-9223372036854775808-9223372036854775807:2", 9223372036854775808),
        ],
    )
    def test_length_limit(self, range_expr: str, count: int) -> None:
        if count > INT64_MAX:
            with pytest.raises(ExpressionError) as excinfo:
                IntRangeExpr.from_str(range_expr)
            assert str(excinfo.value) == (
                "Range expression has too many values; the maximum is 9223372036854775807"
            )
        else:
            assert len(IntRangeExpr.from_str(range_expr)) == count

    def test_overlap_of_a_long_range(self) -> None:
        # The overlap check runs on ranges whose length does not fit len().
        with pytest.raises(ExpressionError) as excinfo:
            IntRangeExpr.from_str("0-9223372036854775807,1")
        assert str(excinfo.value) == "Failed to create IntRangeExpr"
        assert str(excinfo.value.__cause__) == (
            "Range expression is not valid due to overlapping ranges:\n"
            "\t0-9223372036854775807 overlaps with 1"
        )

    def test_long_digit_string(self) -> None:
        # More digits than int() converts (sys.get_int_max_str_digits()).
        digits = "1" * 5000
        with pytest.raises(ExpressionError) as excinfo:
            IntRangeExpr.from_str(f"1-{digits}")
        assert str(excinfo.value) == f"Invalid integer '{digits}' in '1-{digits}'"

    def test_range_expr_job_parameter_default(self) -> None:
        message = _decode_error(
            _template([{"name": "R", "type": "RANGE_EXPR", "default": "1-9223372036854775808"}])
        )
        assert message == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> RANGE_EXPR -> default:\n"
            "\tInvalid integer '9223372036854775808' in '1-9223372036854775808'"
        )

    @pytest.mark.parametrize("value", ["1-9223372036854775808", "0-9223372036854775807"])
    def test_range_expr_job_parameter_value(self, value: str) -> None:
        message = _preprocess_error(_template([{"name": "R", "type": "RANGE_EXPR"}]), {"R": value})
        expected = (
            "Invalid integer '9223372036854775808' in '1-9223372036854775808'"
            if value.startswith("1-")
            else "Range expression has too many values; the maximum is 9223372036854775807"
        )
        assert message == f"Value ({value}) for parameter R: {expected}"
