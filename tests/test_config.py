import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from lpexpert.claude import ClaudeSettings
from lpexpert.config import Config, load_config


class LoadConfigTests(unittest.TestCase):
    def load(self, text: str) -> tuple[Config, Path]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "lpexpert.toml"
            path.parent.mkdir()
            path.write_text(text)
            return load_config(path), path.parent

    def test_an_empty_file_gives_the_defaults(self):
        config, root = self.load("")
        self.assertEqual(config, Config(data_dir=root / "data"))

    def test_relative_paths_are_resolved_against_the_config_file(self):
        config, root = self.load('data_dir = "elsewhere"\n')
        self.assertEqual(config.data_dir, root / "elsewhere")

    def test_file_values_override_the_defaults(self):
        config, _ = self.load(
            "[claude]\n"
            'model = "opus"\n'
            'permission_mode = "plan"\n'
            'tools = ["Read"]\n'
            'allowed_tools = ["Bash(git log:*)"]\n'
            'extra_args = ["--bare"]\n'
            "sandbox = false\n"
        )
        self.assertEqual(
            config.claude,
            ClaudeSettings(
                model="opus",
                permission_mode="plan",
                tools=("Read",),
                allowed_tools=("Bash(git log:*)",),
                sandbox=False,
                extra_args=("--bare",),
            ),
        )

    def test_the_shipped_file_records_the_defaults(self):
        shipped = Path(__file__).parent.parent / "lpexpert.toml"
        self.assertEqual(load_config(shipped), Config(data_dir=shipped.parent / "data"))

    def test_mistakes_are_rejected_when_loading(self):
        for text in (
            '[claude]\nmodle = "opus"\n',
            '[claude]\npermission_mode = "yolo"\n',
            '[claude]\nsandbox = "yes"\n',
            '[kernel]\nbranchs = ["android16-6.12-2025-09"]\n',
        ):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                self.load(text)
