# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""The 64-bit signed integer range that an Expression Language ``int`` holds
(Expression Language §1.2.1). INT job parameter values, their constraints and
defaults, LIST[INT] items, INT task parameter range items and the integers of a
range expression are checked against it where they enter the model, so a value
outside it is a validation error."""

import unicodedata
from typing import Any

INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1

INT64_RANGE_TEXT = f"the 64-bit signed integer range, {INT64_MIN} to {INT64_MAX}"
"""For error messages: "... is outside {INT64_RANGE_TEXT}."."""

# An integer with more significant digits than this is outside the range.
# Checking the digit count first means a very long digit string is refused
# without being converted, since CPython refuses to convert more than 4300
# digits (sys.get_int_max_str_digits()).
_INT64_MAX_DIGITS = len(str(INT64_MAX))


def is_int64(value: int) -> bool:
    """Whether ``value`` is in the 64-bit signed integer range."""
    return INT64_MIN <= value <= INT64_MAX


def int64_digits_in_range(sign: str, digits: str) -> bool:
    """Whether an integer written as ``sign`` (``""``, ``"+"`` or ``"-"``) and
    base-10 ``digits`` is in the 64-bit signed integer range. The digits may be
    any that ``int()`` reads, such as ARABIC-INDIC DIGIT FIVE."""
    ascii_digits = "".join(str(unicodedata.decimal(c)) for c in digits)
    significant = ascii_digits.lstrip("0") or "0"
    if len(significant) > _INT64_MAX_DIGITS:
        return False
    return is_int64(int(sign + significant))


def int_text(value: int) -> str:
    """``value`` in base 10 for an error message. An int with more digits than
    CPython converts to text (sys.get_int_max_str_digits(), 4300 by default)
    is described by its size instead."""
    try:
        return str(value)
    except ValueError:
        return f"<{'negative ' if value < 0 else ''}{value.bit_length()}-bit integer>"


def check_int64(value: Any) -> Any:
    """Pydantic after-validator for an ``int`` field: raises ValueError when the
    value is outside the 64-bit signed integer range."""
    if isinstance(value, int) and not is_int64(value):
        raise ValueError(f"Value {int_text(value)} is outside {INT64_RANGE_TEXT}.")
    return value
