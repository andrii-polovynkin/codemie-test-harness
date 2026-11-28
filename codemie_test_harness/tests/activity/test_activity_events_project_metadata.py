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

"""API tests for the project activity-event metadata endpoint.

Covers:
    The category list is the fixed set Account, Budget, Members, Settings,
    in alphabetical order, without an "Other" entry
"""

import pytest
from hamcrest import assert_that, equal_to


@pytest.mark.activity
@pytest.mark.api
def test_project_metadata_categories_are_alphabetical(activity_utils, trail_project):
    metadata = activity_utils.get_project_event_metadata(trail_project.instance_id)

    assert_that(
        metadata.categories,
        equal_to(["Account", "Budget", "Members", "Settings"]),
        "Metadata categories must be the fixed set Account, Budget, Members, "
        "Settings in that order, with no 'Other'",
    )
    assert_that(
        metadata.categories,
        equal_to(sorted(metadata.categories)),
        "Metadata categories must be alphabetical",
    )
