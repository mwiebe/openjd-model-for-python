# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""What ``deserialize_step`` refuses in a job-side Step document."""

from __future__ import annotations

from typing import Any

import pytest

from openjd._openjd_rs import deserialize_step


def _step(**fields: Any) -> dict[str, Any]:
    step: dict[str, Any] = {"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}
    step.update(fields)
    return step


def _int_space(chunks: Any) -> dict[str, Any]:
    return {
        "taskParameterDefinitions": {"A": {"int": {"range": {"list": [1]}, "chunks": chunks}}},
        "combination": None,
    }


def test_a_number_in_args_is_refused() -> None:
    """A format-string field takes only a string (openjd-rs#633)."""
    with pytest.raises(ValueError) as exc_info:
        deserialize_step(_step(script={"actions": {"onRun": {"command": "echo", "args": [5]}}}))
    assert str(exc_info.value) == (
        "failed to deserialize Step: invalid type: integer `5`, expected a string "
        "at line 1 column 76"
    )


def test_an_int_parameter_with_chunks_is_refused() -> None:
    """A chunked parameter is ``chunkInt`` only (openjd-rs#612)."""
    chunks = {"defaultTaskCount": 1, "targetRuntimeSeconds": None, "rangeConstraint": "CONTIGUOUS"}
    with pytest.raises(ValueError) as exc_info:
        deserialize_step(_step(parameterSpace=_int_space(chunks)))
    assert str(exc_info.value) == (
        "failed to deserialize Step: an `int` task parameter cannot have `chunks`; "
        "a chunked parameter is `chunkInt` (CHUNK[INT]) at line 1 column 165"
    )


def test_an_int_parameter_with_null_chunks_reads() -> None:
    step = deserialize_step(_step(parameterSpace=_int_space(None)))
    assert step.parameterSpace is not None
    assert list(step.parameterSpace.taskParameterDefinitions) == ["A"]
