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

"""Test data for the masking of inline MCP server secrets in assistant responses.

A read of an assistant returns every inline MCP secret as ``MASK``: each non-empty value
of ``config.headers`` and ``config.env``, ``config.auth_token``, the credential-named keys
of ``config.auth_config`` and the ``credential_values`` of ``settings`` and
``mcp_connect_auth_token``. A write that sends a mask back keeps the stored value only
when the server's destination is unchanged; otherwise it is refused with a 400 naming the
server and each masked field.
"""

import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from typing import List, Optional

import pytest

from codemie_sdk.models.assistant import (
    MCPServerConfig,
    MCPServerDetails,
    PromptVariable,
)
from codemie_sdk.models.integration import (
    CredentialTypes,
    CredentialValues,
    Integration,
)
from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.test_data.mcp_server_test_data import CLI_MCP_SERVER
from codemie_test_harness.tests.utils.base_utils import get_random_name

# The mask a read puts in place of a secret (backend core/constants.py SENSITIVE_VALUE_MASK).
MASK = "********"
# A ten-asterisk value is treated as a mask on every write path too (mcp_secrets.py is_masked).
LEGACY_MASK = "*" * 10

# Start of the 400 message of a write that holds a mask it cannot resolve; the listing
# "<server>: <field>, <field>" follows it (mcp_secrets.py masked_secrets_error).
MASKED_SECRETS_MESSAGE = (
    "MCP server secrets are masked and cannot be used. Enter these values again."
)

MCP_SERVER_URL = "https://mcp.example.com/mcp"
OTHER_MCP_SERVER_URL = "https://mcp-other.example.com/mcp"
TOKEN_URL = "https://auth.example.com/oauth/token"
OTHER_TOKEN_URL = "https://auth-other.example.com/oauth/token"
API_HOST = "api.example.com"
OTHER_API_HOST = "api-other.example.com"
CLIENT_ID = "harness-client"

# The CLI MCP server runs `ls` in ALLOWED_DIR. These entries of its /usr listing
# (cli_mcp_server_test_data, "ls") are absent from a listing of any other directory the
# tests use, and the server cannot start or run `ls` with a mask in its env.
CLI_ALLOWED_DIR = CLI_MCP_SERVER.config.env["ALLOWED_DIR"]
CLI_OTHER_ALLOWED_DIR = "/tmp"
CLI_LS_ENTRIES = ("sbin", "share")
CLI_LS_PROMPT = (
    "execute command: 'ls'. Return the raw command output only. In case of error just "
    "explain the issue and do not try any other command."
)
# Tools the CLI MCP server lists (live check of POST /v1/assistants/mcp_tools).
CLI_MCP_TOOL_NAMES = ("run_command", "show_security_rules")


def secret_value() -> str:
    """A unique secret, so a test can look for it anywhere in a response body."""
    return f"secret-{uuid.uuid4().hex}"


def inline_credentials(key: str, value: str) -> Integration:
    """An integration section written inline (no id), so its value is a secret of the server."""
    return Integration(
        project_name=PROJECT,
        credential_type=CredentialTypes.MCP,
        credential_values=[CredentialValues(key=key, value=value)],
    )


def masked_integration_copy(integration: Integration) -> Integration:
    """The integration referenced by id, with every credential value masked."""
    copy = integration.model_copy(deep=True)
    copy.credential_values = [
        CredentialValues(key=value.key, value=MASK)
        for value in integration.credential_values
    ]
    return copy


def masked_secrets_listing(server_name: str, fields) -> str:
    """The masked-secrets 400 message for one server, its fields in the given order."""
    return f"{MASKED_SECRETS_MESSAGE} {server_name}: {', '.join(fields)}"


@dataclass
class SecretServer:
    """An MCP server as sent, how a read must return it, and its secret values."""

    server: MCPServerDetails
    masked_view: dict
    secrets: List[str] = field(default_factory=list)


