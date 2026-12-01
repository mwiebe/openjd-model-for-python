# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.

"""Fields that read a string as an ``<intstring>`` (Template Schemas §7.5):
white space around an optional sign and base-10 ASCII digits."""

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from openjd.model import (
    ParameterValue,
    ParameterValueType,
    create_job,
    decode_job_template,
    preprocess_job_parameters,
)
from openjd.model._errors import DecodeValidationError
from openjd.model._internal import int_string_parts, parse_int_string
from openjd.model.v2023_09 import JobIntParameterDefinition, JobParameterType

# Strings that are an <intstring>, and the integer each denotes.
_ACCEPTED = (
    pytest.param("3", 3, id="digits"),
    pytest.param(" 3 ", 3, id="white space"),
    pytest.param("+3", 3, id="plus sign"),
    pytest.param("-3", -3, id="minus sign"),
    pytest.param("03", 3, id="leading zero"),
    pytest.param("\u3000+3\u2028", 3, id="unicode white space"),
    pytest.param("\t\n\x0b\x0c\r \x85\xa03", 3, id="U+0009 to U+000D, U+0085, U+00A0"),
)

# Strings that are not an <intstring>.
_REFUSED = (
    pytest.param("3_0", id="digit separator"),
    pytest.param("\u0663", id="arabic-indic digit"),
    pytest.param("\uff13", id="fullwidth digit"),
    pytest.param("\x1c3", id="U+001C before"),
    pytest.param("3\x1f", id="U+001F after"),
    pytest.param("\u200b3", id="zero width space"),
    pytest.param("\ufeff3", id="zero width no-break space"),
    pytest.param("3.0", id="decimal point"),
    pytest.param("3 0", id="white space inside"),
    pytest.param("+ 3", id="white space after the sign"),
    pytest.param("+-3", id="two signs"),
    pytest.param("0x10", id="hexadecimal"),
    pytest.param("", id="empty"),
    pytest.param("  ", id="white space only"),
    pytest.param("+", id="sign only"),
)

_INT_FMTSTRING_MSG = "Value must be an integer or a string containing an integer."
_PYDANTIC_INT_MSG = "Input should be a valid integer, unable to parse string as an integer"


class TestParseIntString:
    @pytest.mark.parametrize("value,expected", _ACCEPTED)
    def test_accepted(self, value: str, expected: int) -> None:
        assert parse_int_string(value) == expected

    @pytest.mark.parametrize("value", _REFUSED)
    def test_refused(self, value: str) -> None:
        assert parse_int_string(value) is None
        assert int_string_parts(value) is None

    @pytest.mark.parametrize(
        "value,expected",
        (
            pytest.param("007", ("", "7"), id="leading zeros"),
            pytest.param("-000", ("-", "0"), id="zero"),
            pytest.param(" +12 ", ("+", "12"), id="sign and white space"),
        ),
    )
    def test_parts(self, value: str, expected: tuple[str, str]) -> None:
        assert int_string_parts(value) == expected

    def test_more_digits_than_int_converts(self) -> None:
        # int() refuses more than 4300 digits by default; leading zeros don't count.
        assert parse_int_string("1" * 5000) is None
        assert parse_int_string("0" * 5000 + "5") == 5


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


def _range_template(param_type: str, element: Any) -> dict[str, Any]:
    param: dict[str, Any] = {"name": "F", "type": param_type, "range": [1, element]}
    if param_type == "CHUNK[INT]":
        param["chunks"] = {"defaultTaskCount": 1, "rangeConstraint": "NONCONTIGUOUS"}
    return {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": ["TASK_CHUNKING"],
        "name": "Job",
        "steps": [
            {
                "name": "Step",
                "parameterSpace": {"taskParameterDefinitions": [param]},
                "script": {"actions": {"onRun": {"command": "echo"}}},
            }
        ],
    }


def _decode(template: dict[str, Any]) -> Any:
    return decode_job_template(template=template, supported_extensions=["TASK_CHUNKING"])


def _decode_error(template: dict[str, Any]) -> str:
    with pytest.raises(DecodeValidationError) as excinfo:
        _decode(template)
    return str(excinfo.value)


_CHUNKS_LOC = "steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> CHUNK[INT] -> chunks"
_CHUNKS_FIELDS = (
    pytest.param("defaultTaskCount", id="defaultTaskCount"),
    pytest.param("targetRuntimeSeconds", id="targetRuntimeSeconds"),
)


