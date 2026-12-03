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

"""Workflow configurations for the runtime contract check tests.

A state may declare an input contract (``input_schema``, JSON-schema text) and a
schema-form output contract (``output_schema``). While runtime checks are enabled on
the platform, a node's live input and output are compared with them and every
mismatch is stored as a finding of the execution. ``runtime_validation`` (state,
else workflow, else ``warn``) decides whether a finding only gets recorded (``warn``)
or also fails the node (``strict``).

Transform nodes are used wherever the node kind does not matter: they need no LLM,
so their output is exact.
"""

import json
import uuid
from dataclasses import dataclass
from typing import Optional

from codemie_test_harness.tests.enums.tools import FileManagementTool
from codemie_test_harness.tests.utils.yaml_utils import (
    AssistantModel,
    CustomNodeModel,
    StateModel,
    ToolModel,
    WorkflowYamlModel,
)

WARN = "warn"
STRICT = "strict"

CHECK_INPUT = "input"
CHECK_OUTPUT = "output"
ACTUAL_MISSING = "missing"

# Short retries: a node that would be retried is retried within seconds.
FAST_RETRY = {"initial_interval": 1, "backoff_factor": 1, "max_interval": 1}

# At most this many findings are stored per execution; the rest are only counted.
MAX_STORED_FINDINGS = 100

# Node kinds of the cases that run the same contract on different nodes.
TOOL = "tool"
AGENT = "agent"
TRANSFORM = "transform"


def input_contract(required: dict, optional: Optional[dict] = None) -> str:
    """An ``input_schema`` text: ``{name: JSON type}`` of required and of optional fields."""
    properties = {name: {"type": kind} for name, kind in required.items()}
    properties.update({name: {"type": kind} for name, kind in (optional or {}).items()})
    return json.dumps(
        {"type": "object", "properties": properties, "required": list(required)}
    )


def object_output_contract(required: dict) -> str:
    """A schema-form ``output_schema`` text: an object whose ``{name: JSON type}`` fields are all required."""
    return json.dumps(
        {
            "type": "object",
            "properties": {name: {"type": kind} for name, kind in required.items()},
            "required": list(required),
        }
    )


def constant(output_field: str, value) -> dict:
    return {"output_field": output_field, "type": "constant", "value": value}


def failing_script(output_field: str) -> dict:
    """A mapping whose script raises ZeroDivisionError when the transform runs."""
    return {"output_field": output_field, "type": "script", "script": "1 / 0"}


def transform_node(
    node_id: str,
    mappings: list,
    on_error: str = "fail",
    output_schema: Optional[dict] = None,
):
    """A transform node; ``output_schema`` is the node's own schema, left out when not given."""
    config = {
        "input_source": "context_store",
        "on_error": on_error,
        "mappings": mappings,
    }
    if output_schema is not None:
        config["output_schema"] = output_schema
    return CustomNodeModel(id=node_id, custom_node_id="transform_node", config=config)


def transform_state(state_id: str, next_state: Optional[dict] = None, **contract):
    """A state that runs the transform node ``<state_id>_node``.

    The transition is ``next_state``, else a ``next`` key of ``contract``, else the end.
    """
    contract.setdefault("next", next_state or {"state_id": "end"})
    return StateModel(id=state_id, custom_node_id=f"{state_id}_node", **contract)


def json_input(**fields) -> str:
    """A JSON initial input: its keys are the context store at the entry node.

    ``run_id`` makes every run's prompt unique; it is an extra key no contract declares.
    """
    return json.dumps({**fields, "run_id": str(uuid.uuid4())})


def text_input() -> str:
    """A plain-text initial input: the context store at the entry node is empty."""
    return f"Start; REQUEST_UUID: {uuid.uuid4()};"


def code_executor_tool(
    tool_id: str, code: str, input_key: Optional[str] = None
) -> ToolModel:
    return ToolModel(
        id=tool_id,
        tool=FileManagementTool.CODE_EXECUTOR.value,
        tool_args={"code": code},
        input_key=input_key,
    )


def plain_assistant(assistant_id: str, llm_model: str) -> AssistantModel:
    return AssistantModel(
        id=assistant_id,
        model=llm_model,
        system_prompt="You are a helpful assistant. Answer in one short sentence.",
    )


# --- input check on the entry node -------------------------------------------------------


