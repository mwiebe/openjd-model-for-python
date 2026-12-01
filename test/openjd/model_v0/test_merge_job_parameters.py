# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.

import pytest
from pathlib import Path
from typing import Any, Optional

from openjd.model._merge_job_parameter import (
    SourcedParamDefinition,
    merge_job_parameter_definitions,
    merge_job_parameter_definitions_for_one,
)
from openjd.model.v2023_09 import (
    EnvironmentTemplate,
    JobStringParameterDefinition,
    JobPathParameterDefinition,
    JobIntParameterDefinition,
    JobFloatParameterDefinition,
    JobTemplate,
)
from openjd.model import (
    CompatibilityError,
    JobParameterDefinition,
    decode_environment_template,
    decode_job_template,
    parse_model,
    preprocess_job_parameters,
)


class TestMergeForOne_v2023_09:
    @pytest.mark.parametrize(
        "given, expected",
        [
            # ========================================
            #
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env", definition=JobIntParameterDefinition(name="foo", type="INT")
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=JobIntParameterDefinition(name="foo", type="INT"),
                    ),
                ],
                JobIntParameterDefinition(name="foo", type="INT"),
                id="simple int",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobIntParameterDefinition,
                            obj={
                                "name": "foo",
                                "type": "INT",
                                "allowedValues": [10, 20, 30],
                                "minValue": 0,
                                "maxValue": 40,
                                "default": 20,
                            },
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobIntParameterDefinition,
                            obj={
                                "name": "foo",
                                "type": "INT",
                                "allowedValues": [10, 30],
                                "minValue": 5,
                                "maxValue": 50,
                                "default": 10,
                            },
                        ),
                    ),
                ],
                parse_model(
                    model=JobIntParameterDefinition,
                    obj={
                        "name": "foo",
                        "type": "INT",
                        "allowedValues": [10, 30],
                        "minValue": 5,
                        "maxValue": 40,
                        "default": 10,
                    },
                ),
                id="all int property checks",
            ),
            # ========================================
            #
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=JobFloatParameterDefinition(name="foo", type="FLOAT"),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=JobFloatParameterDefinition(name="foo", type="FLOAT"),
                    ),
                ],
                JobFloatParameterDefinition(name="foo", type="FLOAT"),
                id="simple float",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobFloatParameterDefinition,
                            obj={
                                "name": "foo",
                                "type": "FLOAT",
                                "allowedValues": [10, 20, 30],
                                "minValue": 0,
                                "maxValue": 40,
                                "default": 20,
                            },
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobFloatParameterDefinition,
                            obj={
                                "name": "foo",
                                "type": "FLOAT",
                                "allowedValues": [10, 30],
                                "minValue": 5,
                                "maxValue": 50,
                                "default": 10,
                            },
                        ),
                    ),
                ],
                parse_model(
                    model=JobFloatParameterDefinition,
                    obj={
                        "name": "foo",
                        "type": "FLOAT",
                        "allowedValues": [10, 30],
                        "minValue": 5,
                        "maxValue": 40,
                        "default": 10,
                    },
                ),
                id="all float property checks",
            ),
            # ========================================
            #
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=JobStringParameterDefinition(name="foo", type="STRING"),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=JobStringParameterDefinition(name="foo", type="STRING"),
                    ),
                ],
                JobStringParameterDefinition(name="foo", type="STRING"),
                id="simple string",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobStringParameterDefinition,
                            obj={
                                "name": "foo",
                                "type": "STRING",
                                "allowedValues": ["aaa", "bbbbb", "cccccc"],
                                "minLength": 1,
                                "maxLength": 9,
                                "default": "aaa",
                            },
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobStringParameterDefinition,
                            obj={
                                "name": "foo",
                                "type": "STRING",
                                "allowedValues": ["bbbbb", "cccccc"],
                                "minLength": 2,
                                "maxLength": 10,
                                "default": "bbbbb",
                            },
                        ),
                    ),
                ],
                parse_model(
                    model=JobStringParameterDefinition,
                    obj={
                        "name": "foo",
                        "type": "STRING",
                        "allowedValues": ["bbbbb", "cccccc"],
                        "minLength": 2,
                        "maxLength": 9,
                        "default": "bbbbb",
                    },
                ),
                id="all string property checks",
            ),
            # ========================================
            #
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env", definition=JobPathParameterDefinition(name="foo", type="PATH")
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=JobPathParameterDefinition(name="foo", type="PATH"),
                    ),
                ],
                JobPathParameterDefinition(name="foo", type="PATH"),
                id="simple path",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobPathParameterDefinition,
                            obj={
                                "name": "foo",
                                "type": "PATH",
                                "objectType": "FILE",
                                "dataFlow": "IN",
                                "allowedValues": ["aaa", "bbbbb", "cccccc"],
                                "minLength": 1,
                                "maxLength": 10,
                                "default": "aaa",
                            },
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobPathParameterDefinition,
                            obj={
                                "name": "foo",
                                "type": "PATH",
                                "objectType": "FILE",
                                "dataFlow": "IN",
                                "allowedValues": ["bbbbb", "cccccc"],
                                "minLength": 2,
                                "maxLength": 9,
                                "default": "bbbbb",
                            },
                        ),
                    ),
                ],
                parse_model(
                    model=JobPathParameterDefinition,
                    obj={
                        "name": "foo",
                        "type": "PATH",
                        "objectType": "FILE",
                        "dataFlow": "IN",
                        "allowedValues": ["bbbbb", "cccccc"],
                        "minLength": 2,
                        "maxLength": 9,
                        "default": "bbbbb",
                    },
                ),
                id="all path property checks",
            ),
        ],
    )
    def test_success(
        self, given: list[SourcedParamDefinition], expected: JobParameterDefinition
    ) -> None:
        # WHEN
        result = merge_job_parameter_definitions_for_one(given)
        # THEN
        assert result == expected

    @pytest.mark.parametrize(
        "given, expected",
        [
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env", definition=JobIntParameterDefinition(name="foo", type="INT")
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=JobIntParameterDefinition(name="bar", type="INT"),
                    ),
                ],
                "Parameter names differ",
                id="parameter names",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env", definition=JobIntParameterDefinition(name="foo", type="INT")
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=JobFloatParameterDefinition(name="foo", type="FLOAT"),
                    ),
                ],
                "Parameter type in 'Env' differs from expected type 'FLOAT'",
                id="types differ",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobIntParameterDefinition,
                            obj={"name": "foo", "type": "INT", "allowedValues": [10, 20]},
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobIntParameterDefinition,
                            obj={"name": "foo", "type": "INT", "allowedValues": [30, 40]},
                        ),
                    ),
                ],
                "The intersection of all allowedValues is empty. There are no values that can satisfy all constraints.",
                id="non-compatible allowedValues",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobPathParameterDefinition,
                            obj={"name": "foo", "type": "PATH"},  # default objectType is DIRECTORY
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobPathParameterDefinition,
                            obj={"name": "foo", "type": "PATH", "objectType": "FILE"},
                        ),
                    ),
                ],
                "Parameter objectTypes differ",
                id="non-compatible PATH objectType with default",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobPathParameterDefinition,
                            obj={"name": "foo", "type": "PATH", "objectType": "FILE"},
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobPathParameterDefinition,
                            obj={"name": "foo", "type": "PATH", "objectType": "DIRECTORY"},
                        ),
                    ),
                ],
                "Parameter objectTypes differ",
                id="non-compatible PATH objectType",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobPathParameterDefinition,
                            obj={"name": "foo", "type": "PATH", "dataFlow": "IN"},
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobPathParameterDefinition,
                            obj={"name": "foo", "type": "PATH", "dataFlow": "OUT"},
                        ),
                    ),
                ],
                "Parameter dataFlows differ",
                id="non-compatible PATH dataFlow",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobStringParameterDefinition,
                            obj={"name": "foo", "type": "STRING", "minLength": 10, "maxLength": 20},
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobStringParameterDefinition,
                            obj={"name": "foo", "type": "STRING", "minLength": 5, "maxLength": 8},
                        ),
                    ),
                ],
                "Merged constraint minLength (10) <= maxLength (8) is not satisfyable.",
                id="non-compatible length constraints",
            ),
            pytest.param(
                [
                    SourcedParamDefinition(
                        source="Env",
                        definition=parse_model(
                            model=JobIntParameterDefinition,
                            obj={
                                "name": "foo",
                                "type": "INT",
                                "minValue": 10,
                                "maxValue": 20,
                            },
                        ),
                    ),
                    SourcedParamDefinition(
                        source="JobTemplate",
                        definition=parse_model(
                            model=JobIntParameterDefinition,
                            obj={"name": "foo", "type": "INT", "minValue": 5, "maxValue": 8},
                        ),
                    ),
                ],
                "Merged constraint minValue (10) <= maxValue (8) is not satisfyable.",
                id="non-compatible value constraints",
            ),
        ],
    )
    def test_not_compatible(self, given: list[SourcedParamDefinition], expected: str) -> None:
        # WHEN
        with pytest.raises(CompatibilityError) as excinfo:
            merge_job_parameter_definitions_for_one(given)

        # THEN
        assert expected in str(excinfo.value)