class TestChunksLiteral:
    """``chunks.defaultTaskCount`` and ``chunks.targetRuntimeSeconds`` written
    as a string in the template (Template Schemas §3.4.1.5)."""

    @pytest.mark.parametrize("field", _CHUNKS_FIELDS)
    @pytest.mark.parametrize("value,expected", [p for p in _ACCEPTED if p.values[1] > 0])
    def test_accepted(self, field: str, value: str, expected: int) -> None:
        chunks = {"defaultTaskCount": 5, field: value}
        template = _decode(_chunk_template(chunks))
        decoded = getattr(
            template.steps[0].parameterSpace.taskParameterDefinitions[0].chunks, field
        )
        assert type(decoded) is int
        assert decoded == expected

    @pytest.mark.parametrize("field", _CHUNKS_FIELDS)
    @pytest.mark.parametrize("value", _REFUSED)
    def test_refused(self, field: str, value: str) -> None:
        chunks = {"defaultTaskCount": 5, field: value}
        assert _decode_error(_chunk_template(chunks)) == (
            f"1 validation errors for JobTemplate\n{_CHUNKS_LOC} -> {field}:\n\t{_INT_FMTSTRING_MSG}"
        )

    @pytest.mark.parametrize(
        "field,value,minimum",
        (
            pytest.param("defaultTaskCount", " 0 ", 1, id="defaultTaskCount"),
            pytest.param("targetRuntimeSeconds", "-1", 0, id="targetRuntimeSeconds"),
        ),
    )
    def test_below_minimum(self, field: str, value: str, minimum: int) -> None:
        chunks = {"defaultTaskCount": 5, field: value}
        assert _decode_error(_chunk_template(chunks)) == (
            f"1 validation errors for JobTemplate\n{_CHUNKS_LOC} -> {field}:\n"
            f"\tInput should be greater than or equal to {minimum}"
        )


class TestChunksResolved:
    """The string a format string in a ``chunks`` field resolves to when a Job
    is created (Template Schemas §7.5, item 2)."""

    @staticmethod
    def _create(field: str, value: str, param_type: str = "STRING") -> Any:
        template = _chunk_template({"defaultTaskCount": 5, field: "{{Param.S}}"})
        template["parameterDefinitions"] = [{"name": "S", "type": param_type}]
        return create_job(
            job_template=_decode(template),
            job_parameter_values={
                "S": ParameterValue(type=ParameterValueType(param_type), value=value)
            },
        )

    @staticmethod
    def _resolved(job: Any, field: str) -> Any:
        return getattr(job.steps[0].parameterSpace.taskParameterDefinitions["F"].chunks, field)

    @pytest.mark.parametrize("field", _CHUNKS_FIELDS)
    @pytest.mark.parametrize(
        "value,expected",
        [p for p in _ACCEPTED if p.values[1] > 0],
    )
    def test_accepted(self, field: str, value: str, expected: int) -> None:
        resolved = self._resolved(self._create(field, value), field)
        assert type(resolved) is int
        assert resolved == expected

    @pytest.mark.parametrize("field", _CHUNKS_FIELDS)
    @pytest.mark.parametrize(
        "value,expected",
        (
            pytest.param("3", 3, id="integer"),
            pytest.param("3.0", 3, id="whole number"),
            pytest.param(" +4.00 ", 4, id="whole number with sign and white space"),
        ),
    )
    def test_whole_number_float_parameter(self, field: str, value: str, expected: int) -> None:
        resolved = self._resolved(self._create(field, value, param_type="FLOAT"), field)
        assert type(resolved) is int
        assert resolved == expected

    @pytest.mark.parametrize("field", _CHUNKS_FIELDS)
    @pytest.mark.xfail(
        strict=True,
        reason="The resolved text does not say the value was a STRING, so it is read like a FLOAT.",
    )
    def test_whole_number_string_parameter_is_refused(self, field: str) -> None:
        with pytest.raises(DecodeValidationError):
            self._create(field, "3.0")

    @pytest.mark.parametrize("field", _CHUNKS_FIELDS)
    @pytest.mark.parametrize(
        "value",
        [p for p in _REFUSED if p.values[0] != "3.0"]
        + [
            pytest.param("abc", id="not a number"),
            pytest.param("3.5", id="fraction"),
            pytest.param("3.", id="decimal point only"),
            pytest.param("3.0e0", id="exponent"),
            pytest.param("3_0.0", id="digit separator in a float"),
            pytest.param("\u0663.0", id="arabic-indic digit in a float"),
            pytest.param("\x1c3.0", id="U+001C before a float"),
        ],
    )
    def test_refused(self, field: str, value: str) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            self._create(field, value)
        assert str(excinfo.value) == (
            "1 validation errors for JobTemplate\n"
            f"steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> chunks -> {field}:\n"
            f"\t{_INT_FMTSTRING_MSG}"
        )

    @pytest.mark.parametrize(
        "field,value,minimum",
        (
            pytest.param("defaultTaskCount", " 0 ", 1, id="defaultTaskCount"),
            pytest.param("defaultTaskCount", "0.0", 1, id="defaultTaskCount whole-number float"),
            pytest.param("targetRuntimeSeconds", "-1", 0, id="targetRuntimeSeconds"),
        ),
    )
    def test_below_minimum(self, field: str, value: str, minimum: int) -> None:
        with pytest.raises(DecodeValidationError) as excinfo:
            self._create(field, value)
        assert str(excinfo.value) == (
            "1 validation errors for JobTemplate\n"
            f"steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> chunks -> {field}:\n"
            f"\tInput should be greater than or equal to {minimum}"
        )


