# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Parity with ``test/openjd/model_v0/v2023_09/test_int64_range.py``: an INT
value is a 64-bit signed integer (Expression Language §1.2.1), and the binding
refuses one outside that range. Only the paths the binding already refuses
are here; the ones it accepts are in ``test_known_gaps.py``."""

import json
import re
from pathlib import Path
from typing import Any, Sequence

import pytest

from openjd.model._v1 import decode_job_template, preprocess_job_parameters
from openjd.model._v1.errors import DecodeValidationError, ModelValidationError

INT64_MIN = -9223372036854775808
INT64_MAX = 9223372036854775807
OUT_OF_RANGE = [INT64_MIN - 1, INT64_MAX + 1, 2**64]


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


def _preprocess(t: dict[str, Any], values: dict[str, str]):
    return preprocess_job_parameters(
        job_template=_decode(t),
        job_parameter_values=values,
        job_template_dir=Path.cwd(),
        current_working_dir=Path.cwd(),
    )


def _preprocess_error(t: dict[str, Any], values: dict[str, str]) -> str:
    with pytest.raises(DecodeValidationError) as excinfo:
        _preprocess(t, values)
    return str(excinfo.value)


def _task_space(param: dict[str, Any]) -> dict[str, Any]:
    return {"taskParameterDefinitions": [param]}


@pytest.mark.parametrize("value", OUT_OF_RANGE)
@pytest.mark.parametrize("extensions", [("EXPR",), ()])
def test_int_value_out_of_range(value: int, extensions: tuple[str, ...]) -> None:
    message = _preprocess_error(
        _template([{"name": "I", "type": "INT"}], extensions=extensions), {"I": str(value)}
    )
    assert message == f"Parameter 'I': Value '{value}' is not a valid integer or integer string."


@pytest.mark.parametrize("value", [INT64_MIN, INT64_MAX])
def test_int_value_ends_accepted(value: int) -> None:
    _preprocess(_template([{"name": "I", "type": "INT"}]), {"I": str(value)})


@pytest.mark.parametrize("value", OUT_OF_RANGE)
def test_int_default_string_out_of_range(value: int) -> None:
    with pytest.raises(DecodeValidationError) as excinfo:
        _decode(_template([{"name": "I", "type": "INT", "default": str(value)}]))
    assert str(excinfo.value) == (
        f"'jobtemplate-2023-09' failed checks: Cannot parse '{value}' as integer"
    )


@pytest.mark.parametrize("value", OUT_OF_RANGE)
def test_task_range_string_item_out_of_range(value: int) -> None:
    with pytest.raises(DecodeValidationError) as excinfo:
        _decode(
            _template(
                parameter_space=_task_space({"name": "P", "type": "INT", "range": [1, str(value)]})
            )
        )
    assert str(excinfo.value) == (
        f"'jobtemplate-2023-09' failed checks: Cannot parse '{value}' as integer"
    )


@pytest.mark.parametrize("value", [INT64_MAX + 1, 2**64])
@pytest.mark.parametrize("type_name", ["LIST[INT]", "LIST[LIST[INT]]"])
def test_list_value_item_above_range(value: int, type_name: str) -> None:
    items: list[Any] = [1, value] if type_name == "LIST[INT]" else [[1], [2, value]]
    path = "item[1]" if type_name == "LIST[INT]" else "item[1][1]"
    message = _preprocess_error(
        _template([{"name": "L", "type": type_name}]), {"L": json.dumps(items)}
    )
    # The quoted value is the item as the binding reads it from the JSON text.
    assert re.fullmatch(
        rf"Parameter 'L': {re.escape(path)}: Value '[^']+' is not a valid integer or integer"
        r" string\.",
        message,
    ), message


@pytest.mark.parametrize(
    "range_expr,digits",
    [
        ("9223372036854775808", "9223372036854775808"),
        ("-9223372036854775809", "9223372036854775809"),
        ("1-9223372036854775808", "9223372036854775808"),
        ("1-10:9223372036854775808", "9223372036854775808"),
    ],
)
def test_task_range_expression_integer(range_expr: str, digits: str) -> None:
    with pytest.raises(ModelValidationError) as excinfo:
        _decode(
            _template(
                parameter_space=_task_space({"name": "P", "type": "INT", "range": range_expr})
            )
        )
    assert str(excinfo.value) == (
        "1 validation error for JobTemplate\n"
        "steps[0] -> parameterSpace -> taskParameterDefinitions[0]:\n"
        f"\tINT parameter 'P' range expression error: Invalid integer '{digits}' in '{range_expr}'"
    )


def test_task_range_expression_too_many_values() -> None:
    with pytest.raises(ModelValidationError) as excinfo:
        _decode(
            _template(
                parameter_space=_task_space(
                    {"name": "P", "type": "INT", "range": "0-9223372036854775807"}
                )
            )
        )
    assert str(excinfo.value) == (
        "1 validation error for JobTemplate\n"
        "steps[0] -> parameterSpace -> taskParameterDefinitions[0]:\n"
        "\tINT parameter 'P' range expression error: Range expression has too many values;"
        " the maximum is 9223372036854775807"
    )


@pytest.mark.parametrize(
    "value,reason",
    [
        (
            "1-9223372036854775808",
            "Invalid integer '9223372036854775808' in '1-9223372036854775808'",
        ),
        (
            "0-9223372036854775807",
            "Range expression has too many values; the maximum is 9223372036854775807",
        ),
    ],
)
def test_range_expr_job_parameter_value(value: str, reason: str) -> None:
    message = _preprocess_error(_template([{"name": "R", "type": "RANGE_EXPR"}]), {"R": value})
    assert message == f"Parameter 'R': Value '{value}' is not a valid range expression: {reason}"


def test_range_expr_job_parameter_default() -> None:
    with pytest.raises(ModelValidationError) as excinfo:
        _decode(
            _template([{"name": "R", "type": "RANGE_EXPR", "default": "1-9223372036854775808"}])
        )
    assert str(excinfo.value) == (
        "1 validation error for JobTemplate\n"
        "parameterDefinitions[0]:\n"
        "\tParameter 'R': default '1-9223372036854775808' is not a valid range expression."
    )
