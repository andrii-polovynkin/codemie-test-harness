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

"""UI tests for the USERS filter of Analytics as a platform admin.

For an admin (and an auditor) with no project selected, the filter sends the typed term to the
server-side user search (GET v1/analytics/users?search=<term>), which matches every active
user by e-mail, username or name, not only the users of the admin's projects. Each option
shows the user's name and, under it, the e-mail.

The browser logs in as the harness admin (tests/ui/conftest.py). The searched user is a fresh
`platform_user`, which only has its own personal project, so it shares no project with the
admin; the fixture deletes it after the test.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.analytics.analytics_page import (
    AnalyticsPage,
)


# @case remove-user-management-feature-flag_TC_009
@pytest.mark.analytics
@pytest.mark.user
@pytest.mark.ui
def test_admin_user_filter_finds_user_outside_admin_projects(page, platform_user):
    """Typing a fresh user's e-mail into the USERS filter offers that user, although the
    user shares no project with the admin: the search spans all users."""
    analytics = AnalyticsPage(page).navigate_to()

    analytics.should_see_all_users_in_filter(platform_user.email)
