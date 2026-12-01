"""TOML configuration: every user-tunable setting of lpexpert lives in ``lpexpert.toml``."""

import tomllib
from os import PathLike

from pydantic import BaseModel, ConfigDict

from .claude import ClaudeSettings


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    claude: ClaudeSettings = ClaudeSettings()


def load_config(path: str | PathLike[str]) -> Config:
    with open(path, "rb") as stream:
        return Config.model_validate(tomllib.load(stream))
