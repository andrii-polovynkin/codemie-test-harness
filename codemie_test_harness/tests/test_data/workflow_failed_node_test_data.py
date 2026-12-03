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

"""Workflow configurations for the failed-node state tests.

They are built from the runtime contract builders: transform nodes need no LLM, so
what each node writes and where it fails is exact.
"""

from codemie_test_harness.tests.test_data.workflow_runtime_contract_test_data import (
    FAST_RETRY,
    constant,
    transform_node,
    transform_state,
)
from codemie_test_harness.tests.utils.yaml_utils import (
    WorkflowYamlModel,
    prepare_yaml_content,
)

PRODUCE_STATE = "produce"
SUMMARIZE_STATE = "summarize"
SUMMARY_FIELD = "summary"

ITERATOR_STATE = "list_items"
ITERATOR_NEXT_STATE = "per_item"
MISSING_ITERATOR_KEY = "missing_items"


def repro_workflow() -> WorkflowYamlModel:
    """``produce`` writes ``greeting``; ``summarize`` fails: it never writes the required ``summary``.

    ``summarize`` has ``on_error: fail`` and a single attempt. No workflow or state
    declares a runtime contract.
    """
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(f"{PRODUCE_STATE}_node", [constant("greeting", "hello")]),
            transform_node(
                f"{SUMMARIZE_STATE}_node",
                [constant("greeting_copy", "hello")],
                on_error="fail",
                output_schema={
                    "type": "object",
                    "properties": {SUMMARY_FIELD: {"type": "string"}},
                    "required": [SUMMARY_FIELD],
                },
            ),
        ],
        states=[
            transform_state(PRODUCE_STATE, next_state={"state_id": SUMMARIZE_STATE}),
            transform_state(
                SUMMARIZE_STATE,
                retry_policy={**FAST_RETRY, "max_attempts": 1},
            ),
        ],
    )


def repro_workflow_yaml() -> str:
    """The YAML text of ``repro_workflow``, for a run started from the UI."""
    return prepare_yaml_content(repro_workflow().model_dump(exclude_none=True))


def iterator_missing_key_workflow() -> WorkflowYamlModel:
    """A transform writes a dict; the transition iterates over a key that dict does not have."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(
                f"{ITERATOR_STATE}_node", [constant("items", {"name": "alpha"})]
            ),
            transform_node(f"{ITERATOR_NEXT_STATE}_node", [constant("seen", "yes")]),
        ],
        states=[
            transform_state(
                ITERATOR_STATE,
                next_state={
                    "state_id": ITERATOR_NEXT_STATE,
                    "iter_key": MISSING_ITERATOR_KEY,
                },
            ),
            transform_state(ITERATOR_NEXT_STATE),
        ],
    )
