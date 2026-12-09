"""TOML configuration: every user-tunable setting of lpexpert lives in ``lpexpert.toml``."""

import tomllib
from os import PathLike
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from .analysis import AnalysisSettings
from .daemon import DaemonSettings
from .claude import ClaudeSettings
from .exploit import ExploitSettings
from .kernel import KernelSettings
from .knowledge import KnowledgeSettings
from .lore import LoreSettings
from .qemu import DeviceSettings


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    data_dir: Path = Path("data")
    claude: ClaudeSettings = ClaudeSettings()
    kernel: KernelSettings = KernelSettings()
    lore: LoreSettings = LoreSettings()
    analysis: AnalysisSettings = AnalysisSettings()
    exploit: ExploitSettings = ExploitSettings()
    knowledge: KnowledgeSettings = KnowledgeSettings()
    daemon: DaemonSettings = DaemonSettings()
    device: DeviceSettings = DeviceSettings()


def load_config(path: str | PathLike[str]) -> Config:
    """Parse ``path``; relative paths in it are relative to the file's directory."""
    with open(path, "rb") as stream:
        config = Config.model_validate(tomllib.load(stream))
    return config.model_copy(update={"data_dir": Path(path).resolve().parent / config.data_dir})