def build_all_secrets_server() -> SecretServer:
    """An HTTP MCP server with a secret in every slot the masking covers.

    ``auth_config`` holds a credential key at the top level and a camelCase one nested
    below it; ``client_id``, ``token_url`` and ``type`` are not credential keys and come
    back as sent. ``REGION`` is masked although its value is not secret: every env value is.
    """
    header_token, header_key, env_key, auth_token = (secret_value() for _ in range(4))
    client_secret, access_token, settings_token, connect_token = (
        secret_value() for _ in range(4)
    )
    auth_config = {
        "type": "oauth2",
        "client_id": CLIENT_ID,
        "token_url": TOKEN_URL,
        "client_secret": client_secret,
        "credentials": {"accessToken": access_token},
    }
    server = MCPServerDetails(
        name=get_random_name(),
        description="MCP server holding every kind of inline secret",
        enabled=True,
        config=MCPServerConfig(
            url=MCP_SERVER_URL,
            type="streamable-http",
            headers={
                "Authorization": f"Bearer {header_token}",
                "X-Api-Key": header_key,
            },
            env={"API_KEY": env_key, "REGION": "eu-west-1"},
            auth_token=auth_token,
            auth_config=auth_config,
        ),
        settings=inline_credentials("TOKEN", settings_token),
        mcp_connect_auth_token=inline_credentials("AUTH", connect_token),
    )
    masked_view = {
        "name": server.name,
        "url": MCP_SERVER_URL,
        "command": None,
        "headers": {"Authorization": MASK, "X-Api-Key": MASK},
        "env": {"API_KEY": MASK, "REGION": MASK},
        "auth_token": MASK,
        "auth_config": {
            **auth_config,
            "client_secret": MASK,
            "credentials": {"accessToken": MASK},
        },
        "settings": {"TOKEN": MASK},
        "mcp_connect_auth_token": {"AUTH": MASK},
    }
    return SecretServer(
        server=server,
        masked_view=masked_view,
        secrets=[
            header_token,
            header_key,
            env_key,
            auth_token,
            client_secret,
            access_token,
            settings_token,
            connect_token,
        ],
    )


def with_new_header_secret(secret_server: SecretServer) -> SecretServer:
    """The same server with a new real Authorization header: an update that saves a new version."""
    new_token = secret_value()
    server = secret_server.server.model_copy(deep=True)
    server.config.headers["Authorization"] = f"Bearer {new_token}"
    return SecretServer(
        server=server,
        masked_view=secret_server.masked_view,
        secrets=[*secret_server.secrets, new_token],
    )


def build_cli_server(
    allowed_dir: str = CLI_ALLOWED_DIR, settings: Optional[Integration] = None
) -> MCPServerDetails:
    """The CLI MCP server under a unique name; its env values are its secrets."""
    server = deepcopy(CLI_MCP_SERVER)
    server.name = get_random_name()
    server.config.env = {**server.config.env, "ALLOWED_DIR": allowed_dir}
    server.settings = settings
    return server


def with_allowed_dir(server: MCPServerDetails, allowed_dir: str) -> MCPServerDetails:
    """A copy of the CLI server that runs in another directory."""
    server = server.model_copy(deep=True)
    server.config.env = {**server.config.env, "ALLOWED_DIR": allowed_dir}
    return server


def masked_env(server: MCPServerDetails) -> dict:
    """The env of the server as a read returns it: same keys, every value masked."""
    return {key: MASK for key in server.config.env}


def env_fields(server: MCPServerDetails) -> List[str]:
    """Field names the masked-secrets 400 gives the env values of the server."""
    return [f"env.{key}" for key in server.config.env]


def with_changed_args(server: MCPServerDetails) -> MCPServerDetails:
    """A copy of a stdio server with one more argument: a changed destination."""
    server = server.model_copy(deep=True)
    server.config.args = [*(server.config.args or []), "--changed"]
    return server


# The two calls that run an unsaved MCP server configuration: test it, or list its tools.
MCP_CALL_ROUTES = [
    pytest.param("test_mcp_server", id="mcp_test"),
    pytest.param("get_mcp_tools", id="mcp_tools"),
]


def _http_server(settings: Optional[Integration] = None, **config) -> MCPServerDetails:
    return MCPServerDetails(
        name=get_random_name(),
        description="Inline HTTP MCP server",
        enabled=True,
        config=MCPServerConfig(url=MCP_SERVER_URL, **config),
        settings=settings,
    )


