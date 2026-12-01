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

"""API tests for the masking of inline MCP server secrets of assistants.

Every response that carries an assistant's ``mcp_servers`` returns each inline secret as
``********``. A write that sends a mask back keeps the stored value only when the server's
destination is unchanged; any other mask is refused with a 400 naming the server and the
field. The MCP test and tools-list calls fill masks from the stored server of an
assistant the caller may write.
"""

import uuid

import pytest
from hamcrest import (
    all_of,
    assert_that,
    contains_string,
    empty,
    equal_to,
    has_item,
    has_items,
    has_length,
    only_contains,
)
from requests import HTTPError

from codemie_sdk.models.assistant import SubAssistantPublishSettings
from codemie_test_harness.tests.enums.tools import CliMcpServer
from codemie_test_harness.tests.test_data.marketplace_approval_gate_test_data import (
    build_marketplace_submission,
)
from codemie_test_harness.tests.test_data.mcp_secret_masking_test_data import (
    CLI_LS_ENTRIES,
    CLI_LS_PROMPT,
    CLI_MCP_TOOL_NAMES,
    MASKED_CREATE_REJECTIONS,
    MASKED_UPDATE_REJECTIONS,
    MCP_CALL_ROUTES,
    REAL_VALUE_UPDATES,
    build_all_secrets_server,
    build_cli_server,
    build_destination_server,
    build_header_secret_server,
    build_integration_reference_server,
    build_masked_header_server,
    env_fields,
    masked_env,
    with_changed_args,
    with_new_header_secret,
    with_real_secrets,
)
from codemie_test_harness.tests.utils.assistant_utils import AssistantUtils
from codemie_test_harness.tests.utils.base_utils import (
    assert_error_details,
    assert_tool_triggered,
    get_random_name,
)
from codemie_test_harness.tests.utils.mcp_secret_utils import (
    assert_masked_secrets_error,
    assert_no_clear_text_secrets,
    destination_view,
    find_server,
    mcp_secret_view,
)

# Message of the access check that guards a write (backend raise_access_denied("update")).
NO_WRITE_ACCESS_MESSAGE = (
    "You do not have the necessary permissions to update this entity."
)


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("assistant_reader", ["owner", "shared_reader"], indirect=True)
def test_assistant_reads_return_inline_mcp_secrets_masked(
    assistant_factory, assistant_utils, assistant_reader
):
    # @case assistant-responses-return-inline-mcp_TC_001
    original = build_all_secrets_server()
    created = assistant_factory.create(mcp_servers=[original.server])
    full = assistant_utils.get_assistant_by_id(created.id)
    # A second version, with a new real header value, so there is a compare to read.
    updated = with_new_header_secret(original)
    assistant_utils.resave_assistant(full, mcp_servers=[updated.server])
    server_name = original.server.name
    reader = assistant_reader(created.id)

    detail = reader.assistants.get(created.id)
    assert_that(
        mcp_secret_view(find_server(detail.mcp_servers, server_name)),
        equal_to(updated.masked_view),
        "the detail must mask every secret and keep keys and other fields",
    )
    assert_no_clear_text_secrets(detail, updated.secrets, "the assistant detail")

    by_slug = reader.assistants.get_by_slug(full.slug)
    assert_that(
        mcp_secret_view(find_server(by_slug.mcp_servers, server_name)),
        equal_to(updated.masked_view),
        "the read by slug must mask every secret and keep keys and other fields",
    )
    assert_no_clear_text_secrets(by_slug, updated.secrets, "the read by slug")

    listed = reader.assistants.list(
        minimal_response=False, filters={"search": created.name}
    )
    entries = [entry for entry in listed if entry.id == created.id]
    assert_that(entries, has_length(1), "the full list must hold the assistant")
    assert_that(
        mcp_secret_view(find_server(entries[0].mcp_servers, server_name)),
        equal_to(updated.masked_view),
        "the full list must mask every secret and keep keys and other fields",
    )
    assert_no_clear_text_secrets(entries[0], updated.secrets, "the full list")

    minimal = AssistantUtils(reader).list_assistants_response(
        minimal_response=True, filters={"search": created.name}
    )
    assert_that(minimal.status_code, equal_to(200), minimal.text)
    assert_that(
        [entry["id"] for entry in minimal.json()["data"]],
        has_item(created.id),
        "the minimal list must hold the assistant",
    )
    assert_no_clear_text_secrets(minimal.text, updated.secrets, "the minimal list")

    versions = reader.assistants.list_versions(created.id)
    assert_that(versions, has_length(2), "create and the MCP update give two versions")
    assert_that(
        [
            mcp_secret_view(find_server(version.mcp_servers, server_name))
            for version in versions
        ],
        only_contains(equal_to(updated.masked_view)),
        "every listed version must mask every secret",
    )
    assert_no_clear_text_secrets(versions, updated.secrets, "the versions list")

    version_1 = reader.assistants.get_version(created.id, 1)
    assert_that(
        mcp_secret_view(find_server(version_1.mcp_servers, server_name)),
        equal_to(updated.masked_view),
        "version 1 must mask every secret",
    )
    assert_no_clear_text_secrets(version_1, updated.secrets, "version 1")

    comparison = reader.assistants.compare_versions(created.id, 1, 2)
    assert_no_clear_text_secrets(
        comparison, updated.secrets, "the compare of versions 1 and 2"
    )


