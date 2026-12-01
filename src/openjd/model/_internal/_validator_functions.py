# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.

import re
from typing import cast, Any, Callable, Union, Optional
from decimal import Decimal, InvalidOperation

from pydantic_core import PydanticKnownError, ValidationError, InitErrorDetails

from .._format_strings import FormatString
from .._types import ModelParsingContextInterface

# The characters Template Schemas §7.5 counts as white space around a numeric
# string: those with the Unicode White_Space property. ``str.strip()`` with no
# argument would also strip U+001C to U+001F, which are not white space here.
NUMERIC_STRING_WHITE_SPACE = (
    "\t\n\x0b\x0c\r \x85\xa0\u1680"
    "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000"
)
_INT_STRING_RE = re.compile(r"([+-]?)([0-9]+)")


def int_string_parts(value: str) -> Optional[tuple[str, str]]:
    """The sign (``""``, ``"+"`` or ``"-"``) and the significant digits of an
    ``<intstring>`` (Template Schemas §7.5): an optional sign and base-10 ASCII
    digits, with white space around them ignored. The digits have no leading
    zeros, so zero is ``"0"``. None when ``value`` is not one.

    Python's ``int()`` is not used on the raw string because it also reads
    digit separators (``"3_0"``) and non-ASCII digits.
    """
    match = _INT_STRING_RE.fullmatch(value.strip(NUMERIC_STRING_WHITE_SPACE))
    if match is None:
        return None
    sign, digits = match.groups()
    return sign, digits.lstrip("0") or "0"


def parse_int_string(value: str) -> Optional[int]:
    """The integer an ``<intstring>`` denotes (see ``int_string_parts``). None
    when ``value`` is not one, or when it has more significant digits than
    ``int()`` converts (``sys.get_int_max_str_digits()``, 4300 by default)."""
    parts = int_string_parts(value)
    if parts is None:
        return None
    try:
        return int(parts[0] + parts[1])
    except ValueError:
        return None


_INT_FMTSTRING_TYPE_WRONG_MSG = "Value must be an integer or a string containing an integer."

# A whole-number FLOAT value as a format string renders it, such as "3.0".
_WHOLE_DECIMAL_STRING_RE = re.compile(r"([+-]?[0-9]+)\.0+")


def read_resolved_int_string(value: Any) -> Any:
    """Reads the string a Format String resolved to, for a field typed
    ``int | FormatString``, as an ``<intstring>`` (Template Schemas §7.5).

    Job creation resolves such a field to a plain ``str`` and checks it against
    the field's type without a parsing context, so this runs as the field's
    annotated before-validator. Any other value, including a ``FormatString``
    while a template is parsed, is returned unchanged for the field's own
    validators.

    A resolved value is text, so a whole-number FLOAT value arrives spelled as
    it was written, such as ``"3.0"``. Base-10 digits followed by a decimal
    point and zeros are read as their integer; openjd-rs reads any
    whole-number FLOAT value here, which also covers spellings such as
    ``"1e3"`` and ``"3."`` that this refuses. The text does not say what type
    the value had, so a STRING value ``"3.0"`` is read like a FLOAT value,
    where openjd-rs refuses it.
    """
    if type(value) is str:
        parsed = parse_int_string(value)
        if parsed is None:
            whole = _WHOLE_DECIMAL_STRING_RE.fullmatch(value.strip(NUMERIC_STRING_WHITE_SPACE))
            if whole is not None:
                parsed = parse_int_string(whole.group(1))
        if parsed is None:
            raise ValueError(_INT_FMTSTRING_TYPE_WRONG_MSG)
        return parsed
    return value


