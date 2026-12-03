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

"""Test data for runtime contract findings in the workflow execution view.

Every workflow here is built from Transform custom nodes with constant mappings, so a run
needs no LLM and its findings are deterministic. Contracts are JSON text: the backend types
``input_schema`` / ``output_schema`` as strings.

Backend texts (runtime_check.py): a missing required field gives
"Required field '<f>' is missing" with Expected = the declared type and Actual = "missing";
a type mismatch gives "Field '<f>' expected <t>, got <a>". A strict node fails with
"Contract <check> check failed for state '<id>' (<n> finding(s))" (exceptions.py), stored as
the failed node's output (base_node.py).

Frontend texts: FindingsSummary.tsx, FindingsGroup.tsx, FindingsCountBadge.tsx,
NodeFindingsCount.tsx, provenanceText.ts, contractModes.ts.
"""

import json
from dataclasses import dataclass
from typing import Callable, Optional

import yaml

from codemie_test_harness.tests.utils.yaml_utils import prepare_yaml_content

# /v1/config component behind runtime checks, findings and the "Runtime validation" controls.
RUNTIME_CHECKS_COMPONENT_ID = "features:workflowContractRuntimeChecks"

WARN_MODE = "warn"
STRICT_MODE = "strict"
RUNTIME_VALIDATION_KEY = "runtime_validation"

TRANSFORM_NODE_TYPE = "transform_node"

# ---------------------------------------------------------------------------
# Warn-only workflow: ``src`` breaks its output contract, ``inp`` misses an input field.
# ---------------------------------------------------------------------------
OUTPUT_FINDING_STATE_ID = "src"
INPUT_FINDING_STATE_ID = "inp"
TYPED_FIELD = "count"
MISSING_FIELD = "customer_id"

OUTPUT_FINDING_MESSAGE = f"Field '{TYPED_FIELD}' expected integer, got string"
OUTPUT_FINDING_EXPECTED = "integer"
OUTPUT_FINDING_ACTUAL = "string"
INPUT_FINDING_MESSAGE = f"Required field '{MISSING_FIELD}' is missing"
INPUT_FINDING_EXPECTED = "string"
INPUT_FINDING_ACTUAL = "missing"
# Stored provenance of ``inp``: nothing declares ``customer_id`` (recon-confirmed text).
NO_PRODUCER_PROVENANCE = (
    f"No known producer. Sources checked: initial_input, {OUTPUT_FINDING_STATE_ID}"
)

# ``raw`` (optional third node): its Transform config requires a field the mappings never
# produce, so the transform fails over to ``on_error: default`` and returns ``default_output``
# unchanged (transform_node.py:198-201, :598-600). A list default is not an object, so the
# state's output contract gives a field-less finding (runtime_check.py:51-53).
NON_OBJECT_OUTPUT_STATE_ID = "raw"
NON_OBJECT_DEFAULT_OUTPUT = ["not", "an", "object"]
NON_OBJECT_OUTPUT_MESSAGE = "Output is not an object (got array)"
NON_OBJECT_OUTPUT_EXPECTED = "object"
NON_OBJECT_OUTPUT_ACTUAL = "array"
WARN_RUN_SUMMARY = "2 contract findings on 2 nodes"
# Graph of that workflow in a read-only view: Start, src, inp and End.
WARN_WORKFLOW_GRAPH_NODES = 4
# Saving that workflow in the editor reports one contract warning: the output contract of
# ``src`` disagrees with its own mappings on the type of ``count`` (EditWorkflowPage.tsx
# warningsToast). The toast reads 'Workflow saved with 1 warning'.
WARN_WORKFLOW_SAVE_WARNINGS = 1

INPUT_GROUP_ONE = "Input contract (1 finding)"
OUTPUT_GROUP_ONE = "Output contract (1 finding)"
INPUT_SECTION_TITLE = "Input"
RESULT_SECTION_TITLE = "Result"

# ---------------------------------------------------------------------------
# Iterator workflow: ``src2`` yields 2 items, ``ch`` runs once per item and misses ``name``.
# ---------------------------------------------------------------------------
ITERATOR_SOURCE_STATE_ID = "src2"
ITERATED_STATE_ID = "ch"
AFTER_ITERATOR_STATE_ID = "st"
ITERATOR_META_STATE_ID = "iterator_1"
ITERATOR_ITEM_COUNT = 2
ITERATOR_ROW_NAME = f"{ITERATOR_META_STATE_ID} ({ITERATOR_ITEM_COUNT} items)"
ONE_FINDING_CHIP = "1 finding"
ITERATOR_SUM_CHIP = f"{ITERATOR_ITEM_COUNT} findings"
ITERATED_NODE_FINDINGS = ITERATOR_ITEM_COUNT

