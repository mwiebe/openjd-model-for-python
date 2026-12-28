# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.

from collections import Counter
from collections.abc import Iterable
from functools import reduce
from operator import mul
from ._combination_expr import AssociationNode, IdentifierNode, Node, Parser, ProductNode
from .._errors import ExpressionError


def combination_identifier_errors(parse_tree: Node, parameter_names: Iterable[str]) -> list[str]:
    """Check §3.4.3 constraint 4: each identifier in the combination expression is the
    name of a defined task parameter, and each task parameter occurs exactly once.

    The checks compare the names themselves, so an undefined name is reported even when
    the expression has as many distinct names as there are parameters (e.g. ``BB`` with
    only ``B`` defined).

    Args:
      - parse_tree: Node -- The parsed combination expression.
      - parameter_names: Iterable[str] -- The names of the defined task parameters.

    Returns:
      A list of error messages, in the order: missing, undefined, repeated. Empty when
      the expression satisfies the constraint.
    """
    expr_identifiers = list[str]()
    parse_tree.collect_identifiers(expr_identifiers)
    counts = Counter(expr_identifiers)
    defined = set(parameter_names)

    errors = list[str]()
    missing = sorted(defined - counts.keys())
    if missing:
        errors.append(f"Expression missing parameters: {','.join(missing)}")
    undefined = sorted(counts.keys() - defined)
    if undefined:
        errors.append(f"Expression references undefined parameters: {','.join(undefined)}")
    repeated = sorted(name for name, count in counts.items() if count > 1)
    if repeated:
        errors.append(f"Expression can only reference each parameter once: {','.join(repeated)}")
    return errors


def validate_step_parameter_space_dimensions(
    parameter_range_lengths: dict[str, int], combination: str
) -> None:
    """This validates that a CombinationExpr satisfies §3.4.3 constraint 4
    (each identifier names a parameter in ``parameter_range_lengths``, and each
    of those parameters occurs exactly once), and the constraints placed on the
    ranges of the elements of the expression: the arguments to an Associative
    operator all have the exact same number of elements.

    Args:
      - parameter_range_lengths: dict[str,int] -- A map from identifier name
          to the number of elements in that parameter's range. Its keys are the
          defined task parameters.
      - combination: str -- The combination expression.

    Raises:
       ExpressionError if the combination expression violates constraints. A
       constraint-4 failure lists every problem, separated by "; ", and the range
       check doesn't run.
    """
    parse_tree = Parser().parse(combination)
    name_errors = combination_identifier_errors(parse_tree, parameter_range_lengths.keys())
    if name_errors:
        raise ExpressionError("; ".join(name_errors))
    _validate_expr_tree_dimensions(parse_tree, parameter_range_lengths)


def validate_step_parameter_space_chunk_constraint(chunk_parameter: str, parse_tree: Node) -> bool:
    """This validates that the task parameter of type CHUNK[INT] never appears
    within scope of an associative expression. A single chunk consists of
    individual values from the non-chunk parameters, and a set of values from the
    chunk parameter. With this restriction, the session script code can interpret
    these parameters easily, while without it the specification would need to define
    how the associations are represented and provided to the script.

    Raises:
      ExpressionError if the combination expression violates the chunk constraint.
    """
    # Returns True if the subtree includes the chunk parameter, otherwise False
    if isinstance(parse_tree, IdentifierNode):
        return parse_tree.parameter == chunk_parameter
    elif isinstance(parse_tree, AssociationNode):
        for child in parse_tree.children:
            if validate_step_parameter_space_chunk_constraint(chunk_parameter, child):
                raise ExpressionError(
                    (
                        f"CHUNK[INT] parameter {chunk_parameter} must not be part of an associative expression. "
                    )
                )
        return False
    else:
        # For type hinting
        assert isinstance(parse_tree, ProductNode)
        return any(
            validate_step_parameter_space_chunk_constraint(chunk_parameter, child)
            for child in parse_tree.children
        )


def _validate_expr_tree_dimensions(root: Node, parameter_range_lengths: dict[str, int]) -> int:
    # Returns the length of the subtree while recursively validating it.
    if isinstance(root, IdentifierNode):
        name = root.parameter
        return parameter_range_lengths[name]
    elif isinstance(root, AssociationNode):
        # Association requires that all arguments are the exact same length.
        # Ensure that is the case
        arg_lengths = tuple(
            _validate_expr_tree_dimensions(child, parameter_range_lengths)
            for child in root.children
        )
        if len(set(arg_lengths)) > 1:
            raise ExpressionError(
                (
                    "Associative expressions must have arguments with identical ranges. "
                    "Expression %s has argument lengths %s." % (str(root), arg_lengths)
                )
            )
        return arg_lengths[0]
    else:
        # For type hinting
        assert isinstance(root, ProductNode)
        return reduce(
            mul,
            (
                _validate_expr_tree_dimensions(child, parameter_range_lengths)
                for child in root.children
            ),
            1,
        )