_RANGE_TYPES = (pytest.param("INT", id="INT"), pytest.param("CHUNK[INT]", id="CHUNK[INT]"))


class TestRangeListElementLiteral:
    """A string element of an INT or CHUNK[INT] task parameter's ``range``
    list (Template Schemas §3.4.1.1)."""

    @pytest.mark.parametrize("param_type", _RANGE_TYPES)
    @pytest.mark.parametrize("value,expected", _ACCEPTED)
    def test_accepted(self, param_type: str, value: str, expected: int) -> None:
        template = _decode(_range_template(param_type, value))
        # The template keeps the text; job creation reads it as the integer.
        assert template.steps[0].parameterSpace.taskParameterDefinitions[0].range == [1, value]
        job = create_job(job_template=template, job_parameter_values={})
        assert job.steps[0].parameterSpace.taskParameterDefinitions["F"].range == [1, expected]

    @pytest.mark.parametrize("param_type", _RANGE_TYPES)
    @pytest.mark.parametrize("value", _REFUSED)
    def test_refused(self, param_type: str, value: str) -> None:
        assert _decode_error(_range_template(param_type, value)) == (
            "1 validation errors for JobTemplate\n"
            f"steps[0] -> parameterSpace -> taskParameterDefinitions[0] -> {param_type} -> range[1]:\n"
            f"\t{_INT_FMTSTRING_MSG}"
        )


def _int_param_template(fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "Job",
        "parameterDefinitions": [{"name": "N", "type": "INT", **fields}],
        "steps": [{"name": "Step", "script": {"actions": {"onRun": {"command": "echo"}}}}],
    }


_INT_PARAM_FIELDS = (
    pytest.param("default", id="default"),
    pytest.param("minValue", id="minValue"),
    pytest.param("maxValue", id="maxValue"),
    pytest.param("allowedValues", id="allowedValues"),
)


