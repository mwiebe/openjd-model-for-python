# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""A value nested too deep raises before the bindings convert its contents.

The bindings convert a Python ``list`` by converting each item in turn, and a
symbol table ``dict`` by converting each value in turn. Without a limit on the
depth, a list or dict that contains itself, or one nested 100,000 deep,
recursed until the stack overflowed and the interpreter died with SIGSEGV
before any ``except`` could run.

Lists nest at most two deep in a value, so a third level raises the
``TypeError`` that a three-deep list always raised, before its items are read.
A symbol's path, its dict keys and the names in a dotted key together, has at
most ``MAX_EXPRESSION_DEPTH + 1`` (65) names: an expression names a symbol with
at most that many (``a.b.c`` is three), so no expression can name a deeper one.
A dotted key 100,000 names long also killed the interpreter: openjd-expr's
symbol table copies and drops itself recursively, one level per name.

Every hostile value runs in its own subprocess, so a regression fails one test
with the subprocess's exit status instead of killing the test run.
"""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any, Callable

import pytest

from openjd.expr import ExpressionError
from openjd._openjd_rs import (
    ExprValue,
    FormatString,
    SerializedSymbolTable,
    SymbolTable,
    _reconstruct_serialized_symtab,
    build_symbol_table,
    evaluate_expression,
    parse_expression,
)

# Builds the hostile values. `v` is the value under test and `d` a dict of
# symbols holding it.
_PRELUDE = """
import json, sys, tempfile
from openjd import _openjd_rs as rs

def cyclic_list():
    a = []
    a.append(a)
    return a

def deep_list():
    v = []
    for _ in range(100_000):
        v = [v]
    return v

def yaml_anchor():
    import yaml
    return yaml.safe_load("Frames: &frames [*frames]")["Frames"]

def cyclic_dict():
    d = {}
    d["X"] = d
    return d

def long_dotted_name():
    return ".".join(["X"] * 100_000)

def deep_dict():
    d = {"X": 1}
    for _ in range(100_000):
        d = {"X": d}
    return d

_TEMPLATE = {
    "specificationVersion": "jobtemplate-2023-09",
    "name": "J",
    "parameterDefinitions": [{"name": "Frames", "type": "STRING"}],
    "steps": [
        {
            "name": "S",
            "parameterSpace": {
                "taskParameterDefinitions": [{"name": "F", "type": "INT", "range": "1-2"}]
            },
            "script": {"actions": {"onRun": {"command": "echo"}}},
        }
    ],
}

def job_template():
    return rs.decode_job_template(template=_TEMPLATE)

def step():
    job = rs.create_job(job_template=job_template(), job_parameter_values={"Frames": "a"})
    return job.steps[0]

def environment_template():
    return rs.decode_environment_template(
        template={
            "specificationVersion": "environment-2023-09",
            "parameterDefinitions": [{"name": "P", "type": "STRING"}],
            "environment": {"name": "E", "script": {"actions": {"onEnter": {"command": "echo"}}}},
        }
    )

class ParameterValue:
    def __init__(self, value):
        self.type = "STRING"
        self.value = value

def serialized(name):
    # The long name is the second entry, so every entry's name is checked.
    return json.dumps(
        [{"name": "A", "type": "int", "value": "1"}, {"name": name, "type": "int", "value": "1"}]
    )

def session():
    return rs.Session(
        session_id="s", job_parameter_values={}, session_root_directory=tempfile.mkdtemp()
    )

def call(code, v):
    try:
        exec(code, globals(), {"v": v})
    except BaseException as e:
        print(f"{type(e).__name__}: {e}")
    else:
        print("no error")

