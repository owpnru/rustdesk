#!/usr/bin/env python3
"""Derives .github/workflows/owpn-build.yml from RustDesk's own flutter-build.yml,
so the toolchain versions and hashes always match the sources being built.
Run from the repository root after updating to a newer RustDesk."""
import re
import sys
from pathlib import Path

SRC = Path(".github/workflows/flutter-build.yml")
DST = Path(".github/workflows/owpn-build.yml")
text = SRC.read_text(encoding="utf-8").replace("\r\n", "\n")

env = re.search(r"^env:\n.*?(?=^#|^jobs:)", text, re.S | re.M).group(0)
body = text.split("\njobs:\n", 1)[1]
parts = re.split(r"^(?=  [A-Za-z][\w-]*:\n)", body, flags=re.M)
jobs = {p.split(":", 1)[0].strip(): p for p in parts if p.strip()}


def sub(s, old, new, count=1):
    if s.count(old) != count:
        sys.exit(f"expected {count} of {old!r}, found {s.count(old)}")
    return s.replace(old, new)


def split_steps(job):
    head, steps = job.split("    steps:\n", 1)
    return head + "    steps:\n", re.split(r"^(?=      - )", steps, flags=re.M)[1:]


def step_name(step):
    m = re.search(r"^(?:      - |        )name: (.+)$", step, re.M)
    return m.group(1).strip() if m else ""


def rebuild(job, drop=(), after_checkout="", replace=None):
    """Drops steps by name, adds branding after checkout, swaps named steps."""
    head, steps = split_steps(job)
    names = [step_name(s) for s in steps]
    replace = replace or {}
    for n in [*drop, *replace, "Checkout source code"]:
        if names.count(n) != 1:
            sys.exit(f"step {n!r} found {names.count(n)} times")
    # Comments that introduce a dropped step sit at the end of the previous one; harmless.
    out = []
    for n, s in zip(names, steps):
        if n in drop:
            continue
        out.append(replace.get(n, s))
        if n == "Checkout source code":
            out.append(after_checkout)
    return head + "".join(out)


def brand(variant):
    return f"""      - name: Apply OWPN branding
        shell: bash
        run: |
          PY=$(command -v python3 || command -v python)
          "$PY" owpn/brand.py {variant}

"""


def upload(name, path):
    return f"""      - name: Upload package
        uses: actions/upload-artifact@043fb46d1a93c77aae656e7c1c64a875d1fc6a0a # v7.0.1
        with:
          name: {name}
          path: {path}
          if-no-files-found: error

"""


bridge = sub(jobs["generate-bridge"], "    needs: [validate-update-metadata-keys]\n", "")
topmost = sub(jobs["build-RustDeskTempTopMostWindow"], "    needs: [validate-update-metadata-keys]\n", "")
topmost = sub(
    topmost,
    """          - {
              target: windows-11-arm,
              platform: ARM64,
            }
""",
    "",
)

# --- Windows x64 client ---
win = jobs["build-for-windows-flutter"]
arm = re.search(r"          - \{\n              target: aarch64-pc-windows-msvc,.*?\n            \}\n", win, re.S)
win = win.replace(arm.group(0), "")
_, win_steps = split_steps(win)
keep_until = [step_name(s) for s in win_steps].index("Download RustDeskTempTopMostWindow artifacts")
win_drop = [
    n
    for n in map(step_name, win_steps[keep_until + 1 :])
    if n not in ("Build self-extracted executable",)
]
win = rebuild(
    win,
    drop=["Run the Rust tests", *win_drop],
    after_checkout=brand("client"),
    replace={
        "Build self-extracted executable": """      - name: Build self-extracted executable
        shell: bash
        run: |
          # Only letters, digits, "-" and "_": this is also the service name
          mv ./rustdesk/rustdesk.exe ./rustdesk/OWPN-Support.exe
          sed -i '/dpiAware/d' res/manifest.xml
          pushd ./libs/portable
          pip3 install --only-binary=:all: --require-hashes -r ../../.github/requirements/portable-pack.txt
          python3 ./generate.py -f ../../rustdesk/ -o . -e ../../rustdesk/OWPN-Support.exe
          popd
          mkdir -p ./package
          mv ./target/release/rustdesk-portable-packer.exe ./package/OWPN-Support.exe

"""
        + upload("OWPN-Support-Windows-x64", "./package/OWPN-Support.exe")
    },
)

