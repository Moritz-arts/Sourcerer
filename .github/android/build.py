"""Build Sourcerer-Android.apk: Sourcerer with Python inside, for phones and tablets with Android 7 or newer (64-bit).

    ANDROID_HOME=<the Android SDK> python .github/android/build.py [out_dir]      (needs: cmake, ninja, a JDK, pip)

Everything to publish ends up in <out_dir>/assets/. The APK is
    java/, res/, AndroidManifest.xml    the app: a window (WebView) and a service that keeps Python running
    lib/<abi>/                          python.org's Python for Android, its libraries, and main.c, the program the service starts
    assets/common.zip, <abi>.zip        what Python reads by path: its standard library, the packages, Sourcerer_files; unpacked at the first start
No Gradle: the app is two classes and uses nothing but Android itself, so the SDK's own tools build it.

Signing: an update installs over the old app only when both are signed with the same key. ANDROID_KEYSTORE (a file) and
ANDROID_KEYSTORE_PASSWORD name it; without them the APK gets a key made for this build, good for trying it out.
"""
import concurrent.futures
import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
FILES = HERE.parents[1] / "Sourcerer_files"
PYTHON, PLATFORM, NDK = "3.14.9", "android-35", "27.3.13750724"        # (the NDK python.org built it with: android-env.sh in its archive)
MIN_API, TARGET_API = 24, 34          # 24: python.org's. 34: from 35 on Android ends a download service after six hours a day
ABIS = {"arm64-v8a": "aarch64", "x86_64": "x86_64"}
SOURCES = {
    "python-aarch64": ("https://www.python.org/ftp/python/%s/python-%s-aarch64-linux-android.tar.gz" % (PYTHON, PYTHON),
                       "e2601ffefb36bd34f49e8743d7ba3dad793bb4478fe879d45773311868b85cc5"),
    "python-x86_64": ("https://www.python.org/ftp/python/%s/python-%s-x86_64-linux-android.tar.gz" % (PYTHON, PYTHON),
                      "af218190e6ad0fbce98e46c17ea495383db045488298cfdeb081278a86941170"),
    # Pillow has no wheel for Android: built here, with the two formats it does not bring itself.
    "pillow": ("https://files.pythonhosted.org/packages/ce/a4/9cc30690a394a8305e8be4c9036aa16d0dfddadd09079860b582f562496d/pillow-13.0.0.tar.gz",
               "cdcd1ba258178f7356d74170c9a81ba4eab6a5d55748bc402a5a2a6fe6be3510"),
    "jpeg": ("https://github.com/libjpeg-turbo/libjpeg-turbo/releases/download/3.1.0/libjpeg-turbo-3.1.0.tar.gz",
             "9564c72b1dfd1d6fe6274c5f95a8d989b59854575d4bbee44ade7bc17aa9bc93"),
    "webp": ("https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.6.0.tar.gz",
             "e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564"),
}
# Parts of the standard library no program of ours uses (38 of its 50 MB are Python's own tests).
UNUSED = ("test", "idlelib", "ensurepip", "turtledemo", "tkinter", "pydoc_data", "__pycache__", "site-packages")


def run(*args, **kwargs):
    print("+", " ".join(str(a) for a in args)[:300], flush=True)
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def source(name, out):
    """The unpacked archive's folder, downloaded once and checked."""
    url, sha = SOURCES[name]
    folder = out / "src" / name
    if not folder.is_dir():
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit("%s is not the file this script knows" % url)
        archive, fresh = folder.with_suffix(".tar.gz"), folder.with_suffix(".new")
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(data)
        with tarfile.open(archive) as t:
            t.extractall(fresh, filter="data")
        fresh.rename(folder)
    inside = list(folder.iterdir())
    return inside[0] if len(inside) == 1 else folder


def libraries(abi, ndk, out):
    """libjpeg-turbo and libwebp as static libraries: {"include", "lib"} under the returned folder."""
    prefix = out / abi / "deps"
    for name, options in (("jpeg", ["-DENABLE_SHARED=OFF", "-DWITH_TURBOJPEG=OFF", "-DWITH_SIMD=%s" % ("ON" if abi == "arm64-v8a" else "OFF")]),
                          ("webp", ["-DWEBP_BUILD_%s=OFF" % x for x in ("ANIM_UTILS", "CWEBP", "DWEBP", "GIF2WEBP", "IMG2WEBP", "VWEBP", "WEBPINFO", "WEBPMUX", "EXTRAS")])):
        build = out / abi / name
        run("cmake", "-S", source(name, out), "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_INSTALL_PREFIX=%s" % prefix,
            "-DCMAKE_INSTALL_LIBDIR=lib", "-DCMAKE_TOOLCHAIN_FILE=%s" % (ndk / "build/cmake/android.toolchain.cmake"), "-DANDROID_ABI=%s" % abi,
            "-DANDROID_PLATFORM=%d" % MIN_API, "-DCMAKE_POSITION_INDEPENDENT_CODE=ON", "-DBUILD_SHARED_LIBS=OFF", *options, stdout=subprocess.DEVNULL)
        run("cmake", "--build", build, "--target", "install", stdout=subprocess.DEVNULL)
    return prefix