# ------------------------------------------------------------------------------------
# Update of a stored server: destination rules
# ------------------------------------------------------------------------------------

# Masked fields of build_destination_server as a read returns it; the integration
# referenced by id is not one of them (its masked copy is exempt).
DESTINATION_SECRET_FIELDS = (
    "headers.Authorization",
    "env.API_KEY",
    "env.HOST",
    "auth_token",
    "auth_config.client_secret",
)


def build_destination_server(integration: Integration) -> MCPServerDetails:
    """An HTTP MCP server with secrets in headers, env, auth_token and auth_config,
    and an MCP integration referenced by id."""
    return _http_server(
        settings=integration,
        headers={"Authorization": f"Bearer {secret_value()}"},
        env={"API_KEY": secret_value(), "HOST": API_HOST},
        auth_token=secret_value(),
        auth_config={
            "client_id": CLIENT_ID,
            "token_url": TOKEN_URL,
            "client_secret": secret_value(),
        },
    )


def with_real_secrets(server: MCPServerDetails) -> MCPServerDetails:
    """A copy of a read server with every masked slot of build_destination_server filled
    with a new real value; the integration referenced by id stays as read."""
    server = server.model_copy(deep=True)
    server.config.headers = {
        key: f"Bearer {secret_value()}" for key in server.config.headers
    }
    server.config.env = {
        **server.config.env,
        "API_KEY": secret_value(),
        "HOST": API_HOST,
    }
    server.config.auth_token = secret_value()
    server.config.auth_config = {
        **server.config.auth_config,
        "client_secret": secret_value(),
    }
    return server


def _changed_url(server, make_integration):
    server = server.model_copy(deep=True)
    server.config.url = OTHER_MCP_SERVER_URL
    return server


def _changed_clear_text_env(server, make_integration):
    server = server.model_copy(deep=True)
    server.config.env = {**server.config.env, "HOST": OTHER_API_HOST}
    return server


def _different_integration(server, make_integration):
    server = server.model_copy(deep=True)
    server.settings = make_integration()
    return server


def _changed_token_url(server, make_integration):
    server = server.model_copy(deep=True)
    server.config.auth_config = {
        **server.config.auth_config,
        "token_url": OTHER_TOKEN_URL,
    }
    return server


def _masked_new_env_key(server, make_integration):
    server = server.model_copy(deep=True)
    server.config.env = {**server.config.env, "NEW_KEY": MASK}
    return server


def _renamed_server(server, make_integration):
    server = server.model_copy(deep=True)
    server.name = get_random_name()
    return server


def _added_env_key(server, make_integration):
    server = server.model_copy(deep=True)
    server.config.env = {**server.config.env, "NEW_KEY": secret_value()}
    return server


def _omitted_env_key(server, make_integration):
    server = server.model_copy(deep=True)
    server.config.env = {
        key: value for key, value in server.config.env.items() if key != "HOST"
    }
    return server


def _real_values_only(server, make_integration):
    return server.model_copy(deep=True)


# (change applied to the masked read server, masked fields the 400 must name)
MASKED_UPDATE_REJECTIONS = [
    pytest.param(_changed_url, DESTINATION_SECRET_FIELDS, id="changed_url"),
    pytest.param(
        _changed_clear_text_env,
        (
            "headers.Authorization",
            "env.API_KEY",
            "auth_token",
            "auth_config.client_secret",
        ),
        id="changed_clear_text_env_value",
    ),
    pytest.param(
        _different_integration, DESTINATION_SECRET_FIELDS, id="different_integration"
    ),
    pytest.param(
        _changed_token_url,
        DESTINATION_SECRET_FIELDS,
        id="changed_auth_config_token_url",
    ),
    pytest.param(
        _masked_new_env_key,
        (*DESTINATION_SECRET_FIELDS, "env.NEW_KEY"),
        id="masked_value_for_new_env_key",
    ),
    pytest.param(
        _renamed_server, DESTINATION_SECRET_FIELDS, id="masked_value_on_unstored_server"
    ),
]

