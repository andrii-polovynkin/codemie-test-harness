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

"""Runtime contract findings of the workflow execution view.

Evidence (frontend):
- WorkflowDrawerList.tsx: the findings summary button sits above the node list and selects
  the first row with a finding; iterator rows sum their children's findings.
- WorkflowDrawerListItem.tsx: each row is a button with the node name, a findings chip
  (FindingsCountBadge.tsx, "<n> finding(s)") and the status; a selected row carries
  ``bg-surface-specific-button-secondary``.
- FindingsSummary.tsx: "<total> contract finding(s) on <nodes> node(s)" and
  "<dropped> not shown"; ERROR styling when any finding is strict, WARNING otherwise.
- FindingsGroup.tsx: section with heading "Input contract (<n> finding(s))" /
  "Output contract (...)", rendered above the Input / Result code block
  (WorkflowDrawerState.tsx).
- FindingCard.tsx: ``li[data-testid=finding-card-<id>]`` with a StatusBadge (role status,
  named by the mode), the message as h4, "Field" / "Expected" / "Actual" rows and the
  provenance ``p``, whose node names are buttons only when that node ran in the execution.
- NodeFindingsCount.tsx: canvas badge ``data-testid=node-findings-count`` with the count and
  title "<n> contract finding(s)".
"""

import re

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.workflows.workflow_findings_common import (
    NODE_FINDINGS_BADGE_TEST_ID,
    findings_summary_button,
    workflow_canvas,
)

FINDING_CARD_SELECTOR = '[data-testid^="finding-card-"]'
SELECTED_ROW_CLASS = "bg-surface-specific-button-secondary"
FINDINGS_CHIP_PATTERN = re.compile(r"^\d+ findings?$")
NODE_ISSUE_OUTLINE_PATTERN = re.compile(r"outline-(failed|aborted)-secondary")
FAILED_ROW_STATUS = "Failed"
# Icon class of a succeeded row's StatusIndicator (StatusIndicator.tsx iconColorClasses).
SUCCEEDED_ROW_ICON_SELECTOR = "svg.text-success-primary"

# ISSUE_SEVERITY (issueSeverity.ts): text and border classes of the WARNING / ERROR styles.
SEVERITY_CLASSES = {
    "warning": ("text-aborted-primary", "border-aborted-secondary"),
    "error": ("text-text-error", "border-border-error/50"),
}
# FindingCard.tsx MODE_OUTCOME: warn -> WARNING, strict -> ERROR.
CARD_BORDER_CLASS_BY_MODE = {
    "warn": "border-aborted-secondary",
    "strict": "border-border-error/50",
}
# StatusBadge.tsx: text colour of the mode badge, amber for WARNING and red for ERROR.
CARD_BADGE_CLASS_BY_MODE = {
    "warn": "text-aborted-primary",
    "strict": "text-failed-secondary",
}
# The findings of a run can show up a few seconds after its final status (about 2 s on the
# stand for a strict failure); a wait for them gets this much time.
FINDINGS_ARRIVAL_TIMEOUT_MS = 15_000