# ---------------------------------------------------------------------------
# Storage cap: one node misses 105 required fields; the backend stores 100 (exceptions.py).
# ---------------------------------------------------------------------------
CAPPED_STATE_ID = "big"
CAPPED_FIELD_COUNT = 105
STORED_FINDINGS_CAP = 100
CAPPED_RUN_SUMMARY = f"{CAPPED_FIELD_COUNT} contract findings on 1 node"
CAPPED_NOT_SHOWN = f"{CAPPED_FIELD_COUNT - STORED_FINDINGS_CAP} not shown"

# ---------------------------------------------------------------------------
# Strict failure: ``prep`` succeeds, strict ``st`` misses ``customer_id`` and fails the run.
# ---------------------------------------------------------------------------
STRICT_PREP_STATE_ID = "prep"
STRICT_STATE_ID = "st"
STRICT_FAILURE_REASON = (
    f"Contract input check failed for state '{STRICT_STATE_ID}' (1 finding(s))"
)
STRICT_RUN_SUMMARY = "1 contract finding on 1 node"
# The workflow's own states. A failed run can also show rows the backend adds for the failure
# (workflow.py _handle_task_exception); those are not workflow states.
STRICT_WORKFLOW_STATE_IDS = [STRICT_PREP_STATE_ID, STRICT_STATE_ID]

# ---------------------------------------------------------------------------
# Provenance workflow (recon recipe): ``src`` routes on ``go``; branch "a" is
# pa (produces token) -> ra (resets token) -> cons; branch "b" is pb -> cons.
# ``cons`` needs ``token`` (and ``tag`` when asked); ``pb`` declares ``tag`` but omits it.
# ---------------------------------------------------------------------------
ROUTER_STATE_ID = "src"
PRODUCER_STATE_ID = "pa"
REMOVER_STATE_ID = "ra"
OTHER_BRANCH_STATE_ID = "pb"
CONSUMER_STATE_ID = "cons"
REMOVED_FIELD = "token"
EXPECTED_FIELD = "tag"
PRODUCER_BRANCH = "a"
OTHER_BRANCH = "b"

REMOVED_FIELD_MESSAGE = f"Required field '{REMOVED_FIELD}' is missing"
EXPECTED_FIELD_MESSAGE = f"Required field '{EXPECTED_FIELD}' is missing"
PRODUCED_AND_REMOVED_PROVENANCE = (
    f"Produced by {PRODUCER_STATE_ID}, removed by {REMOVER_STATE_ID}"
)
EXPECTED_FROM_PROVENANCE = f"Expected from {OTHER_BRANCH_STATE_ID}"

# ---------------------------------------------------------------------------
# One Transform node with an input contract: the node panel shows "Runtime validation".
# ---------------------------------------------------------------------------
RUNTIME_MODE_STATE_ID = "w"

# Version comparison tag of a changed node (diffChromeContext.ts DIFF_BADGE_LABEL).
MODIFIED_DIFF_TAG = "MODIFIED"

# Help of the "Runtime validation" selects (contractModes.ts NODE_RUNTIME_HINT,
# WORKFLOW_RUNTIME_HINT).
_RUNTIME_MODE_LINES = (
    "- warn: a failed check is recorded as a finding and the node continues.\n"
    "- strict: the node fails and is not retried."
)
NODE_RUNTIME_HINT = (
    "How a failed contract check on this node is treated during a run.\n\n"
    "- Use workflow default: follow the workflow-level runtime validation "
    "(warn when that is unset).\n"
    f"{_RUNTIME_MODE_LINES}"
)
WORKFLOW_RUNTIME_HINT = (
    'Workflow-level runtime validation, used by nodes set to "Use workflow default".\n\n'
    "- Default (warn): same as warn.\n"
    f"{_RUNTIME_MODE_LINES}"
)


def _object_schema(properties: dict, required: list) -> str:
    """JSON-schema text of an object with ``properties`` and ``required`` keys."""
    return json.dumps(
        {"type": "object", "properties": properties, "required": required}
    )


def _strings(*keys: str) -> dict:
    return {key: {"type": "string"} for key in keys}


def _transform(
    state_id: str,
    mapping: dict,
    next_step: Optional[dict] = None,
    input_schema: Optional[str] = None,
    output_schema: Optional[str] = None,
    runtime_validation: Optional[str] = None,
) -> tuple[dict, dict]:
    """A Transform custom node with constant mappings and the state that runs it."""
    custom_node = {
        "id": state_id,
        "custom_node_id": TRANSFORM_NODE_TYPE,
        "config": {
            "input_source": "context_store",
            "mappings": [
                {"output_field": field, "type": "constant", "value": value}
                for field, value in mapping.items()
            ],
        },
    }
    state = {"id": state_id, "custom_node_id": state_id}
    if input_schema:
        state["input_schema"] = input_schema
    if output_schema:
        state["output_schema"] = output_schema
    if runtime_validation:
        state[RUNTIME_VALIDATION_KEY] = runtime_validation
    state["next"] = next_step or {"state_id": "end"}
    return custom_node, state


