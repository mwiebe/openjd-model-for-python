# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.

"""Fields that read a string as an ``<intstring>`` (Template Schemas §7.5),
through the Rust-backed model. The pure-Python reference tests are in
``test/openjd/model_v0/v2023_09/test_intstring_fields.py``."""

from pathlib import Path
from typing import Any

import pytest

from openjd.expr import ExpressionError
from openjd.model._v1 import create_job, decode_job_template, preprocess_job_parameters
from openjd.model._v1.errors import DecodeValidationError

_REFUSED = (
    pytest.param("3_0", id="digit separator"),
    pytest.param("\u0663", id="arabic-indic digit"),
    pytest.param("\x1c3", id="U+001C before"),
    pytest.param("3.0", id="decimal point"),
)
_ACCEPTED = (
    pytest.param(" 3 ", 3, id="white space"),
    pytest.param("+3", 3, id="plus sign"),
    pytest.param("03", 3, id="leading zero"),
)


def _chunk_template(chunks: dict[str, Any]) -> dict[str, Any]:
    return {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": ["TASK_CHUNKING"],
        "name": "Job",
        "parameterDefinitions": [{"name": "S", "type": "STRING", "default": "x"}],
        "steps": [
            {
                "name": "Step",
                "parameterSpace": {
                    "taskParameterDefinitions": [
                        {
                            "name": "F",
                            "type": "CHUNK[INT]",
                            "range": "1-10",
                            "chunks": {"rangeConstraint": "CONTIGUOUS", **chunks},
                        }
                    ]
                },
                "script": {"actions": {"onRun": {"command": "echo"}}},
            }
        ],
    }


def _range_template(element: str) -> dict[str, Any]:
    return {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "Job",
        "steps": [
            {
                "name": "Step",
                "parameterSpace": {
                    "taskParameterDefinitions": [
                        {"name": "F", "type": "INT", "range": [1, element]}
                    ]
                },
                "script": {"actions": {"onRun": {"command": "echo"}}},
            }
        ],
    }


def _int_param_template(fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "Job",
        "parameterDefinitions": [{"name": "N", "type": "INT", **fields}],
        "steps": [{"name": "Step", "script": {"actions": {"onRun": {"command": "echo"}}}}],
    }


def _decode(template: dict[str, Any]) -> Any:
    return decode_job_template(template=template, supported_extensions=["TASK_CHUNKING"])


def _chunks(template: Any) -> Any:
    return template.steps[0].parameterSpace.taskParameterDefinitions[0].chunks


# Each field written as a string in a template, and how to read the value
# it decoded to.
_TEMPLATE_FIELDS = (
    pytest.param(
        lambda v: _chunk_template({"defaultTaskCount": v}),
        lambda t: _chunks(t).defaultTaskCount,
        id="defaultTaskCount",
    ),
    pytest.param(
        lambda v: _chunk_template({"defaultTaskCount": 5, "targetRuntimeSeconds": v}),
        lambda t: _chunks(t).targetRuntimeSeconds,
        id="targetRuntimeSeconds",
    ),
    pytest.param(_range_template, None, id="range element"),
    pytest.param(
        lambda v: _int_param_template({"default": v}),
        lambda t: t.parameterDefinitions[0].default,
        id="default",
    ),
    pytest.param(
        lambda v: _int_param_template({"minValue": v}),
        lambda t: t.parameterDefinitions[0].minValue,
        id="minValue",
    ),
    pytest.param(
        lambda v: _int_param_template({"minValue": -10, "maxValue": v}),
        lambda t: t.parameterDefinitions[0].maxValue,
        id="maxValue",
    ),
    pytest.param(
        lambda v: _int_param_template({"allowedValues": [v]}),
        lambda t: t.parameterDefinitions[0].allowedValues[0],
        id="allowedValues",
    ),
)


class TestTemplateLiteral:
    @pytest.mark.parametrize("template_of,read", _TEMPLATE_FIELDS)
    @pytest.mark.parametrize("value", _REFUSED)
    def test_refused(self, template_of: Any, read: Any, value: str) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            _decode(template_of(value))
        assert str(excinfo.value) == (
            f"'jobtemplate-2023-09' failed checks: Cannot parse '{value}' as integer"
        )

    @pytest.mark.parametrize("template_of,read", _TEMPLATE_FIELDS)
    @pytest.mark.parametrize("value,expected", _ACCEPTED)
    def test_accepted(self, template_of: Any, read: Any, value: str, expected: int) -> None:
        template = _decode(template_of(value))
        if read is not None:
            assert read(template) == expected


class TestChunksResolved:
    @staticmethod
    def _create(field: str, value: str) -> Any:
        template = _decode(_chunk_template({"defaultTaskCount": 5, field: "{{Param.S}}"}))
        return create_job(job_template=template, job_parameter_values={"S": value})

    @pytest.mark.parametrize("value", _REFUSED)
    def test_default_task_count_refused(self, value: str) -> None:
        with pytest.raises(ExpressionError) as excinfo:
            self._create("defaultTaskCount", value)
        assert str(excinfo.value).split("\n")[0] == (
            f"chunks.defaultTaskCount: Cannot convert '{value}' to int: invalid digit found in string"
        )

    @pytest.mark.parametrize("value", _REFUSED)
    def test_target_runtime_seconds_refused(self, value: str) -> None:
        with pytest.raises(ExpressionError) as excinfo:
            self._create("targetRuntimeSeconds", value)
        assert str(excinfo.value).split("\n")[0] == (
            "chunks.targetRuntimeSeconds: Cannot coerce string to int?"
        )

    @pytest.mark.parametrize("field", ("defaultTaskCount", "targetRuntimeSeconds"))
    @pytest.mark.parametrize("value,expected", _ACCEPTED)
    def test_accepted(self, field: str, value: str, expected: int) -> None:
        job = self._create(field, value)
        chunks = job.steps[0].parameterSpace.taskParameterDefinitions["F"].chunks
        attribute = (
            "default_task_count" if field == "defaultTaskCount" else "target_runtime_seconds"
        )
        assert getattr(chunks, attribute) == expected


class TestIntJobParameterValue:
    @staticmethod
    def _preprocess(value: str) -> Any:
        return preprocess_job_parameters(
            job_template=_decode(_int_param_template({"allowedValues": [3, 4]})),
            job_parameter_values={"N": value},
            job_template_dir=Path("/"),
            current_working_dir=Path("/"),
        )

    @pytest.mark.parametrize("value", _REFUSED)
    def test_refused(self, value: str) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            self._preprocess(value)
        assert str(excinfo.value) == (
            f"Parameter 'N': Value '{value}' is not a valid integer or integer string."
        )

    @pytest.mark.parametrize("value,expected", _ACCEPTED)
    def test_accepted(self, value: str, expected: int) -> None:
        # allowedValues is [3, 4], so the value is checked as the integer it reads as.
        assert self._preprocess(value)["N"].value == str(expected)