ENTRY_STATE = "load_order"
REQUIRED_FIELD = "customer_id"
TYPED_FIELD = "quantity"


def entry_input_contract_workflow() -> WorkflowYamlModel:
    """The entry node requires ``customer_id`` (string) and types ``quantity`` as integer, in warn mode."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(f"{ENTRY_STATE}_node", [constant("loaded", "yes")])
        ],
        states=[
            transform_state(
                ENTRY_STATE,
                input_schema=input_contract(
                    {REQUIRED_FIELD: "string"}, optional={TYPED_FIELD: "integer"}
                ),
                runtime_validation=WARN,
            )
        ],
    )


# --- strict input failure ------------------------------------------------------------------

GUARDED_STATE = "guarded"
AFTER_GUARDED_STATE = "after_guarded"
GUARDED_FIELD = "ticket_id"


@dataclass(frozen=True)
class ModeSource:
    """Where the strict mode of the checked state comes from."""

    workflow_mode: Optional[str]
    state_mode: Optional[str]


STATE_STRICT_OVER_WORKFLOW_WARN = ModeSource(workflow_mode=WARN, state_mode=STRICT)
WORKFLOW_STRICT_STATE_UNSET = ModeSource(workflow_mode=STRICT, state_mode=None)


def strict_input_failure_workflow(
    node_kind: str, mode: ModeSource, llm_model: str
) -> WorkflowYamlModel:
    """A tool or agent node that requires ``ticket_id`` no one provides, with three attempts allowed."""
    contract = {
        "input_schema": input_contract({GUARDED_FIELD: "string"}),
        "runtime_validation": mode.state_mode,
        "retry_policy": {**FAST_RETRY, "max_attempts": 3},
        "next": {"state_id": AFTER_GUARDED_STATE},
    }
    if node_kind == TOOL:
        tools = [code_executor_tool(f"{GUARDED_STATE}_tool", "print('tool ran')")]
        assistants = []
        guarded = StateModel(
            id=GUARDED_STATE, tool_id=f"{GUARDED_STATE}_tool", **contract
        )
    else:
        tools = []
        assistants = [plain_assistant(f"{GUARDED_STATE}_agent", llm_model)]
        guarded = StateModel(
            id=GUARDED_STATE,
            assistant_id=f"{GUARDED_STATE}_agent",
            task="Reply with the word OK.",
            **contract,
        )
    return WorkflowYamlModel(
        enable_summarization_node=False,
        runtime_validation=mode.workflow_mode,
        tools=tools,
        assistants=assistants,
        custom_nodes=[
            transform_node(f"{AFTER_GUARDED_STATE}_node", [constant("after", "yes")])
        ],
        states=[guarded, transform_state(AFTER_GUARDED_STATE)],
    )


# --- output checks -------------------------------------------------------------------------

PRODUCER_STATE = "produce_summary"
AFTER_PRODUCER_STATE = "after_produce"
PRODUCED_STATUS = "ok"
MISSING_OUTPUT_FIELD = "total"


def warn_output_workflow(state_mode: Optional[str]) -> WorkflowYamlModel:
    """A transform writes ``status`` but its schema-form output contract also requires ``total``.

    ``state_mode`` None leaves out every contract mode key, so the default (warn) applies.
    """
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(
                f"{PRODUCER_STATE}_node", [constant("status", PRODUCED_STATUS)]
            ),
            transform_node(f"{AFTER_PRODUCER_STATE}_node", [constant("seen", "yes")]),
        ],
        states=[
            transform_state(
                PRODUCER_STATE,
                next_state={"state_id": AFTER_PRODUCER_STATE},
                output_schema=object_output_contract(
                    {"status": "string", MISSING_OUTPUT_FIELD: "integer"}
                ),
                runtime_validation=state_mode,
            ),
            transform_state(AFTER_PRODUCER_STATE),
        ],
    )


@dataclass(frozen=True)
class StrictOutputVariant:
    """A producer whose output breaks its strict output contract, and the finding it must give."""

    node_kind: str
    finding_field: str
    finding_expected: str
    finding_actual: str
    finding_message: str


TRANSFORM_MISSING_FIELD = StrictOutputVariant(
    node_kind=TRANSFORM,
    finding_field=MISSING_OUTPUT_FIELD,
    finding_expected="integer",
    finding_actual=ACTUAL_MISSING,
    finding_message=f"Required field '{MISSING_OUTPUT_FIELD}' is missing",
)
TOOL_TEXT_OUTPUT = StrictOutputVariant(
    node_kind=TOOL,
    finding_field="",
    finding_expected="object",
    finding_actual="string",
    finding_message="Output is not an object (got string)",
)


def strict_output_failure_workflow(variant: StrictOutputVariant) -> WorkflowYamlModel:
    """The producer's output breaks its strict output contract; three attempts are allowed."""
    contract = {
        "next": {"state_id": AFTER_PRODUCER_STATE},
        "runtime_validation": STRICT,
        "retry_policy": {**FAST_RETRY, "max_attempts": 3},
    }
    tools = []
    custom_nodes = [
        transform_node(f"{AFTER_PRODUCER_STATE}_node", [constant("seen", "yes")])
    ]
    if variant.node_kind == TOOL:
        tools.append(
            code_executor_tool(f"{PRODUCER_STATE}_tool", "print('plain text result')")
        )
        producer = StateModel(
            id=PRODUCER_STATE,
            tool_id=f"{PRODUCER_STATE}_tool",
            output_schema=object_output_contract({"result": "string"}),
            **contract,
        )
    else:
        custom_nodes.append(
            transform_node(
                f"{PRODUCER_STATE}_node", [constant("status", PRODUCED_STATUS)]
            )
        )
        producer = transform_state(
            PRODUCER_STATE,
            output_schema=object_output_contract(
                {"status": "string", MISSING_OUTPUT_FIELD: "integer"}
            ),
            **contract,
        )
    return WorkflowYamlModel(
        enable_summarization_node=False,
        tools=tools,
        custom_nodes=custom_nodes,
        states=[producer, transform_state(AFTER_PRODUCER_STATE)],
    )


