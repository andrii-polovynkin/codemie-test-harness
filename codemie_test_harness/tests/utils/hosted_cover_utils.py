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

"""Read the cover of a hosted application, and check which image the platform served.

The cover is the ``/thumbnail`` answer of the application, read through the SDK. The checks
read the served bytes only: how the platform stores the picture is not visible to a caller.
"""

import io
import time
from typing import Optional

from hamcrest import (
    assert_that,
    equal_to,
    has_length,
    less_than_or_equal_to,
    starts_with,
)
from PIL import Image
from requests import HTTPError, Response

from codemie_test_harness.tests.test_data.hosted_cover_test_data import (
    JPEG_SIGNATURE,
    MAX_PREVIEW_BYTES,
    MAX_PREVIEW_SIDE,
    PNG_MEDIA_TYPE,
    PREVIEW_MEDIA_TYPE,
    quoted_sha256,
)
from codemie_test_harness.tests.utils.base_utils import poll_until

COVER_WAIT_SECONDS = 60
COVER_POLL_INTERVAL = 2.0
# Consecutive 204 answers after which the application is taken to have no cover; a preview is
# stored before its version is accepted, so a 204 that lasts is not lag between servers.
NO_COVER_POLLS = 3
SERVER_ERROR_FROM = 500
STABLE_READS = 5


def _read_cover(service, app_id: str) -> Response:
    """Read the thumbnail; a 5xx answer is returned as the answer, any other refusal is raised."""
    try:
        return service.get_thumbnail(app_id)
    except HTTPError as error:
        response = error.response
        if response is None or response.status_code < SERVER_ERROR_FROM:
            raise
        return response


def wait_for_cover(
    service,
    app_id: str,
    body: Optional[bytes] = None,
    other_than: Optional[str] = None,
) -> Response:
    """Poll the thumbnail of an application until it is an image; return the last answer.

    ``body`` waits for exactly those bytes, ``other_than`` for an ETag different from that one.
    Waiting absorbs only the lag between servers (a 5xx answer included) and stops early on a
    steady 204; the caller still asserts what it got.
    """
    no_cover_streak = 0

    def settled(answer: Response) -> bool:
        nonlocal no_cover_streak
        no_cover_streak = no_cover_streak + 1 if answer.status_code == 204 else 0
        if no_cover_streak >= NO_COVER_POLLS:
            return True
        return (
            answer.status_code == 200
            and (body is None or answer.content == body)
            and (other_than is None or answer.headers.get("ETag") != other_than)
        )

    return poll_until(
        lambda: _read_cover(service, app_id),
        settled,
        timeout=COVER_WAIT_SECONDS,
        interval=COVER_POLL_INTERVAL,
    )


def read_cover_repeatedly(
    service, app_id: str, reads: int = STABLE_READS, interval: float = 1.0
) -> list[Response]:
    """Read the thumbnail ``reads`` times, ``interval`` seconds apart, so that reads served by different servers are all seen."""
    answers = []
    for index in range(reads):
        if index:
            time.sleep(interval)
        answers.append(_read_cover(service, app_id))
    return answers


def should_be_image(response: Response, body: bytes, media_type: str) -> None:
    """The answer is exactly the image ``body``, served as ``media_type`` with its SHA-256 as ETag."""
    assert_that(response.status_code, equal_to(200), "the cover is served")
    assert_that(
        response.headers.get("Content-Type"),
        equal_to(media_type),
        "the cover is served with the type of its image",
    )
    assert_that(response.content, equal_to(body), "the served bytes are the image")
    assert_that(
        response.headers.get("ETag"),
        equal_to(quoted_sha256(body)),
        "the ETag is the quoted SHA-256 of the image",
    )


def should_be_automatic_preview(response: Response) -> None:
    """The answer is the automatic preview: a JPEG within the size and side limits, with its digest as ETag."""
    assert_that(response.status_code, equal_to(200), "the preview is served")
    assert_that(
        response.headers.get("Content-Type"),
        equal_to(PREVIEW_MEDIA_TYPE),
        "the preview is a JPEG",
    )
    body = response.content
    assert_that(
        body[: len(JPEG_SIGNATURE)], equal_to(JPEG_SIGNATURE), "the body is a JPEG file"
    )
    assert_that(
        len(body), less_than_or_equal_to(MAX_PREVIEW_BYTES), "the preview fits 1 MiB"
    )
    with Image.open(io.BytesIO(body)) as picture:
        assert_that(picture.format, equal_to("JPEG"), "the picture decodes as a JPEG")
        assert_that(
            picture.width,
            less_than_or_equal_to(MAX_PREVIEW_SIDE),
            "the picture is at most 2048 px wide",
        )
        assert_that(
            picture.height,
            less_than_or_equal_to(MAX_PREVIEW_SIDE),
            "the picture is at most 2048 px high",
        )
    assert_that(
        response.headers.get("ETag"),
        equal_to(quoted_sha256(body)),
        "the ETag is the quoted SHA-256 of the preview",
    )


def should_have_no_cover(response: Response) -> None:
    """The answer says the application has no cover: 204 with no body."""
    assert_that(response.status_code, equal_to(204), "the application has no cover")
    assert_that(response.content, has_length(0), "no image is sent")


def should_fall_back_to(response: Response, bundled: Optional[bytes]) -> None:
    """The bundled raster ``bundled`` is served when there is one, otherwise the automatic preview."""
    if bundled is None:
        should_be_automatic_preview(response)
    else:
        should_be_image(response, bundled, PNG_MEDIA_TYPE)


def should_have_bundled_or_no_cover(
    response: Response, bundled: Optional[bytes]
) -> None:
    """The bundled raster ``bundled`` is served when there is one, otherwise the application has no cover."""
    if bundled is None:
        should_have_no_cover(response)
    else:
        should_be_image(response, bundled, PNG_MEDIA_TYPE)


def should_not_be_modified(response: Response) -> None:
    """The answer to a matching ``If-None-Match``: 304 with no body."""
    assert_that(response.status_code, equal_to(304), "the cover is not modified")
    assert_that(response.content, has_length(0), "a 304 answer carries no body")
    assert_that(
        response.headers.get("ETag"), starts_with('"'), "the answer names its ETag"
    )
