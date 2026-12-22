#!/usr/bin/env python3
"""Turns a clean RustDesk checkout into OWPN Support. Run from the repository root:

    python3 owpn/brand.py client   # accepts connections, cannot make them
    python3 owpn/brand.py admin    # makes connections, does not accept them

Every edit states how many matches it expects, so an upstream change that moves
an anchor stops the build instead of shipping a half-branded or unlocked client.
"""
import re
import shutil
import sys
from pathlib import Path

SERVER = "support.owpn.org"
KEY = "9s1s4aLNlEuks0gQK2UCwfZJ1RVuxHtS8agEP2IfTNU="

# `name` is the service, file and process name: RustDesk allows only letters,
# digits, "-" and "_" there. `title` is what people read.
VARIANTS = {
    "client": {
        "name": "OWPN-Support",
        "title": "OWPN Support",
        "id": "org.owpn.support",
        "conn": "incoming",
    },
    "admin": {
        "name": "OWPN-Support-Admin",
        "title": "OWPN Support Admin",
        "id": "org.owpn.support.admin",
        "conn": "outgoing",
    },
}

if len(sys.argv) != 2 or sys.argv[1] not in VARIANTS:
    sys.exit(__doc__)
V = VARIANTS[sys.argv[1]]
NAME, TITLE, APP_ID = V["name"], V["title"], V["id"]
URI = NAME.lower()


def edit(path, *changes):
    """changes: (old, new, expected count). Bytes, so CRLF checkouts survive."""
    data = Path(path).read_bytes()
    for old, new, count in changes:
        old, new = old.encode(), new.encode()
        found = data.count(old)
        if found != count:
            sys.exit(f"{path}: expected {count} of {old!r}, found {found}")
        data = data.replace(old, new)
    Path(path).write_bytes(data)
    print(f"edited {path}")


def rust_map(items):
    pairs = ", ".join(f'("{k}".to_owned(), "{v}".to_owned())' for k, v in items.items())
    return f"RwLock::new(HashMap::from([{pairs}]));"


def static(name):
    return f"pub static ref {name}: RwLock<HashMap<String, String>> = "


# --- Core: name, server, key and connection direction are compiled in ---
edit(
    "libs/hbb_common/src/config.rs",
    ('RwLock::new("RustDesk".to_owned())', f'RwLock::new("{NAME}".to_owned())', 1),
    ('&["rs-ny.rustdesk.com"]', f'&["{SERVER}"]', 1),
    ('"OeVuKk5nlHiXp+APNn0Y3pC1Iwpwn44JGqrQCsWqmBw="', f'"{KEY}"', 1),
    (
        static("HARD_SETTINGS") + "Default::default();",
        static("HARD_SETTINGS") + rust_map({"conn-type": V["conn"], "disable-account": "Y"}),
        1,
    ),
    (
        static("OVERWRITE_SETTINGS") + "Default::default();",
        static("OVERWRITE_SETTINGS")
        + rust_map({"custom-rendezvous-server": SERVER, "relay-server": SERVER, "key": KEY}),
        1,
    ),
    (
        static("BUILTIN_SETTINGS") + "Default::default();",
        static("BUILTIN_SETTINGS")
        + rust_map({"hide-server-settings": "Y", "hide-powered-by-me": "Y"}),
        1,
    ),
)
edit(
    "src/lang.rs",
    ("let app_name = crate::get_app_name();", f'let app_name = "{TITLE}".to_owned();', 1),
)

# --- Flutter UI ---
edit(
    "flutter/lib/desktop/widgets/tabbar_widget.dart",
    ('"RustDesk",', f'"{TITLE}",', 1),
)
edit(
    "flutter/lib/mobile/pages/home_page.dart",
    ("return Text(bind.mainGetAppNameSync());", f"return const Text('{TITLE}');", 1),
)

