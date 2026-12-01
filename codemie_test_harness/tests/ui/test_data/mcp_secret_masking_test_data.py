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

"""UI test data for inline MCP server secrets on the assistant form."""

from codemie_sdk.models.assistant import MCPServerDetails
from codemie_test_harness.tests.test_data.mcp_secret_masking_test_data import (
    MASK,
    env_fields,
    masked_secrets_listing,
    with_changed_args,
)

# Tool of the CLI MCP server as Step 2 (Select Tools) labels it.
CLI_MCP_TOOL_LABEL = "Run Command"


def mcp_json_config(server: MCPServerDetails) -> str:
    """The server's configuration as the "Configuration (JSON format)" field takes it."""
    return server.config.model_dump_json(indent=2, exclude_none=True)


def masked_mcp_json_config(
    server: MCPServerDetails, changed_destination: bool = False
) -> str:
    """The configuration with every env value masked, as the editor of a saved server
    shows it; with ``changed_destination`` the server also gets one more argument."""
    masked = server.model_copy(deep=True)
    masked.config.env = {key: MASK for key in server.config.env}
    if changed_destination:
        masked = with_changed_args(masked)
    return mcp_json_config(masked)


def masked_secrets_message(server: MCPServerDetails) -> str:
    """The backend's 400 message naming the server and each masked env field."""
    return masked_secrets_listing(server.name, env_fields(server))
