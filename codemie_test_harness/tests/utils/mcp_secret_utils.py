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

"""Views and checks of inline MCP server secrets in assistant responses."""

import json
from typing import Iterable, Optional

from hamcrest import all_of, assert_that, contains_string, empty, equal_to, starts_with

from codemie_sdk.models.assistant import MCPServerConfig, MCPServerDetails
from codemie_sdk.models.integration import Integration
from codemie_test_harness.tests.test_data.mcp_secret_masking_test_data import (
    MASKED_SECRETS_MESSAGE,
)


def _credentials(section: Optional[Integration]) -> Optional[dict]:
    if section is None:
        return None
    return {value.key: value.value for value in section.credential_values}


def mcp_secret_view(server: MCPServerDetails) -> dict:
    """The secret slots of a server and the fields beside them that must not change."""
    config = server.config or MCPServerConfig()
    return {
        "name": server.name,
        "url": config.url,
        "command": config.command,
        "headers": config.headers,
        "env": config.env,
        "auth_token": config.auth_token,
        "auth_config": config.auth_config,
        "settings": _credentials(server.settings),
        "mcp_connect_auth_token": _credentials(server.mcp_connect_auth_token),
    }


def destination_view(server: MCPServerDetails) -> dict:
    """Where a server sends its secrets: what a masked value may not be moved away from."""
    config = server.config or MCPServerConfig()
    return {
        "name": server.name,
        "url": config.url,
        "env_keys": sorted(config.env or {}),
        "token_url": (config.auth_config or {}).get("token_url"),
        "integration_id": server.settings.id if server.settings else None,
    }


def find_server(servers: Iterable[MCPServerDetails], name: str) -> MCPServerDetails:
    """The server of that name; fails the test when there is none."""
    matches = [server for server in servers or [] if server.name == name]
    assert_that(
        [server.name for server in matches],
        equal_to([name]),
        f"expected exactly one MCP server named '{name}'",
    )
    return matches[0]


def _as_text(payload) -> str:
    if hasattr(payload, "model_dump_json"):
        return payload.model_dump_json()
    if isinstance(payload, str):
        return payload
    if isinstance(payload, list):
        return "\n".join(_as_text(item) for item in payload)
    return json.dumps(payload, default=str)


def assert_no_clear_text_secrets(payload, secrets: Iterable[str], where: str) -> None:
    """No secret value appears anywhere in the payload (a model, dict, list or text)."""
    text = _as_text(payload)
    assert_that(
        [secret for secret in secrets if secret in text],
        empty(),
        f"MCP secrets returned in clear text in {where}",
    )


def assert_masked_secrets_error(
    response, server_name: str, fields: Iterable[str], prefix: str = ""
) -> None:
    """A 400 whose message is the masked-secrets message naming the server and each field.

    ``prefix`` is what precedes the message, e.g. the sub-assistant a publish names.
    """
    assert_that(response.status_code, equal_to(400), response.text)
    message = response.json().get("error", {}).get("message", "")
    assert_that(
        message,
        all_of(
            starts_with(f"{prefix}{MASKED_SECRETS_MESSAGE}"),
            contains_string(f" {server_name}: "),
            *[contains_string(field) for field in fields],
        ),
        "the 400 must name the server and every masked field it cannot resolve",
    )
