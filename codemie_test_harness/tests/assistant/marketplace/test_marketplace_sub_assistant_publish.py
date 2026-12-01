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

"""API test for marketplace publish of sub-assistants and an unavailable MCP link.

``_publish_sub_assistants`` now runs ``MCPAccessControlService.validate_on_save`` on
the ``mcp_servers`` settings of every sub-assistant before any of them is saved,
closing the gap where publish could write MCP data with no catalog check.
"""

import pytest
from hamcrest import all_of, assert_that, contains_string, equal_to, has_length
from requests import HTTPError

from codemie_sdk.models.assistant import (
    AssistantUpdateRequest,
    SubAssistantPublishSettings,
)
from codemie_test_harness.tests.enums.tools import CliMcpServer
from codemie_test_harness.tests.test_data.marketplace_approval_gate_test_data import (
    PENDING_REVIEW,
    build_marketplace_submission,
)
from codemie_test_harness.tests.test_data.mcp_link_test_data import (
    catalog_unavailable_message,
    link_server,
)
from codemie_test_harness.tests.test_data.mcp_secret_masking_test_data import (
    CLI_LS_ENTRIES,
    CLI_LS_PROMPT,
    SUB_ASSISTANT_PUBLISH_REJECTIONS,
    build_cli_server,
    build_sub_assistant_server,
)
from codemie_test_harness.tests.utils.base_utils import (
    assert_tool_triggered,
    get_random_name,
)
from codemie_test_harness.tests.utils.mcp_secret_utils import (
    assert_masked_secrets_error,
    destination_view,
    find_server,
)


@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_publish_rejects_unavailable_sub_assistant_mcp_link(
    assistant_factory,
    assistant_utils,
    marketplace_management_utils,
    marketplace_core_gates,
    client,
    catalog_mcp_config,
):
    # @case mcp-link-predicate-save-validation_TC_008
    config = catalog_mcp_config()
    server_name = get_random_name()
    link = link_server(name=server_name, mcp_config_id=config.id, enabled=True)
    sub_submission = build_marketplace_submission(marketplace_core_gates)
    sub = assistant_factory.create(
        description=sub_submission.description,
        system_prompt=sub_submission.system_prompt,
        mcp_servers=[link],
    )
    parent_submission = build_marketplace_submission(marketplace_core_gates)
    parent = assistant_factory.create(
        description=parent_submission.description,
        system_prompt=parent_submission.system_prompt,
        assistant_ids=[sub.id],
    )

    # The catalog config's usage_count only reaches zero once the sub-assistant's own
    # stored mcp_servers no longer references it, so drop that stored link first; the
    # publish call's own SubAssistantPublishSettings payload below re-asserts an
    # enabled link to the (now dead) config id, which is what the publish-time catalog
    # check actually validates -- confirmed live (the payload's mcp_servers are applied
    # to the sub-assistant in-memory before the publish save, not the assistant's own
    # pre-existing stored link).
    full_sub = assistant_utils.get_assistant_by_id(sub.id)
    assistant_utils.update_assistant(
        sub.id,
        AssistantUpdateRequest(
            name=full_sub.name,
            description=full_sub.description or "",
            system_prompt=full_sub.system_prompt,
            project=full_sub.project,
            llm_model_type=full_sub.llm_model_type,
            mcp_servers=[],
        ),
    )

    # The sub-assistant's linked catalog config is now unavailable.
    client.mcp_configs.delete(config.id)

    with pytest.raises(HTTPError) as exc_info:
        marketplace_management_utils.publish(
            parent.id,
            parent_submission.categories,
            sub_assistants_settings=[
                SubAssistantPublishSettings(assistant_id=sub.id, mcp_servers=[link])
            ],
        )

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    assert_that(
        response.json()["error"]["message"],
        equal_to(catalog_unavailable_message(server_name)),
    )

    # No sub-assistant copy was saved: the rejected publish must not apply the
    # payload's (dead-link) mcp_servers to the sub-assistant's stored state, which
    # is still the empty list this test set above.
    stored_sub = assistant_utils.get_assistant_by_id(sub.id)
    assert_that(stored_sub.mcp_servers, has_length(0))


@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize(
    "sub_assistant_factory",
    [
        pytest.param("pending_assistant", id="sub_pending"),
        pytest.param("approved_assistant", id="sub_approved"),
    ],
)
def test_parent_publish_with_masked_sub_assistant_settings_keeps_stored_secrets(
    request, marketplace_submitter, draft_assistant, sub_assistant_factory
):
    # @case assistant-responses-return-inline-mcp_TC_008
    server = build_cli_server()
    sub = request.getfixturevalue(sub_assistant_factory)(mcp_servers=[server])
    masked_servers = marketplace_submitter.assistant_utils.get_assistant_by_id(
        sub.id
    ).mcp_servers
    parent = draft_assistant(assistant_ids=[sub.id])

    # The settings carry the sub-assistant's servers as read: masked, same destination.
    response = marketplace_submitter.management.publish(
        parent.id,
        parent.categories,
        sub_assistants_settings=[
            SubAssistantPublishSettings(assistant_id=sub.id, mcp_servers=masked_servers)
        ],
    )

    assert_that(
        response["marketplace_status"],
        equal_to(PENDING_REVIEW),
        "the publish must be accepted (no 409 for the reviewed sub-assistant)",
    )
    # cli-mcp-server cannot start with a masked ALLOWED_DIR; a listing of ALLOWED_DIR
    # shows the sub-assistant kept its stored values.
    answer, triggered_tools = marketplace_submitter.assistant_utils.ask_assistant(
        sub, CLI_LS_PROMPT, minimal_response=False
    )
    assert_tool_triggered(CliMcpServer.RUN_COMMAND, triggered_tools)
    assert_that(
        answer,
        all_of(*[contains_string(entry) for entry in CLI_LS_ENTRIES]),
        "the sub-assistant's CLI tool must list ALLOWED_DIR with its stored env values",
    )


@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("change, masked_fields", SUB_ASSISTANT_PUBLISH_REJECTIONS)
def test_parent_publish_with_unresolvable_sub_assistant_mask_is_refused(
    marketplace_submitter, draft_assistant, change, masked_fields
):
    # @case assistant-responses-return-inline-mcp_TC_009
    server = build_sub_assistant_server()
    sub = draft_assistant(mcp_servers=[server])
    before = marketplace_submitter.assistant_utils.get_assistant_by_id(sub.id)
    sent = change(find_server(before.mcp_servers, server.name), None)
    parent = draft_assistant(assistant_ids=[sub.id])

    with pytest.raises(HTTPError) as exc_info:
        marketplace_submitter.management.publish(
            parent.id,
            parent.categories,
            sub_assistants_settings=[
                SubAssistantPublishSettings(assistant_id=sub.id, mcp_servers=[sent])
            ],
        )

    assert_masked_secrets_error(
        exc_info.value.response,
        server.name,
        masked_fields,
        prefix=f"Sub-assistant '{sub.name}' ({sub.id}): ",
    )
    after = marketplace_submitter.assistant_utils.get_assistant_by_id(sub.id)
    assert_that(
        [destination_view(stored) for stored in after.mcp_servers],
        equal_to([destination_view(stored) for stored in before.mcp_servers]),
        "a refused publish must leave the sub-assistant's server as it was",
    )
