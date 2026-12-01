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
    JobBoolParameterDefinition,
    JobListBoolParameterDefinition,
    JobListFloatParameterDefinition,
    JobListIntParameterDefinition,
    JobListListIntParameterDefinition,
    JobListPathParameterDefinition,
    JobListStringParameterDefinition,
    JobRangeExprParameterDefinition,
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
                job_template_dir=Path.cwd(),
                current_working_dir=Path.cwd(),
            )

        # THEN
        assert (
            str(excinfo.value)
            == "The definitions for job parameter 'Foo' are in conflict:\n\t"
            + _EMPTY_ALLOWED_VALUES_INTERSECTION
        )


# ---- EXPR extension types: BOOL, RANGE_EXPR and LIST[*] ----

_EXPR_MODELS: dict[str, Any] = {
    "BOOL": JobBoolParameterDefinition,
    "RANGE_EXPR": JobRangeExprParameterDefinition,
    "LIST[STRING]": JobListStringParameterDefinition,
    "LIST[PATH]": JobListPathParameterDefinition,
    "LIST[INT]": JobListIntParameterDefinition,
    "LIST[FLOAT]": JobListFloatParameterDefinition,
    "LIST[BOOL]": JobListBoolParameterDefinition,
    "LIST[LIST[INT]]": JobListListIntParameterDefinition,
}

_LIST_AND_RANGE_TYPES = [t for t in _EXPR_MODELS if t != "BOOL"]


def _expr_definition(param_type: str, props: dict[str, Any]) -> JobParameterDefinition:
    return parse_model(
        model=_EXPR_MODELS[param_type],
        obj={"name": "Foo", "type": param_type, **props},
        supported_extensions=["EXPR"],
    )


def _sourced_expr(
    param_type: str, props_list: list[dict[str, Any]]
) -> list[SourcedParamDefinition]:
    return [
        SourcedParamDefinition(
            source="JobTemplate" if i == len(props_list) - 1 else f"Env{i}",
            definition=_expr_definition(param_type, props),
        )
        for i, props in enumerate(props_list)
    ]


def _expr_templates(
    param_type: str, props_list: list[dict[str, Any]]
) -> tuple[JobTemplate, list[EnvironmentTemplate]]:
    """One environment template per definition but the last, which is the job template's."""
    envs = [
        decode_environment_template(
            template={
                "specificationVersion": "environment-2023-09",
                "extensions": ["EXPR"],
                "parameterDefinitions": [{"name": "Foo", "type": param_type, **props}],
                "environment": {"name": f"Env{i}", **BASIC_ENVIRONMENT_TEMPLATE_ACTION_2023_09},
            },
            supported_extensions=["EXPR"],
        )
        for i, props in enumerate(props_list[:-1])
    ]
    job_template = decode_job_template(
        template={
            "specificationVersion": "jobtemplate-2023-09",
            "extensions": ["EXPR"],
            "name": "Job",
            "parameterDefinitions": [{"name": "Foo", "type": param_type, **props_list[-1]}],
            "steps": [BASIC_JOB_TEMPLATE_STEP_2023_09],
        },
        supported_extensions=["EXPR"],
    )
    return job_template, envs


def _preprocess_expr(
    param_type: str, props_list: list[dict[str, Any]], value: Optional[str]
) -> dict[str, Any]:
    job_template, envs = _expr_templates(param_type, props_list)
    return preprocess_job_parameters(
        job_template=job_template,
        environment_templates=envs,
        job_parameter_values={} if value is None else {"Foo": value},
        job_template_dir=Path.cwd(),
        current_working_dir=Path.cwd(),
    )


def _conflict(message: str) -> str:
    return f"The definitions for job parameter 'Foo' are in conflict:\n\t{message}"