# --- sub-workflow node ---------------------------------------------------------------------

CHILD_STATE = "child_step"
CALL_CHILD_STATE = "call_child"
AFTER_CHILD_STATE = "after_child"
CHILD_INPUT_FIELD = "ticket_id"
PARENT_OUTPUT_FIELD = "summary"
CHILD_REQUIRED_FIELD = "order_id"

SUB_WORKFLOW_INPUT_FAILURE = "input"
SUB_WORKFLOW_OUTPUT_FAILURE = "output"


def child_workflow() -> WorkflowYamlModel:
    """A child that writes ``note`` and nothing else."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(f"{CHILD_STATE}_node", [constant("note", "child ran")])
        ],
        states=[transform_state(CHILD_STATE)],
    )


def child_with_strict_input_failure_workflow() -> WorkflowYamlModel:
    """A child whose entry node requires ``order_id`` in strict mode, so every run of it fails the check."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        runtime_validation=STRICT,
        custom_nodes=[
            transform_node(f"{CHILD_STATE}_node", [constant("note", "child ran")])
        ],
        states=[
            transform_state(
                CHILD_STATE,
                input_schema=input_contract({CHILD_REQUIRED_FIELD: "string"}),
            )
        ],
    )


def parent_workflow(child_id: str, failure: Optional[str] = None) -> WorkflowYamlModel:
    """A parent whose sub-workflow node runs ``child_id`` with three attempts allowed.

    ``failure`` ``input``: the node requires ``ticket_id`` no one provides (strict).
    ``failure`` ``output``: the node's output (the child's ``note``) lacks the required ``summary`` (strict).
    """
    contract = {}
    if failure == SUB_WORKFLOW_INPUT_FAILURE:
        contract["input_schema"] = input_contract({CHILD_INPUT_FIELD: "string"})
    if failure == SUB_WORKFLOW_OUTPUT_FAILURE:
        contract["output_schema"] = object_output_contract(
            {PARENT_OUTPUT_FIELD: "string"}
        )
    return WorkflowYamlModel(
        enable_summarization_node=False,
        runtime_validation=STRICT,
        custom_nodes=[
            transform_node(f"{AFTER_CHILD_STATE}_node", [constant("after", "yes")])
        ],
        states=[
            StateModel(
                id=CALL_CHILD_STATE,
                workflow_id=child_id,
                task="Run the child workflow.",
                retry_policy={**FAST_RETRY, "max_attempts": 3},
                next={"state_id": AFTER_CHILD_STATE},
                **contract,
            ),
            transform_state(AFTER_CHILD_STATE),
        ],
    )


