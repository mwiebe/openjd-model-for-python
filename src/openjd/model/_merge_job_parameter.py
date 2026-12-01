# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.

from collections import defaultdict
from decimal import Decimal
from typing import Any, Iterable, NamedTuple, Optional, Union, cast

from ._errors import CompatibilityError
from ._parse import parse_model
from ._types import (
    JobParameterDefinition,
    JobTemplate,
    EnvironmentTemplate,
    TemplateSpecificationVersion,
)
from .v2023_09 import (
    JobParameterType,
    JobPathParameterDefinition,
    JobStringParameterDefinition,
    JobFloatParameterDefinition,
    JobIntParameterDefinition,
)

# The four original scalar parameter types. Their allowedValues / length /
# value-range constraints are merged into a re-validated definition. The
# EXPR-extension types (BOOL, RANGE_EXPR, LIST[*]) carry different constraint
# shapes and are merged by _merge_expr_param_definitions.
_LEGACY_CONSTRAINT_TYPES = frozenset(
    {
        JobParameterType.STRING,
        JobParameterType.INT,
        JobParameterType.FLOAT,
        JobParameterType.PATH,
    }
)


class SourcedParamDefinition(NamedTuple):
    source: str
    definition: JobParameterDefinition


class SourcedStringParameterDefinition(NamedTuple):
    source: str
    definition: JobStringParameterDefinition


class SourcedPathParameterDefinition(NamedTuple):
    source: str
    definition: JobPathParameterDefinition


class SourcedIntParameterDefinition(NamedTuple):
    source: str
    definition: JobIntParameterDefinition


class SourcedFloatParameterDefinition(NamedTuple):
    source: str
    definition: JobFloatParameterDefinition


def merge_job_parameter_definitions(
    *,
    job_template: Optional[JobTemplate] = None,
    environment_templates: Optional[list[EnvironmentTemplate]] = None,
) -> list[JobParameterDefinition]:
    """This function merges the definitions of the Job Parameters in a given list of EnvironmentTemplates with
    that in a JobTemplate; both the environment and job templates are optional, however. In the act of doing so,
    it also checks that any multiply-defined job parameters' definitions are compatible with one another.

    The merge order for these definitions is to first process all of the given environments in the order given,
    and then to process the job template last.

    Args:
        job_template (Optional[JobTemplate], optional): A Job Template whose parameter definitions will
            be merged last. Defaults to None.
        environment_templates (Optional[list[EnvironmentTemplate]], optional): A list of Environment Templates
            whose parameter definitions will be merged in the order given. Defaults to None.

    Raises:
        CompatibilityError: Raised if the given template's job parameter definitions are not compatible.

    Returns:
        list[JobParameterDefinition]: The result of merging the Job Parameter Definitions from all of the given
            templates.
    """
    if job_template and job_template.specificationVersion not in (
        TemplateSpecificationVersion.JOBTEMPLATE_v2023_09,
    ):
        raise NotImplementedError(f"Not implemented for schema: {str(job_template.revision.value)}")
    if environment_templates and any(
        env.specificationVersion not in (TemplateSpecificationVersion.ENVIRONMENT_v2023_09,)
        for env in environment_templates
    ):
        raise NotImplementedError(
            f"Not implemented for Environment Template schemas other than: {str(TemplateSpecificationVersion.ENVIRONMENT_v2023_09.value)}"
        )

    # param name -> list[SourcedParamDefinition]
    collected_definitions = defaultdict[str, list[SourcedParamDefinition]](list)

    # external environments' definitions always come before the job template, so collect them first.
    for env in environment_templates or []:
        if not env.parameterDefinitions:
            continue
        for param in env.parameterDefinitions:
            collected_definitions[param.name].append(
                SourcedParamDefinition(
                    source=f"EnvironmentTemplate for {env.environment.name}", definition=param
                )
            )

    if job_template is not None and job_template.parameterDefinitions is not None:
        for param in job_template.parameterDefinitions:
            collected_definitions[param.name].append(
                SourcedParamDefinition(source="JobTemplate", definition=param)
            )

    # The merge re-validates each merged definition, so it must run under the same
    # extension set decode ran under or it rejects what decode accepted -- e.g. a
    # FEATURE_BUNDLE_1 parameter name between 65 and 512 characters.
    supported_extensions = _declared_extensions(job_template, environment_templates)

    errors = list[str]()
    return_value = list[JobParameterDefinition]()

    for name, source in collected_definitions.items():
        try:
            return_value.append(
                merge_job_parameter_definitions_for_one(
                    source, supported_extensions=supported_extensions
                )
            )
        except CompatibilityError as e:
            compat_errors = "\n\t".join(str(e).split("\n"))
            errors.append(
                f"The definitions for job parameter '{name}' are in conflict:\n\t{compat_errors}"
            )

    if errors:
        raise CompatibilityError("\n".join(errors))
    return return_value


