#!/usr/bin/env python3
"""Reconstroi a TWG-Audit-Tool como app Electron nativo Apple silicon (arm64).

Fonte: app.asar da app original (v3.3.5, Electron 15, x86_64).
Runtime: Electron oficial darwin-arm64 (ELECTRON_APP).
Alterações ao app.asar:
  - background.js: auto-updater GitHub (repo briantwg/at, 404) desligado;
    SDK Electrolytic (api.electrolytic.app, morto) substituido por stub inerte.
  - keytar.node: binario x86_64 -> prebuild arm64 (napi-v3).
Sign: ad-hoc com hardened runtime + entitlements Electron (JIT etc.).
"""
import argparse
import hashlib
import json
import os
import plistlib
import shutil
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ORIG_ASAR = os.path.join(ROOT, "orig", "app.asar")
DEFAULT_ORIG_PLIST = os.path.join(ROOT, "orig", "Info.plist")
DEFAULT_ORIG_ICON = os.path.join(ROOT, "orig", "icon.icns")
UI_DIR = os.path.join(ROOT, "ui")
ELECTRON_APP = os.environ.get("ELECTRON_APP", os.path.join(ROOT, "work", "Electron.app"))
KEYTAR_ARM64 = os.environ.get("KEYTAR_ARM64", os.path.join(ROOT, "work", "keytar.node"))
PRODUCT = "TWG-Audit-Tool"
BUNDLE_ID = "com.electron.audittoolapp"

