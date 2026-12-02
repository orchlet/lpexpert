"""Google's GKI release lists: the releases of a kernel series and the build behind each."""

import html
import re
import urllib.request
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict

from .store import Release, number

LIST = (
    "https://source.android.com/static/docs/core/architecture/kernel/"
    "gki-{series}-release-builds.json"
)
_TAG = re.compile(r"(?P<branch>.+)_r(?P<number>\d+)$")
# The site serves a list as JSON, or as the page that shows the JSON in a code block.
_SHOWN = re.compile(r"<devsite-code>.*?<code[^>]*>(.*?)</code>", re.DOTALL)


class _Build(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    tag: str
    date: str
    sha1: str
    kernel_bid: str


class _Branch(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    name: str
    releases: list[_Build]


class _Series(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    name: str
    branches: list[_Branch]


def list_of(branch: str, template: str = LIST) -> str:
    """The URL of the release list that names ``branch``."""
    series = branch.rsplit("-", 2)[0].replace(".", "_")
    return template.format(series=series)


def read(text: str) -> dict[str, list[Release]]:
    """The releases of every branch a release list names, oldest first."""
    shown = _SHOWN.search(text)
    series = _Series.model_validate_json(html.unescape(shown[1]) if shown else text)
    lists: dict[str, list[Release]] = {}
    for listed in series.branches:
        releases: list[Release] = []
        for build in listed.releases:
            tag = _TAG.fullmatch(build.tag)
            assert tag is not None and tag["branch"] == listed.name, f"{build.tag} in {listed.name}"
            releases.append(Release(build.tag, build.date, build.sha1, int(build.kernel_bid)))
        lists[listed.name] = sorted(releases, key=lambda release: number(release.tag))
    return lists


def fetch(url: str) -> Mapping[str, list[Release]]:
    with urllib.request.urlopen(url, timeout=60) as response:
        return read(response.read().decode("utf-8"))