# --- retries -------------------------------------------------------------------------------

FLAKY_STATE = "flaky_transform"
RETRY_ATTEMPTS = 2


def failing_transform_with_contracts_workflow() -> WorkflowYamlModel:
    """A transform that raises on every attempt (on_error fail), retried twice.

    It declares an input contract that the run leaves unmet (warn) and a schema-form
    output contract its output would break.
    """
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(
                f"{FLAKY_STATE}_node", [failing_script(MISSING_OUTPUT_FIELD)]
            )
        ],
        states=[
            transform_state(
                FLAKY_STATE,
                input_schema=input_contract({REQUIRED_FIELD: "string"}),
                output_schema=object_output_contract(
                    {"status": "string", MISSING_OUTPUT_FIELD: "integer"}
                ),
                retry_policy={**FAST_RETRY, "max_attempts": RETRY_ATTEMPTS},
            )
        ],
    )


# --- iteration -----------------------------------------------------------------------------

LIST_STATE = "list_items"
ITEM_STATE = "per_item"
COLLECT_STATE = "collect"
ITEM_FIELD = "name"
ITEMS = [{ITEM_FIELD: "alpha"}, {ITEM_FIELD: "beta"}]
# The tool's input_key namespace: a dict ``list_items`` writes beside the items. The item
# fields are still laid over it, so ``{{name}}`` resolves from the item.
TOOL_INPUT_KEY = "tool_settings"
TOOL_SETTINGS = {"label": "item"}


def iteration_workflow(node_kind: str, llm_model: str) -> WorkflowYamlModel:
    """``list_items`` writes two items; the first node of the iteration requires the item field ``name``.

    The tool variant sets ``input_key``: it narrows where the tool's arguments resolve, not
    what the node can read, so the item field still satisfies the input contract.
    """
    contract = {
        "input_schema": input_contract({ITEM_FIELD: "string"}),
        "runtime_validation": WARN,
        "next": {"state_id": COLLECT_STATE},
    }
    tools, assistants = [], []
    custom_nodes = [
        transform_node(
            f"{LIST_STATE}_node",
            [constant("items", ITEMS), constant(TOOL_INPUT_KEY, TOOL_SETTINGS)],
        ),
        transform_node(f"{COLLECT_STATE}_node", [constant("collected", "yes")]),
    ]
    if node_kind == TOOL:
        tools.append(
            code_executor_tool(
                f"{ITEM_STATE}_tool",
                "print('item {{name}}')",
                input_key=TOOL_INPUT_KEY,
            )
        )
        item_state = StateModel(id=ITEM_STATE, tool_id=f"{ITEM_STATE}_tool", **contract)
    elif node_kind == AGENT:
        assistants.append(plain_assistant(f"{ITEM_STATE}_agent", llm_model))
        item_state = StateModel(
            id=ITEM_STATE,
            assistant_id=f"{ITEM_STATE}_agent",
            task="Reply with: Processed {{name}}",
            resolve_dynamic_values_in_prompt=True,
            **contract,
        )
    else:
        custom_nodes.append(
            transform_node(f"{ITEM_STATE}_node", [constant("seen", "yes")])
        )
        item_state = transform_state(ITEM_STATE, **contract)
    return WorkflowYamlModel(
        enable_summarization_node=False,
        tools=tools,
        assistants=assistants,
        custom_nodes=custom_nodes,
        states=[
            transform_state(
                LIST_STATE, next_state={"state_id": ITEM_STATE, "iter_key": "items"}
            ),
            item_state,
            transform_state(COLLECT_STATE),
        ],
    )


# --- ineligible contracts ------------------------------------------------------------------

SHAPE_STATE = "shape"
SHAPE_OUTPUT = {"other": 1}

# Output contracts the runtime does not check: only a schema-form object contract is checked.
INELIGIBLE_OUTPUT_CONTRACTS = {
    "example-form": json.dumps({MISSING_OUTPUT_FIELD: "integer"}),
    "list-form": json.dumps([{MISSING_OUTPUT_FIELD: "integer"}]),
    "array-root": json.dumps(
        {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {MISSING_OUTPUT_FIELD: {"type": "integer"}},
                "required": [MISSING_OUTPUT_FIELD],
            },
        }
    ),
    "invalid": json.dumps(
        {
            "type": "object",
            "properties": {MISSING_OUTPUT_FIELD: {"type": "not-a-json-type"}},
            "required": [MISSING_OUTPUT_FIELD],
        }
    ),
    "absent": None,
}