def pillow(abi, cc, flags, python, out, site):
    """Pillow's C parts, compiled as its setup.py would: the image core with JPEG and PNG, WebP, and the two small ones without a library."""
    root, deps = source("pillow", out), libraries(abi, pathlib.Path(os.environ["ANDROID_HOME"]) / "ndk" / NDK, out)
    src = root / "src"
    mode = src / "libImaging/Mode.c"                          # (a library of its own in setup.py: every part links it)
    core = [src / "_imaging.c", *sorted(src.glob("[a-z]*.c")), *sorted((src / "libImaging").glob("*.c"))]
    version = re.search(r'"(.+?)"', (src / "PIL/_version.py").read_text()).group(1)
    shutil.copytree(src / "PIL", site / "PIL", dirs_exist_ok=True)
    for name, files, libs in (("_imaging", core, ["-ljpeg", "-lz"]), ("_webp", [src / "_webp.c", mode], ["-lwebpmux", "-lwebpdemux", "-lwebp", "-lsharpyuv"]),
                              ("_imagingmath", [src / "_imagingmath.c", mode], []), ("_imagingmorph", [src / "_imagingmorph.c", mode], [])):
        objects = out / abi / name
        objects.mkdir(parents=True, exist_ok=True)
        compile_ = [cc, "-c", "-O2", "-fPIC", "-w", "-DHAVE_LIBJPEG", "-DHAVE_LIBZ", '-DPILLOW_VERSION="%s"' % version, "-I%s" % (deps / "include"),
                    "-I%s" % (python / "include/python3.14")]
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
            list(pool.map(lambda f: subprocess.run([*compile_, f], check=True, cwd=objects), files))
        run(cc, "-shared", *flags, "-o", site / "PIL" / ("%s.cpython-314-%s-linux-android.so" % (name, ABIS[abi])), *objects.glob("*.o"),
            "-L%s" % (deps / "lib"), "-L%s" % (python / "lib"), *libs, "-lpython3.14", "-lm")


def packages(abi, site):
    """What requirements.txt names, but for the window (python/webview.py is it here) and Pillow (above)."""
    wanted = [line.split("#")[0].strip() for line in (FILES / "requirements.txt").read_text(encoding="utf-8").splitlines()]
    wanted = [w for w in wanted if w and not re.match(r"(?i)(pywebview|pyqt|qtpy|pillow|pythonnet)", w)]
    run(sys.executable, "-m", "pip", "install", "-q", "--no-compile", "--disable-pip-version-check", "--target", site, "--only-binary=:all:", "--upgrade",
        "--implementation", "cp", "--python-version", "3.14", "--abi", "cp314", "--platform", "android_%d_%s" % (MIN_API, abi.replace("-", "_")), *wanted)
    shutil.rmtree(site / "bin", ignore_errors=True)


def tree(abi, out):
    """(the folder the phone gets as Python's home, the libraries of lib/<abi>)."""
    host = ABIS[abi]
    python = source("python-" + host, out) / "prefix"
    tools = next((pathlib.Path(os.environ["ANDROID_HOME"]) / "ndk" / NDK / "toolchains/llvm/prebuilt").iterdir()) / "bin"
    cc = tools / ("%s-linux-android%d-clang" % (host, MIN_API))
    flags = ["-Wl,-z,max-page-size=16384", "-Wl,--no-undefined", "-Wl,-s"]          # (16 KB: phones with larger memory pages)
    home, libs = out / abi / "home", out / abi / "lib"
    for folder in (home, libs):
        shutil.rmtree(folder, ignore_errors=True)
    libs.mkdir(parents=True)
    site = home / "lib/python3.14/site-packages"
    drop = lambda folder, names: [n for n in names if n.startswith(("config-3.14", "_test", "_xxtest", "xxlimited", "xxsubtype")) or
                                  n in UNUSED and pathlib.Path(folder).name == "python3.14" or n == "__pycache__"]
    shutil.copytree(python / "lib/python3.14", home / "lib/python3.14", ignore=drop)
    packages(abi, site)
    pillow(abi, cc, flags, python, out, site)
    for f in (HERE / "python").glob("*.py"):
        shutil.copy(f, site)
    app = home / "app"
    app.mkdir()
    for name in ("app.py", "VERSION", "LICENSE.txt", "sourcerer", "static"):
        (shutil.copytree if (FILES / name).is_dir() else shutil.copy)(FILES / name, app / name, **({"ignore": drop} if (FILES / name).is_dir() else {}))
    # Every library is named here and found beside the program: its modules' own needs (_ssl's, _sqlite3's) are then loaded already, wherever LD_LIBRARY_PATH is ignored.
    run(cc, "-O2", "-fPIE", "-pie", *flags, "-I%s" % (python / "include/python3.14"), HERE / "main.c", "-o", libs / "libsourcerer.so", "-L%s" % (python / "lib"),
        "-Wl,-rpath,$ORIGIN", "-Wl,--no-as-needed", "-lpython3.14", "-lcrypto_python", "-lssl_python", "-lsqlite3_python")
    for name in ("libpython3.14.so", "libcrypto_python.so", "libssl_python.so", "libsqlite3_python.so"):
        shutil.copy(python / "lib" / name, libs)
    return home, libs


