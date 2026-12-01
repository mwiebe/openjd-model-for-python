# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Pickle round-trip tests for the ``openjd.expr`` value types.

Every public value type listed in ``specs/python-expr-interface.md``
should round-trip through ``pickle.dumps`` / ``pickle.loads`` and
compare equal to the original. Exception classes pickle correctly via
the ``register_renamed_exception`` plumbing in ``rust-bindings/src/lib.rs``;
the value-type reducers were added alongside model and sessions
counterparts.

Cross-reference: ``reports/expr-bindings-quality-evaluation-report.md``
recommendation #6.
"""

import copy
import pickle
import sys
from types import FrameType
from typing import Optional

import pytest

from openjd.expr import (
    ExprProfile,
    ExprRevision,
    ExprType,
    ExprValue,
    FormatString,
    HostContext,
    PathFormat,
    PathMappingRule,
    RangeExpr,
    SymbolTable,
    TypeCode,
)

# ── Group A: enums round-trip via variant name ───────────────────


@pytest.mark.parametrize(
    "value",
    [
        PathFormat.POSIX,
        PathFormat.WINDOWS,
        PathFormat.URI,
    ],
)
def test_path_format_pickle_round_trip(value):
    loaded = pickle.loads(pickle.dumps(value))
    assert loaded == value
    assert loaded is value  # enum singletons


@pytest.mark.parametrize(
    "value",
    [
        TypeCode.NULLTYPE,
        TypeCode.BOOL,
        TypeCode.INT,
        TypeCode.FLOAT,
        TypeCode.STRING,
        TypeCode.PATH,
        TypeCode.LIST,
        TypeCode.RANGE_EXPR,
        TypeCode.UNRESOLVED,
        TypeCode.UNION,
        TypeCode.ANY,
        TypeCode.NORETURN,
        TypeCode.TYPEVAR_T,
        TypeCode.TYPEVAR_T1,
        TypeCode.TYPEVAR_T2,
        TypeCode.TYPEVAR_T3,
        TypeCode.SIGNATURE,
    ],
)
def test_type_code_pickle_round_trip(value):
    loaded = pickle.loads(pickle.dumps(value))
    assert loaded == value
    assert loaded is value


def test_expr_revision_pickle_round_trip():
    loaded = pickle.loads(pickle.dumps(ExprRevision.V2026_02))
    assert loaded == ExprRevision.V2026_02


def test_pickled_enum_qualifies_under_canonical_module():
    """Sanity: pickled bytes reference ``openjd.expr.PathFormat``."""
    data = pickle.dumps(PathFormat.WINDOWS)
    assert b"openjd.expr" in data
    assert b"PathFormat" in data


# ── Group B: flat value types round-trip through their constructor ──


def test_path_mapping_rule_round_trip():
    rule = PathMappingRule(
        source_path_format=PathFormat.POSIX,
        source_path="/mnt/shared",
        destination_path="/local/cache",
    )
    loaded = pickle.loads(pickle.dumps(rule))
    # Per the equality contract pinned in test_equality.py, the
    # round-tripped rule compares equal to the original (and hashes
    # equal too).
    assert loaded == rule
    assert hash(loaded) == hash(rule)
    # `to_dict` round-trip is now redundant but kept as a sanity
    # check on the field-level reconstruction.
    assert loaded.to_dict() == rule.to_dict()


@pytest.mark.parametrize(
    "spec",
    [
        "int",
        "string",
        "path",
        "list[int]",
        "list[string]",
        "list[path]",
        "list[list[int]]",
        "int | string",
        "int | string | path",
        "int?",
        "list[int | nulltype]",
        "unresolved",
        "unresolved[list[int]]",
        "list[T]",
        "T1 | T2",
        "range_expr",
        "any",
        "noreturn",
    ],
)
def test_expr_type_round_trip(spec):
    """``ExprType`` reduces to its type code's name and its type parameters."""
    t = ExprType(spec)
    loaded = pickle.loads(pickle.dumps(t))
    assert str(loaded) == str(t)
    assert loaded == t
    assert hash(loaded) == hash(t)
    assert copy.deepcopy(t) == t