BASIC_JOB_TEMPLATE_STEP_2023_09: dict[str, Any] = {
    "name": "Test",
    "script": {"actions": {"onRun": {"command": "foo"}}},
}
BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09: dict[str, Any] = {
    "script": {"actions": {"onEnter": {"command": "bar"}}}
}


class TestMergeTemplates_v2023_09:
    @pytest.mark.parametrize(
        "given_job_template, given_envs, expected",
        [
            pytest.param(
                parse_model(
                    model=JobTemplate,
                    obj={
                        "specificationVersion": "jobtemplate-2023-09",
                        "name": "Job",
                        "parameterDefinitions": [
                            {"name": "Foo", "type": "INT", "maxValue": 50},
                            {"name": "Bar", "type": "STRING", "minLength": 1},
                        ],
                        "steps": [BASIC_JOB_TEMPLATE_STEP_2023_09],
                    },
                ),
                None,  # No environments
                [
                    parse_model(
                        model=JobIntParameterDefinition,
                        obj={"name": "Foo", "type": "INT", "maxValue": 50},
                    ),
                    parse_model(
                        model=JobStringParameterDefinition,
                        obj={"name": "Bar", "type": "STRING", "minLength": 1},
                    ),
                ],
                id="only job template",
            ),
            pytest.param(
                None,  # No job template
                [
                    parse_model(
                        model=EnvironmentTemplate,
                        obj={
                            "specificationVersion": "environment-2023-09",
                            "parameterDefinitions": [
                                {"name": "Foo", "type": "INT", "minValue": 1},
                                {"name": "Bar", "type": "STRING", "minLength": 5},
                            ],
                            "environment": {
                                "name": "Env1",
                                **BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09,
                            },
                        },
                    ),
                    parse_model(
                        model=EnvironmentTemplate,
                        obj={
                            "specificationVersion": "environment-2023-09",
                            "parameterDefinitions": [
                                {"name": "Foo", "type": "INT", "maxValue": 10},
                                {"name": "Bar", "type": "STRING", "maxLength": 50},
                            ],
                            "environment": {
                                "name": "Env2",
                                **BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09,
                            },
                        },
                    ),
                ],
                [
                    parse_model(
                        model=JobIntParameterDefinition,
                        obj={"name": "Foo", "type": "INT", "minValue": 1, "maxValue": 10},
                    ),
                    parse_model(
                        model=JobStringParameterDefinition,
                        obj={"name": "Bar", "type": "STRING", "minLength": 5, "maxLength": 50},
                    ),
                ],
                id="merging two environments",
            ),
            pytest.param(
                parse_model(
                    model=JobTemplate,
                    obj={
                        "specificationVersion": "jobtemplate-2023-09",
                        "name": "Job",
                        "parameterDefinitions": [
                            {"name": "Foo", "type": "INT", "minValue": 5, "maxValue": 10},
                            {
                                "name": "Bar",
                                "type": "STRING",
                                "minLength": 20,
                                "maxLength": 30,
                                "default": "b" * 25,
                            },
                        ],
                        "steps": [BASIC_JOB_TEMPLATE_STEP_2023_09],
                    },
                ),
                [
                    parse_model(
                        model=EnvironmentTemplate,
                        obj={
                            "specificationVersion": "environment-2023-09",
                            "parameterDefinitions": [
                                {"name": "Foo", "type": "INT", "minValue": 1, "default": 8},
                                {"name": "Bar", "type": "STRING", "minLength": 5},
                            ],
                            "environment": {
                                "name": "Env1",
                                **BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09,
                            },
                        },
                    ),
                    parse_model(
                        model=EnvironmentTemplate,
                        obj={
                            "specificationVersion": "environment-2023-09",
                            "parameterDefinitions": [
                                {"name": "Foo", "type": "INT", "maxValue": 20},
                                {
                                    "name": "Bar",
                                    "type": "STRING",
                                    "maxLength": 50,
                                    "default": "a" * 40,
                                },
                            ],
                            "environment": {
                                "name": "Env2",
                                **BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09,
                            },
                        },
                    ),
                ],
                [
                    parse_model(
                        model=JobIntParameterDefinition,
                        obj={
                            "name": "Foo",
                            "type": "INT",
                            "minValue": 5,
                            "maxValue": 10,
                            "default": 8,
                        },
                    ),
                    parse_model(
                        model=JobStringParameterDefinition,
                        obj={
                            "name": "Bar",
                            "type": "STRING",
                            "minLength": 20,
                            "maxLength": 30,
                            "default": "b" * 25,
                        },
                    ),
                ],
                id="merging environments and job template in correct order",
            ),
        ],
    )
    def test_success(
        self,
        given_job_template: Optional[JobTemplate],
        given_envs: Optional[list[EnvironmentTemplate]],
        expected: list[JobParameterDefinition],
    ) -> None:
        # WHEN
        result = merge_job_parameter_definitions(
            job_template=given_job_template, environment_templates=given_envs
        )

        # THEN
        # note: convert to sets in the compare to be order-agnostic
        assert set(result) == set(expected)

    @pytest.mark.parametrize(
        "given_job_template, given_envs, expected",
        [
            pytest.param(
                parse_model(
                    model=JobTemplate,
                    obj={
                        "specificationVersion": "jobtemplate-2023-09",
                        "name": "Job",
                        "parameterDefinitions": [
                            # Only Bar is in conflict
                            {"name": "Foo", "type": "INT", "minValue": 5},
                            {"name": "Bar", "type": "STRING", "minLength": 5, "maxLength": 10},
                        ],
                        "steps": [BASIC_JOB_TEMPLATE_STEP_2023_09],
                    },
                ),
                [
                    parse_model(
                        model=EnvironmentTemplate,
                        obj={
                            "specificationVersion": "environment-2023-09",
                            "parameterDefinitions": [
                                {"name": "Foo", "type": "INT", "minValue": 10},
                            ],
                            "environment": {
                                "name": "Env1",
                                **BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09,
                            },
                        },
                    ),
                    parse_model(
                        model=EnvironmentTemplate,
                        obj={
                            "specificationVersion": "environment-2023-09",
                            "parameterDefinitions": [
                                {"name": "Foo", "type": "INT", "minValue": 5},
                                {"name": "Bar", "type": "STRING", "minLength": 20},
                            ],
                            "environment": {
                                "name": "Env2",
                                **BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09,
                            },
                        },
                    ),
                ],
                "The definitions for job parameter 'Bar' are in conflict:\n\tMerged constraint minLength (20) <= maxLength (10) is not satisfyable.",
                id="two defs conflict",
            ),
        ],
    )
    def test_not_compatible(
        self,
        given_job_template: Optional[JobTemplate],
        given_envs: Optional[list[EnvironmentTemplate]],
        expected: str,
    ):
        # WHEN
        with pytest.raises(CompatibilityError) as excinfo:
            merge_job_parameter_definitions(
                job_template=given_job_template, environment_templates=given_envs
            )

        # THEN
        assert str(excinfo.value) == expected


