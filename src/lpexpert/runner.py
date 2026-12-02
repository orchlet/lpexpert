"""The runner app: an APK with no permissions whose only act is to start an exploit that ships
as its native library, so that the exploit runs as an app."""

import hashlib
import subprocess
import zipfile
from os import PathLike
from pathlib import Path

from . import gki

PACKAGE = "io.lpexpert.runner"
LIBRARY = "libexploit.so"
OUTPUT = f"/data/user/0/{PACKAGE}/files/output.txt"
SDK = "https://dl.google.com/android/repository/"
# An archive of the SDK, the SHA-1 its repository lists for it, and where it is unpacked.
TOOLS = (
    "build-tools_r35_linux.zip",
    "2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc",
    "build-tools/35.0.0",
)
PLATFORM = (
    "platform-35_r02.zip",
    "0bb560a90a7a2cbd0dd8348224d518b638fe7949",
    "platforms/android-35",
)

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="io.lpexpert.runner"
    android:versionCode="1"
    android:versionName="1">
  <uses-sdk android:minSdkVersion="29" android:targetSdkVersion="34" />
  <application
      android:allowBackup="false"
      android:extractNativeLibs="true"
      android:label="lpexpert">
    <activity
        android:exported="true"
        android:name=".Main"
        android:theme="@android:style/Theme.Translucent.NoTitleBar" />
  </application>
</manifest>
"""

APP = """package io.lpexpert.runner;

import android.app.Activity;
import android.content.pm.ApplicationInfo;
import android.os.Bundle;
import android.util.Log;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;

/** Starts the exploit that ships as this app's native library and keeps what it prints. */
public final class Main extends Activity {
    private static final String TAG = "LPEX";

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        new Thread(this::exploit, "exploit").start();
    }

    private void exploit() {
        File library = new File(getApplicationInfo().nativeLibraryDir, "LIBRARY");
        File output = new File(getFilesDir(), "output.txt");
        int status = -1;
        try {
            Process process = new ProcessBuilder(library.getPath()).redirectErrorStream(true).start();
            try (InputStream in = process.getInputStream();
                    FileOutputStream out = new FileOutputStream(output)) {
                byte[] buffer = new byte[4096];
                int read;
                while ((read = in.read(buffer)) > 0) {
                    out.write(buffer, 0, read);
                }
            }
            status = process.waitFor();
        } catch (Exception error) {
            Log.e(TAG, "the exploit did not start", error);
        }
        Log.i(TAG, "exit " + status);
        finish();
    }
}
""".replace("LIBRARY", LIBRARY)


def _run(*command: str | PathLike[str], cwd: PathLike[str] | None = None) -> None:
    result = subprocess.run(
        [str(part) for part in command],
        cwd=cwd,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        raise RuntimeError(f"{command[0]} failed: {result.stderr.strip()[:2000]}")


def unpack(archive: Path, directory: Path, inside: tuple[str, ...] = ()) -> None:
    """Unpack a zip archive of Google's repository into ``directory``, with the executable
    bits its files carry in the archive. Without ``inside``, everything but the archive's
    single top folder; with it, only what lies under that leading path, without it."""
    with zipfile.ZipFile(archive) as zipped:
        for member in zipped.infolist():
            parts = Path(member.filename).parts
            parts = parts[len(inside) :] if inside else parts[1:]
            if member.is_dir() or not parts:
                continue
            target = directory.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zipped.read(member))
            target.chmod((member.external_attr >> 16) & 0o777 or 0o644)


class Runner:
    """Builds the APK that carries an exploit into a device as an app."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.sdk = home / "sdk"
        self._tools = self.sdk / TOOLS[2]
        self._android = self.sdk / PLATFORM[2] / "android.jar"

    def prepare(self) -> None:
        """Fetch the SDK, then build the template APK and the signing key. Each is done once."""
        for name, sha1, where in (TOOLS, PLATFORM):
            if (self.sdk / where).is_dir():
                continue
            archive = self.sdk / "archives" / name
            gki.download(SDK + name, archive)
            if hashlib.sha1(archive.read_bytes()).hexdigest() != sha1:
                raise RuntimeError(f"{name} is not the archive Google lists")
            unpacking = self.sdk / "unpacking"
            unpacking.mkdir(parents=True, exist_ok=True)
            (self.sdk / where).parent.mkdir(parents=True, exist_ok=True)
            unpack(archive, unpacking)
            archive.unlink()
            unpacking.replace(self.sdk / where)
        if not (self.home / "base.apk").is_file():
            self._template()
        if not (self.home / "key.pk8").is_file():
            self._key()

    def _template(self) -> None:
        source = self.home / "src" / "io" / "lpexpert" / "runner" / "Main.java"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(APP)
        manifest = self.home / "AndroidManifest.xml"
        manifest.write_text(MANIFEST)
        classes = self.home / "classes"
        dex = self.home / "dex"
        dex.mkdir()
        _run("javac", "--release", "11", "-classpath", self._android, "-d", classes, source)
        _run(
            self._tools / "d8",
            "--lib",
            self._android,
            "--min-api",
            "29",
            "--output",
            dex,
            *sorted(classes.rglob("*.class")),
        )
        template = self.home / "base.apk"
        _run(
            self._tools / "aapt2",
            "link",
            "-I",
            self._android,
            "--manifest",
            manifest,
            "-o",
            template,
        )
        with zipfile.ZipFile(template, "a") as apk:
            apk.write(dex / "classes.dex", "classes.dex")

    def _key(self) -> None:
        key = self.home / "key.pem"
        _run(
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            key,
            "-out",
            self.home / "cert.pem",
            "-days",
            "3650",
            "-subj",
            "/CN=lpexpert",
        )
        _run(
            "openssl",
            "pkcs8",
            "-topk8",
            "-nocrypt",
            "-outform",
            "DER",
            "-in",
            key,
            "-out",
            self.home / "key.pk8",
        )
        key.unlink()

    def package(self, exploit: Path, into: Path) -> Path:
        """A signed APK with ``exploit`` as the app's native library, written to ``into``."""
        self.prepare()
        unsigned = into.with_name(into.stem + "-unsigned.apk")
        aligned = into.with_name(into.stem + "-aligned.apk")
        with (
            zipfile.ZipFile(self.home / "base.apk") as template,
            zipfile.ZipFile(unsigned, "w") as apk,
        ):
            for member in template.infolist():
                apk.writestr(member, template.read(member))
            apk.write(exploit, f"lib/arm64-v8a/{LIBRARY}", compress_type=zipfile.ZIP_STORED)
        _run(self._tools / "zipalign", "-f", "-P", "16", "4", unsigned, aligned)
        _run(
            self._tools / "apksigner",
            "sign",
            "--key",
            self.home / "key.pk8",
            "--cert",
            self.home / "cert.pem",
            "--out",
            into,
            aligned,
        )
        unsigned.unlink()
        aligned.unlink()
        return into