def ineligible_output_workflow(output_schema: Optional[str]) -> WorkflowYamlModel:
    """A strict-mode transform with no input contract whose output lacks ``total``."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        runtime_validation=STRICT,
        custom_nodes=[
            transform_node(
                f"{SHAPE_STATE}_node",
                [constant(name, value) for name, value in SHAPE_OUTPUT.items()],
            )
        ],
        states=[transform_state(SHAPE_STATE, output_schema=output_schema)],
    )


SUMMARIZE_STATE = "summarize_history"


def summarize_conversation_workflow(llm_model: str) -> WorkflowYamlModel:
    """A summarize-conversation node with a strict schema-form output contract it never writes."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        runtime_validation=STRICT,
        assistants=[plain_assistant("talker", llm_model)],
        custom_nodes=[
            CustomNodeModel(
                id=f"{SUMMARIZE_STATE}_node",
                custom_node_id="summarize_conversation_node",
                model=llm_model,
            )
        ],
        states=[
            StateModel(
                id="talk",
                assistant_id="talker",
                task="Reply with the word OK.",
                next={"state_id": SUMMARIZE_STATE},
            ),
            StateModel(
                id=SUMMARIZE_STATE,
                custom_node_id=f"{SUMMARIZE_STATE}_node",
                output_schema=object_output_contract({MISSING_OUTPUT_FIELD: "integer"}),
            ),
        ],
    )


def input_only_eligible_workflow() -> WorkflowYamlModel:
    """An eligible input contract the run leaves unmet, and an example-form output contract the output breaks."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(
                f"{SHAPE_STATE}_node",
                [constant(name, value) for name, value in SHAPE_OUTPUT.items()],
            )
        ],
        states=[
            transform_state(
                SHAPE_STATE,
                input_schema=input_contract({REQUIRED_FIELD: "string"}),
                output_schema=INELIGIBLE_OUTPUT_CONTRACTS["example-form"],
                runtime_validation=WARN,
            )
        ],
    )


def extra_keys_workflow() -> WorkflowYamlModel:
    """Strict contracts that the run meets, with extra context keys and extra output fields beside them."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        runtime_validation=STRICT,
        custom_nodes=[
            transform_node(
                f"{SHAPE_STATE}_node",
                [constant("status", PRODUCED_STATUS), constant("extra_output", "yes")],
            )
        ],
        states=[
            transform_state(
                SHAPE_STATE,
                input_schema=input_contract({REQUIRED_FIELD: "string"}),
                output_schema=object_output_contract({"status": "string"}),
            )
        ],
    )


# --- provenance ----------------------------------------------------------------------------

SEED_STATE = "seed"
CONSUMER_STATE = "consume"
# The remover variant only: writes the field, then picks the branch that runs ``seed`` or goes straight to ``consume``.
LOAD_STATE = "load_customer"
KEEP_FLAG = "keep_customer"

PROVENANCE_PRODUCER = "producer"
PROVENANCE_REMOVER = "remover"
PROVENANCE_NONE = "none"


def provenance_workflow(variant: str) -> WorkflowYamlModel:
    """``consume`` requires ``customer_id`` (warn); ``seed`` decides why it is missing at run time.

    producer: ``seed`` maps ``customer_id``, but its script fails and ``on_error: skip`` drops it.
    remover: ``load_customer`` writes ``customer_id``; its condition (``keep_customer`` is false, so
        ``otherwise``) runs ``seed``, whose transition resets the field before ``consume``. The other branch
        goes straight to ``consume``. One alternative keeps the field, so the save-time linker reports a
        warning (not every alternative provides it) and the workflow saves; a straight removal on every path
        is a blocking error at save time.
    none: nothing writes ``customer_id``.
    """
    if variant == PROVENANCE_REMOVER:
        return _provenance_remover_workflow()
    on_error = "fail"
    if variant == PROVENANCE_PRODUCER:
        mappings = [failing_script(REQUIRED_FIELD)]
        on_error = "skip"
    else:
        mappings = [constant("other", "value")]
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(f"{SEED_STATE}_node", mappings, on_error=on_error),
            transform_node(f"{CONSUMER_STATE}_node", [constant("consumed", "yes")]),
        ],
        states=[
            transform_state(SEED_STATE, next_state={"state_id": CONSUMER_STATE}),
            _provenance_consumer_state(),
        ],
    )


