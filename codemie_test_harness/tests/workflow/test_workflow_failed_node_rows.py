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

"""Execution-state rows of a workflow run when a node fails.

A node that fails must leave exactly one FAILED row, and the nodes that ran before it must
keep their SUCCEEDED rows. Every row assertion reads the full, unfiltered row list.
"""

import pytest
from hamcrest import (
    assert_that,
    contains_inanyorder,
    contains_string,
    equal_to,
    has_item,
)
from codemie_sdk.models.workflow import ExecutionStatus
from codemie_sdk.models.workflow_state import WorkflowExecutionStatusEnum

from codemie_test_harness.tests.test_data.workflow_failed_node_test_data import (
    ITERATOR_STATE,
    PRODUCE_STATE,
    SUMMARIZE_STATE,
    SUMMARY_FIELD,
    iterator_missing_key_workflow,
    repro_workflow,
)
from codemie_test_harness.tests.test_data.workflow_runtime_contract_test_data import (
    text_input,
)

FAILED = WorkflowExecutionStatusEnum.FAILED
SUCCEEDED = WorkflowExecutionStatusEnum.SUCCEEDED

EXECUTION_ERROR_ROW = "Execution error"

RED = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "Known defect: a failing node leaves more than one FAILED row, or a row named "
        "other than the failing node. Strict: XPASS fails the run once the product is fixed."
    ),
)


# @case workflow-failed-node-rows_TC_001
@RED
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.api
def test_failed_node_leaves_single_failed_row_with_earlier_node_succeeded(
    workflow_utils, yaml_workflow
):
    workflow = yaml_workflow(repro_workflow())

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(
        execution.status,
        equal_to(ExecutionStatus.FAILED),
        "The run fails: the second node misses its required output field",
    )
    rows = workflow_utils.get_all_state_rows(workflow.id, execution_id)
    failed_outputs = [
        workflow_utils.get_state_row_output(workflow.id, execution_id, row.id)
        for row in rows
        if row.status == FAILED
    ]
    assert_that(
        failed_outputs,
        has_item(contains_string(f"Required field missing: {SUMMARY_FIELD}")),
        "The failed row records why the node failed",
    )
    workflow_utils.assert_failed_rows(rows, [SUMMARIZE_STATE])
    assert_that(
        [(row.name, row.status) for row in rows],
        contains_inanyorder(
            (PRODUCE_STATE, SUCCEEDED),
            (SUMMARIZE_STATE, FAILED),
        ),
        "The run has one SUCCEEDED row for the first node, one FAILED row for the failing node, nothing else",
    )


# @case workflow-failed-node-rows_TC_002
@RED
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.api
def test_edge_routing_failure_records_one_execution_error_row(
    workflow_utils, yaml_workflow
):
    workflow = yaml_workflow(iterator_missing_key_workflow())

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(
        execution.status,
        equal_to(ExecutionStatus.FAILED),
        "The run fails: the transition iterates over a key the node did not write",
    )
    rows = workflow_utils.get_all_state_rows(workflow.id, execution_id)
    workflow_utils.assert_failed_rows(rows, [EXECUTION_ERROR_ROW])
    assert_that(
        [(row.name, row.status) for row in rows],
        contains_inanyorder(
            (ITERATOR_STATE, SUCCEEDED),
            (EXECUTION_ERROR_ROW, FAILED),
        ),
        "The source node stays SUCCEEDED and the routing failure adds one FAILED execution error row",
    )