# --- Windows ---
edit(
    "flutter/windows/runner/Runner.rc",
    ('"FileDescription", "RustDesk Remote Desktop"', f'"FileDescription", "{TITLE}"', 1),
    ('"InternalName", "rustdesk"', f'"InternalName", "{NAME}"', 1),
    ('"OriginalFilename", "rustdesk.exe"', f'"OriginalFilename", "{NAME}.exe"', 1),
    ('"ProductName", "RustDesk"', f'"ProductName", "{TITLE}"', 1),
    ('"CompanyName", "Purslane Tech Pte. Ltd."', '"CompanyName", "OWPN"', 1),
)
edit(
    "libs/portable/Cargo.toml",
    ('ProductName = "RustDesk"', f'ProductName = "{TITLE}"', 1),
    ('OriginalFilename = "rustdesk.exe"', f'OriginalFilename = "{NAME}.exe"', 1),
    ('FileDescription = "RustDesk Remote Desktop"', f'FileDescription = "{TITLE}"', 1),
)
# Own unpack directory, so it never mixes with a stock RustDesk
edit(
    "libs/portable/src/main.rs",
    ('const APP_PREFIX: &str = "rustdesk";', f'const APP_PREFIX: &str = "{URI}";', 1),
)

# --- macOS ---
edit(
    "flutter/macos/Runner/Configs/AppInfo.xcconfig",
    # The xib and generated headers refer to the Swift module, so its name stays
    ("PRODUCT_NAME = RustDesk", f"PRODUCT_NAME = {NAME}\nPRODUCT_MODULE_NAME = RustDesk", 1),
    ("com.carriez.flutterHbb", APP_ID, 1),
)
edit(
    "flutter/macos/Runner.xcodeproj/project.pbxproj",
    ("PRODUCT_BUNDLE_IDENTIFIER = com.carriez.rustdesk;", f"PRODUCT_BUNDLE_IDENTIFIER = {APP_ID};", 3),
    ("/* RustDesk.app */", f"/* {NAME}.app */", 3),
    ("path = RustDesk.app;", f'path = "{NAME}.app";', 1),
)
edit(
    "flutter/macos/Runner.xcodeproj/xcshareddata/xcschemes/Runner.xcscheme",
    ('"RustDesk.app"', f'"{NAME}.app"', 4),
)
edit(
    "flutter/macos/Runner/Info.plist",
    ("<string>com.carriez.rustdesk</string>", f"<string>{APP_ID}</string>", 1),
    ("<string>rustdesk</string>", f"<string>{URI}</string>", 1),
)
edit("build.py", ("Release/RustDesk.app/Contents/MacOS/", f"Release/{NAME}.app/Contents/MacOS/", 1))

# --- Android: the code namespace stays, only the installed identity changes ---
ANDROID = "flutter/android/app/src/main"
edit(
    "flutter/android/app/build.gradle",
    ('applicationId "com.carriez.flutter_hbb"', f'applicationId "{APP_ID}"', 1),
)
edit(
    f"{ANDROID}/AndroidManifest.xml",
    ('android:label="RustDesk"', f'android:label="{TITLE}"', 1),
    ('android:label="RustDesk Input"', f'android:label="{TITLE} Input"', 1),
    ('android:scheme="rustdesk"', f'android:scheme="{URI}"', 1),
)
edit(f"{ANDROID}/res/values/strings.xml", ("RustDesk", TITLE, 3))
edit(f"{ANDROID}/res/values/ic_launcher_background.xml", ("#ffffff", "#111317", 1))
KOTLIN = f"{ANDROID}/kotlin/com/carriez/flutter_hbb"
edit(f"{KOTLIN}/BootReceiver.kt", ('"RustDesk is Open"', f'"{TITLE} is Open"', 1))
edit(
    f"{KOTLIN}/MainService.kt",
    ('DEFAULT_NOTIFY_TITLE = "RustDesk"', f'DEFAULT_NOTIFY_TITLE = "{TITLE}"', 1),
    ('channelName = "RustDesk Service"', f'channelName = "{TITLE}"', 1),
    ('description = "RustDesk Service Channel"', f'description = "{TITLE}"', 1),
)

# --- Icons and logos ---
assets = Path("owpn/assets")
files = [p for p in assets.rglob("*") if p.is_file()]
if len(files) < 30:
    sys.exit(f"owpn/assets looks incomplete: {len(files)} files")
for src in files:
    dst = src.relative_to(assets)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
print(f"copied {len(files)} assets")

# --- Proof that the restriction is really in the source being compiled ---
config = Path("libs/hbb_common/src/config.rs").read_text(encoding="utf-8")
hard = re.search(r"HARD_SETTINGS: [^=]*= (.*);", config).group(1)
if f'("conn-type".to_owned(), "{V["conn"]}".to_owned())' not in hard:
    sys.exit("conn-type is not compiled in")
print(f"{TITLE}: {V['conn']} only, server {SERVER}")
