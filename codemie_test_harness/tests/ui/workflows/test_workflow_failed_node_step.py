# Copyright 2026 EPAM Systems, Inc. (“EPAM”)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""A node that fails shows one Failed step in the workflow execution view.

The run is started from the UI. The workflow is built from Transform nodes, so the failure
does not depend on an LLM.
"""

import pytest
from codemie_sdk.models.workflow import ExecutionStatus

from codemie_test_harness.tests.test_data.workflow_failed_node_test_data import (
    SUMMARIZE_STATE,
    SUMMARY_FIELD,
    repro_workflow_yaml,
)

RED = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="A failed node is shown as more than one Failed step, one of them named "
    "differently from the node.",
)


@RED
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_failed_node_shows_single_failed_step(ui_run):
    # @case workflow-failed-node-rows_TC_003
    """A node fails on a missing required field: its step is the only one shown as Failed
    and its result holds the reason."""
    run = ui_run(repro_workflow_yaml(), ExecutionStatus.FAILED)
    executions_page = run.executions_page

    executions_page.click_execution_step(SUMMARIZE_STATE)
    executions_page.should_have_step_result_containing(
        f"Required field missing: {SUMMARY_FIELD}"
    )
    executions_page.findings.should_have_exactly_one_failed_step(SUMMARIZE_STATE)