def _declared_extensions(
    job_template: Optional[JobTemplate],
    environment_templates: Optional[list[EnvironmentTemplate]],
) -> list[str]:
    """The union of the extensions declared by all of the given templates.

    A definition was decoded under its own template's extension set, and every
    definition of one job parameter carries the same name, so the union cannot admit a
    value that decode did not already accept for the template that declared it.
    """
    extensions: set[str] = set()
    for template in (*(environment_templates or []), job_template):
        if template is not None and template.extensions:
            extensions.update(template.extensions)
    return sorted(extensions)


def merge_job_parameter_definitions_for_one(
    params: list[SourcedParamDefinition],
    *,
    supported_extensions: Optional[Iterable[str]] = None,
) -> JobParameterDefinition:
    """Given an ordered list of job parameter definitions of the *same* job parameter, this merges the definitions into a single
    job parameter definition. In the act of doing the merger, this performs checks to ensure that the job parameter definitions are
    compatible with one another.

    Args:
        params: The definitions of one job parameter, in merge order.
        supported_extensions (optional): The extensions declared by the templates the definitions
            came from. A merged STRING, INT, FLOAT or PATH definition is re-validated under this
            set, so omitting it applies the base limits to a definition decode may have accepted
            under an extension. The EXPR types are not re-validated as a whole.

    Returns (JobParameterDefinition):
        The result of merging all of the given definitions in to a single definition.

    Raises:
        CompatibilityError -- if the given definitions are not compatible in some way. The error's message is a newline-separated
           string containing the compatibility errors that were discovered.
    """

    merged_properties = dict[str, Any]()

    # Protect from programmer error; all parameters need to have the same name.
    name = params[-1].definition.name
    if any(param.definition.name != name for param in params):
        raise CompatibilityError("Parameter names differ. Please report this as a bug.")
    merged_properties["name"] = name

    # The two parameters must be from compatible revision versions.
    # This is the same schema version right now, but may be relaxed as new versions are added.
    schema_revision = params[-1].definition.revision
    if any(param.definition.revision != schema_revision for param in params):
        raise CompatibilityError("Parameter models are from different specification revisions.")

    # All parameters must be the same parameter type.
    param_type = params[-1].definition.type
    for param in params:
        if param.definition.type != param_type:
            raise CompatibilityError(
                f"Parameter type in '{param.source}' differs from expected type '{str(param_type.value)}'"
            )
    merged_properties["type"] = param_type

    # Default value is the last defined one in the list.
    default_values = [
        param.definition.default for param in params if param.definition.default is not None
    ]
    if default_values:
        merged_properties["default"] = default_values[-1]

    errors = list[str]()

    if param_type in _LEGACY_CONSTRAINT_TYPES:
        # The set of allowedValues for a parameter definition must be a subset as we proceed down the list.
        av_ret, err = _merge_allowed_values(params)
        if av_ret is not None:
            merged_properties["allowedValues"] = av_ret
        if err:
            errors.extend(err)

        if param_type == JobParameterType.PATH:
            ret, err = _merge_path_param_types(params)
            if ret:
                merged_properties.update(**ret)
            if err:
                errors.extend(err)

        if param_type in (JobParameterType.STRING, JobParameterType.PATH):
            ret, err = _merge_string_kind_param_constraints(params)
            if ret:
                merged_properties.update(**ret)
            if err:
                errors.extend(err)
        else:
            ret, err = _merge_number_kind_param_constraints(params)
            if ret:
                merged_properties.update(**ret)
            if err:
                errors.extend(err)

        if errors:
            raise CompatibilityError("\n".join(errors))

        return parse_model(
            model=params[0].definition.__class__,
            obj=merged_properties,
            supported_extensions=supported_extensions,
        )

    return _merge_expr_param_definitions(params, merged_properties.get("default"))


