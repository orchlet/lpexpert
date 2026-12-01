import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from lpexpert.claude import ClaudeSettings
from lpexpert.config import Config, load_config


class LoadConfigTests(unittest.TestCase):
    def load(self, text: str) -> Config:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "lpexpert.toml"
            path.write_text(text)
            return load_config(path)

    def test_an_empty_file_gives_the_defaults(self):
        self.assertEqual(self.load(""), Config())

    def test_file_values_override_the_defaults(self):
        config = self.load(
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
        self.assertEqual(load_config(shipped), Config())

    def test_mistakes_are_rejected_when_loading(self):
        for text in (
            '[claude]\nmodle = "opus"\n',
            '[claude]\npermission_mode = "yolo"\n',
            '[claude]\nsandbox = "yes"\n',
            "[kernel]\nbranches = []\n",
        ):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                self.load(text)