class ExecutionFindingsSection(BasePage):
    """Findings summary, node-row chips, finding cards and canvas badges of an execution."""

    # ==============================================
    # PROPERTIES - UI ELEMENTS
    # ==============================================

    @property
    def node_rows(self) -> Locator:
        """Every button of the node list: the summary, Starting Prompt and each node row.

        Rows are wrapped in a div each, so the list is two levels above 'Starting Prompt'.
        """
        return (
            self.page.get_by_role("button", name="Starting Prompt")
            .locator("../..")
            .locator("button")
        )

    @property
    def summary_button(self) -> Locator:
        """Run-level findings summary above the node list (no test id)."""
        return findings_summary_button(self.page)

    @property
    def findings_chips(self) -> Locator:
        """'<n> finding(s)' chips of the node rows."""
        return self.node_rows.get_by_text(FINDINGS_CHIP_PATTERN)

    @property
    def canvas(self) -> Locator:
        """Workflow graph of the execution."""
        return workflow_canvas(self.page)

    @property
    def canvas_badges(self) -> Locator:
        """Findings count badges on canvas nodes."""
        return self.canvas.get_by_test_id(NODE_FINDINGS_BADGE_TEST_ID)

    @property
    def finding_cards(self) -> Locator:
        """Finding cards of the selected node."""
        return self.page.locator(FINDING_CARD_SELECTOR)

    def row(self, name: str) -> Locator:
        """Node rows whose name is exactly ``name`` (several for iterated children)."""
        return self.node_rows.filter(has=self.page.get_by_text(name, exact=True))

    def row_chip(self, name: str) -> Locator:
        """Findings chips of the rows named ``name``."""
        return self.row(name).get_by_text(FINDINGS_CHIP_PATTERN)

    def canvas_node(self, state_id: str) -> Locator:
        """Canvas node of ``state_id`` (React Flow ``data-testid=rf__node-<state_id>``)."""
        return self.canvas.get_by_test_id(f"rf__node-{state_id}")

    def findings_group(self, heading: str) -> Locator:
        """Findings group section with the exact ``heading``."""
        return self.page.locator("section").filter(
            has=self.page.get_by_role("heading", name=heading, exact=True)
        )

    def finding_card(self, message: str) -> Locator:
        """Finding card whose message heading is exactly ``message``."""
        return self.finding_cards.filter(
            has=self.page.get_by_role("heading", name=message, exact=True)
        )

    def card_provenance(self, message: str) -> Locator:
        """Provenance line of the card with ``message``."""
        return self.finding_card(message).locator("p")

    @staticmethod
    def _card_row_value(card: Locator, label: str) -> Locator:
        """Value next to a 'Field' / 'Expected' / 'Actual' label of a card."""
        return card.get_by_text(label, exact=True).locator(
            "xpath=following-sibling::span[1]"
        )

    # ==============================================
    # METHODS - ACTIONS
    # ==============================================

    @step
    def select_row(self, name: str):
        """Click the node row ``name`` (expands an iterator row, selects a node row)."""
        expect(self.row(name)).to_have_count(1)
        self.row(name).click()
        return self

    @step
    def click_summary(self):
        """Click the findings summary."""
        self.summary_button.click()
        return self

    @step
    def click_provenance_node(self, message: str, node: str):
        """Click the node name in the provenance line of the card with ``message``."""
        self.card_provenance(message).get_by_role(
            "button", name=node, exact=True
        ).click()
        return self

    # ==============================================
    # METHODS - VERIFICATIONS
    # ==============================================

    @step
    def should_show_summary(self, text: str):
        """The summary shows ``text`` ('<total> contract finding(s) on <nodes> node(s)')."""
        expect(self.summary_button).to_have_count(1)
        expect(self.summary_button).to_contain_text(text)
        return self

    @step
    def should_show_summary_not_shown_line(self, text: str):
        """The summary's second line reads ``text`` ('<dropped> not shown')."""
        expect(self.summary_button.get_by_text(text, exact=True)).to_be_visible()
        return self

    @step
    def should_have_summary_severity(self, severity: str):
        """The summary has the 'warning' (amber) or 'error' (red) text and border."""
        text_class, border_class = SEVERITY_CLASSES[severity]
        expect(self.summary_button).to_contain_class(text_class)
        expect(self.summary_button).to_contain_class(border_class)
        return self

    @step
    def should_have_rows_with_chip(self, name: str, rows: int, chip: str):
        """``rows`` rows are named ``name`` and each shows the chip ``chip``."""
        expect(self.row(name)).to_have_count(rows)
        expect(self.row(name).get_by_text(chip, exact=True)).to_have_count(rows)
        return self

    @step
    def should_have_no_row_chip(self, name: str):
        """The row ``name`` is shown without a findings chip.

        Waits for the run's findings summary first: an absence check made before the
        findings arrive would pass on any run.
        """
        expect(self.summary_button).to_be_visible(timeout=FINDINGS_ARRIVAL_TIMEOUT_MS)
        expect(self.row(name)).to_have_count(1)
        expect(self.row_chip(name)).to_have_count(0)
        return self

    @step
    def should_have_selected_row(self, name: str):
        """The row ``name`` is the selected one."""
        expect(self.row(name)).to_have_count(1)
        expect(self.row(name)).to_contain_class(SELECTED_ROW_CLASS)
        return self

    @step
    def should_have_failed_workflow_rows(self, names: list[str], state_ids: list[str]):
        """Among the workflow's own states ``state_ids``, exactly ``names`` show 'Failed'.

        Each state has one row (it was not retried), so a failed state is not also shown
        as succeeded. Rows the backend adds to a failed run besides the workflow's own
        states (workflow.py _handle_task_exception) are not counted.
        """
        for state_id in state_ids:
            expect(self.row(state_id)).to_have_count(1)
            expect(
                self.row(state_id).get_by_text(FAILED_ROW_STATUS, exact=True)
            ).to_have_count(1 if state_id in names else 0)
        return self

    @step
    def should_have_exactly_one_failed_step(self, expected_name: str):
        """Of all the steps of the run, exactly one shows 'Failed' and its row is ``expected_name``.

        Counts every step row that shows 'Failed', whatever its name. The summary button and
        the Starting Prompt button are not steps; the summary may show the run's own 'Failed'.
        """
        expect(self.node_rows.first).to_be_visible()
        summary_text = (
            self.summary_button.inner_text() if self.summary_button.count() else None
        )
        failed_rows = []
        for row in self.node_rows.all():
            text = row.inner_text()
            if text == summary_text or text.startswith("Starting Prompt"):
                continue
            if FAILED_ROW_STATUS in text.split("\n"):
                failed_rows.append(text)
        assert len(failed_rows) == 1, (
            f"expected exactly one failed step named '{expected_name}', "
            f"got {len(failed_rows)}: {failed_rows}"
        )
        assert expected_name in failed_rows[0].split("\n"), (
            f"the failed step is not '{expected_name}': {failed_rows[0]!r}"
        )
        return self

    @step
    def wait_for_summary(self, text: str):
        """Wait until the findings arrive and the summary shows ``text``."""
        expect(self.summary_button).to_contain_text(
            text, timeout=FINDINGS_ARRIVAL_TIMEOUT_MS
        )
        return self

    @step
    def should_have_card_mode_badge(self, message: str, mode: str):
        """The mode badge of the card ``message`` reads ``mode`` in its severity colour;
        the card shows the mode, never the outcome word 'ERROR' (FindingCard.tsx)."""
        card = self.finding_card(message)
        badge = card.get_by_role("status", name=mode, exact=True)
        expect(badge).to_have_text(mode)
        expect(badge).to_contain_class(CARD_BADGE_CLASS_BY_MODE[mode])
        expect(card).not_to_contain_text("ERROR")
        return self

    @step
    def should_show_group_above(self, heading: str, section_title: str):
        """The findings group ``heading`` is shown and the code block titled
        ``section_title`` ('Input' or 'Result') follows it in the same panel."""
        group = self.findings_group(heading)
        expect(group).to_be_visible()
        expect(
            group.locator(
                f"xpath=following-sibling::*[.//p[normalize-space()='{section_title}']]"
            )
        ).to_have_count(1)
        return self

    @step
    def should_show_finding_card(
        self,
        message: str,
        mode: str,
        field: str,
        expected: str,
        actual: str,
    ):
        """The card ``message`` shows the mode badge with its severity border and the
        Field / Expected / Actual rows."""
        card = self.finding_card(message)
        expect(card).to_have_count(1)
        expect(card.get_by_role("status", name=mode, exact=True)).to_be_visible()
        expect(card).to_contain_class(CARD_BORDER_CLASS_BY_MODE[mode])
        expect(self._card_row_value(card, "Field")).to_have_text(field)
        expect(self._card_row_value(card, "Expected")).to_have_text(expected)
        expect(self._card_row_value(card, "Actual")).to_have_text(actual)
        return self

    @step
    def should_show_field_less_finding_card(
        self, message: str, mode: str, expected: str, actual: str
    ):
        """The card ``message`` has no Field row (the finding has no field) and still
        shows the mode badge, Expected and Actual (FindingCard.tsx)."""
        card = self.finding_card(message)
        expect(card).to_have_count(1)
        expect(card.get_by_role("status", name=mode, exact=True)).to_be_visible()
        expect(self._card_row_value(card, "Expected")).to_have_text(expected)
        expect(self._card_row_value(card, "Actual")).to_have_text(actual)
        expect(card.get_by_text("Field", exact=True)).to_have_count(0)
        return self

    @step
    def should_have_provenance(self, message: str, text: str):
        """The provenance line of the card ``message`` reads exactly ``text``."""
        expect(self.card_provenance(message)).to_have_text(text)
        return self

    @step
    def should_have_linked_provenance_nodes(self, message: str, nodes: list[str]):
        """Exactly the provenance node names ``nodes`` are links (buttons)."""
        links = self.card_provenance(message).get_by_role("button")
        expect(links).to_have_count(len(nodes))
        for node in nodes:
            expect(links.get_by_text(node, exact=True)).to_be_visible()
        return self

    @step
    def should_have_canvas_badge(self, state_id: str, count: int):
        """The canvas node ``state_id`` shows ``count`` with the title
        '<count> contract finding(s)'."""
        badge = self.canvas_node(state_id).get_by_test_id(NODE_FINDINGS_BADGE_TEST_ID)
        noun = "finding" if count == 1 else "findings"
        expect(badge).to_have_text(str(count))
        expect(badge).to_have_attribute("title", f"{count} contract {noun}")
        return self

    @step
    def should_have_canvas_badge_count(self, count: int):
        """``count`` canvas nodes carry a findings badge."""
        expect(self.canvas_badges).to_have_count(count)
        return self

    @step
    def should_have_no_issue_outline(self, state_id: str):
        """The findings do not paint the node outline (the badge is a separate element)."""
        node = self.canvas_node(state_id).locator(".workflow-base-node")
        expect(node).to_be_visible()
        expect(node).not_to_have_class(NODE_ISSUE_OUTLINE_PATTERN)
        return self

    @step
    def should_have_no_findings(self):
        """A finished run without findings: no summary, no row chip, no canvas badge.

        Waits first for a node row with the succeeded icon. The findings come with the
        execution the page loads (workflowExecutions.ts getExecution), so once the page
        shows the finished run its findings are there too; an absence check made earlier
        would pass before anything loaded.
        """
        expect(
            self.node_rows.locator(SUCCEEDED_ROW_ICON_SELECTOR).first
        ).to_be_visible()
        expect(self.canvas).to_be_visible()
        expect(self.summary_button).to_have_count(0)
        expect(self.findings_chips).to_have_count(0)
        expect(self.canvas_badges).to_have_count(0)
        expect(self.finding_cards).to_have_count(0)
        return self