def _workflow_yaml(nodes: list, **top_level) -> str:
    """Workflow YAML with workflow-level ``warn`` runtime and save validation."""
    return prepare_yaml_content(
        {
            RUNTIME_VALIDATION_KEY: WARN_MODE,
            "save_validation": WARN_MODE,
            "custom_nodes": [custom_node for custom_node, _ in nodes],
            "states": [state for _, state in nodes],
            **top_level,
        }
    )


def _non_object_output_transform() -> tuple[dict, dict]:
    """``raw``: its config ``output_schema`` requires ``never_mapped``, the mapping does not
    produce it, and ``on_error: default`` returns the list ``default_output`` instead."""
    custom_node, state = _transform(
        NON_OBJECT_OUTPUT_STATE_ID,
        {"marker": "x"},
        output_schema=_object_schema(_strings("summary"), []),
    )
    custom_node["config"].update(
        {
            "output_schema": {"properties": {}, "required": ["never_mapped"]},
            "on_error": "default",
            "default_output": NON_OBJECT_DEFAULT_OUTPUT,
        }
    )
    return custom_node, state


def build_warn_findings_yaml(
    produce_missing_field: bool = False, with_non_object_output: bool = False
) -> str:
    """``src`` maps ``count`` to the string "3" against an integer output contract; ``inp``
    requires ``customer_id``, which nothing produces: one warn finding on each node.

    ``produce_missing_field=True`` is the same workflow after an edit: ``src`` now also maps
    ``customer_id``. Used to show that a stored finding keeps its provenance.

    ``with_non_object_output=True`` appends ``raw`` after ``inp``: a third warn finding,
    without a field.
    """
    source_mapping = {TYPED_FIELD: "3"}
    if produce_missing_field:
        source_mapping[MISSING_FIELD] = "c-1"
    nodes = [
        _transform(
            OUTPUT_FINDING_STATE_ID,
            source_mapping,
            next_step={"state_id": INPUT_FINDING_STATE_ID},
            output_schema=_object_schema(
                {TYPED_FIELD: {"type": "integer"}}, [TYPED_FIELD]
            ),
        ),
        _transform(
            INPUT_FINDING_STATE_ID,
            {"note": "x"},
            input_schema=_object_schema(_strings(MISSING_FIELD), [MISSING_FIELD]),
        ),
    ]
    if with_non_object_output:
        nodes[-1][1]["next"] = {"state_id": NON_OBJECT_OUTPUT_STATE_ID}
        nodes.append(_non_object_output_transform())
    return _workflow_yaml(nodes)


def build_iterator_findings_yaml() -> str:
    """``src2`` yields two items without ``name``; ``ch`` iterates over them and requires
    ``name``: one warn finding per iteration (recon-confirmed iterator shape)."""
    _, source_state = source = _transform(
        ITERATOR_SOURCE_STATE_ID,
        {"items": [{"id": index} for index in range(1, ITERATOR_ITEM_COUNT + 1)]},
    )
    source_state["next"] = {"state_id": ITERATED_STATE_ID, "iter_key": "items"}
    _, iterated_state = iterated = _transform(
        ITERATED_STATE_ID,
        {"n": "k"},
        input_schema=_object_schema(_strings("name"), ["name"]),
    )
    iterated_state["next"] = {
        "state_id": AFTER_ITERATOR_STATE_ID,
        "meta_iter_state_id": ITERATOR_META_STATE_ID,
    }
    return _workflow_yaml(
        [source, iterated, _transform(AFTER_ITERATOR_STATE_ID, {"m": "j"})],
        meta_states=[
            {
                "id": ITERATOR_META_STATE_ID,
                "type": "iterator",
                "is_connected": False,
                "data": {"next": {"iter_key": "items"}},
            }
        ],
    )


def build_capped_findings_yaml() -> str:
    """One node requires 105 string fields and gets none: 105 findings, 100 stored."""
    keys = [f"k{index:03d}" for index in range(CAPPED_FIELD_COUNT)]
    return _workflow_yaml(
        [
            _transform(
                CAPPED_STATE_ID,
                {"marker": "x"},
                input_schema=_object_schema(_strings(*keys), keys),
                runtime_validation=WARN_MODE,
            )
        ]
    )