class TestIntJobParameterDefinition:
    """``default``, ``minValue``, ``maxValue`` and ``allowedValues`` of an
    INT Job Parameter written as a string (Template Schemas §2.3)."""

    @staticmethod
    def _fields(field: str, value: Any) -> dict[str, Any]:
        if field == "allowedValues":
            return {field: [value]}
        if field == "maxValue":
            return {"minValue": -10, field: value}
        return {field: value}

    @pytest.mark.parametrize("field", _INT_PARAM_FIELDS)
    @pytest.mark.parametrize("value,expected", _ACCEPTED)
    def test_accepted(self, field: str, value: str, expected: int) -> None:
        template = _decode(_int_param_template(self._fields(field, value)))
        decoded = getattr(template.parameterDefinitions[0], field)
        if field == "allowedValues":
            assert decoded == [expected]
            assert type(decoded[0]) is int
        else:
            assert decoded == expected
            assert type(decoded) is int

    @pytest.mark.parametrize("field", _INT_PARAM_FIELDS)
    @pytest.mark.parametrize("value", _REFUSED)
    def test_refused(self, field: str, value: str) -> None:
        loc = f"{field}[0]" if field == "allowedValues" else field
        assert _decode_error(_int_param_template(self._fields(field, value))) == (
            f"1 validation errors for JobTemplate\nparameterDefinitions[0] -> INT -> {loc}:\n"
            f"\t{_PYDANTIC_INT_MSG}"
        )

    def test_allowed_values_every_item_is_read(self) -> None:
        template = _decode(_int_param_template({"allowedValues": [1, " 2 ", "+3", "04"]}))
        assert template.parameterDefinitions[0].allowedValues == [1, 2, 3, 4]

    def test_allowed_values_reports_each_refused_item(self) -> None:
        template = _int_param_template({"allowedValues": ["3_0", 1, True, "3.0"]})
        assert _decode_error(template) == (
            "3 validation errors for JobTemplate\n"
            f"parameterDefinitions[0] -> INT -> allowedValues[0]:\n\t{_PYDANTIC_INT_MSG}\n"
            "parameterDefinitions[0] -> INT -> allowedValues[2]:\n"
            "\tValue must be an integer or integer string.\n"
            f"parameterDefinitions[0] -> INT -> allowedValues[3]:\n\t{_PYDANTIC_INT_MSG}"
        )

    @pytest.mark.parametrize("value", (3, "3", True, {"a": 1}, {True: 1}))
    def test_allowed_values_not_a_list(self, value: Any) -> None:
        assert _decode_error(_int_param_template({"allowedValues": value})) == (
            "1 validation errors for JobTemplate\n"
            "parameterDefinitions[0] -> INT -> allowedValues:\n\tInput should be a valid list"
        )

    @pytest.mark.parametrize("value", (b"3", bytearray(b"3"), {"3": 1}))
    def test_allowed_values_not_a_list_constructed(self, value: Any) -> None:
        with pytest.raises(ValidationError) as excinfo:
            JobIntParameterDefinition(name="N", type=JobParameterType.INT, allowedValues=value)
        assert [(e["loc"], e["msg"]) for e in excinfo.value.errors()] == [
            (("allowedValues",), "Input should be a valid list")
        ]

    @pytest.mark.parametrize("field", _INT_PARAM_FIELDS)
    @pytest.mark.parametrize(
        "value",
        (
            pytest.param("1" * 5000, id="5000 digits"),
            pytest.param(" -" + "1" * 4301 + " ", id="sign, white space and 4301 digits"),
        ),
    )
    def test_more_digits_than_int_converts(self, field: str, value: str) -> None:
        loc = f"{field}[0]" if field == "allowedValues" else field
        assert _decode_error(_int_param_template(self._fields(field, value))) == (
            f"1 validation errors for JobTemplate\nparameterDefinitions[0] -> INT -> {loc}:\n"
            "\tUnable to parse input string as an integer, exceeded maximum size"
        )

    @pytest.mark.parametrize(
        "value",
        (
            pytest.param(("3_0", True, " 4 "), id="tuple"),
            pytest.param(iter(["3_0", True, " 4 "]), id="iterator"),
        ),
    )
    def test_allowed_values_any_sequence_is_read(self, value: Any) -> None:
        with pytest.raises(ValidationError) as excinfo:
            JobIntParameterDefinition(name="N", type=JobParameterType.INT, allowedValues=value)
        assert [(e["loc"], e["msg"]) for e in excinfo.value.errors()] == [
            (("allowedValues", 0), _PYDANTIC_INT_MSG),
            (("allowedValues", 1), "Value error, Value must be an integer or integer string."),
        ]

    @pytest.mark.parametrize(
        "make_value",
        (
            pytest.param(lambda: (" 3 ", 4), id="tuple"),
            pytest.param(lambda: iter([" 3 ", 4]), id="iterator"),
            pytest.param(lambda: (v for v in [" 3 ", 4]), id="generator"),
        ),
    )
    def test_allowed_values_any_sequence_is_accepted(self, make_value: Any) -> None:
        definition = JobIntParameterDefinition(
            name="N", type=JobParameterType.INT, allowedValues=make_value()
        )
        assert definition.allowedValues == [3, 4]

    def test_default_is_checked_against_the_read_bounds(self) -> None:
        template = _int_param_template({"minValue": " +5 ", "default": "04"})
        assert _decode_error(template) == (
            "1 validation errors for JobTemplate\nparameterDefinitions[0] -> INT -> default:\n"
            "\tValue less than minValue."
        )


class TestIntJobParameterValue:
    """A value given as a string for an INT Job Parameter when a Job is
    created (Template Schemas §7.5, item 3)."""

    @staticmethod
    def _preprocess(value: str) -> Any:
        template = _decode(_int_param_template({"minValue": -5}))
        return preprocess_job_parameters(
            job_template=template,
            job_parameter_values={"N": value},
            job_template_dir=Path("/"),
            current_working_dir=Path("/"),
        )

    @pytest.mark.parametrize("value,expected", _ACCEPTED)
    def test_accepted(self, value: str, expected: int) -> None:
        values = self._preprocess(value)
        assert values == {"N": ParameterValue(type=ParameterValueType.INT, value=value)}

    @pytest.mark.parametrize("value", _REFUSED)
    def test_refused(self, value: str) -> None:
        with pytest.raises(ValueError) as excinfo:
            self._preprocess(value)
        assert str(excinfo.value) == (
            f"Value ({value}) for parameter N must an integer or integer string."
        )

    def test_below_minimum(self) -> None:
        with pytest.raises(ValueError) as excinfo:
            self._preprocess(" -6 ")
        assert str(excinfo.value) == ("Value (-6) for parameter N must be at least -5.")
