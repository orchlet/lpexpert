"""The runner app: an APK with no permission but the Internet, which any app is granted for
the asking, whose only act is to start an exploit that ships as its native library, so that
the exploit runs as an app."""

import hashlib
import shutil
import subprocess
import zipfile
from os import PathLike
from pathlib import Path

from . import gki
from .archives import unzip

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
  <uses-permission android:name="android.permission.INTERNET" />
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
    // How much of what the exploit prints is kept: one that prints without end must not
    // swamp the report.
    private static final int KEPT = 64 * 1024;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        new Thread(this::exploit, "exploit").start();
    }

    private void exploit() {
        File library = new File(getApplicationInfo().nativeLibraryDir, "LIBRARY");
        File output = new File(getFilesDir(), "output.txt");
        int status = -1;
        long printed = 0;
        try {
            Process process = new ProcessBuilder(library.getPath()).redirectErrorStream(true).start();
            try (InputStream in = process.getInputStream();
                    FileOutputStream out = new FileOutputStream(output)) {
                byte[] buffer = new byte[4096];
                int read;
                while ((read = in.read(buffer)) > 0) {
                    out.write(buffer, 0, (int) Math.max(0, Math.min(read, KEPT - printed)));
                    printed += read;
                }
                if (printed > KEPT) {
                    out.write(("\\n((" + printed + " bytes in all; the first " + KEPT + " are kept))\\n").getBytes());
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
            unzip(archive, unpacking)
            archive.unlink()
            unpacking.replace(self.sdk / where)
        # The template is built once, and again when what it is built from changes.
        digest = hashlib.sha256((MANIFEST + APP).encode()).hexdigest()
        stamp = self.home / "base.sha256"
        if not stamp.is_file() or stamp.read_text() != digest:
            self._template()
            stamp.write_text(digest)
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
        shutil.rmtree(classes, ignore_errors=True)
        shutil.rmtree(dex, ignore_errors=True)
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