def _merge_expr_param_definitions(
    params: list[SourcedParamDefinition], merged_default: Any
) -> JobParameterDefinition:
    """Merge the definitions of one EXPR-extension (BOOL, RANGE_EXPR or LIST[*]) job parameter.

    The result is the last definition with these properties replaced:

    * ``minLength`` / ``maxLength`` (RANGE_EXPR and every LIST type): the largest minimum and
      the smallest maximum. A merged minLength above the merged maxLength is a conflict.
    * ``item`` (and the inner ``item`` of LIST[LIST[INT]]): narrowed property by property, as
      :func:`_merge_item_constraints` describes.
    * ``objectType`` / ``dataFlow`` (LIST[PATH]): the last value defined. Differing values are
      not a conflict; Template Schemas 1.2.1 names that conflict only for PATH.
    * ``default``: ``merged_default``, which must satisfy the merged constraints.

    BOOL has no constraints, so only its default is merged.

    The constraint values come from definitions that were already validated, so the merged
    definition is built with ``model_copy`` and is not re-validated as a whole; only the
    default is checked against it. Re-validating would also need the extensions the definitions
    were decoded under, which callers of :func:`merge_job_parameter_definitions_for_one` may
    leave out, and every EXPR type is refused without EXPR.
    """
    param_type = params[-1].definition.type
    update = dict[str, Any]()
    errors = list[str]()

    if param_type != JobParameterType.BOOL:
        ret, err = _merge_string_kind_param_constraints(params)
        update.update(ret)
        errors.extend(err)

    if param_type == JobParameterType.LIST_PATH:
        for prop in ("objectType", "dataFlow"):
            values = [
                getattr(param.definition, prop)
                for param in params
                if getattr(param.definition, prop, None) is not None
            ]
            if values:
                update[prop] = values[-1]

    # getattr: only the LIST types other than LIST[BOOL] have an ``item`` property.
    items = [
        getattr(param.definition, "item")
        for param in params
        if getattr(param.definition, "item", None) is not None
    ]
    if items:
        update["item"] = _merge_item_constraints(items)

    if errors:
        raise CompatibilityError("\n".join(errors))

    merged = params[-1].definition.model_copy(update=update)
    if merged_default is None:
        return merged
    # model_copy skips validators, so check the default against the merged constraints here.
    # The last definition's own default can break a constraint that another definition adds.
    check_constraints = getattr(merged, "_check_constraints", None)
    if check_constraints is not None:
        try:
            check_constraints(merged_default)
        except ValueError as err:
            raise CompatibilityError(str(err))
    return merged.model_copy(update={"default": merged_default})


def _merge_item_constraints(items: list[Any]) -> Any:
    """Merge the ``item`` constraints of several definitions of one LIST job parameter.

    Every item is an instance of the same constraint model. Each property narrows the way the
    matching top-level property does: ``allowedValues`` lists are intersected, ``minValue`` and
    ``minLength`` take the largest value given, ``maxValue`` and ``maxLength`` the smallest, and
    a nested ``item`` (LIST[LIST[INT]]) is merged the same way.

    An ``allowedValues: []`` is a constraint that no value satisfies, as it is in one
    definition. Unsatisfiable item constraints are not a conflict here: an empty intersection,
    or a minimum above a maximum, refuses every item of a value at job creation, and an empty
    list still satisfies them.
    """
    model = type(items[-1])
    merged = dict[str, Any]()
    for prop in model.model_fields:
        values = [getattr(item, prop) for item in items if getattr(item, prop) is not None]
        if not values:
            continue
        if prop == "allowedValues":
            common = set(values[0])
            for value in values[1:]:
                common.intersection_update(value)
            merged[prop] = sorted(common)
        elif prop in ("minValue", "minLength"):
            merged[prop] = max(values)
        elif prop in ("maxValue", "maxLength"):
            merged[prop] = min(values)
        elif prop == "item":
            merged[prop] = _merge_item_constraints(values)
        else:
            raise NotImplementedError(
                f"Merging item property '{prop}'. Please report this as a bug."
            )
    return model(**merged)