_EMPTY_ALLOWED_VALUES_INTERSECTION = "The intersection of all allowedValues is empty. There are no values that can satisfy all constraints."

# For each parameter type with allowedValues: (definition model, type name, value lists).
# The value lists are ordered so that the first two have no values in common, and every
# later list overlaps one of them.
_ALLOWED_VALUES_TYPES: list[tuple[Any, str, list[list[Any]]]] = [
    (JobIntParameterDefinition, "INT", [[1, 2], [3], [2, 3], [3]]),
    (JobFloatParameterDefinition, "FLOAT", [["1.5", "2.5"], ["3.5"], ["2.5", "3.5"], ["3.5"]]),
    (JobStringParameterDefinition, "STRING", [["a", "b"], ["c"], ["b", "c"], ["c"]]),
    (JobPathParameterDefinition, "PATH", [["/a", "/b"], ["/c"], ["/b", "/c"], ["/c"]]),
]


def _sourced_allowed_values(
    model: Any, param_type: str, value_lists: list[Optional[list[Any]]]
) -> list[SourcedParamDefinition]:
    sourced = list[SourcedParamDefinition]()
    for i, values in enumerate(value_lists):
        obj: dict[str, Any] = {"name": "foo", "type": param_type}
        if values is not None:
            obj["allowedValues"] = values
        source = "JobTemplate" if i == len(value_lists) - 1 else f"Env{i}"
        sourced.append(
            SourcedParamDefinition(source=source, definition=parse_model(model=model, obj=obj))
        )
    return sourced