def zips(homes, folder):
    """The files every ABI has alike go into common.zip once, the others into <abi>.zip."""
    folder.mkdir(parents=True, exist_ok=True)
    files = {abi: {p.relative_to(home).as_posix(): p for p in sorted(home.rglob("*")) if p.is_file()} for abi, home in homes.items()}
    first = next(iter(files.values()))
    common = {n for n, p in first.items() if all(n in f and f[n].read_bytes() == p.read_bytes() for f in files.values())}
    for name, some in [("common", {n: first[n] for n in common})] + [(abi, {n: p for n, p in f.items() if n not in common}) for abi, f in files.items()]:
        with zipfile.ZipFile(folder / (name + ".zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for n in sorted(some):
                z.write(some[n], n)


def keystore(out):
    path, password = os.environ.get("ANDROID_KEYSTORE"), os.environ.get("ANDROID_KEYSTORE_PASSWORD")
    if path and password:
        return path, password
    path = out / "throwaway.jks"
    print("NOTE: no ANDROID_KEYSTORE: signed with a key of this build only", flush=True)
    if not path.exists():
        run("keytool", "-genkeypair", "-keystore", path, "-storepass", "throwaway", "-alias", "sourcerer", "-keyalg", "RSA", "-keysize", "2048",
            "-validity", "10000", "-dname", "CN=Sourcerer test build")
    return path, "throwaway"


def main():
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "build-android").resolve()
    sdk = pathlib.Path(os.environ["ANDROID_HOME"])
    tools = max((sdk / "build-tools").iterdir(), key=lambda p: [int(x) for x in re.findall(r"\d+", p.name)])
    android_jar = sdk / "platforms" / PLATFORM / "android.jar"
    work, apk = out / "app", out / "app" / "app.apk"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    trees = {abi: tree(abi, out) for abi in ABIS}
    zips({abi: home for abi, (home, _) in trees.items()}, work / "assets")

    version = (FILES / "VERSION").read_text(encoding="utf-8").strip()
    major, minor = version.split(".")
    run(tools / "aapt2", "compile", "--dir", HERE / "res", "-o", work / "res.zip")
    run(tools / "aapt2", "link", "-o", apk, "-I", android_jar, "--manifest", HERE / "AndroidManifest.xml", "--java", work / "gen", "--min-sdk-version", MIN_API,
        "--target-sdk-version", TARGET_API, "--version-code", int(major) * 10000 + int(minor), "--version-name", version, "-A", work / "assets", work / "res.zip")
    run("javac", "-nowarn", "-source", "11", "-target", "11", "-Xlint:-options", "-encoding", "utf-8", "-classpath", android_jar, "-d", work / "classes",
        *(HERE / "java").glob("*.java"), *(work / "gen").rglob("*.java"))
    run(tools / "d8", "--release", "--min-api", MIN_API, "--lib", android_jar, "--output", work, *(work / "classes").rglob("*.class"))
    with zipfile.ZipFile(apk, "a", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(work / "classes.dex", "classes.dex")
        for abi, (_, libs) in trees.items():
            for lib in sorted(libs.iterdir()):
                z.write(lib, "lib/%s/%s" % (abi, lib.name))

    assets = out / "assets"
    shutil.rmtree(assets, ignore_errors=True)
    assets.mkdir()
    done = assets / "Sourcerer-Android.apk"
    run(tools / "zipalign", "-f", "4", apk, done)
    key, password = keystore(out)
    run(tools / "apksigner", "sign", "--ks", key, "--ks-pass", "env:KEY_PASSWORD", "--v4-signing-enabled", "false", done, env=dict(os.environ, KEY_PASSWORD=password))
    run(tools / "apksigner", "verify", "--print-certs", done)
    print("%s: v%s, %.1f MB" % (done, version, done.stat().st_size / 1e6))


if __name__ == "__main__":
    main()