# Changes applied after every masked slot got a real value (with_real_secrets).
REAL_VALUE_UPDATES = [
    pytest.param(_changed_url, id="changed_url_with_real_secrets"),
    pytest.param(_added_env_key, id="added_env_key"),
    pytest.param(_real_values_only, id="changed_secret_values"),
    pytest.param(_omitted_env_key, id="omitted_env_key"),
    pytest.param(_different_integration, id="switched_integration"),
]


# ------------------------------------------------------------------------------------
# Create: a mask in any inline secret is refused
# ------------------------------------------------------------------------------------


def _masked_header_server():
    return _http_server(headers={"Authorization": MASK})


def _masked_env_server():
    return _http_server(env={"API_KEY": MASK})


def _masked_auth_token_server():
    return _http_server(auth_token=MASK)


def _masked_auth_config_server():
    return _http_server(
        auth_config={
            "client_id": CLIENT_ID,
            "token_url": TOKEN_URL,
            "client_secret": MASK,
        }
    )


def _masked_inline_settings_server():
    return _http_server(settings=inline_credentials("TOKEN", MASK))


def _legacy_masked_header_server():
    return _http_server(headers={"Authorization": LEGACY_MASK})


# (server factory, masked field the 400 must name)
MASKED_CREATE_REJECTIONS = [
    pytest.param(_masked_header_server, "headers.Authorization", id="header"),
    pytest.param(_masked_env_server, "env.API_KEY", id="env"),
    pytest.param(_masked_auth_token_server, "auth_token", id="auth_token"),
    pytest.param(
        _masked_auth_config_server,
        "auth_config.client_secret",
        id="auth_config_client_secret",
    ),
    pytest.param(
        _masked_inline_settings_server,
        "settings.credential_values.TOKEN",
        id="inline_settings_credential",
    ),
    pytest.param(
        _legacy_masked_header_server,
        "headers.Authorization",
        id="legacy_ten_asterisk_mask",
    ),
]


def build_header_secret_server() -> MCPServerDetails:
    """An HTTP MCP server whose only secret is a real Authorization header."""
    return _http_server(headers={"Authorization": f"Bearer {secret_value()}"})


def build_masked_header_server() -> MCPServerDetails:
    """An inline HTTP MCP server whose Authorization header is the mask."""
    return _masked_header_server()


def build_integration_reference_server(integration: Integration) -> MCPServerDetails:
    """An HTTP MCP server referencing the integration by id, with its values masked."""
    return _http_server(settings=masked_integration_copy(integration))


# ------------------------------------------------------------------------------------
# Parent publish: sub-assistant settings
# ------------------------------------------------------------------------------------


def build_sub_assistant_server() -> MCPServerDetails:
    """An HTTP MCP server with a real header and env secret, for a sub-assistant."""
    return _http_server(
        headers={"Authorization": f"Bearer {secret_value()}"},
        env={"API_KEY": secret_value()},
    )


# (change applied to the sub-assistant's masked server, masked fields the 400 must name)
SUB_ASSISTANT_PUBLISH_REJECTIONS = [
    pytest.param(
        _changed_url, ("headers.Authorization", "env.API_KEY"), id="changed_url"
    ),
    pytest.param(
        _masked_new_env_key, ("env.NEW_KEY",), id="masked_value_for_new_env_key"
    ),
]


# ------------------------------------------------------------------------------------
# Sensitive prompt variables
# ------------------------------------------------------------------------------------

SENSITIVE_VARIABLE_KEY = "project_code"
SENSITIVE_VARIABLE_SYSTEM_PROMPT = (
    "You are a helpful assistant. The project code is {{project_code}}. When the user "
    "asks for the project code, reply with the project code exactly as given."
)
SENSITIVE_VARIABLE_QUESTION = "What is the project code? Reply with the code only."


def build_sensitive_prompt_variable() -> PromptVariable:
    """A sensitive prompt variable with a unique value the system prompt uses."""
    return PromptVariable(
        key=SENSITIVE_VARIABLE_KEY,
        description="Project code used in the system prompt",
        default_value=f"PC-{uuid.uuid4().hex[:10].upper()}",
        is_sensitive=True,
    )