class TestMergeAllowedValuesManyDefinitions_v2023_09:
    """The running intersection of allowedValues stays empty once it is empty, however many
    definitions follow it."""

    @pytest.mark.parametrize(
        "model, param_type, value_lists",
        [pytest.param(*t, id=t[1]) for t in _ALLOWED_VALUES_TYPES],
    )
    @pytest.mark.parametrize("count", [3, 4])
    def test_empty_intersection_is_not_forgotten(
        self, model: Any, param_type: str, value_lists: list[list[Any]], count: int
    ) -> None:
        # GIVEN
        given = _sourced_allowed_values(model, param_type, list(value_lists[:count]))

        # WHEN
        with pytest.raises(CompatibilityError) as excinfo:
            merge_job_parameter_definitions_for_one(given)

        # THEN
        assert str(excinfo.value) == _EMPTY_ALLOWED_VALUES_INTERSECTION

    @pytest.mark.parametrize(
        "model, param_type, value_lists",
        [pytest.param(*t, id=t[1]) for t in _ALLOWED_VALUES_TYPES],
    )
    def test_empty_intersection_then_unconstrained(
        self, model: Any, param_type: str, value_lists: list[list[Any]]
    ) -> None:
        # GIVEN: a definition with no allowedValues after the intersection is empty.
        given = _sourced_allowed_values(model, param_type, [value_lists[0], value_lists[1], None])

        # WHEN
        with pytest.raises(CompatibilityError) as excinfo:
            merge_job_parameter_definitions_for_one(given)

        # THEN
        assert str(excinfo.value) == _EMPTY_ALLOWED_VALUES_INTERSECTION

    @pytest.mark.parametrize(
        "model, param_type, value_lists, expected",
        [
            pytest.param(
                JobIntParameterDefinition,
                "INT",
                [[10, 20, 30, 40], [20, 30, 40], None, [30, 40, 50]],
                [30, 40],
                id="INT",
            ),
            pytest.param(
                JobFloatParameterDefinition,
                "FLOAT",
                [["1.5", "2.5", "3.5"], None, ["2.5", "3.5"], ["3.5", "4.5"]],
                ["3.5"],
                id="FLOAT",
            ),
            pytest.param(
                JobStringParameterDefinition,
                "STRING",
                [["a", "b", "c", "d"], ["b", "c", "d"], ["c", "d", "e"], None],
                ["c", "d"],
                id="STRING",
            ),
            pytest.param(
                JobPathParameterDefinition,
                "PATH",
                [None, ["/a", "/b", "/c"], ["/b", "/c"], ["/c", "/d"]],
                ["/c"],
                id="PATH",
            ),
        ],
    )
    def test_nonempty_intersection(
        self,
        model: Any,
        param_type: str,
        value_lists: list[Optional[list[Any]]],
        expected: list[Any],
    ) -> None:
        # GIVEN
        given = _sourced_allowed_values(model, param_type, value_lists)

        # WHEN
        result = merge_job_parameter_definitions_for_one(given)

        # THEN
        assert result == parse_model(
            model=model, obj={"name": "foo", "type": param_type, "allowedValues": expected}
        )

    @pytest.mark.parametrize(
        "param_type, value_lists",
        [pytest.param(t[1], t[2], id=t[1]) for t in _ALLOWED_VALUES_TYPES],
    )
    @pytest.mark.parametrize("count", [3, 4])
    def test_templates_empty_intersection(
        self, param_type: str, value_lists: list[list[Any]], count: int
    ) -> None:
        # GIVEN: environment templates followed by the job template, as a job submission merges them.
        envs = [
            parse_model(
                model=EnvironmentTemplate,
                obj={
                    "specificationVersion": "environment-2023-09",
                    "parameterDefinitions": [
                        {"name": "Foo", "type": param_type, "allowedValues": values}
                    ],
                    "environment": {"name": f"Env{i}", **BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09},
                },
            )
            for i, values in enumerate(value_lists[: count - 1])
        ]
        job_template = parse_model(
            model=JobTemplate,
            obj={
                "specificationVersion": "jobtemplate-2023-09",
                "name": "Job",
                "parameterDefinitions": [
                    {"name": "Foo", "type": param_type, "allowedValues": value_lists[count - 1]}
                ],
                "steps": [BASIC_JOB_TEMPLATE_STEP_2023_09],
            },
        )

        # WHEN
        with pytest.raises(CompatibilityError) as excinfo:
            merge_job_parameter_definitions(job_template=job_template, environment_templates=envs)

        # THEN
        assert (
            str(excinfo.value)
            == "The definitions for job parameter 'Foo' are in conflict:\n\t"
            + _EMPTY_ALLOWED_VALUES_INTERSECTION
        )

    @pytest.mark.parametrize(
        "param_type, value_lists, value",
        [pytest.param(t[1], t[2], t[2][1][0], id=t[1]) for t in _ALLOWED_VALUES_TYPES],
    )
    @pytest.mark.parametrize("count", [3, 4])
    def test_preprocess_refuses_value(
        self, param_type: str, value_lists: list[list[Any]], value: Any, count: int
    ) -> None:
        # GIVEN: a value the later definitions allow, but the first definition does not.
        envs = [
            decode_environment_template(
                template={
                    "specificationVersion": "environment-2023-09",
                    "parameterDefinitions": [
                        {"name": "Foo", "type": param_type, "allowedValues": values}
                    ],
                    "environment": {"name": f"Env{i}", **BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09},
                },
            )
            for i, values in enumerate(value_lists[: count - 1])
        ]
        job_template = decode_job_template(
            template={
                "specificationVersion": "jobtemplate-2023-09",
                "name": "Job",
                "parameterDefinitions": [
                    {"name": "Foo", "type": param_type, "allowedValues": value_lists[count - 1]}
                ],
                "steps": [BASIC_JOB_TEMPLATE_STEP_2023_09],
            },
        )

        # WHEN
        with pytest.raises(ValueError) as excinfo:
            preprocess_job_parameters(
                job_template=job_template,
                environment_templates=envs,
                job_parameter_values={"Foo": str(value)},
                job_template_dir=Path("/tmp"),
                current_working_dir=Path("/tmp"),
            )

        # THEN
        assert (
            str(excinfo.value)
            == "The definitions for job parameter 'Foo' are in conflict:\n\t"
            + _EMPTY_ALLOWED_VALUES_INTERSECTION
        )
