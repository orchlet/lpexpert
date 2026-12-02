"""Google's GKI releases: the release list of a kernel series, the build behind each release,
and the artifacts of such a build."""

import html
import re
import shutil
import time
import urllib.request
from collections.abc import Mapping
from http.client import HTTPException
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .store import Release, number

LIST = (
    "https://source.android.com/static/docs/core/architecture/kernel/"
    "gki-{series}-release-builds.json"
)
_TAG = re.compile(r"(?P<branch>.+)_r(?P<number>\d+)$")
# The site serves a list as JSON, or as the page that shows the JSON in a code block.
_SHOWN = re.compile(r"<devsite-code>.*?<code[^>]*>(.*?)</code>", re.DOTALL)
VIEWER = "https://ci.android.com/builds/submitted/{build}/{target}/latest/{artifact}"
_EMBEDDED = re.compile(r"var JSVariables = (\{.*?\});", re.DOTALL)
TRIES = 3
PAUSE = 3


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


class _Viewer(BaseModel):
    """What the page of one artifact embeds."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    build_id: str = Field(alias="buildId")
    artifact: str
    artifact_url: str = Field(default="", alias="artifactUrl")


def artifact_url(build: int, target: str, artifact: str, viewer: str = VIEWER) -> str:
    """The signed storage URL of an artifact of a public build. It lasts about a day.

    The list of a build is not public: the page of one artifact is, and it embeds where the
    artifact is. A missing artifact has a page without a URL.
    """
    page_url = viewer.format(build=build, target=target, artifact=artifact)
    found = _EMBEDDED.search(_fetched(page_url))
    assert found is not None, f"{page_url} embeds no data"
    shown = _Viewer.model_validate_json(found[1])
    assert shown.build_id == str(build) and shown.artifact == artifact
    if not shown.artifact_url:
        raise LookupError(f"build {build} of {target} has no artifact {artifact}")
    return shown.artifact_url


def _fetched(url: str) -> str:
    """The text of a page, asked for again when it does not come: the site of the build
    viewer answers 503 for a moment now and then."""
    left = TRIES
    while True:
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return response.read().decode("utf-8")
        except OSError, HTTPException:
            left -= 1
            if left == 0:
                raise
            time.sleep(PAUSE)


def download(url: str, path: Path) -> None:
    """Write what ``url`` serves to ``path``, over at most three tries.

    A try that fails leaves nothing behind, so a file that is there is whole.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    for left in range(TRIES, 0, -1):
        try:
            with urllib.request.urlopen(url, timeout=120) as response, part.open("wb") as out:
                shutil.copyfileobj(response, out)
        except OSError, HTTPException:
            part.unlink(missing_ok=True)
            if left == 1:
                raise
        else:
            part.replace(path)
            return


def artifact(build: int, target: str, name: str, directory: Path) -> Path:
    """A file of a public build under ``directory``, fetched where it is not there yet."""
    path = directory / name
    if not path.is_file():
        download(artifact_url(build, target, name), path)
    return path
