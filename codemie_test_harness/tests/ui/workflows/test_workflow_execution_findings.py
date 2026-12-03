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

"""Runtime contract findings in the workflow execution view.

Every run here is started from the UI (Run workflow, then Create): the execution view of a
run started through the API showed no node findings on the stand. The workflows are built
from Transform nodes with constant mappings, so the findings do not depend on an LLM.

- Finding cards above Input and Result, with Field / Expected / Actual and the mode badge.
- Finding counts on node rows, on a collapsed iterator row and on the canvas node.
- The run-level summary, its storage-cap line, and its selection of the first node.
- A strict node: the run fails with the contract reason and the findings are error-styled.
- The provenance line as stored, and its links to nodes that ran.
- No findings badge outside execution mode (editor, read-only view, version comparison).
"""

import logging

import pytest
from codemie_sdk.models.workflow import ExecutionStatus
from hamcrest import assert_that, is_

from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.pageobject.workflows import (
    EditWorkflowPage,
    WorkflowDetailsPage,
)
from codemie_test_harness.tests.ui.test_data.workflow_execution_findings_test_data import (
    CAPPED_NOT_SHOWN,
    CAPPED_RUN_SUMMARY,
    CONSUMER_STATE_ID,
    EXPECTED_FIELD_MESSAGE,
    INPUT_FINDING_ACTUAL,
    INPUT_FINDING_EXPECTED,
    INPUT_FINDING_MESSAGE,
    INPUT_FINDING_STATE_ID,
    INPUT_GROUP_ONE,
    INPUT_SECTION_TITLE,
    ITERATED_NODE_FINDINGS,
    ITERATED_STATE_ID,
    ITERATOR_ITEM_COUNT,
    ITERATOR_ROW_NAME,
    ITERATOR_SOURCE_STATE_ID,
    ITERATOR_SUM_CHIP,
    MISSING_FIELD,
    MODIFIED_DIFF_TAG,
    NO_PRODUCER_PROVENANCE,
    NON_OBJECT_OUTPUT_ACTUAL,
    NON_OBJECT_OUTPUT_EXPECTED,
    NON_OBJECT_OUTPUT_MESSAGE,
    NON_OBJECT_OUTPUT_STATE_ID,
    ONE_FINDING_CHIP,
    OTHER_BRANCH,
    OTHER_BRANCH_STATE_ID,
    OUTPUT_FINDING_ACTUAL,
    OUTPUT_FINDING_EXPECTED,
    OUTPUT_FINDING_MESSAGE,
    OUTPUT_FINDING_STATE_ID,
    OUTPUT_GROUP_ONE,
    PRODUCED_AND_REMOVED_PROVENANCE,
    PROVENANCE_CASES,
    REMOVED_FIELD_MESSAGE,
    RESULT_SECTION_TITLE,
    RUNTIME_CHECKS_COMPONENT_ID,
    STRICT_FAILURE_REASON,
    STRICT_MODE,
    STRICT_PREP_STATE_ID,
    STRICT_RUN_SUMMARY,
    STRICT_STATE_ID,
    STRICT_WORKFLOW_STATE_IDS,
    TYPED_FIELD,
    WARN_MODE,
    WARN_RUN_SUMMARY,
    WARN_WORKFLOW_GRAPH_NODES,
    WARN_WORKFLOW_SAVE_WARNINGS,
    build_capped_findings_yaml,
    build_iterator_findings_yaml,
    build_provenance_yaml,
    build_strict_failure_yaml,
    build_warn_findings_yaml,
    source_produces_missing_field,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager

logger = logging.getLogger(__name__)


@pytest.fixture
def project_member_page(new_context, platform_user, project_utils):
    """A browser page signed in as a plain member (not admin, not owner) of ``PROJECT``,
    the project the shared workflows of ``workflow_factory`` belong to.

    The user signs in after the assignment, so the session lists the project. Teardown
    removes the membership; ``platform_user`` deletes the user.
    """
    project_utils.assign_user_to_project(
        PROJECT, platform_user.user_id, is_project_admin=False
    )
    project_utils.wait_for_project_member(PROJECT, platform_user.user_id)
    member_page = new_context().new_page()
    LoginPage(member_page).login_suppressing_popups(
        platform_user.email,
        platform_user.password,
        platform_user.user_id,
        CredentialsManager.get_parameter("FRONTEND_URL", ""),
    )
    yield member_page
    try:
        project_utils.remove_user_from_project(PROJECT, platform_user.user_id)
    except Exception as e:
        logger.warning(f"Failed to remove {platform_user.user_id} from {PROJECT}: {e}")


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_node_findings_show_as_cards_above_input_and_result(ui_run):
    # @case runtime-contract-findings-execution-view_TC_001
    """An output finding sits above Result and an input finding above Input, each card
    with its message, Field, Expected, Actual and the warn badge; a finding without a
    field has no Field row."""
    findings = ui_run(
        build_warn_findings_yaml(with_non_object_output=True)
    ).executions_page.findings

    findings.select_row(OUTPUT_FINDING_STATE_ID)
    findings.should_show_group_above(OUTPUT_GROUP_ONE, RESULT_SECTION_TITLE)
    findings.should_show_finding_card(
        OUTPUT_FINDING_MESSAGE,
        WARN_MODE,
        TYPED_FIELD,
        OUTPUT_FINDING_EXPECTED,
        OUTPUT_FINDING_ACTUAL,
    )

    findings.select_row(INPUT_FINDING_STATE_ID)
    findings.should_show_group_above(INPUT_GROUP_ONE, INPUT_SECTION_TITLE)
    findings.should_show_finding_card(
        INPUT_FINDING_MESSAGE,
        WARN_MODE,
        MISSING_FIELD,
        INPUT_FINDING_EXPECTED,
        INPUT_FINDING_ACTUAL,
    )

    findings.select_row(NON_OBJECT_OUTPUT_STATE_ID)
    findings.should_show_group_above(OUTPUT_GROUP_ONE, RESULT_SECTION_TITLE)
    findings.should_show_field_less_finding_card(
        NON_OBJECT_OUTPUT_MESSAGE,
        WARN_MODE,
        NON_OBJECT_OUTPUT_EXPECTED,
        NON_OBJECT_OUTPUT_ACTUAL,
    )


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_finding_counts_on_node_rows_iterator_row_and_canvas_node(ui_run):
    # @case runtime-contract-findings-execution-view_TC_002
    """A collapsed iterator row sums the findings of its runs, each iteration row shows
    its own count, and the canvas node shows the count over all its runs without an
    issue outline."""
    findings = ui_run(build_iterator_findings_yaml()).executions_page.findings

    findings.should_have_rows_with_chip(ITERATOR_ROW_NAME, 1, ITERATOR_SUM_CHIP)
    findings.should_have_no_row_chip(ITERATOR_SOURCE_STATE_ID)

    findings.select_row(ITERATOR_ROW_NAME)
    findings.should_have_rows_with_chip(
        ITERATED_STATE_ID, ITERATOR_ITEM_COUNT, ONE_FINDING_CHIP
    )

    findings.should_have_canvas_badge_count(1)
    findings.should_have_canvas_badge(ITERATED_STATE_ID, ITERATED_NODE_FINDINGS)
    findings.should_have_no_issue_outline(ITERATED_STATE_ID)


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_findings_summary_shows_totals_and_selects_first_node_with_finding(ui_run):
    # @case runtime-contract-findings-execution-view_TC_003
    """The summary of a warn-only run reads '2 contract findings on 2 nodes' in the warning
    style; clicking it selects the first node row with a finding."""
    findings = ui_run(build_warn_findings_yaml()).executions_page.findings

    findings.should_show_summary(WARN_RUN_SUMMARY)
    findings.should_have_summary_severity("warning")

    findings.click_summary()
    findings.should_have_selected_row(OUTPUT_FINDING_STATE_ID)
    findings.should_show_group_above(OUTPUT_GROUP_ONE, RESULT_SECTION_TITLE)


@pytest.fixture
def run_with_findings(ui_run):
    """A finished warn-only run whose execution view shows the canvas badge of
    ``OUTPUT_FINDING_STATE_ID``, so the views checked next have findings to leave out."""
    run = ui_run(build_warn_findings_yaml())
    run.executions_page.findings.should_have_canvas_badge(OUTPUT_FINDING_STATE_ID, 1)
    return run


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_findings_badge_not_shown_in_editor(page, run_with_findings):
    # @case runtime-contract-findings-execution-view_TC_004
    """After a run with findings, the editor shows the workflow graph without a findings
    badge or summary."""
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(run_with_findings.workflow.id)
    edit_page.should_have_no_node_findings_badge()


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_findings_badge_not_shown_in_member_read_only_view(
    run_with_findings, project_member_page
):
    # @case runtime-contract-findings-execution-view_TC_004
    """After a run with findings, a project member's read-only view shows the workflow
    graph without a findings badge or summary."""
    read_only_page = WorkflowDetailsPage(project_member_page)
    read_only_page.navigate_to(run_with_findings.workflow.id)
    read_only_page.should_have_no_node_findings_badge(WARN_WORKFLOW_GRAPH_NODES)


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_findings_badge_not_shown_in_version_comparison(page, run_with_findings):
    # @case runtime-contract-findings-execution-view_TC_004
    """After a run with findings, the graph version comparison shows the changed node
    without a findings badge."""
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(run_with_findings.workflow.id)

    # The comparison needs a version saved in the UI editor.
    panel = edit_page.open_node_config_panel(INPUT_FINDING_STATE_ID)
    panel.select_runtime_validation(STRICT_MODE)
    panel.click_save()
    # The fixture's deliberate type mismatch makes the save report one contract warning.
    edit_page.save_workflow_with_warnings(WARN_WORKFLOW_SAVE_WARNINGS)

    edit_page.navigate_to(run_with_findings.workflow.id)
    popup = edit_page.open_visual_version_history()
    popup.should_show_node_diff_tag(INPUT_FINDING_STATE_ID, MODIFIED_DIFF_TAG)
    popup.should_have_no_node_findings_badge()


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_findings_summary_shows_total_and_not_shown_count_above_cap(ui_run):
    # @case runtime-contract-findings-execution-view_TC_005
    """105 findings on one node: the summary shows the total 105 and '5 not shown' for the
    findings above the storage cap of 100."""
    findings = ui_run(build_capped_findings_yaml()).executions_page.findings

    findings.should_show_summary(CAPPED_RUN_SUMMARY)
    findings.should_show_summary_not_shown_line(CAPPED_NOT_SHOWN)


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_strict_contract_failure_shows_reason_error_cards_and_one_failed_row(ui_run):
    # @case runtime-contract-findings-execution-view_TC_007
    """A strict node with a missing input field fails the run: only its row is Failed, its
    Result holds the contract failure reason, its card is strict and error-styled, and the
    summary is error-styled."""
    run = ui_run(build_strict_failure_yaml(), ExecutionStatus.FAILED)
    findings = run.executions_page.findings

    findings.wait_for_summary(STRICT_RUN_SUMMARY)
    findings.should_show_summary(STRICT_RUN_SUMMARY)
    findings.should_have_summary_severity("error")
    findings.should_have_failed_workflow_rows(
        [STRICT_STATE_ID], STRICT_WORKFLOW_STATE_IDS
    )
    findings.should_have_no_row_chip(STRICT_PREP_STATE_ID)
    findings.should_have_rows_with_chip(STRICT_STATE_ID, 1, ONE_FINDING_CHIP)

    findings.select_row(STRICT_STATE_ID)
    findings.should_show_group_above(INPUT_GROUP_ONE, INPUT_SECTION_TITLE)
    findings.should_show_finding_card(
        INPUT_FINDING_MESSAGE,
        STRICT_MODE,
        MISSING_FIELD,
        INPUT_FINDING_EXPECTED,
        INPUT_FINDING_ACTUAL,
    )
    findings.should_have_card_mode_badge(INPUT_FINDING_MESSAGE, STRICT_MODE)
    run.executions_page.should_have_step_result_containing(STRICT_FAILURE_REASON)


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
@pytest.mark.parametrize(
    "case", PROVENANCE_CASES, ids=[case.case_id for case in PROVENANCE_CASES]
)
def test_provenance_line_shows_stored_producer_remover_or_no_producer(ui_run, case):
    # @case runtime-contract-findings-execution-view_TC_008
    """The provenance line of a missing-input finding reads 'Produced by <p>, removed by
    <r>', 'Expected from <p>' or 'No known producer. Sources checked: <nodes>'."""
    findings = ui_run(case.yaml_builder()).executions_page.findings

    findings.select_row(case.consumer_row)
    findings.should_have_provenance(case.finding_message, case.provenance_text)


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_provenance_line_unchanged_after_workflow_gains_producer(
    ui_run, workflow_utils
):
    # @case runtime-contract-findings-execution-view_TC_008
    """The provenance is shown as stored with the run: after the workflow is edited so a
    node now produces the field, the old run still reads 'No known producer'."""
    run = ui_run(build_warn_findings_yaml())

    workflow_utils.update_workflow(
        run.workflow, yaml_config=build_warn_findings_yaml(produce_missing_field=True)
    )
    stored_yaml = workflow_utils.get_workflow(run.workflow.id).yaml_config
    assert_that(
        source_produces_missing_field(stored_yaml),
        is_(True),
        f"the edited workflow must map '{MISSING_FIELD}' in '{OUTPUT_FINDING_STATE_ID}'",
    )

    run.executions_page.navigate_to(run.workflow.id, run.execution_id)
    findings = run.executions_page.findings
    findings.select_row(INPUT_FINDING_STATE_ID)
    findings.should_have_provenance(INPUT_FINDING_MESSAGE, NO_PRODUCER_PROVENANCE)


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.workflow_execution
@pytest.mark.ui
def test_provenance_node_link_selects_its_run_and_unrun_node_is_plain_text(ui_run):
    # @case runtime-contract-findings-execution-view_TC_009
    """On the branch not taken, 'pa' and 'ra' have no run and stay plain text; 'pb' ran,
    so its name is a link that selects its row."""
    findings = ui_run(
        build_provenance_yaml(OTHER_BRANCH, require_expected_field=True)
    ).executions_page.findings

    findings.select_row(CONSUMER_STATE_ID)
    findings.should_have_provenance(
        REMOVED_FIELD_MESSAGE, PRODUCED_AND_REMOVED_PROVENANCE
    )
    findings.should_have_linked_provenance_nodes(REMOVED_FIELD_MESSAGE, [])
    findings.should_have_linked_provenance_nodes(
        EXPECTED_FIELD_MESSAGE, [OTHER_BRANCH_STATE_ID]
    )

    findings.click_provenance_node(EXPECTED_FIELD_MESSAGE, OTHER_BRANCH_STATE_ID)
    findings.should_have_selected_row(OTHER_BRANCH_STATE_ID)
