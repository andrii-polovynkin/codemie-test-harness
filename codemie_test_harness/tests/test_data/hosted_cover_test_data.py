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

"""Test data for the hosted application cover tests: images and pages built in memory.

Nothing here touches the network. A test uploads what a builder returns and asserts which
image the platform serves for it. The cover order is: the uploaded cover, a raster bundled in
the version, then the automatic preview the validator captured from the start page.
"""

import hashlib
import io
from dataclasses import dataclass
from typing import Optional

from PIL import Image

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    INVALID_UPLOADS,
    HostedArtifact,
    InvalidUpload,
    html_artifact,
    html_page,
    zip_artifact,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name

# Limits of an automatic preview: its size, and the length of each side of the picture.
MAX_PREVIEW_BYTES = 1024 * 1024
MAX_PREVIEW_SIDE = 2048
JPEG_SIGNATURE = b"\xff\xd8\xff"
PREVIEW_MEDIA_TYPE = "image/jpeg"
PNG_MEDIA_TYPE = "image/png"

# The names a bundled raster must have to be a cover, each with the extension of its type.
BUNDLED_COVER_NAMES = ["preview", "thumbnail", "screenshot", "cover", "poster"]
BUNDLED_COVER_FILE = "cover.png"

IMAGE_SIDE = 64
BUNDLED_COLOR = (200, 40, 40)
UPLOADED_COLOR = (40, 90, 200)
REPLACEMENT_COLOR = (40, 160, 70)

# A page with a large coloured block: its screenshot differs from that of the plain marker page.
SECOND_PAGE_COLOR = "#2471a3"

NOT_FOUND_STATUS = 404

# The invalid uploads that must leave an application without a cover.
NO_COVER_UPLOAD_IDS = ("secret", "server-code")
NO_COVER_UPLOADS: list[InvalidUpload] = [
    upload for upload in INVALID_UPLOADS if upload.id in NO_COVER_UPLOAD_IDS
]
_missing_upload_ids = set(NO_COVER_UPLOAD_IDS) - {item.id for item in NO_COVER_UPLOADS}
if _missing_upload_ids:
    raise RuntimeError(
        f"INVALID_UPLOADS no longer has the uploads {sorted(_missing_upload_ids)}"
    )


def quoted_sha256(body: bytes) -> str:
    """The strong validator the platform sends for an image: the quoted SHA-256 of its bytes."""
    return f'"{hashlib.sha256(body).hexdigest()}"'


def solid_png(color: tuple[int, int, int]) -> bytes:
    """A small valid PNG of one colour; a different colour gives different bytes."""
    buffer = io.BytesIO()
    Image.new("RGB", (IMAGE_SIDE, IMAGE_SIDE), color).save(buffer, format="PNG")
    return buffer.getvalue()


def painted_page_artifact(color: str) -> HostedArtifact:
    """A single HTML page with a large block of ``color``, which a screenshot cannot mistake for blank."""
    block = f'<div style="width:600px;height:300px;background:{color}"></div>'
    marker = get_random_name()
    return HostedArtifact(
        "index.html", "html", html_page(marker, block).encode(), marker
    )


def blank_page_artifact() -> HostedArtifact:
    """A valid HTML page that draws nothing: a screenshot of it is one flat colour, so none is kept."""
    marker = get_random_name()
    page = (
        '<!doctype html><html><head><meta charset="utf-8">'
        f"<title>{marker}</title></head><body></body></html>"
    )
    return HostedArtifact("index.html", "html", page.encode(), marker)


def bundle_with_cover(
    cover: bytes, file_name: str = BUNDLED_COVER_FILE, page: Optional[str] = None
) -> HostedArtifact:
    """A ZIP holding a start page and the raster ``cover`` under ``file_name``."""
    page = page or html_artifact().content.decode()
    return zip_artifact([("index.html", page.encode()), (file_name, cover)])


def blank_bundle_with_cover(cover: bytes) -> HostedArtifact:
    """A ZIP whose start page draws nothing and that holds the raster ``cover``."""
    return bundle_with_cover(cover, page=blank_page_artifact().content.decode())


@dataclass(frozen=True)
class CoverFallback:
    """An application with or without a bundled raster, for the cases that fall back from a cover."""

    id: str
    bundled: bool

    def artifact(self, image: bytes) -> HostedArtifact:
        """The version to go live with: a bundle holding ``image``, or a lone page."""
        return bundle_with_cover(image) if self.bundled else html_artifact()

    def served(self, image: bytes) -> Optional[bytes]:
        """The bytes the cover must be once a bundled raster is the fallback; None for the automatic preview."""
        return image if self.bundled else None

    def blank_artifact(self, image: bytes) -> HostedArtifact:
        """Like ``artifact``, with a start page that draws nothing."""
        if self.bundled:
            return blank_bundle_with_cover(image)
        return blank_page_artifact()


COVER_FALLBACKS = [
    CoverFallback("with-bundled-image", True),
    CoverFallback("without-bundled-image", False),
]