def _merge_allowed_values(
    params: list[SourcedParamDefinition],
) -> tuple[Optional[Union[list[str], list[int], list[Decimal]]], list[str]]:
    errors = list[str]()
    return_value: Optional[Union[set[str], set[int], set[Decimal]]] = None

    for param in params:
        definition = param.definition
        # Only the original scalar definitions carry allowedValues, and this
        # helper only runs for them; getattr keeps it type-safe over the full
        # JobParameterDefinition union (the EXPR list/bool/range types have no
        # allowedValues and are never merged here).
        allowed = getattr(definition, "allowedValues", None)
        if not allowed:
            # If this definition doesn't have a set of allowedValues, then it's unconstrained.
            # Thus, it's happy with any values and we can move on to the next one.
            continue
        if return_value is None:
            return_value = cast(Union[set[str], set[int], set[Decimal]], set(allowed))
        else:
            param_as_set = cast(Union[set[str], set[int], set[Decimal]], set(allowed))
            return_value.intersection_update(param_as_set)

    if return_value is not None and not return_value:
        errors.append(
            "The intersection of all allowedValues is empty. There are no values that can satisfy all constraints."
        )

    return (
        (
            cast(Union[list[str], list[int], list[Decimal]], sorted(return_value))
            if return_value
            else None
        ),
        errors,
    )


def _merge_path_param_types(
    params: list[SourcedParamDefinition],
) -> tuple[dict[str, Any], list[str]]:
    errors = list[str]()
    return_value = dict[str, Any]()

    casted_params = cast(list[SourcedPathParameterDefinition], params)
    # objectType & dataFlow must be identical in all templates, if provided.
    object_types = set(
        [
            # objectType's default value is DIRECTORY if it's not provided.
            param.definition.objectType if param.definition.objectType is not None else "DIRECTORY"
            for param in casted_params
        ]
    )
    data_flows = set(
        [
            param.definition.dataFlow
            for param in casted_params
            if param.definition.dataFlow is not None
        ]
    )
    if len(object_types) > 1:
        errors.append("Parameter objectTypes differ.")
    if len(data_flows) > 1:
        errors.append("Parameter dataFlows differ.")
    try:
        defined_object_type = next(
            iter(
                param.definition.objectType
                for param in casted_params
                if param.definition.objectType is not None
            )
        )
        return_value["objectType"] = defined_object_type
    except StopIteration:
        # There were no objectTypes defined.
        pass
    if data_flows:
        return_value["dataFlow"] = list(data_flows)[0]

    return return_value, errors


def _merge_string_kind_param_constraints(
    params: list[SourcedParamDefinition],
) -> tuple[dict[str, Any], list[str]]:
    errors = list[str]()
    return_value = dict[str, Any]()

    casted_params = cast(
        Union[list[SourcedStringParameterDefinition], list[SourcedPathParameterDefinition]], params
    )
    # Check common constraints for string-valued parameteter types.
    #  minLength -- cannot get smaller as we iterate through the list
    #  maxLength -- cannot get bigger as we iterate through the list
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    for param in casted_params:
        definition = param.definition
        if definition.minLength is not None:
            if min_length is None:
                min_length = definition.minLength
            else:
                min_length = max(min_length, definition.minLength)
        if definition.maxLength is not None:
            if max_length is None:
                max_length = definition.maxLength
            else:
                max_length = min(max_length, definition.maxLength)

    if min_length is not None:
        return_value["minLength"] = min_length
    if max_length is not None:
        return_value["maxLength"] = max_length

    if min_length is not None and max_length is not None and min_length > max_length:
        errors.append(
            f"Merged constraint minLength ({min_length}) <= maxLength ({max_length}) is not satisfyable."
        )

    return return_value, errors


def _merge_number_kind_param_constraints(
    params: list[SourcedParamDefinition],
) -> tuple[dict[str, Any], list[str]]:
    errors = list[str]()
    return_value = dict[str, Any]()

    casted_params = cast(
        Union[list[SourcedIntParameterDefinition], list[SourcedFloatParameterDefinition]], params
    )
    # Check common constraints for number-valued parameteter types.
    #  minValue -- cannot get smaller as we iterate through the list
    #  maxValue -- cannot get bigger as we iterate through the list
    min_value: Optional[Union[int, Decimal]] = None
    max_value: Optional[Union[int, Decimal]] = None
    for param in casted_params:
        definition = param.definition
        if definition.minValue is not None:
            if min_value is None:
                min_value = definition.minValue
            else:
                min_value = max(min_value, definition.minValue)
        if definition.maxValue is not None:
            if max_value is None:
                max_value = definition.maxValue
            else:
                max_value = min(max_value, definition.maxValue)

    if min_value is not None:
        return_value["minValue"] = min_value
    if max_value is not None:
        return_value["maxValue"] = max_value

    if min_value is not None and max_value is not None and min_value > max_value:
        errors.append(
            f"Merged constraint minValue ({min_value}) <= maxValue ({max_value}) is not satisfyable."
        )

    return return_value, errors
