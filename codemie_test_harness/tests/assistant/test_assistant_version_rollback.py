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

"""API tests for restoring an assistant version whose MCP link became unavailable.

A rollback never blocks on an unavailable catalog link the way a normal save does:
``MCPAccessControlService.restore_mcp_servers`` disables the link instead and the
rollback response reports it in ``disabledMcpServers`` (camelCase at the top level;
each entry's own ``name``/``mcp_config_id``/``reason`` stays snake_case) -- confirmed
live against the backend's raw, unparsed response.
"""

import pytest
from hamcrest import (
    all_of,
    assert_that,
    contains_string,
    equal_to,
    has_key,
    has_length,
    is_not,
    only_contains,
)

from codemie_sdk.models.assistant import AssistantUpdateRequest
from codemie_sdk.models.mcp_config import MCPConfigUpdateRequest
from codemie_test_harness.tests.enums.tools import CliMcpServer
from codemie_test_harness.tests.test_data.mcp_link_test_data import link_server
from codemie_test_harness.tests.test_data.mcp_secret_masking_test_data import (
    CLI_LS_ENTRIES,
    CLI_LS_PROMPT,
    CLI_OTHER_ALLOWED_DIR,
    build_cli_server,
    masked_env,
    with_allowed_dir,
)
from codemie_test_harness.tests.utils.base_utils import (
    assert_tool_triggered,
    get_random_name,
)
from codemie_test_harness.tests.utils.mcp_secret_utils import find_server

# The version created at assistant creation time, before the "save a new version"
# step below creates version 2. It is the target of every rollback in this file.
_INITIAL_VERSION_NUMBER = 1


@pytest.mark.parametrize(
    "catalog_state, expected_reason",
    [
        pytest.param("missing", "missing", id="missing"),
        pytest.param("inactive", "inactive", id="inactive"),
        pytest.param("not_public", "not_public", id="not_public"),
        pytest.param("active", None, id="no_disable_needed_empty_list"),
    ],
)
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_rollback_disables_and_reports_unavailable_link(
    assistant_factory,
    assistant_utils,
    client,
    catalog_mcp_config,
    catalog_state,
    expected_reason,
):
    # @case mcp-link-predicate-save-validation_TC_005
    config = catalog_mcp_config()
    server_name = get_random_name()
    server = link_server(name=server_name, mcp_config_id=config.id, enabled=True)
    created = assistant_factory.create(mcp_servers=[server])
    # assistant_factory.create() returns the minimal list-response entity
    # (client.assistants.list(minimal_response=True) by default); system_prompt/
    # project/llm_model_type only exist on the full Assistant detail object.
    full_created = assistant_utils.get_assistant_by_id(created.id)

    # Save a new version (version 2) while the catalog entry is still active, so the
    # update's own validate_on_save does not reject it; version 1 still holds the link.
    assistant_utils.update_assistant(
        created.id,
        AssistantUpdateRequest(
            name=full_created.name,
            description="Version 2 - unrelated change",
            system_prompt=full_created.system_prompt,
            project=full_created.project,
            llm_model_type=full_created.llm_model_type,
        ),
    )

    if catalog_state == "missing":
        client.mcp_configs.delete(config.id)
    elif catalog_state == "inactive":
        client.mcp_configs.update(config.id, MCPConfigUpdateRequest(is_active=False))
    elif catalog_state == "not_public":
        client.mcp_configs.update(config.id, MCPConfigUpdateRequest(is_public=False))
    # catalog_state == "active": leave the catalog entry available.

    response = assistant_utils.rollback_to_version(created.id, _INITIAL_VERSION_NUMBER)

    # AssistantService.rollback_to_version() is pre-existing (out of this run's SDK
    # scope) and returns the backend's raw dict unparsed: the wrapper's own field
    # serializes as camelCase (disabledMcpServers) even though its nested entries
    # stay snake_case (name, mcp_config_id, reason) -- confirmed live.
    if expected_reason is None:
        assert_that(response["disabledMcpServers"], equal_to([]))
    else:
        assert_that(response["disabledMcpServers"], has_length(1))
        disabled = response["disabledMcpServers"][0]
        assert_that(disabled["name"], equal_to(server_name))
        assert_that(disabled["mcp_config_id"], equal_to(config.id))
        assert_that(disabled["reason"], equal_to(expected_reason))

    restored = assistant_utils.get_assistant_by_id(created.id)
    restored_server = next(
        entry for entry in restored.mcp_servers if entry.mcp_config_id == config.id
    )
    assert_that(restored_server.enabled, equal_to(expected_reason is None))


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_rollback_after_masked_reads_restores_stored_mcp_secrets(
    assistant_factory, assistant_utils
):
    # @case assistant-responses-return-inline-mcp_TC_012
    server = build_cli_server()
    created = assistant_factory.create(mcp_servers=[server])
    full_created = assistant_utils.get_assistant_by_id(created.id)
    # Version 2 runs the CLI server in another directory, with real values.
    assistant_utils.resave_assistant(
        full_created, mcp_servers=[with_allowed_dir(server, CLI_OTHER_ALLOWED_DIR)]
    )
    read_versions = [
        assistant_utils.get_assistant_version(created.id, number)
        for number in (_INITIAL_VERSION_NUMBER, _INITIAL_VERSION_NUMBER + 1)
    ]
    assert_that(
        [find_server(v.mcp_servers, server.name).config.env for v in read_versions],
        only_contains(equal_to(masked_env(server))),
        "both versions must be read with the env masked",
    )

    response = assistant_utils.rollback_to_version(created.id, _INITIAL_VERSION_NUMBER)

    assert_that(
        response,
        is_not(has_key("_rollback_fallback")),
        "the rollback route itself must succeed, not the SDK's update fallback",
    )
    # cli-mcp-server cannot start with a masked ALLOWED_DIR; a listing of version 1's
    # ALLOWED_DIR shows the rollback restored its real stored values.
    answer, triggered_tools = assistant_utils.ask_assistant(
        created, CLI_LS_PROMPT, minimal_response=False
    )
    assert_tool_triggered(CliMcpServer.RUN_COMMAND, triggered_tools)
    assert_that(
        answer,
        all_of(*[contains_string(entry) for entry in CLI_LS_ENTRIES]),
        "the CLI tool must list version 1's ALLOWED_DIR",
    )