def _nested_list_type(depth: int) -> ExprType:
    """``list[...[int]...]`` ``depth`` levels deep: ``int`` is one level and
    each list adds one."""
    t = ExprType("int")
    for _ in range(depth - 1):
        t = ExprType.list(t)
    return t


# 12 deep is 11 levels of nesting, the shallowest type a spec-form string
# can't carry (``ExprType.parse`` stops at 10 levels, 11 deep); 64 is the limit.
_DEEP = [11, 12, 64]


@pytest.mark.parametrize("depth", _DEEP)
@pytest.mark.parametrize(
    "round_trip",
    [lambda v: pickle.loads(pickle.dumps(v)), copy.deepcopy],
    ids=["pickle", "deepcopy"],
)
def test_deep_expr_type_round_trip(depth, round_trip):
    """A type deeper than a spec-form string can carry still round-trips, up
    to the 64-level limit."""
    t = _nested_list_type(depth)
    loaded = round_trip(t)
    assert loaded == t
    assert str(loaded) == "list[" * (depth - 1) + "int" + "]" * (depth - 1)


@pytest.mark.parametrize("depth", _DEEP)
@pytest.mark.parametrize(
    "round_trip",
    [lambda v: pickle.loads(pickle.dumps(v)), copy.deepcopy],
    ids=["pickle", "deepcopy"],
)
def test_deep_unresolved_expr_value_round_trip(depth, round_trip):
    """An unresolved ``ExprValue`` reduces through its constraint's
    ``ExprType``, so a deep constraint round-trips too."""
    v = ExprValue.unresolved(_nested_list_type(depth))
    loaded = round_trip(v)
    assert loaded.type == v.type
    assert loaded.type == ExprType(TypeCode.UNRESOLVED, [_nested_list_type(depth)])


@pytest.mark.parametrize("depth", _DEEP)
@pytest.mark.parametrize(
    "round_trip",
    [lambda v: pickle.loads(pickle.dumps(v)), copy.deepcopy],
    ids=["pickle", "deepcopy"],
)
def test_deep_typed_expr_value_round_trip(depth, round_trip):
    """An ``ExprValue`` reduces through its ``ExprType``, so an empty list
    typed ``depth`` deep round-trips, alone and in a ``SymbolTable``."""
    v = ExprValue([], type=_nested_list_type(depth))
    loaded = round_trip(v)
    assert loaded == v
    assert loaded.type == _nested_list_type(depth)
    st = SymbolTable({"x": v})
    loaded_st = round_trip(st)
    assert loaded_st == st
    assert loaded_st["x"].type == _nested_list_type(depth)


class _StringTypeExprValueReduction:
    """Pickles as ``_reconstruct_expr_value`` with a type string, the
    reduction older versions wrote."""

    def __reduce__(self):
        from openjd._openjd_rs import _reconstruct_expr_value  # type: ignore[attr-defined]

        return (_reconstruct_expr_value, ([1, 2], "list[int]", None))


def test_expr_value_loads_a_type_string_pickle():
    loaded = pickle.loads(pickle.dumps(_StringTypeExprValueReduction()))
    assert loaded == ExprValue([1, 2], type=ExprType("list[int]"))
    assert loaded.type == ExprType("list[int]")


class _SpecFormStringReduction:
    """Pickles as ``ExprType(spec)``, the reduction older versions wrote."""

    def __init__(self, spec: str) -> None:
        self._spec = spec

    def __reduce__(self):
        return (ExprType, (self._spec,))


def test_expr_type_loads_a_spec_form_string_pickle():
    """A pickle that reduces through the spec-form string still loads."""
    loaded = pickle.loads(pickle.dumps(_SpecFormStringReduction("list[int | string]")))
    assert loaded == ExprType("list[int | string]")


def _frame_depth() -> int:
    frame: Optional[FrameType] = sys._getframe()
    depth = 0
    while frame is not None:
        depth += 1
        frame = frame.f_back
    return depth