def _provenance_remover_workflow() -> WorkflowYamlModel:
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(
                f"{LOAD_STATE}_node",
                [constant(REQUIRED_FIELD, "C-1"), constant(KEEP_FLAG, False)],
            ),
            transform_node(f"{SEED_STATE}_node", [constant("other", "value")]),
            transform_node(f"{CONSUMER_STATE}_node", [constant("consumed", "yes")]),
        ],
        states=[
            transform_state(
                LOAD_STATE,
                next_state={
                    "condition": {
                        "expression": KEEP_FLAG,
                        "then": CONSUMER_STATE,
                        "otherwise": SEED_STATE,
                    }
                },
            ),
            transform_state(
                SEED_STATE,
                next_state={
                    "state_id": CONSUMER_STATE,
                    "reset_keys_in_context_store": [REQUIRED_FIELD],
                },
            ),
            _provenance_consumer_state(),
        ],
    )


def _provenance_consumer_state():
    return transform_state(
        CONSUMER_STATE,
        input_schema=input_contract({REQUIRED_FIELD: "string"}),
        runtime_validation=WARN,
    )


def provenance_edited_workflow() -> WorkflowYamlModel:
    """The provenance workflow after an edit: ``seed`` now always writes ``customer_id``."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(f"{SEED_STATE}_node", [constant(REQUIRED_FIELD, "C-2")]),
            transform_node(f"{CONSUMER_STATE}_node", [constant("consumed", "yes")]),
        ],
        states=[
            transform_state(SEED_STATE, next_state={"state_id": CONSUMER_STATE}),
            transform_state(
                CONSUMER_STATE,
                input_schema=input_contract({REQUIRED_FIELD: "string"}),
                runtime_validation=WARN,
            ),
        ],
    )


# --- resume after an edit ------------------------------------------------------------------

PAUSED_STATE = "check_after_pause"
MARKER_FIELD = "config_marker"
ORIGINAL_MARKER = "original-config"
EDITED_MARKER = "edited-config"


def paused_workflow(edited: bool) -> WorkflowYamlModel:
    """``seed`` runs, then the run pauses before ``check_after_pause``, which requires ``customer_id``.

    Original: no node writes ``customer_id``; ``check_after_pause`` writes the original marker.
    Edited: ``seed`` writes ``customer_id`` (too late for this run, which already ran ``seed``)
    and ``check_after_pause`` writes the edited marker.
    """
    seed_mappings = [constant("other", "value")]
    if edited:
        seed_mappings.append(constant(REQUIRED_FIELD, "C-3"))
    marker = EDITED_MARKER if edited else ORIGINAL_MARKER
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(f"{SEED_STATE}_node", seed_mappings),
            transform_node(f"{PAUSED_STATE}_node", [constant(MARKER_FIELD, marker)]),
        ],
        states=[
            transform_state(SEED_STATE, next_state={"state_id": PAUSED_STATE}),
            transform_state(
                PAUSED_STATE,
                input_schema=input_contract({REQUIRED_FIELD: "string"}),
                runtime_validation=WARN,
                interrupt_before=True,
            ),
        ],
    )


# --- findings cap --------------------------------------------------------------------------

WIDE_STATE = "wide_input"
WIDE_FIELD_COUNT = 105


def wide_input_contract_workflow() -> WorkflowYamlModel:
    """The entry node requires 105 string fields, in warn mode; a plain-text run provides none of them."""
    required = {f"field_{index:03d}": "string" for index in range(WIDE_FIELD_COUNT)}
    return WorkflowYamlModel(
        enable_summarization_node=False,
        custom_nodes=[
            transform_node(f"{WIDE_STATE}_node", [constant("loaded", "yes")])
        ],
        states=[
            transform_state(
                WIDE_STATE,
                input_schema=input_contract(required),
                runtime_validation=WARN,
            )
        ],
    )
