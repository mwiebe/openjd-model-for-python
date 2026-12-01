# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Which symbol table ``Session`` resolves an environment against when it is
given none (openjd-rs#632): the environment's own, which ``create_job`` sets,
so a Job Environment can use ``Job.Name``. ``exit_environment`` uses the table
the environment was entered with."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from openjd._openjd_rs import ActionState, Session, SessionState
from openjd.model._v1 import create_job, decode_job_template


def _write(name: str, text: str) -> dict:
    return {
        "command": sys.executable,
        "args": [
            "-c",
            "import sys; open(sys.argv[1], 'w').write(sys.argv[2])",
            "{{Session.WorkingDirectory}}/" + name,
            text,
        ],
    }


def _settle(session: Session) -> None:
    deadline = time.monotonic() + 30
    while session.state == SessionState.RUNNING and time.monotonic() < deadline:
        time.sleep(0.05)
    assert session.state != SessionState.RUNNING, "action did not finish within 30s"


def test_a_job_environment_resolves_against_its_own_table(tmp_path: Path) -> None:
    template = {
        "specificationVersion": "jobtemplate-2023-09",
        "extensions": ["EXPR"],
        "name": "MyJob",
        "jobEnvironments": [
            {
                "name": "E",
                "variables": {"V": "{{Job.Name}}"},
                "script": {
                    "actions": {
                        "onEnter": _write("enter.txt", "{{Job.Name}}"),
                        "onExit": _write("exit.txt", "{{Job.Name}}"),
                    }
                },
            }
        ],
        "steps": [{"name": "S", "script": {"actions": {"onRun": {"command": "echo"}}}}],
    }
    job = create_job(
        job_template=decode_job_template(template=template, supported_extensions=["EXPR"]),
        job_parameter_values={},
    )
    session = Session(session_id="s", job_parameter_values={}, session_root_directory=str(tmp_path))
    try:
        assert job.jobEnvironments is not None
        identifier = session.enter_environment(environment=job.jobEnvironments[0])
        _settle(session)
        status = session.action_status
        assert status is not None
        assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)
        working_directory = Path(session.working_directory)
        assert (working_directory / "enter.txt").read_text() == "MyJob"

        session.exit_environment(identifier=identifier)
        _settle(session)
        status = session.action_status
        assert status is not None
        assert (status.state, status.fail_message) == (ActionState.SUCCESS, None)
        assert (working_directory / "exit.txt").read_text() == "MyJob"
    finally:
        session.cleanup()