call(sys.argv[1], globals()[sys.argv[2]]())
"""

_LISTS_TOO_DEEP = "TypeError: Lists may be nested at most 2 levels deep"
_SYMBOL_TABLE_TOO_DEEP = "ValueError: Symbol tables may be nested at most 65 levels deep"


def _run(code: str, make_value: str) -> str:
    done = subprocess.run(
        [sys.executable, "-c", _PRELUDE, code, make_value],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, f"exit status {done.returncode}: {done.stderr[-2000:]}"
    return done.stdout.strip()


# Every entry point that converts a Python value with the value converter.
_VALUE_ENTRY_POINTS = [
    pytest.param("rs.ExprValue(v)", id="ExprValue"),
    pytest.param("rs.ExprValue(v, 'list[int]')", id="ExprValue-typed"),
    pytest.param("rs.SymbolTable({'X': v})", id="SymbolTable"),
    pytest.param("rs.SymbolTable()['X'] = v", id="SymbolTable.__setitem__"),
    pytest.param("rs.SymbolTable().union({'X': v})", id="SymbolTable.union"),
    pytest.param("rs.build_symbol_table({'X': v})", id="build_symbol_table"),
    pytest.param("rs.evaluate_expression('1', values={'X': v})", id="evaluate_expression"),
    pytest.param(
        "rs.parse_expression('1').evaluate(values={'X': v})", id="ParsedExpression.evaluate"
    ),
    pytest.param(
        "rs.parse_expression('1').typecheck(values={'X': v})", id="ParsedExpression.typecheck"
    ),
    pytest.param(
        "rs.parse_expression('1').evaluate_with_metrics(values={'X': v})",
        id="ParsedExpression.evaluate_with_metrics",
    ),
    pytest.param("rs.FormatString('a').resolve({'X': v})", id="FormatString.resolve"),
    pytest.param("rs.FormatString('a').resolve_string({'X': v})", id="FormatString.resolve_string"),
    pytest.param(
        "rs.FormatString('a').validate_expressions({'X': v})",
        id="FormatString.validate_expressions",
    ),
    pytest.param(
        "rs.TaskParameterValue(type=rs.TaskParameterType.STRING, value=v)", id="TaskParameterValue"
    ),
    pytest.param(
        "rs.JobParameterValue(type=rs.JobParameterType.STRING, value=v)", id="JobParameterValue"
    ),
    pytest.param(
        "rs.create_job(job_template=job_template(), job_parameter_values={'Frames': v})",
        id="create_job",
    ),
    pytest.param(
        "rs.create_job(job_template=job_template(),"
        " job_parameter_values={'Frames': {'type': 'STRING', 'value': v}})",
        id="create_job-value-dict",
    ),
    pytest.param(
        "rs.create_job(job_template=job_template(),"
        " job_parameter_values={'Frames': ParameterValue(v)})",
        id="create_job-value-object",
    ),
    pytest.param(
        "rs.preprocess_job_parameters(job_template=job_template(),"
        " job_parameter_values={'Frames': v}, job_template_dir='/', current_working_dir='/')",
        id="preprocess_job_parameters",
    ),
    pytest.param(
        "rs.create_environment(environment_template(),"
        " job_parameter_values={'P': {'type': 'STRING', 'value': v}})",
        id="create_environment",
    ),
    pytest.param(
        "{'F': v} in rs.StepParameterSpaceIterator(space=step().parameter_space)",
        id="StepParameterSpaceIterator.__contains__",
    ),
    pytest.param(
        "rs.StepParameterSpaceIterator(space=step().parameter_space)"
        ".validate_containment({'F': v})",
        id="StepParameterSpaceIterator.validate_containment",
    ),
    pytest.param(
        "rs.Session(session_id='s', session_root_directory=tempfile.mkdtemp(),"
        " job_parameter_values={'Frames': {'type': 'STRING', 'value': v}})",
        id="Session",
    ),
    pytest.param(
        "session().run_task(step_script=step().script, resolved_symtab=step().resolved_symtab,"
        " task_parameter_values={'F': {'type': 'STRING', 'value': v}})",
        id="Session.run_task",
    ),
    pytest.param(
        "session().run_task(step_script=step().script, resolved_symtab=step().resolved_symtab,"
        " task_parameter_values={'F': v})",
        id="Session.run_task-raw-value",
    ),
]

# Every entry point that converts a dict of symbols with the symbol table
# converter.
_SYMBOL_TABLE_ENTRY_POINTS = [
    pytest.param("rs.SymbolTable(v)", id="SymbolTable"),
    pytest.param("rs.SymbolTable().union(v)", id="SymbolTable.union"),
    pytest.param("rs.evaluate_expression('1', values=v)", id="evaluate_expression"),
    pytest.param("rs.parse_expression('1').evaluate(values=v)", id="ParsedExpression.evaluate"),
    pytest.param("rs.parse_expression('1').typecheck(values=v)", id="ParsedExpression.typecheck"),
    pytest.param(
        "rs.parse_expression('1').evaluate_with_metrics(values=v)",
        id="ParsedExpression.evaluate_with_metrics",
    ),
    pytest.param("rs.FormatString('a').resolve(v)", id="FormatString.resolve"),
    pytest.param("rs.FormatString('a').resolve_string(v)", id="FormatString.resolve_string"),
    pytest.param(
        "rs.FormatString('a').validate_expressions(v)", id="FormatString.validate_expressions"
    ),
]


@pytest.mark.parametrize("make_value", ["cyclic_list", "deep_list", "yaml_anchor"])
@pytest.mark.parametrize("code", _VALUE_ENTRY_POINTS)
def test_a_list_nested_without_end_raises(code: str, make_value: str) -> None:
    assert _run(code, make_value) == _LISTS_TOO_DEEP


@pytest.mark.parametrize("make_value", ["cyclic_dict", "deep_dict"])
@pytest.mark.parametrize("code", _SYMBOL_TABLE_ENTRY_POINTS)
def test_a_symbol_table_nested_without_end_raises(code: str, make_value: str) -> None:
    assert _run(code, make_value) == _SYMBOL_TABLE_TOO_DEEP


@pytest.mark.parametrize(
    "code",
    [
        pytest.param("rs.SymbolTable({v: 1})", id="SymbolTable"),
        pytest.param("rs.SymbolTable({'A': {v: 1}})", id="SymbolTable-nested"),
        pytest.param("rs.SymbolTable()[v] = 1", id="SymbolTable.__setitem__"),
        pytest.param("rs.SymbolTable().union({v: 1})", id="SymbolTable.union"),
        pytest.param("rs.build_symbol_table({v: 1})", id="build_symbol_table"),
        pytest.param("rs.evaluate_expression('1', values={v: 1})", id="evaluate_expression"),
        pytest.param("rs.FormatString('a').resolve({v: 1})", id="FormatString.resolve"),
        pytest.param(
            "rs.SerializedSymbolTable.from_json_str(serialized(v)).to_symtab()",
            id="SerializedSymbolTable.from_json_str",
        ),
        pytest.param(
            "rs._reconstruct_serialized_symtab(serialized(v)).to_symtab()",
            id="SerializedSymbolTable-unpickle",
        ),
        pytest.param(
            "session().run_task(step_script=step().script,"
            " resolved_symtab=rs.SerializedSymbolTable.from_json_str(serialized(v)))",
            id="Session.run_task-resolved_symtab",
        ),
    ],
)
def test_a_dotted_name_without_end_raises(code: str) -> None:
    assert _run(code, "long_dotted_name") == _SYMBOL_TABLE_TOO_DEEP


def test_a_list_nested_without_end_inside_a_symbol_table_raises() -> None:
    code = "rs.SymbolTable({'A': {'B': {'X': v}}})"
    assert _run(code, "cyclic_list") == _LISTS_TOO_DEEP


def _nested(depth: int, leaf: Any) -> Any:
    value = leaf
    for _ in range(depth - 1):
        value = [value]
    return value


@pytest.mark.parametrize(
    "value",
    [
        pytest.param([[1]], id="ints"),
        pytest.param([[]], id="empty"),
        pytest.param([[], [1]], id="empty-and-ints"),
    ],
)
def test_a_list_two_deep_converts(value: list) -> None:
    assert SymbolTable({"X": value})["X"].item() == value
    assert ExprValue(value).item() == value
    assert ExprValue(value, "list[list[int]]").item() == value


@pytest.mark.parametrize(
    "value",
    [
        pytest.param([[[1]]], id="ints"),
        pytest.param([[[]]], id="empty"),
        # The third level's own error (an int and a string) is not reached:
        # the depth is checked before its items are read.
        pytest.param([[[1, "a"]]], id="incompatible-items"),
        pytest.param([[1], [[2]]], id="second-item"),
        pytest.param(_nested(100, 1), id="100-deep"),
    ],
)
def test_a_list_three_deep_raises(value: list) -> None:
    with pytest.raises(TypeError) as excinfo:
        SymbolTable({"X": value})
    assert str(excinfo.value) == "Lists may be nested at most 2 levels deep"


def test_items_before_a_list_too_deep_are_still_read_first() -> None:
    # The items are read in order, so an earlier item's error still wins.
    with pytest.raises(TypeError) as excinfo:
        SymbolTable({"X": [[1, "a"], [[1]]]})
    assert str(excinfo.value) == "List contains incompatible types: int, string"


def _symbols(depth: int) -> dict[str, Any]:
    # `depth` dicts, the innermost holding `X: 1`, each under the key `X`.
    symbols: dict[str, Any] = {"X": 1}
    for _ in range(depth - 1):
        symbols = {"X": symbols}
    return symbols


def test_the_deepest_symbol_table_an_expression_can_name_converts() -> None:
    # 65 dicts deep: the symbol `X.X. ... .X` has 65 names, the most an
    # expression can name.
    name = ".".join(["X"] * 65)
    assert evaluate_expression(name, values=_symbols(65)).item() == 1
    assert parse_expression(name).evaluate(values=_symbols(65)).item() == 1
    assert FormatString("{{" + name + "}}").resolve_string(_symbols(65)) == "1"


def test_a_name_one_longer_is_not_an_expression() -> None:
    # Why 65 is the limit: an expression cannot name a symbol 66 dicts deep.
    with pytest.raises(ExpressionError) as excinfo:
        parse_expression(".".join(["X"] * 66))
    assert str(excinfo.value) == (
        "Expression nesting depth (65) exceeded limit (64)\n  " + ".".join(["X"] * 66) + "\n  ^"
    )


@pytest.mark.parametrize("depth", [66, 1_000])
def test_a_symbol_table_deeper_raises(depth: int) -> None:
    with pytest.raises(ValueError) as excinfo:
        SymbolTable(_symbols(depth))
    assert str(excinfo.value) == "Symbol tables may be nested at most 65 levels deep"


def test_a_symbol_table_deeper_raises_inside_a_union() -> None:
    with pytest.raises(ValueError) as excinfo:
        SymbolTable({"A": 1}).union({"B": 2}, _symbols(66))
    assert str(excinfo.value) == "Symbol tables may be nested at most 65 levels deep"


def _name(names: int) -> str:
    return ".".join(["X"] * names)


def _wrapped(dicts: int, symbols: dict[str, Any]) -> dict[str, Any]:
    # `symbols` inside `dicts` more dicts, each under the key `X`.
    for _ in range(dicts):
        symbols = {"X": symbols}
    return symbols


def test_the_longest_dotted_name_an_expression_can_name_converts() -> None:
    symbols = SymbolTable({_name(65): 1})
    assert evaluate_expression(_name(65), values=symbols).item() == 1
    symbols = SymbolTable()
    symbols[_name(65)] = 1
    assert evaluate_expression(_name(65), values=symbols).item() == 1
    symbols = build_symbol_table({_name(65): "1"}, {_name(65): "int"})
    assert evaluate_expression(_name(65), values=symbols).item() == 1
    # Dict keys and the names of a dotted key count together.
    symbols = SymbolTable(_wrapped(59, {_name(6): 1}))
    assert evaluate_expression(_name(65), values=symbols).item() == 1


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda: SymbolTable({_name(66): 1}), id="SymbolTable"),
        pytest.param(lambda: SymbolTable({_name(30): {_name(36): 1}}), id="SymbolTable-nested"),
        pytest.param(lambda: SymbolTable(_wrapped(59, {_name(7): 1})), id="SymbolTable-mixed"),
        pytest.param(lambda: SymbolTable().__setitem__(_name(66), 1), id="SymbolTable.__setitem__"),
        pytest.param(lambda: build_symbol_table({_name(66): "1"}), id="build_symbol_table"),
    ],
)
def test_a_dotted_name_longer_raises(call: Callable[[], Any]) -> None:
    with pytest.raises(ValueError) as excinfo:
        call()
    assert str(excinfo.value) == "Symbol tables may be nested at most 65 levels deep"


def test_the_longest_name_in_a_serialized_symbol_table_converts() -> None:
    text = json.dumps([{"name": _name(65), "type": "int", "value": "1"}])
    symbols = SerializedSymbolTable.from_json_str(text).to_symtab()
    assert evaluate_expression(_name(65), values=symbols).item() == 1


@pytest.mark.parametrize("position", [0, 1, 2])
def test_a_longer_name_in_a_serialized_symbol_table_raises(position: int) -> None:
    entries = [{"name": f"A{i}", "type": "int", "value": "1"} for i in range(3)]
    entries[position]["name"] = _name(66)
    text = json.dumps(entries)
    with pytest.raises(ValueError) as excinfo:
        SerializedSymbolTable.from_json_str(text)
    assert str(excinfo.value) == "Symbol tables may be nested at most 65 levels deep"
    with pytest.raises(ValueError) as excinfo:
        _reconstruct_serialized_symtab(text)
    assert str(excinfo.value) == "Symbol tables may be nested at most 65 levels deep"
