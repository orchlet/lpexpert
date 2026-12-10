import shutil
import socket
import struct
import tempfile
import time
import unittest
from pathlib import Path

from lpexpert.cuttlefish import BUILD_INFO, KERNEL_VERSION, Hub, Image, message


def exact(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        data += sock.recv(size - len(data))
    return data


def ask(sock: socket.socket, payload: bytes) -> None:
    sock.sendall(struct.pack("<II", Hub.UPDATE, len(payload)) + payload)


def answer(sock: socket.socket) -> bytes:
    command, size = struct.unpack("<II", exact(sock, 8))
    assert command == Hub.UPDATE | 1 << 31, "answers come back marked as answers"
    return exact(sock, size)


class HubTests(unittest.TestCase):
    LINES = [line.encode() for sensor, line in Hub.VALUES if Hub.MASK & (1 << sensor)]

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.control = self._listen("ctl")
        self.values = self._listen("data")

    def _listen(self, name: str) -> socket.socket:
        """What the emulator offers: a unix socket that waits for the host side to connect."""
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(self.root / name))
        sock.listen(1)
        self.addCleanup(sock.close)
        return sock

    def _plugged(self, asked: bool = False) -> tuple[socket.socket, socket.socket]:
        """Start the hub and take the HAL's side of both of its ports."""
        hub = Hub(self.root / "ctl", self.root / "data", asked=asked)
        self.addCleanup(hub.stop)
        hub.start()
        ports: list[socket.socket] = []
        for port in (self.control, self.values):
            hal = port.accept()[0]
            self.addCleanup(hal.close)
            hal.settimeout(5)
            ports.append(hal)
        return ports[0], ports[1]

    def test_a_hal_that_has_not_asked_for_the_sensors_is_given_nothing(self):
        _asked, fed = self._plugged()
        fed.settimeout(2)
        with self.assertRaises(TimeoutError):
            fed.recv(1)

    def test_a_hal_that_has_asked_is_named_its_sensors_and_fed_once_a_second(self):
        asked, fed = self._plugged()
        ask(asked, b"list-sensors")
        self.assertEqual(answer(asked), b"503\n")
        self.assertEqual([answer(fed) for _ in Hub.VALUES], self.LINES)
        began = time.monotonic()
        self.assertEqual([answer(fed) for _ in Hub.VALUES], self.LINES)
        self.assertGreater(time.monotonic() - began, Hub.SECOND * 0.5)

    def test_a_guest_back_from_its_snapshot_is_fed_without_asking_again(self):
        _asked, fed = self._plugged(asked=True)
        self.assertEqual([answer(fed) for _ in Hub.VALUES], self.LINES)

    def test_a_message_names_its_size(self):
        self.assertEqual(message(b"503\n"), struct.pack("<II", Hub.UPDATE | 1 << 31, 4) + b"503\n")


class ImageTests(unittest.TestCase):
    def test_an_image_says_which_android_it_is_and_which_kernel_it_ships(self):
        with tempfile.TemporaryDirectory() as home:
            kept = Path(home) / "15581820"
            kept.mkdir()
            shutil.copy(Path(__file__).with_name("fixtures") / "build_info.json", kept / BUILD_INFO)
            (kept / KERNEL_VERSION).write_text("6.12.38-android16-5-g501f58f107ab-ab13974591-4k\n")
            self.assertEqual(
                Image(Path(home), 15581820).describe(),
                "Android 16 (SDK 36), built Sat Jun  6 15:41:31 UTC 2026, with kernel"
                " 6.12.38-android16-5-g501f58f107ab-ab13974591-4k",
            )


if __name__ == "__main__":
    unittest.main()
