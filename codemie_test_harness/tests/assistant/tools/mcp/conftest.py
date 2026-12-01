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

"""Fixtures of the MCP tool tests."""

import logging

import pytest

from codemie_sdk.models.integration import CredentialTypes
from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager

logger = logging.getLogger(__name__)


@pytest.fixture
def assistant_reader(request, client):
    """Factory: the client that reads an assistant, given the assistant id.

    Parametrize indirectly with ``"owner"`` (the owner's own client) or
    ``"shared_reader"`` (see ``shared_reader``). ``regular_client`` is not used,
    because it can be the owner's own account.
    """
    if request.param == "owner":
        return lambda assistant_id: client
    return request.getfixturevalue("shared_reader")


@pytest.fixture
def shared_reader(client, platform_user, user_utils):
    """Factory: a fresh platform user granted READ (only) on the given assistant.

    The user is a plain member of the assistant's project, so the request clears the
    project check and reaches the assistant's own access check.
    """
    user_utils.assign_user_to_project(platform_user.user_id, PROJECT)

    def _grant(assistant_id: str):
        client.assistants.share(assistant_id, [platform_user.user_id])
        return platform_user.client

    return _grant


@pytest.fixture
def mcp_integration_factory(integration_utils):
    """Factory: MCP integrations of the project, deleted after the test."""
    created = []

    def _create():
        integration = integration_utils.create_integration(
            CredentialTypes.MCP, CredentialsManager.mcp_credentials()
        )
        created.append(integration)
        return integration

    yield _create

    for integration in created:
        try:
            integration_utils.delete_integration(integration)
        except Exception as e:
            logger.warning(f"Failed to delete MCP integration {integration.id}: {e}")