ENTITLEMENTS = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>com.apple.security.cs.allow-jit</key><true/>
<key>com.apple.security.cs.allow-unsigned-executable-memory</key><true/>
<key>com.apple.security.cs.allow-dyld-environment-variables</key><true/>
<key>com.apple.security.cs.disable-library-validation</key><true/>
</dict></plist>
"""


def read_asar(path):
    b = open(path, "rb").read()
    _s1, pickle_size, _s3, hdrsz = struct.unpack("<IIII", b[:16])
    header = json.loads(b[16:16 + hdrsz])
    base = 8 + pickle_size
    files = {}

    def walk(node, prefix):
        for name, v in node.get("files", {}).items():
            p = prefix + name
            if "files" in v:
                walk(v, p + "/")
            else:
                if v.get("unpacked"):
                    raise SystemExit("asar com ficheiros unpacked: " + p)
                files[p] = b[base + int(v["offset"]): base + int(v["offset"]) + v["size"]]

    walk(header, "")
    return files


def write_asar(files, out_path):
    """Escreve asar no formato Electron (pickle de cabecalho + dados) com integrity por ficheiro."""
    blocksize = 4194304

    def node_for(path, offset):
        data = files[path]
        h = hashlib.sha256(data).hexdigest()
        blocks = [h] if len(data) <= blocksize else [
            hashlib.sha256(data[i:i + blocksize]).hexdigest()
            for i in range(0, len(data), blocksize)
        ]
        return {
            "size": len(data),
            "integrity": {"algorithm": "SHA256", "hash": h, "blockSize": blocksize, "blocks": blocks},
            "offset": str(offset),
        }

    paths = sorted(files)
    tree = {}
    data_blob = bytearray()
    for path in paths:
        parts = path.split("/")
        cur = tree
        for p in parts[:-1]:
            cur = cur.setdefault(p, {"files": {}})["files"]
        cur[parts[-1]] = node_for(path, len(data_blob))
        data_blob += files[path]

    hjson = json.dumps({"files": tree}, separators=(",", ":")).encode()
    pad = (4 - len(hjson) % 4) % 4
    payload_size = 4 + len(hjson) + pad
    pre = struct.pack("<IIII", 4, 4 + payload_size, payload_size, len(hjson)) + hjson + b"\0" * pad
    with open(out_path, "wb") as f:
        f.write(pre)
        f.write(data_blob)
    return hashlib.sha256(hjson).hexdigest()


def patch_background(files):
    key = "background.js"
    s = files[key].decode("utf-8")
    reps = [
        ('w.setFeedURL({provider:"github",repo:"at",owner:"briantwg"})', "void 0"),
        ('n.app.on("ready",async()=>{w.checkForUpdates(),R()})', 'n.app.on("ready",async()=>{R()})'),
        (
            'const _=r(320)({appKey:"ioocllpIHrJ0WZTCZBen"});_.analytics.enable(!0).use(n.app).report();',
            'const _=(()=>{const a={enable:()=>a,use:()=>a,report:()=>a};return{on:()=>{},off:()=>{},analytics:a,configs:{get:()=>[]}}})();',
        ),
    ]
    for old, new in reps:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f"patch: esperava 1 ocorrencia, achei {n}: {old[:60]}")
        s = s.replace(old, new)
    files[key] = s.encode("utf-8")
    return files


def apply_glass(files):
    """Inject the Liquid Glass stylesheet/script and enable native vibrancy on the main window."""
    css_path = os.path.join(UI_DIR, "glass.css")
    js_path = os.path.join(UI_DIR, "glass.js")
    if not os.path.exists(css_path):
        raise SystemExit("falta " + css_path)
    files["css/glass.css"] = open(css_path, "rb").read()
    if os.path.exists(js_path):
        files["js/glass.js"] = open(js_path, "rb").read()
    idx = files["index.html"].decode()
    if "glass.css" not in idx:
        anchor = "</head>"
        if anchor not in idx:
            raise SystemExit("index.html sem </head>")
        inject = ('<link href="app://./css/glass.css" rel="stylesheet">'
                  '<script defer src="app://./js/glass.js"></script>')
        files["index.html"] = idx.replace(anchor, inject + anchor, 1).encode()
    # native vibrancy na janela principal (S = BrowserWindow principal)
    bg = files["background.js"].decode()
    old = "S=new n.BrowserWindow({frame:!1,width:480,height:624,resizable:!1,icon:"
    new = ('S=new n.BrowserWindow({frame:!1,width:480,height:624,resizable:!1,'
           'transparent:!0,vibrancy:"hud",visualEffectState:"active",'
           'backgroundColor:"#00000000",icon:')
    if new not in bg:
        if bg.count(old) != 1:
            raise SystemExit("background.js: janela principal nao encontrada")
        bg = bg.replace(old, new)
    files["background.js"] = bg.encode()
    return files


def run(cmd):
    r = subprocess.run(cmd, text=True, capture_output=True)
    if r.returncode != 0:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"falhou: {' '.join(cmd)}")
    return r.stdout.strip()


def sign(path, ent_path):
    run(["codesign", "--force", "--sign", "-", "--options", "runtime",
         "--entitlements", ent_path, "--timestamp=none", path])


def build_app(asar_path, asar_hash, out_app, orig_plist, orig_icon):
    if os.path.exists(out_app):
        shutil.rmtree(out_app)
    run(["ditto", ELECTRON_APP, out_app])
    res = os.path.join(out_app, "Contents", "Resources")
    fw = os.path.join(out_app, "Contents", "Frameworks")

    main_exe = os.path.join(out_app, "Contents", "MacOS", "Electron")
    if not os.path.exists(main_exe):
        raise SystemExit("Electron.app sem Contents/MacOS/Electron")
    os.rename(main_exe, os.path.join(out_app, "Contents", "MacOS", PRODUCT))

    suffix_ids = {"": "helper", " (GPU)": "helper.GPU", " (Renderer)": "helper.Renderer", " (Plugin)": "helper.Plugin"}
    for suffix, ident in suffix_ids.items():
        old_bundle = os.path.join(fw, f"Electron Helper{suffix}.app")
        new_bundle = os.path.join(fw, f"{PRODUCT} Helper{suffix}.app")
        if not os.path.exists(old_bundle):
            raise SystemExit("falta helper: " + old_bundle)
        os.rename(old_bundle, new_bundle)
        exe_dir = os.path.join(new_bundle, "Contents", "MacOS")
        os.rename(os.path.join(exe_dir, f"Electron Helper{suffix}"), os.path.join(exe_dir, f"{PRODUCT} Helper{suffix}"))
        ip = os.path.join(new_bundle, "Contents", "Info.plist")
        with open(ip, "rb") as f:
            p = plistlib.load(f)
        p["CFBundleIdentifier"] = f"{BUNDLE_ID}.{ident}"
        p["CFBundleExecutable"] = f"{PRODUCT} Helper{suffix}"
        p["CFBundleDisplayName"] = f"{PRODUCT} Helper{suffix}"
        with open(ip, "wb") as f:
            plistlib.dump(p, f, fmt=plistlib.FMT_BINARY, sort_keys=False)

    shutil.copyfile(orig_icon, os.path.join(res, "icon.icns"))
    shutil.copyfile(asar_path, os.path.join(res, "app.asar"))
    for junk in ("default_app.asar", "electron.icns"):
        p = os.path.join(res, junk)
        if os.path.exists(p):
            os.remove(p)

    ip = os.path.join(out_app, "Contents", "Info.plist")
    with open(ip, "rb") as f:
        p = plistlib.load(f)
    with open(orig_plist, "rb") as f:
        orig = plistlib.load(f)
    p.update({
        "CFBundleDisplayName": PRODUCT,
        "CFBundleExecutable": PRODUCT,
        "CFBundleIconFile": "icon.icns",
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleName": PRODUCT,
        "CFBundleShortVersionString": orig["CFBundleShortVersionString"],
        "CFBundleVersion": orig["CFBundleVersion"],
        "NSHumanReadableCopyright": orig.get("NSHumanReadableCopyright", ""),
        "LSApplicationCategoryType": orig.get("LSApplicationCategoryType", "public.app-category.developer-tools"),
        "NSAppTransportSecurity": orig.get("NSAppTransportSecurity", {"NSAllowsArbitraryLoads": True}),
        "NSBluetoothAlwaysUsageDescription": orig.get("NSBluetoothAlwaysUsageDescription", "This app needs access to Bluetooth"),
        "NSBluetoothPeripheralUsageDescription": orig.get("NSBluetoothPeripheralUsageDescription", "This app needs access to Bluetooth"),
        "NSCameraUsageDescription": orig.get("NSCameraUsageDescription", "This app needs access to the camera"),
        "NSMicrophoneUsageDescription": orig.get("NSMicrophoneUsageDescription", "This app needs access to the microphone"),
        "NSRequiresAquaSystemAppearance": orig.get("NSRequiresAquaSystemAppearance", False),
        "NSHighResolutionCapable": orig.get("NSHighResolutionCapable", True),
        "NSQuitAlwaysKeepsWindows": orig.get("NSQuitAlwaysKeepsWindows", False),
        "NSSupportsAutomaticGraphicsSwitching": True,
        "ElectronAsarIntegrity": {"Resources/app.asar": {"algorithm": "SHA256", "hash": asar_hash}},
    })
    with open(ip, "wb") as f:
        plistlib.dump(p, f, fmt=plistlib.FMT_BINARY, sort_keys=False)

    ent = os.path.join(ROOT, "entitlements.plist")
    with open(ent, "w") as f:
        f.write(ENTITLEMENTS)

    ef = os.path.join(fw, "Electron Framework.framework")
    for name in ("Electron Framework.framework", "Mantle.framework", "ReactiveObjC.framework", "Squirrel.framework"):
        pth = os.path.join(fw, name)
        inner = os.path.join(pth, "Versions", "A")
        for sub in ("Libraries", "Helpers"):
            d = os.path.join(inner, sub)
            if os.path.isdir(d):
                for n in sorted(os.listdir(d)):
                    sign(os.path.join(d, n), ent)
        if os.path.isdir(pth):
            sign(pth, ent)
    for suffix in suffix_ids:
        sign(os.path.join(fw, f"{PRODUCT} Helper{suffix}.app"), ent)
    sign(out_app, ent)
    return out_app


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig-asar", default=DEFAULT_ORIG_ASAR)
    ap.add_argument("--orig-plist", default=DEFAULT_ORIG_PLIST)
    ap.add_argument("--orig-icon", default=DEFAULT_ORIG_ICON)
    ap.add_argument("--no-glass", action="store_true", help="sem a camada Liquid Glass")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", PRODUCT + ".app"))
    ap.add_argument("--asar-out", default=os.path.join(ROOT, "dist", "app.asar"))
    a = ap.parse_args()

    files = read_asar(a.orig_asar)
    print(f"asar: {len(files)} ficheiros")
    files = patch_background(files)
    if not a.no_glass:
        files = apply_glass(files)
    if not os.path.exists(KEYTAR_ARM64):
        raise SystemExit("falta keytar arm64: " + KEYTAR_ARM64)
    files["node_modules/keytar/build/Release/keytar.node"] = open(KEYTAR_ARM64, "rb").read()
    os.makedirs(os.path.dirname(a.asar_out), exist_ok=True)
    h = write_asar(files, a.asar_out)
    print("asar novo:", a.asar_out, os.path.getsize(a.asar_out), "header sha256:", h)
    build_app(a.asar_out, h, a.out, a.orig_plist, a.orig_icon)
    print("app:", a.out)


if __name__ == "__main__":
    sys.exit(main())