# --- macOS client and admin, Intel and Apple Silicon ---
mac = jobs["build-for-macOS"]
mac = sub(mac, "  build-for-macOS:\n    name: ${{ matrix.job.target }}\n", "  build-for-macOS:\n    name: macOS ${{ matrix.variant }} ${{ matrix.job.arch }}\n")
mac = sub(mac, "      matrix:\n", "      matrix:\n        variant: [client, admin]\n")
_, mac_steps = split_steps(mac)
names = [step_name(s) for s in mac_steps]
mac_drop = names[names.index("Build rustdesk") + 1 :]
mac_drop.remove("create unsigned dmg")
mac = rebuild(
    mac,
    drop=[
        "Import the codesign cert",
        "Check sign and import sign key",
        "Import notarize key",
        "Install rcodesign tool",
        "Run the Dart tests",
        *mac_drop,
    ],
    after_checkout=brand("${{ matrix.variant }}"),
    replace={
        "create unsigned dmg": """      - name: Sign ad hoc and create dmg
        env:
          NAME: ${{ matrix.variant == 'admin' && 'OWPN-Support-Admin' || 'OWPN-Support' }}
        run: |
          APP="./flutter/build/macos/Build/Products/Release/$NAME.app"
          # build.py adds the service binary after Xcode signed the bundle, which breaks its seal
          codesign --force --deep --sign - --entitlements ./flutter/macos/Runner/Release.entitlements "$APP"
          codesign --verify --deep --strict "$APP"
          CREATE_DMG="$(readlink -f "$(command -v create-dmg)")"
          sed -i -e 's/MAXIMUM_UNMOUNTING_ATTEMPTS=3/MAXIMUM_UNMOUNTING_ATTEMPTS=7/' "$CREATE_DMG"
          mkdir -p package
          create-dmg --icon "$NAME.app" 200 190 --hide-extension "$NAME.app" --window-size 800 400 --app-drop-link 600 185 "package/$NAME-${{ matrix.job.arch }}.dmg" "$APP"

"""
        + upload(
            "OWPN-Support-macOS-${{ matrix.variant }}-${{ matrix.job.arch }}", "./package/*.dmg"
        )
    },
)

# --- Android client, 64 and 32 bit phones ---
droid = jobs["build-rustdesk-android"]
x86 = re.search(r"          - \{\n              arch: x86_64,\n              target: x86_64-linux-android,.*?\n            \}\n", droid, re.S)
droid = droid.replace(x86.group(0), "")
_, droid_steps = split_steps(droid)
names = [step_name(s) for s in droid_steps]
droid = rebuild(
    droid,
    drop=[n for n in names if n in (
        "Upload Rustdesk library to Artifacts",
        "Publish signed apk package",
        "Publish unsigned apk package",
    )],
    after_checkout=brand("client"),
    replace={
        "Upload Artifacts": """      - name: Collect package
        shell: bash
        run: |
          mkdir -p package
          SIGNED="${{ steps.sign-rustdesk.outputs.signedReleaseFile }}"
          cp "${SIGNED:-signed-apk/rustdesk-$VERSION-${{ matrix.job.arch }}.apk}" "package/OWPN-Support-${{ matrix.job.arch }}.apk"

"""
        + upload("OWPN-Support-Android-${{ matrix.job.arch }}", "./package/*.apk")
    },
)

result = (
    """# Generated by owpn/make-workflow.py from flutter-build.yml. Do not edit by hand.
name: Build OWPN Support

on:
  workflow_dispatch:
  push:
    branches: [owpn]

permissions:
  contents: read

concurrency:
  group: owpn-build
  cancel-in-progress: true

"""
    + env
    + "\njobs:\n"
    + bridge
    + topmost
    + win
    + mac
    + droid
)
# Same path as RustDesk's published builds: no caches, artifacts on
result = result.replace("inputs.upload-artifact", "true").replace("inputs.publish-update-metadata", "false")
result = result.replace("${{ inputs.upload-tag }}", "owpn")
leftover = re.findall(r"inputs\.[\w-]+", result)
if leftover:
    sys.exit(f"unresolved inputs: {leftover}")
DST.write_text(result, encoding="utf-8", newline="\n")
print(f"wrote {DST}: {len(result.splitlines())} lines")