def build_strict_failure_yaml() -> str:
    """``prep`` succeeds; ``st`` (strict) requires ``customer_id`` and fails the run."""
    return _workflow_yaml(
        [
            _transform(
                STRICT_PREP_STATE_ID,
                {"marker": "p"},
                next_step={"state_id": STRICT_STATE_ID},
            ),
            _transform(
                STRICT_STATE_ID,
                {"done": "1"},
                input_schema=_object_schema(_strings(MISSING_FIELD), [MISSING_FIELD]),
                runtime_validation=STRICT_MODE,
            ),
        ]
    )


def build_provenance_yaml(branch: str, require_expected_field: bool) -> str:
    """Recon recipe for stored provenance; the condition on ``src`` makes the removal of
    ``token`` a possible one, so the save goes through (a straight line is rejected)."""
    consumer_fields = [REMOVED_FIELD]
    if require_expected_field:
        consumer_fields.append(EXPECTED_FIELD)
    return _workflow_yaml(
        [
            _transform(
                ROUTER_STATE_ID,
                {"go": branch},
                next_step={
                    "condition": {
                        "expression": f'go == "{PRODUCER_BRANCH}"',
                        "then": PRODUCER_STATE_ID,
                        "otherwise": OTHER_BRANCH_STATE_ID,
                    }
                },
            ),
            _transform(
                PRODUCER_STATE_ID,
                {REMOVED_FIELD: "t1"},
                next_step={"state_id": REMOVER_STATE_ID},
                output_schema=_object_schema(_strings(REMOVED_FIELD), [REMOVED_FIELD]),
            ),
            _transform(
                REMOVER_STATE_ID,
                {"marker": "r"},
                next_step={
                    "state_id": CONSUMER_STATE_ID,
                    "reset_keys_in_context_store": [REMOVED_FIELD],
                },
            ),
            _transform(
                OTHER_BRANCH_STATE_ID,
                {"marker": "b"},
                next_step={"state_id": CONSUMER_STATE_ID},
                output_schema=_object_schema(_strings(EXPECTED_FIELD), []),
            ),
            _transform(
                CONSUMER_STATE_ID,
                {"done": "1"},
                input_schema=_object_schema(
                    _strings(*consumer_fields), consumer_fields
                ),
                runtime_validation=WARN_MODE,
            ),
        ]
    )


def build_runtime_mode_yaml() -> str:
    """One Transform node ``w`` with an input contract and ``runtime_validation: warn``."""
    return _workflow_yaml(
        [
            _transform(
                RUNTIME_MODE_STATE_ID,
                {"marker": "x"},
                input_schema=_object_schema(_strings(MISSING_FIELD), [MISSING_FIELD]),
                runtime_validation=WARN_MODE,
            )
        ]
    )


def stored_runtime_validation(yaml_config: str, state_id: str) -> Optional[str]:
    """``runtime_validation`` of ``state_id`` in a stored workflow YAML."""
    states = yaml.safe_load(yaml_config)["states"]
    return {state["id"]: state.get(RUNTIME_VALIDATION_KEY) for state in states}[
        state_id
    ]


def source_produces_missing_field(yaml_config: str) -> bool:
    """Whether ``src`` maps ``customer_id`` in a stored workflow YAML."""
    custom_nodes = yaml.safe_load(yaml_config)["custom_nodes"]
    source = {node["id"]: node for node in custom_nodes}[OUTPUT_FINDING_STATE_ID]
    return MISSING_FIELD in {
        mapping["output_field"] for mapping in source["config"]["mappings"]
    }


# ---------------------------------------------------------------------------
# Parametrize rows
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProvenanceCase:
    """A stored provenance result: the run that gives it and the card that shows it."""

    case_id: str
    yaml_builder: Callable[[], str]
    consumer_row: str
    finding_message: str
    provenance_text: str


PROVENANCE_CASES = [
    ProvenanceCase(
        "produced-and-removed",
        lambda: build_provenance_yaml(PRODUCER_BRANCH, require_expected_field=False),
        CONSUMER_STATE_ID,
        REMOVED_FIELD_MESSAGE,
        PRODUCED_AND_REMOVED_PROVENANCE,
    ),
    ProvenanceCase(
        "expected-from",
        lambda: build_provenance_yaml(OTHER_BRANCH, require_expected_field=True),
        CONSUMER_STATE_ID,
        EXPECTED_FIELD_MESSAGE,
        EXPECTED_FROM_PROVENANCE,
    ),
    ProvenanceCase(
        "no-known-producer",
        build_warn_findings_yaml,
        INPUT_FINDING_STATE_ID,
        INPUT_FINDING_MESSAGE,
        NO_PRODUCER_PROVENANCE,
    ),
]
