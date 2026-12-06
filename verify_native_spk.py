#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Byte-level verification of the generated native SPK (r7, proot/no-capability)."""
import io
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPK = ROOT / "dist" / "MoviePilotNative7-3.3.1-7.spk"

failures = []
def check(name, cond):
    print(("PASS" if cond else "FAIL"), name)
    if not cond:
        failures.append(name)

check("SPK exists", SPK.is_file())
with tarfile.open(SPK) as tf:
    names = {m.name: m for m in tf.getmembers()}
    for n in ("INFO", "LICENSE", "CHANGELOG", "package.tgz", "conf/privilege",
              "scripts/start-stop-status", "scripts/postinst", "scripts/preuninst",
              "PACKAGE_ICON.PNG", "PACKAGE_ICON_256.PNG"):
        check(f"member {n}", n in names)
    info = tf.extractfile("INFO").read().decode("utf-8")
    for field in ('package="MoviePilotNative7"', 'version="3.3.1-7"',
                  'arch="x86_64"', 'firmware="7.0"', 'thirdparty="yes"'):
        check(f"INFO {field}", field in info)
    privilege = tf.extractfile("conf/privilege").read().decode("utf-8")
    check("privilege run-as package", '"run-as": "package"' in privilege)
    check("privilege has no root declaration", '"run-as": "root"' not in privilege)
    check("privilege has no tool entries", '"tool"' not in privilege)
    check("privilege has no capabilities", "cap_" not in privilege)
    check("privilege has no helper reference", "mp-helper" not in privilege)
    ctl = tf.extractfile("scripts/start-stop-status").read().decode("utf-8")
    check("control script launches proot", 'nohup "$PROOT" --kill-on-exit -R "$ROOTFS"' in ctl)
    check("control script has no ambiguous -k flag", " -k " not in ctl)
    check("control script exports PROOT_TMP_DIR",
          'export PROOT_TMP_DIR="$ROOT/run/proot-tmp"' in ctl)
    check("control script creates proot scratch dir", '"$ROOT/run/proot-tmp"' in ctl and 'chmod 700' in ctl)
    check("control script maps persistent dirs", '-b "$CONFIG_DIR:/config"' in ctl and '-w /' in ctl)
    postinst = tf.extractfile("scripts/postinst").read().decode("utf-8")
    check("postinst chowns data tree to service user", 'chown -R "$_owner" "$ROOT"' in postinst)
    check("postinst uses SYNOPKG_PKGUSER", 'SYNOPKG_PKGUSER' in postinst)
    check("control script has no chroot", "chroot " not in ctl)
    check("control script has no helper", "mp-helper" not in ctl)
    for n, m in names.items():
        if n.startswith("scripts/"):
            check(f"mode {n}", m.mode == 0o755)
    data = tf.extractfile("package.tgz").read()
    check("package.tgz non-trivial", len(data) > 100 * 1024 * 1024)

with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as pf:
    pn = {m.name: m for m in pf.getmembers()}
    for n in ("rootfs/opt/venv/bin/python", "rootfs/public/index.html",
              "rootfs/app/version.py", "rootfs/usr/bin/tini",
              "bin/proot", "usr/local/bin/moviepilot",
              "rootfs/proc", "rootfs/run/moviepilot",
              "rootfs/var/log/nginx"):
        check(f"payload {n}", n in pn)
    proot = pf.getmember("bin/proot")
    check("payload proot mode 0755", proot.mode == 0o755)
    with pf.extractfile("bin/proot") as fh:
        check("payload proot is ELF", fh.read(4) == b"\x7fELF")

print("RESULT:", "ALL PASS" if not failures else f"{len(failures)} FAILURES")
raise SystemExit(1 if failures else 0)