def validate_int_fmtstring_field(
    value: Union[int, float, Decimal, str, FormatString],
    ge: Optional[int] = None,
    *,
    context: Optional[ModelParsingContextInterface],
) -> Union[int, FormatString]:
    """Validates a field that is allowed to be either an integer, a string containing an integer,
    or a string containing expressions that resolve to an integer."""
    value_type_wrong_msg = _INT_FMTSTRING_TYPE_WRONG_MSG
    if type(value) is str:
        # If processing is being done without a context, the value must already be a FormatString
        if context is None:
            raise ValueError(
                "Internal parsing error: No parsing context was provided during model validation for the FormatString."
            )
        value = FormatString(value, context=context)

    # Validate the type
    if isinstance(value, FormatString):
        # If the string value has no expressions, we can validate the value now.
        if len(value.expressions) == 0:
            parsed = parse_int_string(str(value))
            if parsed is None:
                raise ValueError(value_type_wrong_msg)
            int_value = parsed
        else:
            # In this case, we cannot validate now. We need to validate this later when the template
            # is instantiated into a job and the expressions have been resolved.
            return value
    elif isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        int_value = int(value)
        if int_value != value:
            raise ValueError(value_type_wrong_msg)
    else:
        raise ValueError(value_type_wrong_msg)

    # Validate the value constraints
    if ge is not None and not (int_value >= ge):
        raise PydanticKnownError("greater_than_equal", {"ge": ge})

    return int_value


def validate_float_fmtstring_field(
    value: Union[int, float, Decimal, str, FormatString],
    ge: Optional[Decimal] = None,
    *,
    context: Optional[ModelParsingContextInterface],
) -> Union[Decimal, FormatString]:
    """Validates a field that is allowed to be either an float, a string containing an float,
    or a string containing expressions that resolve to a float."""
    value_type_wrong_msg = "Value must be a float or a string containing a float."

    if type(value) is str:
        # If processing is being done without a context, the value must already be a FormatString
        if context is None:
            raise ValueError(
                "Internal parsing error: No parsing context was provided during model validation for the FormatString"
            )
        value = FormatString(value, context=context)

    # Validate the type
    if isinstance(value, FormatString):
        # If the string value has no expressions, we can validate the value now.
        if len(value.expressions) == 0:
            try:
                float_value = Decimal(str(value))
            except InvalidOperation:
                raise ValueError(value_type_wrong_msg)
        else:
            # In this case, we cannot validate now. We need to validate this later when the template
            # is instantiated into a job and the expressions have been resolved.
            return value
    elif isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        try:
            float_value = Decimal(str(value))
        except InvalidOperation:
            raise ValueError(value_type_wrong_msg)
    else:
        raise ValueError(value_type_wrong_msg)

    # Validate the value constraints
    if ge is not None and not (float_value >= ge):
        raise PydanticKnownError("greater_than_equal", {"ge": ge})

    return float_value


def validate_list_field(
    value: list, validator: Callable, *, context: Optional[ModelParsingContextInterface]
) -> list:
    """Validates a list of values using the provided validator function."""
    errors = list[InitErrorDetails]()
    for i, item in enumerate(value):
        try:
            validator(item, context=context)
        except PydanticKnownError as exc:
            # Copy known errors verbatim with added location data
            errors.append(
                InitErrorDetails(
                    type=exc.type,
                    loc=(i,),
                    ctx=exc.context or {},
                    input=item,
                )
            )
        except ValidationError as exc:
            # Convert the ErrorDetails to InitErrorDetails by extending the 'loc' and excluding the 'msg'
            for error_details in exc.errors():
                init_error_details: dict[str, Any] = {}
                for err_key, err_value in error_details.items():
                    if err_key == "loc":
                        init_error_details["loc"] = (i,) + cast(tuple, err_value)
                    elif err_key != "msg":
                        init_error_details[err_key] = err_value
                errors.append(cast(InitErrorDetails, init_error_details))
        except Exception as exc:
            # Copy other errors as value_error
            errors.append(
                InitErrorDetails(
                    type="value_error",
                    loc=(i,),
                    ctx={"error": exc},
                    input=item,
                )
            )
    if errors:
        # Raise the list of all the individual errors as a new ValidationError
        raise ValidationError.from_exception_data("list", line_errors=errors)
    return value