@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_published_orchestrator_masks_sub_assistant_mcp_secrets_for_non_owner(
    assistant_factory,
    marketplace_management_utils,
    marketplace_core_gates,
    platform_user,
):
    # @case assistant-responses-return-inline-mcp_TC_002
    secret = build_all_secrets_server()
    sub_content = build_marketplace_submission(marketplace_core_gates)
    sub = assistant_factory.create(
        description=sub_content.description,
        system_prompt=sub_content.system_prompt,
        categories=sub_content.categories,
        mcp_servers=[secret.server],
    )
    parent_content = build_marketplace_submission(marketplace_core_gates)
    parent = assistant_factory.create(
        description=parent_content.description,
        system_prompt=parent_content.system_prompt,
        categories=parent_content.categories,
        assistant_ids=[sub.id],
    )
    # The harness admin publishes: the parent and its sub-assistant skip the queue.
    marketplace_management_utils.publish(
        parent.id,
        parent_content.categories,
        sub_assistants_settings=[
            SubAssistantPublishSettings(
                assistant_id=sub.id, categories=sub_content.categories
            )
        ],
    )

    detail = platform_user.client.assistants.get(parent.id)

    nested = [entry for entry in detail.nested_assistants or [] if entry.id == sub.id]
    assert_that(nested, has_length(1), "the detail must list the sub-assistant")
    assert_that(
        mcp_secret_view(find_server(nested[0].mcp_servers, secret.server.name)),
        equal_to(secret.masked_view),
        "a non-owner must get the sub-assistant's MCP secrets masked",
    )
    assert_no_clear_text_secrets(detail, secret.secrets, "the orchestrator detail")


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_masked_resave_keeps_stored_mcp_secrets(
    assistant_factory, assistant_utils, mcp_integration_factory
):
    # @case assistant-responses-return-inline-mcp_TC_003
    integration = mcp_integration_factory()
    server = build_cli_server(settings=integration)
    created = assistant_factory.create(mcp_servers=[server])
    full = assistant_utils.get_assistant_by_id(created.id)
    versions_before = len(assistant_utils.list_assistant_versions(created.id))

    # The read masks every env value; the update sends them back as read.
    assistant_utils.resave_assistant(full)

    stored = find_server(
        assistant_utils.get_assistant_by_id(created.id).mcp_servers, server.name
    )
    assert_that(
        len(assistant_utils.list_assistant_versions(created.id)),
        equal_to(versions_before),
        "a save that changes nothing must not create a version",
    )
    assert_that(
        stored.settings.id,
        equal_to(integration.id),
        "the integration referenced by id must stay the stored one",
    )

    # cli-mcp-server cannot start with a masked ALLOWED_DIR nor run `ls` with masked
    # ALLOWED_COMMANDS, so a listing of ALLOWED_DIR shows the stored values were used.
    response, triggered_tools = assistant_utils.ask_assistant(
        created, CLI_LS_PROMPT, minimal_response=False
    )
    assert_tool_triggered(CliMcpServer.RUN_COMMAND, triggered_tools)
    assert_that(
        response,
        all_of(*[contains_string(entry) for entry in CLI_LS_ENTRIES]),
        "the CLI tool must list ALLOWED_DIR with the stored env values",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("change, masked_fields", MASKED_UPDATE_REJECTIONS)
def test_masked_update_with_changed_destination_is_refused(
    assistant_factory,
    assistant_utils,
    mcp_integration_factory,
    change,
    masked_fields,
):
    # @case assistant-responses-return-inline-mcp_TC_005
    server = build_destination_server(mcp_integration_factory())
    created = assistant_factory.create(mcp_servers=[server])
    full = assistant_utils.get_assistant_by_id(created.id)
    versions_before = len(assistant_utils.list_assistant_versions(created.id))
    sent = change(find_server(full.mcp_servers, server.name), mcp_integration_factory)

    with pytest.raises(HTTPError) as exc_info:
        assistant_utils.resave_assistant(full, mcp_servers=[sent])

    assert_masked_secrets_error(exc_info.value.response, sent.name, masked_fields)
    after = assistant_utils.get_assistant_by_id(created.id)
    assert_that(
        [destination_view(stored) for stored in after.mcp_servers],
        equal_to([destination_view(stored) for stored in full.mcp_servers]),
        "a refused update must leave the stored server as it was",
    )
    assert_that(
        len(assistant_utils.list_assistant_versions(created.id)),
        equal_to(versions_before),
        "a refused update must not create a version",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("change", REAL_VALUE_UPDATES)
def test_update_with_real_mcp_secrets_is_saved(
    assistant_factory, assistant_utils, mcp_integration_factory, change
):
    # @case assistant-responses-return-inline-mcp_TC_006
    server = build_destination_server(mcp_integration_factory())
    created = assistant_factory.create(mcp_servers=[server])
    full = assistant_utils.get_assistant_by_id(created.id)
    sent = change(
        with_real_secrets(find_server(full.mcp_servers, server.name)),
        mcp_integration_factory,
    )

    assistant_utils.resave_assistant(full, mcp_servers=[sent])

    stored = find_server(
        assistant_utils.get_assistant_by_id(created.id).mcp_servers, sent.name
    )
    assert_that(
        destination_view(stored),
        equal_to(destination_view(sent)),
        "the update with real values must be stored as sent",
    )
    assert_that(
        stored.config.env,
        equal_to(masked_env(sent)),
        "the stored env holds exactly the sent keys, read back masked",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("build_server, masked_field", MASKED_CREATE_REJECTIONS)
def test_create_with_masked_mcp_secret_is_refused(
    assistant_utils, cleanup_cloned_assistants, build_server, masked_field
):
    # @case assistant-responses-return-inline-mcp_TC_007
    server = build_server()
    name = get_random_name()
    # Deleted after the test only if the create was wrongly accepted.
    cleanup_cloned_assistants.append(name)

    with pytest.raises(HTTPError) as exc_info:
        assistant_utils.send_create_assistant_request(
            mcp_servers=[server], assistant_name=name
        )

    assert_masked_secrets_error(exc_info.value.response, server.name, [masked_field])
    assert_that(
        assistant_utils.get_assistants(filters={"search": name}),
        empty(),
        "a refused create must not save the assistant",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_clone_with_masked_mcp_secret_is_refused(
    assistant_factory, assistant_utils, cleanup_cloned_assistants
):
    # @case assistant-responses-return-inline-mcp_TC_007
    server = build_header_secret_server()
    source = assistant_factory.create(mcp_servers=[server])
    masked_servers = assistant_utils.get_assistant_by_id(source.id).mcp_servers
    clone_name = get_random_name()
    # Deleted after the test only if the clone was wrongly accepted.
    cleanup_cloned_assistants.append(clone_name)

    with pytest.raises(HTTPError) as exc_info:
        assistant_utils.clone_assistant_api(
            source.id, mcp_servers=masked_servers, name=clone_name
        )

    assert_masked_secrets_error(
        exc_info.value.response, server.name, ["headers.Authorization"]
    )
    assert_that(
        assistant_utils.get_assistants(filters={"search": clone_name}),
        empty(),
        "a refused clone must not save the assistant",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_create_with_masked_copy_of_referenced_integration_is_accepted(
    assistant_factory, assistant_utils, mcp_integration_factory
):
    # @case assistant-responses-return-inline-mcp_TC_007
    integration = mcp_integration_factory()
    server = build_integration_reference_server(integration)

    created = assistant_factory.create(mcp_servers=[server])

    stored = find_server(
        assistant_utils.get_assistant_by_id(created.id).mcp_servers, server.name
    )
    assert_that(
        stored.settings.id,
        equal_to(integration.id),
        "the server must keep the integration referenced by id",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_mcp_test_fills_masked_secrets_from_stored_server(
    assistant_factory, assistant_utils, client
):
    # @case assistant-responses-return-inline-mcp_TC_010
    server = build_cli_server()
    created = assistant_factory.create(mcp_servers=[server])
    masked = find_server(
        assistant_utils.get_assistant_by_id(created.id).mcp_servers, server.name
    )
    assert_that(masked.config.env, equal_to(masked_env(server)), "the read masks env")

    result = client.assistants.test_mcp_server(masked, assistant_id=created.id)

    assert_that(result.success, equal_to(True), result.message)


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_mcp_tools_fill_masked_secrets_from_stored_server(
    assistant_factory, assistant_utils, client
):
    # @case assistant-responses-return-inline-mcp_TC_010
    server = build_cli_server()
    created = assistant_factory.create(mcp_servers=[server])
    masked = find_server(
        assistant_utils.get_assistant_by_id(created.id).mcp_servers, server.name
    )
    assert_that(masked.config.env, equal_to(masked_env(server)), "the read masks env")

    toolkits = client.assistants.get_mcp_tools(masked, assistant_id=created.id)

    assert_that(
        [tool.name for toolkit in toolkits for tool in toolkit.tools],
        has_items(*CLI_MCP_TOOL_NAMES),
        "the stored server must start and list its tools",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("route", MCP_CALL_ROUTES)
def test_mcp_call_without_write_access_is_refused(
    assistant_factory, assistant_utils, shared_reader, route
):
    # @case assistant-responses-return-inline-mcp_TC_011
    server = build_cli_server()
    created = assistant_factory.create(mcp_servers=[server])
    masked = find_server(
        assistant_utils.get_assistant_by_id(created.id).mcp_servers, server.name
    )
    reader = shared_reader(created.id)

    with pytest.raises(HTTPError) as exc_info:
        getattr(reader.assistants, route)(masked, assistant_id=created.id)

    assert_error_details(exc_info.value.response, 401, NO_WRITE_ACCESS_MESSAGE)


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("route", MCP_CALL_ROUTES)
def test_mcp_call_for_unknown_assistant_is_not_found(client, route):
    # @case assistant-responses-return-inline-mcp_TC_011
    server = build_masked_header_server()

    with pytest.raises(HTTPError) as exc_info:
        getattr(client.assistants, route)(server, assistant_id=str(uuid.uuid4()))

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(404), response.text)


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("route", MCP_CALL_ROUTES)
def test_mcp_call_with_changed_destination_refuses_masked_secrets(
    assistant_factory, assistant_utils, client, route
):
    # @case assistant-responses-return-inline-mcp_TC_011
    server = build_cli_server()
    created = assistant_factory.create(mcp_servers=[server])
    masked = find_server(
        assistant_utils.get_assistant_by_id(created.id).mcp_servers, server.name
    )

    with pytest.raises(HTTPError) as exc_info:
        getattr(client.assistants, route)(
            with_changed_args(masked), assistant_id=created.id
        )

    assert_masked_secrets_error(
        exc_info.value.response, server.name, env_fields(server)
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("route", MCP_CALL_ROUTES)
def test_mcp_call_without_assistant_refuses_masked_secrets(
    assistant_factory, assistant_utils, client, route
):
    # @case assistant-responses-return-inline-mcp_TC_011
    server = build_cli_server()
    created = assistant_factory.create(mcp_servers=[server])
    masked = find_server(
        assistant_utils.get_assistant_by_id(created.id).mcp_servers, server.name
    )

    with pytest.raises(HTTPError) as exc_info:
        getattr(client.assistants, route)(masked)

    assert_masked_secrets_error(
        exc_info.value.response, server.name, env_fields(server)
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_virtual_assistant_with_masked_mcp_secret_is_refused(
    assistant_utils, default_llm
):
    # @case assistant-responses-return-inline-mcp_TC_015
    server = build_masked_header_server()

    with pytest.raises(HTTPError) as exc_info:
        assistant_utils.ask_virtual_assistant(
            default_llm.base_name, [server], "Say hello"
        )

    assert_masked_secrets_error(
        exc_info.value.response, server.name, ["headers.Authorization"]
    )
