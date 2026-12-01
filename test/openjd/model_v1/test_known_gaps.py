# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Failing tests demonstrating behavioural gaps between the Rust-backed
``openjd.model._v1`` bindings and the v0 (pure-Python, pydantic-based)
reference implementation that ships in the same repo as
``openjd.model`` / ``openjd.model.v0``.

Every test here is expected to *fail* against the current bindings and
is marked ``xfail``. As gaps are resolved the corresponding tests are
moved to the appropriate home in this directory (e.g. error-class
tests to ``test_errors.py``, parameter tests to
``test_job_param_defs.py``); this file is being driven to zero. An
xpass is a signal that something is mis-categorised — promote it.

Cross-reference:
    reports/model-bindings-quality-evaluation-report.md
"""

from __future__ import annotations

# ── Top-level package no longer leaks typing imports ──
#
# An earlier draft of ``openjd.model._v1`` imported ``Any``,
# ``Optional``, ``Sequence``, ``Union`` from ``typing`` (and ``re``
# from stdlib) without underscore-prefixing or listing them in
# ``__all__``. They were leaking as plain attribute access
# (``openjd.model._v1.Optional``), which tooling that walks the
# public attribute set of the module treated as part of the public
# surface. The v1 module no longer needs any of those imports — the
# capability validators moved entirely to Rust and the document
# parsing helper was removed — so this regression test verifies
# none of them have been re-introduced.


import sys
from typing import Any

import pytest


@pytest.mark.parametrize("name", ["Any", "Optional", "Sequence", "Union", "re", "Enum"])
def test_no_internal_imports_leak_at_top_level(name: str) -> None:
    import openjd.model._v1 as v1

    assert not hasattr(v1, name), f"{name} leaks as a public attribute on openjd.model._v1"


# ── v0 PATH preprocessing lags the spec (openjd-specifications#191) ──
#
# These run v0, not the binding: openjd-model 0.11.0 (openjd-rs#421) made v1 join
# LIST[PATH] defaults and normalize relative submitted PATH values, which Template
# Schemas §2.2 and §2.12 now require. ``TestListPathDefaultRules`` and
# ``TestSubmittedPathNormalization`` in ``test_create_job.py`` pin the v1 side.

_V0_PATH_GAP = "v0 preprocess_job_parameters does not apply openjd-specifications#191 (§2.2, §2.12)"


def _v0_preprocess(definition: dict, values: dict) -> dict:
    from pathlib import Path

    import openjd.model as v0

    template = v0.decode_job_template(
        template={
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": ["EXPR"],
            "name": "T",
            "parameterDefinitions": [definition],
            "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}],
        },
        supported_extensions=["EXPR"],
    )
    out = v0.preprocess_job_parameters(
        job_template=template,
        job_parameter_values=values,
        job_template_dir=Path("/a/job1"),
        current_working_dir=Path("/tmp/cwd"),
    )
    return {name: value.value for name, value in out.items()}


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX fixture paths")
@pytest.mark.xfail(strict=True, reason=_V0_PATH_GAP)
def test_v0_joins_list_path_defaults_to_the_template_directory() -> None:
    out = _v0_preprocess(
        {"name": "Paths", "type": "LIST[PATH]", "default": ["./output", "sub/../other"]}, {}
    )
    assert out["Paths"] == ["/a/job1/output", "/a/job1/other"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX fixture paths")
@pytest.mark.xfail(strict=True, reason=_V0_PATH_GAP)
def test_v0_normalizes_a_relative_submitted_path() -> None:
    out = _v0_preprocess({"name": "P", "type": "PATH"}, {"P": "sub/../other"})
    assert out["P"] == "/tmp/cwd/other"


# ── v0 writes a NONCONTIGUOUS chunk outside canonical form ──
#
# This runs v0, not the binding. Template Schemas §3.4.1.5 writes a NONCONTIGUOUS
# chunk in the canonical form of §3.4.1.1.1, which keeps a run only when it has
# three or more values, so ``[1, 2, 4, 6]`` is ``1,2-6:2``. v0's
# ``IntRangeExpr.from_list`` commits to the first gap as the step and writes
# ``1,2,4,6``, and ``IntRangeExpr.from_str`` keeps the input's elements.
# openjd-model 0.14.0 (openjd-rs#469) brought v1 to canonical form;
# ``TestNoncontiguousChunkRendering`` in ``test_step_param_space_iter.py`` pins
# the v1 side.

_V0_CANONICAL_GAP = "v0 IntRangeExpr does not write canonical form (§3.4.1.1.1)"


@pytest.mark.xfail(strict=True, reason=_V0_CANONICAL_GAP)
@pytest.mark.parametrize(
    "values, expected",
    [
        pytest.param([1, 2, 4, 6], "1,2-6:2", id="pair then even progression"),
        pytest.param([1, 3, 4, 5], "1,3-5", id="gap then consecutive run"),
    ],
)
def test_v0_range_list_renders_in_canonical_form(values: list[int], expected: str) -> None:
    from openjd.model._range_expr import IntRangeExpr

    assert str(IntRangeExpr.from_list(values)) == expected


@pytest.mark.xfail(strict=True, reason=_V0_CANONICAL_GAP)
@pytest.mark.parametrize(
    "text, expected",
    [
        pytest.param("1,3,5,7,9", "1-9:2", id="singles join a run"),
        pytest.param("1,2,4,6", "1,2-6:2", id="a pair leaves the run"),
    ],
)
def test_v0_range_string_renders_in_canonical_form(text: str, expected: str) -> None:
    """``openjd.expr.RangeExpr`` has written canonical form since openjd-expr
    0.13.0; ``TestRangeExprCanonicalForm`` in ``test/openjd/expr`` pins it."""
    from openjd.model._range_expr import IntRangeExpr

    assert str(IntRangeExpr.from_str(text)) == expected


# ── An integer outside the 64-bit signed range is read through a float ──
#
# An INT value is a 64-bit signed integer (Expression Language §1.2.1). openjd-rs
# reads a template's JSON number that does not fit an i64 through f64 and casts
# it with ``as i64``, which saturates, so the binding accepts these templates
# and keeps -2^63 or 2^63-1 in place of the value written. A supplied LIST[INT]
# item just below the range reads as the float -2^63, which is in range, so it
# is accepted too. v0 refuses each of these;
# ``test/openjd/model_v0/v2023_09/test_int64_range.py`` pins it.

_V1_INT64_SATURATION_GAP = (
    "openjd-rs saturates a template integer outside the 64-bit signed range instead of refusing it"
)
_V1_LIST_INT_FLOAT_GAP = (
    "openjd-rs reads a supplied LIST[INT] item through f64, so -2^63-1 reads as -2^63"
)


def _v1_int64_template(param_defs: list, parameter_space: Any = None) -> dict:
    step: dict = {"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}
    if parameter_space is not None:
        step["parameterSpace"] = parameter_space
    template: dict = {
        "specificationVersion": "jobtemplate-2023-09",
        "name": "T",
        "extensions": ["EXPR"],
        "steps": [step],
    }
    if param_defs:
        template["parameterDefinitions"] = param_defs
    return template


@pytest.mark.xfail(strict=True, reason=_V1_INT64_SATURATION_GAP)
@pytest.mark.parametrize(
    "param_defs, parameter_space",
    [
        pytest.param([{"name": "I", "type": "INT", "default": 2**63}], None, id="INT default"),
        pytest.param([{"name": "I", "type": "INT", "minValue": -(2**63) - 1}], None, id="minValue"),
        pytest.param([{"name": "I", "type": "INT", "maxValue": 2**63}], None, id="maxValue"),
        pytest.param(
            [{"name": "I", "type": "INT", "allowedValues": [1, 2**63]}], None, id="allowedValues"
        ),
        pytest.param(
            [{"name": "L", "type": "LIST[INT]", "default": [2**63]}], None, id="LIST[INT] default"
        ),
        pytest.param(
            [{"name": "L", "type": "LIST[INT]", "item": {"minValue": 2**63}}],
            None,
            id="item.minValue",
        ),
        pytest.param(
            [],
            {"taskParameterDefinitions": [{"name": "P", "type": "INT", "range": [2**63]}]},
            id="task range item",
        ),
    ],
)
def test_v1_refuses_an_out_of_range_template_integer(
    param_defs: list, parameter_space: Any
) -> None:
    from openjd.model._v1 import decode_job_template
    from openjd.model._v1.errors import DecodeValidationError, ModelValidationError

    with pytest.raises((DecodeValidationError, ModelValidationError)):
        decode_job_template(
            template=_v1_int64_template(param_defs, parameter_space),
            supported_extensions=["EXPR"],
        )


@pytest.mark.xfail(strict=True, reason=_V1_LIST_INT_FLOAT_GAP)
@pytest.mark.parametrize("type_name", ["LIST[INT]", "LIST[LIST[INT]]"])
def test_v1_refuses_a_list_value_item_below_int64(type_name: str) -> None:
    import json
    from pathlib import Path

    from openjd.model._v1 import decode_job_template, preprocess_job_parameters
    from openjd.model._v1.errors import DecodeValidationError

    item = -(2**63) - 1
    value = [1, item] if type_name == "LIST[INT]" else [[1], [item]]
    template = decode_job_template(
        template=_v1_int64_template([{"name": "L", "type": type_name}]),
        supported_extensions=["EXPR"],
    )
    with pytest.raises(DecodeValidationError):
        preprocess_job_parameters(
            job_template=template,
            job_parameter_values={"L": json.dumps(value)},
            job_template_dir=Path.cwd(),
            current_working_dir=Path.cwd(),
        )


# ── The binding's range expression parser refuses -2^63 ──
#
# -9223372036854775808 is a 64-bit signed integer, so a range expression may
# contain it, and v0 accepts one. The pinned openjd-expr parses a range
# expression integer's digits without its sign, so 9223372036854775808 is out
# of range, and building the symbol table for a RANGE_EXPR value that holds
# -2^63 fails. openjd-rs main parses it.

_RANGE_EXPR_INT64_MIN_GAP = (
    "the pinned openjd-expr refuses -9223372036854775808 in a range expression"
)


@pytest.mark.xfail(strict=True, reason=_RANGE_EXPR_INT64_MIN_GAP)
@pytest.mark.parametrize(
    "value", ["-9223372036854775808", "-9223372036854775808--9223372036854775807"]
)
def test_v0_range_expr_value_at_int64_min_builds_symbol_tables(value: str) -> None:
    from pathlib import Path

    from openjd.model import (
        create_job_with_symbol_tables,
        decode_job_template,
        preprocess_job_parameters,
    )

    template = decode_job_template(
        template=_v1_int64_template([{"name": "R", "type": "RANGE_EXPR"}]),
        supported_extensions=["EXPR"],
    )
    values = preprocess_job_parameters(
        job_template=template,
        job_parameter_values={"R": value},
        job_template_dir=Path.cwd(),
        current_working_dir=Path.cwd(),
    )
    create_job_with_symbol_tables(job_template=template, job_parameter_values=values)