class TestMergeExprParameters_v2023_09:
    """Template Schemas 1.2.1 for the EXPR parameter types: lengths and item bounds narrow,
    item.allowedValues lists are intersected, and the last default must satisfy the result."""

    @pytest.mark.parametrize(
        "param_type, given, expected",
        [
            pytest.param(
                "LIST[STRING]",
                [
                    {
                        "minLength": 1,
                        "maxLength": 5,
                        "item": {"minLength": 1, "maxLength": 9, "allowedValues": ["a", "b", "c"]},
                    },
                    {"minLength": 2, "item": {"maxLength": 4, "allowedValues": ["d", "c", "b"]}},
                ],
                {
                    "minLength": 2,
                    "maxLength": 5,
                    "item": {"minLength": 1, "maxLength": 4, "allowedValues": ["b", "c"]},
                },
                id="LIST[STRING]",
            ),
            pytest.param(
                "LIST[PATH]",
                [
                    {"objectType": "FILE", "dataFlow": "IN", "item": {"maxLength": 9}},
                    {"dataFlow": "OUT", "maxLength": 3, "item": {"minLength": 2, "maxLength": 20}},
                ],
                {
                    "objectType": "FILE",
                    "dataFlow": "OUT",
                    "maxLength": 3,
                    "item": {"minLength": 2, "maxLength": 9},
                },
                id="LIST[PATH]",
            ),
            pytest.param(
                "LIST[INT]",
                [
                    {"item": {"minValue": 0, "maxValue": 100, "allowedValues": [1, 2, 3, 50]}},
                    {"maxLength": 4, "item": {"minValue": -5, "maxValue": 60}},
                    {"minLength": 1, "item": {"minValue": 2, "allowedValues": [2, 3, 50, 70]}},
                ],
                {
                    "minLength": 1,
                    "maxLength": 4,
                    "item": {"minValue": 2, "maxValue": 60, "allowedValues": [2, 3, 50]},
                },
                id="LIST[INT]",
            ),
            pytest.param(
                "LIST[FLOAT]",
                [
                    {"item": {"minValue": "0.5", "allowedValues": ["0.5", "1.5", "2.5"]}},
                    {
                        "item": {
                            "minValue": "0.25",
                            "maxValue": "2",
                            "allowedValues": ["2.5", "1.50"],
                        }
                    },
                ],
                {"item": {"minValue": "0.5", "maxValue": "2", "allowedValues": ["1.5", "2.5"]}},
                id="LIST[FLOAT]",
            ),
            pytest.param(
                "LIST[BOOL]",
                [{"minLength": 1, "maxLength": 9}, {"maxLength": 3}],
                {"minLength": 1, "maxLength": 3},
                id="LIST[BOOL]",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [
                    {"item": {"minLength": 1, "item": {"minValue": 0, "allowedValues": [0, 1, 9]}}},
                    {"maxLength": 2, "item": {"maxLength": 2, "item": {"maxValue": 9}}},
                    {"item": {"minLength": 0, "item": {"allowedValues": [9, 1, 7]}}},
                ],
                {
                    "maxLength": 2,
                    "item": {
                        "minLength": 1,
                        "maxLength": 2,
                        "item": {"minValue": 0, "maxValue": 9, "allowedValues": [1, 9]},
                    },
                },
                id="LIST[LIST[INT]]",
            ),
            pytest.param(
                "LIST[INT]",
                [{"item": {"maxValue": 5}}, {}],
                {"item": {"maxValue": 5}},
                id="item from an earlier definition only",
            ),
            pytest.param(
                "RANGE_EXPR",
                [{"minLength": 2, "maxLength": 20}, {"minLength": 1, "maxLength": 10}],
                {"minLength": 2, "maxLength": 10},
                id="RANGE_EXPR",
            ),
            pytest.param(
                "BOOL",
                [{"default": True}, {"default": False}, {}],
                {"default": False},
                id="BOOL",
            ),
        ],
    )
    def test_merge_for_one(
        self, param_type: str, given: list[dict[str, Any]], expected: dict[str, Any]
    ) -> None:
        # WHEN
        result = merge_job_parameter_definitions_for_one(_sourced_expr(param_type, given))

        # THEN
        assert result == _expr_definition(param_type, expected)

    def test_merge_for_one_keeps_the_last_description_and_user_interface(self) -> None:
        # GIVEN
        given = _sourced_expr(
            "LIST[INT]",
            [
                {"description": "env", "userInterface": {"label": "Env"}, "minLength": 2},
                {"description": "job", "userInterface": {"label": "Job", "control": "HIDDEN"}},
            ],
        )

        # WHEN
        result = merge_job_parameter_definitions_for_one(given)

        # THEN
        assert result == _expr_definition(
            "LIST[INT]",
            {
                "description": "job",
                "userInterface": {"label": "Job", "control": "HIDDEN"},
                "minLength": 2,
            },
        )

    @pytest.mark.parametrize("param_type", _LIST_AND_RANGE_TYPES)
    def test_length_conflict(self, param_type: str) -> None:
        # GIVEN: each definition alone is satisfiable, but no length satisfies both.
        given = _sourced_expr(param_type, [{"minLength": 3}, {"maxLength": 2}])

        # WHEN
        with pytest.raises(CompatibilityError) as excinfo:
            merge_job_parameter_definitions_for_one(given)

        # THEN
        assert (
            str(excinfo.value)
            == "Merged constraint minLength (3) <= maxLength (2) is not satisfyable."
        )

    @pytest.mark.parametrize("param_type", _LIST_AND_RANGE_TYPES)
    def test_length_conflict_refuses_job_creation(self, param_type: str) -> None:
        # GIVEN
        value = "1-3" if param_type == "RANGE_EXPR" else "[]"

        # WHEN
        with pytest.raises(ValueError) as excinfo:
            _preprocess_expr(param_type, [{"minLength": 3}, {"maxLength": 2}], value)

        # THEN
        assert str(excinfo.value) == _conflict(
            "Merged constraint minLength (3) <= maxLength (2) is not satisfyable."
        )

    @pytest.mark.parametrize("param_type", _LIST_AND_RANGE_TYPES)
    def test_one_definition_length_conflict_refuses_job_creation(self, param_type: str) -> None:
        # GIVEN: a definition that template validation accepts, though no length satisfies it.
        value = "1-3" if param_type == "RANGE_EXPR" else "[]"

        # WHEN
        with pytest.raises(ValueError) as excinfo:
            _preprocess_expr(param_type, [{"minLength": 3, "maxLength": 2}], value)

        # THEN
        assert str(excinfo.value) == _conflict(
            "Merged constraint minLength (3) <= maxLength (2) is not satisfyable."
        )

    @pytest.mark.parametrize(
        "param_type, given, value, expected",
        [
            pytest.param(
                "LIST[INT]",
                [{"minLength": 3}, {}],
                "[1, 2]",
                "Parameter Foo: list length 2 is below minLength 3.",
                id="minLength",
            ),
            pytest.param(
                "LIST[STRING]",
                [{"maxLength": 2}, {"maxLength": 5}],
                '["a", "b", "c"]',
                "Parameter Foo: list length 3 exceeds maxLength 2.",
                id="maxLength",
            ),
            pytest.param(
                "LIST[BOOL]",
                [{"minLength": 2}, {}],
                "[true]",
                "Parameter Foo: list length 1 is below minLength 2.",
                id="LIST[BOOL] minLength",
            ),
            pytest.param(
                "LIST[INT]",
                [{"item": {"minValue": 10}}, {}],
                "[10, 5]",
                "Parameter Foo: item 5 is below item.minValue 10.",
                id="LIST[INT] item.minValue",
            ),
            pytest.param(
                "LIST[INT]",
                [{"item": {"maxValue": 10}}, {"item": {"maxValue": 100}}],
                "[50]",
                "Parameter Foo: item 50 is above item.maxValue 10.",
                id="LIST[INT] item.maxValue",
            ),
            pytest.param(
                "LIST[INT]",
                [{"item": {"minValue": 0}}, {"item": {"minValue": 5}}, {"item": {"minValue": 1}}],
                "[3]",
                "Parameter Foo: item 3 is below item.minValue 5.",
                id="LIST[INT] later wider item.minValue",
            ),
            pytest.param(
                "LIST[INT]",
                [{"item": {"allowedValues": [1, 2, 3]}}, {"item": {"allowedValues": [2, 3, 4]}}],
                "[4]",
                "Parameter Foo: item 4 is not in item.allowedValues.",
                id="LIST[INT] item.allowedValues",
            ),
            pytest.param(
                "LIST[FLOAT]",
                [{"item": {"minValue": "1.5"}}, {}],
                "[1.25]",
                "Parameter Foo: item 1.25 is below item.minValue 1.5.",
                id="LIST[FLOAT] item.minValue",
            ),
            pytest.param(
                "LIST[FLOAT]",
                [{"item": {"maxValue": "2.5"}}, {"item": {"maxValue": "10.5"}}],
                "[3.5]",
                "Parameter Foo: item 3.5 is above item.maxValue 2.5.",
                id="LIST[FLOAT] item.maxValue",
            ),
            pytest.param(
                "LIST[FLOAT]",
                [
                    {"item": {"allowedValues": ["0.5", "1.5"]}},
                    {"item": {"allowedValues": ["1.5", "2.5"]}},
                ],
                "[2.5]",
                "Parameter Foo: item 2.5 is not in item.allowedValues.",
                id="LIST[FLOAT] item.allowedValues",
            ),
            pytest.param(
                "LIST[STRING]",
                [{"item": {"minLength": 3}}, {}],
                '["abc", "ab"]',
                "Parameter Foo: item 'ab' is shorter than item.minLength 3.",
                id="LIST[STRING] item.minLength",
            ),
            pytest.param(
                "LIST[STRING]",
                [{"item": {"maxLength": 2}}, {"item": {"maxLength": 5}}],
                '["abc"]',
                "Parameter Foo: item 'abc' is longer than item.maxLength 2.",
                id="LIST[STRING] item.maxLength",
            ),
            pytest.param(
                "LIST[STRING]",
                [{"item": {"allowedValues": ["a", "b"]}}, {"item": {"allowedValues": ["b", "c"]}}],
                '["c"]',
                "Parameter Foo: item 'c' is not in item.allowedValues.",
                id="LIST[STRING] item.allowedValues",
            ),
            pytest.param(
                "LIST[PATH]",
                [{"item": {"maxLength": 1}}, {}],
                '["ab"]',
                "Parameter Foo: item 'ab' is longer than item.maxLength 1.",
                id="LIST[PATH] item.maxLength",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [{"item": {"minLength": 2}}, {}],
                "[[1, 2], [3]]",
                "Parameter Foo: list length 1 is below minLength 2.",
                id="LIST[LIST[INT]] item.minLength",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [{"item": {"maxLength": 1}}, {"item": {"maxLength": 3}}],
                "[[1, 2]]",
                "Parameter Foo: list length 2 exceeds maxLength 1.",
                id="LIST[LIST[INT]] item.maxLength",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [{"item": {"item": {"minValue": 0}}}, {}],
                "[[-1]]",
                "Parameter Foo: item -1 is below item.minValue 0.",
                id="LIST[LIST[INT]] item.item.minValue",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [{"item": {"item": {"maxValue": 5}}}, {"item": {"item": {"maxValue": 10}}}],
                "[[7]]",
                "Parameter Foo: item 7 is above item.maxValue 5.",
                id="LIST[LIST[INT]] item.item.maxValue",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [
                    {"item": {"item": {"allowedValues": [1, 2]}}},
                    {"item": {"item": {"allowedValues": [2, 3]}}},
                ],
                "[[3]]",
                "Parameter Foo: item 3 is not in item.allowedValues.",
                id="LIST[LIST[INT]] item.item.allowedValues",
            ),
        ],
    )
    def test_preprocess_refuses_value(
        self, param_type: str, given: list[dict[str, Any]], value: str, expected: str
    ) -> None:
        # GIVEN: the job template alone accepts the value; an earlier definition refuses it.
        # WHEN
        with pytest.raises(ValueError) as excinfo:
            _preprocess_expr(param_type, given, value)

        # THEN
        assert str(excinfo.value) == expected

    @pytest.mark.parametrize(
        "param_type, given, value, expected",
        [
            pytest.param(
                "LIST[INT]",
                [
                    {"minLength": 1, "item": {"minValue": 0, "allowedValues": [1, 2, 50]}},
                    {"maxLength": 2, "item": {"maxValue": 60, "allowedValues": [2, 50, 70]}},
                ],
                "[2, 50]",
                [2, 50],
                id="LIST[INT]",
            ),
            pytest.param(
                "LIST[FLOAT]",
                [{"item": {"minValue": "0.5"}}, {"item": {"maxValue": "2.5"}}],
                "[0.5, 2.5]",
                [0.5, 2.5],
                id="LIST[FLOAT]",
            ),
            pytest.param(
                "LIST[STRING]",
                [
                    {"item": {"minLength": 1, "allowedValues": ["ab", "cd"]}},
                    {"item": {"maxLength": 2, "allowedValues": ["cd", "ef"]}},
                ],
                '["cd"]',
                ["cd"],
                id="LIST[STRING]",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [
                    {"item": {"minLength": 1, "item": {"minValue": 0}}},
                    {"maxLength": 2, "item": {"maxLength": 2, "item": {"allowedValues": [0, 9]}}},
                ],
                "[[0, 9], [9]]",
                [[0, 9], [9]],
                id="LIST[LIST[INT]]",
            ),
            pytest.param(
                "LIST[BOOL]",
                [{"minLength": 1}, {"maxLength": 2}],
                "[true, false]",
                [True, False],
                id="LIST[BOOL]",
            ),
            pytest.param(
                "RANGE_EXPR",
                [{"minLength": 1}, {"maxLength": 10}],
                "1-3",
                "1-3",
                id="RANGE_EXPR",
            ),
        ],
    )
    def test_preprocess_accepts_value(
        self, param_type: str, given: list[dict[str, Any]], value: str, expected: Any
    ) -> None:
        # WHEN
        result = _preprocess_expr(param_type, given, value)

        # THEN
        assert list(result) == ["Foo"]
        assert result["Foo"].value == expected

    @pytest.mark.parametrize(
        "param_type, given, expected_item",
        [
            pytest.param(
                "LIST[INT]",
                [{"item": {"allowedValues": [1]}}, {"item": {"allowedValues": [2]}}],
                {"allowedValues": []},
                id="empty item.allowedValues intersection",
            ),
            pytest.param(
                "LIST[INT]",
                [{"item": {"minValue": 5}}, {"item": {"maxValue": 3}}],
                {"minValue": 5, "maxValue": 3},
                id="item.minValue above item.maxValue",
            ),
            pytest.param(
                "LIST[STRING]",
                [{"item": {"minLength": 5}}, {"item": {"maxLength": 3}}],
                {"minLength": 5, "maxLength": 3},
                id="item.minLength above item.maxLength",
            ),
            pytest.param(
                "LIST[INT]",
                [{"item": {"allowedValues": []}}, {"item": {"allowedValues": [1, 2]}}],
                {"allowedValues": []},
                id="item.allowedValues [] in one definition",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [{"item": {"minLength": 3}}, {"item": {"maxLength": 2}}],
                {"minLength": 3, "maxLength": 2},
                id="LIST[LIST[INT]] item.minLength above item.maxLength",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [{"item": {"item": {"minValue": 5}}}, {"item": {"item": {"maxValue": 3}}}],
                {"item": {"minValue": 5, "maxValue": 3}},
                id="item.item.minValue above item.item.maxValue",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [
                    {"item": {"item": {"allowedValues": [1]}}},
                    {"item": {"item": {"allowedValues": [2]}}},
                ],
                {"item": {"allowedValues": []}},
                id="empty item.item.allowedValues intersection",
            ),
        ],
    )
    def test_unsatisfiable_item_constraints_are_not_a_conflict(
        self, param_type: str, given: list[dict[str, Any]], expected_item: dict[str, Any]
    ) -> None:
        # GIVEN: item constraints no item satisfies. An empty list still satisfies them.
        # WHEN
        merged = merge_job_parameter_definitions_for_one(_sourced_expr(param_type, given))
        result = _preprocess_expr(param_type, given, "[]")

        # THEN
        assert merged == _expr_definition(param_type, {"item": expected_item})
        assert result["Foo"].value == []

    @pytest.mark.parametrize(
        "param_type, given, value, expected",
        [
            pytest.param(
                "LIST[INT]",
                [{"item": {"allowedValues": [1]}}, {"item": {"allowedValues": [2]}}],
                "[2]",
                "Parameter Foo: item 2 is not in item.allowedValues.",
                id="empty item.allowedValues intersection",
            ),
            pytest.param(
                "LIST[INT]",
                [{"item": {"minValue": 5}}, {"item": {"maxValue": 3}}],
                "[4]",
                "Parameter Foo: item 4 is below item.minValue 5.",
                id="item.minValue above item.maxValue",
            ),
            pytest.param(
                "LIST[STRING]",
                [{"item": {"minLength": 5}}, {"item": {"maxLength": 3}}],
                '["abcd"]',
                "Parameter Foo: item 'abcd' is shorter than item.minLength 5.",
                id="item.minLength above item.maxLength",
            ),
            pytest.param(
                "LIST[INT]",
                [{"item": {"allowedValues": []}}, {"item": {"allowedValues": [1, 2]}}],
                "[1]",
                "Parameter Foo: item 1 is not in item.allowedValues.",
                id="item.allowedValues [] in one definition",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [{"item": {"minLength": 3}}, {"item": {"maxLength": 2}}],
                "[[1, 2]]",
                "Parameter Foo: list length 2 is below minLength 3.",
                id="LIST[LIST[INT]] item.minLength above item.maxLength",
            ),
            pytest.param(
                "LIST[LIST[INT]]",
                [{"item": {"item": {"minValue": 5}}}, {"item": {"item": {"maxValue": 3}}}],
                "[[4]]",
                "Parameter Foo: item 4 is below item.minValue 5.",
                id="item.item.minValue above item.item.maxValue",
            ),
        ],
    )
    def test_unsatisfiable_item_constraints_refuse_every_item(
        self, param_type: str, given: list[dict[str, Any]], value: str, expected: str
    ) -> None:
        # WHEN
        with pytest.raises(ValueError) as excinfo:
            _preprocess_expr(param_type, given, value)

        # THEN
        assert str(excinfo.value) == expected

    @pytest.mark.parametrize(
        "given, value",
        [
            pytest.param(
                [{"item": {"maxValue": 5}}, {"default": [7]}], None, id="job default, no value"
            ),
            pytest.param(
                [{"item": {"maxValue": 5}}, {"default": [7]}], "[1]", id="job default, a value"
            ),
            pytest.param(
                [{"default": [7]}, {"item": {"maxValue": 5}}], None, id="environment default"
            ),
        ],
    )
    def test_merged_default_must_satisfy_merged_constraints(
        self, given: list[dict[str, Any]], value: Optional[str]
    ) -> None:
        # GIVEN: each definition's own default satisfies that definition.
        # WHEN
        with pytest.raises(ValueError) as excinfo:
            _preprocess_expr("LIST[INT]", given, value)

        # THEN
        assert str(excinfo.value) == _conflict("Parameter Foo: item 7 is above item.maxValue 5.")

    @pytest.mark.parametrize(
        "param_type, given, expected",
        [
            pytest.param(
                "LIST[BOOL]",
                [{"minLength": 2}, {"default": [True]}],
                "Parameter Foo: list length 1 is below minLength 2.",
                id="LIST[BOOL] minLength",
            ),
            pytest.param(
                "LIST[STRING]",
                [{"default": ["c"]}, {"item": {"allowedValues": ["a", "b"]}}],
                "Parameter Foo: item 'c' is not in item.allowedValues.",
                id="LIST[STRING] item.allowedValues",
            ),
        ],
    )
    def test_merged_default_must_satisfy_merged_constraints_of_other_types(
        self, param_type: str, given: list[dict[str, Any]], expected: str
    ) -> None:
        # WHEN
        with pytest.raises(ValueError) as excinfo:
            _preprocess_expr(param_type, given, None)

        # THEN
        assert str(excinfo.value) == _conflict(expected)

    @pytest.mark.parametrize(
        "param_type, given, expected",
        [
            pytest.param("BOOL", [{"default": True}, {}], True, id="BOOL"),
            pytest.param(
                "RANGE_EXPR", [{"default": "1-3"}, {"maxLength": 10}], "1-3", id="RANGE_EXPR"
            ),
            pytest.param(
                "LIST[BOOL]",
                [{"default": ["yes", 0]}, {"maxLength": 2}],
                [True, False],
                id="LIST[BOOL]",
            ),
        ],
    )
    def test_merged_default_from_an_environment(
        self, param_type: str, given: list[dict[str, Any]], expected: Any
    ) -> None:
        # WHEN
        result = _preprocess_expr(param_type, given, None)

        # THEN
        assert result["Foo"].value == expected

    def test_merged_default_is_the_last_default(self) -> None:
        # WHEN
        result = _preprocess_expr(
            "LIST[INT]", [{"default": [9]}, {"default": [1, 2]}, {"item": {"maxValue": 5}}], None
        )

        # THEN
        assert result["Foo"].value == [1, 2]

    def test_list_path_object_type_and_data_flow_may_differ(self) -> None:
        # GIVEN: Template Schemas 1.2.1 names an objectType / dataFlow conflict for PATH only.
        given = _sourced_expr(
            "LIST[PATH]",
            [{"objectType": "FILE", "dataFlow": "IN"}, {"objectType": "DIRECTORY"}],
        )

        # WHEN
        result = merge_job_parameter_definitions_for_one(given)

        # THEN
        assert result == _expr_definition(
            "LIST[PATH]", {"objectType": "DIRECTORY", "dataFlow": "IN"}
        )