@pytest.mark.parametrize("copier", [copy.copy, copy.deepcopy], ids=["copy", "deepcopy"])
def test_expr_type_copies_without_recursing(copier):
    """``copy.copy`` and ``copy.deepcopy`` of an ``ExprType`` return an equal
    type without walking its type parameters, so a 64-deep type copies with
    only a few frames to spare. (``copy.copy`` never walked them; that case
    guards the behavior ``__copy__`` keeps.)"""
    t = _nested_list_type(64)
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(_frame_depth() + 20)
    try:
        copied = copier(t)
    finally:
        sys.setrecursionlimit(limit)
    assert copied == t
    assert type(copied) is ExprType
    assert str(copied) == "list[" * 63 + "int" + "]" * 63


def test_expr_type_deepcopy_takes_memo_by_name():
    t = ExprType("list[int]")
    assert t.__deepcopy__(memo={}) == t


def test_expr_value_with_deep_type_deep_copies_without_recursing():
    """An ``ExprValue`` reduces through its ``ExprType``, which deep-copies
    as itself, so a deep type adds no frames."""
    v = ExprValue.unresolved(_nested_list_type(64))
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(_frame_depth() + 40)
    try:
        copied = copy.deepcopy(v)
    finally:
        sys.setrecursionlimit(limit)
    assert copied.type == v.type


def test_signature_expr_type_round_trip():
    """A signature type reduces to ``signature`` and its argument and return
    types, and loads back."""
    t = ExprType("(int, string) -> path")
    helper, args = t.__reduce__()
    assert args == ("signature", [ExprType("int"), ExprType("string"), ExprType("path")])
    loaded = pickle.loads(pickle.dumps(t))
    assert loaded == t
    assert str(loaded) == "(int, string) -> path"


@pytest.mark.parametrize(
    "args, message",
    [
        (
            ("signature", []),
            "Signature requires at least one type parameter (its return type), got 0",
        ),
        (("list", []), "List requires exactly one type parameter, got 0"),
        (
            ("unresolved", [ExprType("int"), ExprType("string")]),
            "Unresolved requires exactly one type parameter, got 2",
        ),
        (("int", [ExprType("int")]), "Int does not accept type parameters, got 1"),
    ],
)
def test_reconstruct_expr_type_checks_arity(args, message):
    """The pickle helper refuses the shapes ``ExprType(...)`` refuses, so a
    hand-made pickle can't build a type with no string form."""
    from openjd._openjd_rs import _reconstruct_expr_type  # type: ignore[attr-defined]

    with pytest.raises(ValueError) as exc_info:
        _reconstruct_expr_type(*args)
    assert str(exc_info.value) == message


def test_reconstruct_expr_type_accepts_bare_unresolved():
    """The helper accepts a bare ``unresolved`` (no type parameter), which
    ``ExprType(...)`` refuses, and the result has a string form and
    round-trips. ``ExprType("unresolved")`` is ``unresolved[any]``."""
    from openjd._openjd_rs import _reconstruct_expr_type  # type: ignore[attr-defined]

    bare = _reconstruct_expr_type("unresolved", [])
    assert bare.type_code == TypeCode.UNRESOLVED
    assert bare.type_params == []
    assert str(bare) == "unresolved"
    assert repr(bare) == 'ExprType("unresolved")'
    assert bare.__reduce__()[1] == ("unresolved", [])
    assert pickle.loads(pickle.dumps(bare)) == bare
    assert ExprType("unresolved").__reduce__()[1] == ("unresolved", [ExprType("any")])


def test_expr_type_reduces_to_its_code_and_params():
    t = ExprType("list[int?]")
    helper, args = t.__reduce__()
    assert helper.__name__ == "_reconstruct_expr_type"
    assert args == ("list", [ExprType("int?")])
    assert helper(*args) == t


@pytest.mark.parametrize(
    "spec",
    [
        "1-10",
        "1-10:2",
        "1,3,5,7-10",
        "100",
    ],
)
def test_range_expr_round_trip(spec):
    r = RangeExpr(spec)
    loaded = pickle.loads(pickle.dumps(r))
    assert str(loaded) == str(r)
    assert loaded == r


@pytest.mark.parametrize(
    "raw",
    [
        "literal text",
        "hello {{Param.Name}}",
        "no expressions here",
        "",
    ],
)
def test_format_string_round_trip(raw):
    fs = FormatString(raw)
    loaded = pickle.loads(pickle.dumps(fs))
    assert loaded == fs
    assert hash(loaded) == hash(fs)
    assert loaded.raw() == fs.raw()


