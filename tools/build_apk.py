"""Builds and signs build/college-baseball-tv.apk, and with --install puts it on the Fire TV Stick.

    python tools/build_apk.py [--install 10.0.0.205:5555]
Needs %USERPROFILE%\\android-sdk with Android platform 34, build-tools 34.0.0 and a Java JDK 17 (folder "java").
"""
import os
import secrets
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP, OUT, SIGN = ROOT / "app", ROOT / "build", ROOT / "signing"
SDK = Path(os.environ.get("ANDROID_HOME", Path.home() / "android-sdk"))
TOOLS, JAR = SDK / "build-tools" / "34.0.0", SDK / "platforms" / "android-34" / "android.jar"


def java_home():
    found = sorted((SDK / "java").glob("PFiles64/Microsoft/jdk-17*")) + sorted(Path("C:/Program Files/Microsoft").glob("jdk-17*"))
    if not found:
        sys.exit("Java JDK 17 was not found.")
    return found[0]


JAVA = java_home()
ENV = {**os.environ, "JAVA_HOME": str(JAVA), "PATH": f"{JAVA / 'bin'};{os.environ['PATH']}"}


def run(*args):
    r = subprocess.run([str(a) for a in args], env=ENV, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{Path(str(args[0])).name} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def key():
    """The same key must sign every version, or the stick refuses the update. It stays in signing/, outside git."""
    store, secret = SIGN / "app.keystore", SIGN / "password.txt"
    if not store.exists():
        SIGN.mkdir(exist_ok=True)
        secret.write_text(secrets.token_urlsafe(24))
        run(JAVA / "bin/keytool.exe", "-genkeypair", "-keystore", store, "-storepass:file", secret, "-keypass:file", secret,
            "-alias", "app", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=College Baseball TV")
    return store, secret


def build():
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "classes").mkdir(parents=True)
    run(TOOLS / "aapt2.exe", "compile", "--dir", APP / "res", "-o", OUT / "res.zip")
    run(TOOLS / "aapt2.exe", "link", "-I", JAR, "--manifest", APP / "AndroidManifest.xml", "-A", APP / "assets",
        "--version-code", int(time.time() // 60), "--version-name", time.strftime("%Y.%m.%d"),
        "-o", OUT / "raw.apk", OUT / "res.zip")
    run(JAVA / "bin/javac.exe", "-source", "8", "-target", "8", "-Xlint:-options", "-bootclasspath", f"{JAR};{TOOLS / 'core-lambda-stubs.jar'}",
        "-d", OUT / "classes", *(APP / "src").rglob("*.java"))
    run(TOOLS / "d8.bat", "--release", "--min-api", "25", "--lib", JAR, "--output", OUT, *(OUT / "classes").rglob("*.class"))
    with zipfile.ZipFile(OUT / "raw.apk", "a", zipfile.ZIP_DEFLATED) as z:
        z.write(OUT / "classes.dex", "classes.dex")
    run(TOOLS / "zipalign.exe", "-f", "4", OUT / "raw.apk", OUT / "aligned.apk")
    store, secret = key()
    apk = OUT / "college-baseball-tv.apk"
    run(TOOLS / "apksigner.bat", "sign", "--ks", store, "--ks-key-alias", "app", "--ks-pass", f"file:{secret}",
        "--out", apk, OUT / "aligned.apk")
    run(TOOLS / "apksigner.bat", "verify", apk)
    print(f"Built {apk} ({apk.stat().st_size / 1e6:.1f} MB)")
    return apk


def adb():
    if shutil.which("adb"):
        return shutil.which("adb")
    base = Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Packages"
    return next(base.glob("Google.PlatformTools*/platform-tools/adb.exe"))


if __name__ == "__main__":
    apk = build()
    if "--install" in sys.argv:
        stick = sys.argv[sys.argv.index("--install") + 1]
        run(adb(), "connect", stick)
        print(run(adb(), "-s", stick, "install", "-r", apk).strip())