def test_symbol_table_round_trip_flat():
    st = SymbolTable({"a": 1, "b": "hello", "c": [1, 2, 3]})
    loaded = pickle.loads(pickle.dumps(st))
    assert loaded == st
    assert loaded["a"].item() == 1
    assert loaded["b"].item() == "hello"
    assert loaded["c"][0].item() == 1


def test_symbol_table_round_trip_nested():
    st = SymbolTable({"Param": {"Frame": 42, "Name": "test"}, "Task": {"Index": 5}})
    loaded = pickle.loads(pickle.dumps(st))
    assert loaded == st
    assert loaded["Param.Frame"].item() == 42
    assert loaded["Param.Name"].item() == "test"
    assert loaded["Task.Index"].item() == 5


def test_symbol_table_round_trip_empty():
    st = SymbolTable({})
    loaded = pickle.loads(pickle.dumps(st))
    assert loaded == st
    assert loaded.symbols == set()


def test_host_context_none_round_trip():
    h = HostContext.none()
    loaded = pickle.loads(pickle.dumps(h))
    assert loaded == h
    assert hash(loaded) == hash(h)
    assert not loaded.is_enabled()
    assert not loaded.is_unresolved()


def test_host_context_unresolved_round_trip():
    h = HostContext.unresolved()
    loaded = pickle.loads(pickle.dumps(h))
    assert loaded == h
    assert hash(loaded) == hash(h)
    assert loaded.is_enabled()
    assert loaded.is_unresolved()


def test_host_context_with_rules_round_trip():
    rule = PathMappingRule(
        source_path_format=PathFormat.POSIX,
        source_path="/a",
        destination_path="/b",
    )
    h = HostContext.with_rules([rule])
    loaded = pickle.loads(pickle.dumps(h))
    assert loaded == h
    assert hash(loaded) == hash(h)
    assert loaded.is_enabled()
    assert not loaded.is_unresolved()


def test_expr_profile_round_trip_default():
    p = ExprProfile()
    loaded = pickle.loads(pickle.dumps(p))
    assert loaded == p
    assert hash(loaded) == hash(p)
    assert loaded.revision == p.revision


def test_expr_profile_round_trip_with_host_context():
    p = ExprProfile(host_context=HostContext.unresolved())
    loaded = pickle.loads(pickle.dumps(p))
    assert loaded == p
    assert hash(loaded) == hash(p)
    assert loaded.host_context.is_unresolved()


@pytest.mark.parametrize(
    "value, type_str",
    [
        (42, "int"),
        (3.14, "float"),
        ("hello", "string"),
        (True, "bool"),
        (False, "bool"),
        (None, "nulltype"),
    ],
)
def test_expr_value_scalar_round_trip(value, type_str):
    v = ExprValue(value)
    loaded = pickle.loads(pickle.dumps(v))
    assert loaded == v
    assert str(loaded.type) == type_str


def test_expr_value_list_round_trip():
    v = ExprValue([1, 2, 3])
    loaded = pickle.loads(pickle.dumps(v))
    assert loaded == v
    assert str(loaded.type) == "list[int]"


def test_expr_value_path_round_trip():
    v = ExprValue("/tmp/x", type="path", path_format=PathFormat.POSIX)
    loaded = pickle.loads(pickle.dumps(v))
    assert loaded == v


def test_expr_value_list_path_round_trip():
    v = ExprValue(["/a", "/b"], type="list[path]", path_format=PathFormat.POSIX)
    loaded = pickle.loads(pickle.dumps(v))
    assert loaded == v


def test_expr_value_unresolved_round_trip():
    v = ExprValue.unresolved("int")
    loaded = pickle.loads(pickle.dumps(v))
    assert loaded == v
    assert str(loaded.type) == "unresolved[int]"


def test_expr_value_range_expr_round_trip():
    v = ExprValue("1-10", type="range_expr")
    loaded = pickle.loads(pickle.dumps(v))
    assert loaded == v
