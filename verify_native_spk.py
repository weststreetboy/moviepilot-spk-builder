#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Byte-level verification of the generated native SPK."""
import io
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPK = ROOT / "dist" / "MoviePilotNative3-3.3.1-3.spk"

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
    for field in ('package="MoviePilotNative3"', 'version="3.3.1-3"',
                  'arch="x86_64"', 'firmware="7.0"', 'thirdparty="yes"'):
        check(f"INFO {field}", field in info)
    privilege = tf.extractfile("conf/privilege").read().decode("utf-8")
    check("privilege run-as package", '"run-as": "package"' in privilege)
    check("privilege has no root declaration", '"run-as": "root"' not in privilege)
    check("privilege declares helper capabilities",
          "cap_sys_admin,cap_sys_chroot" in privilege and "bin/mp-helper" in privilege)
    ctl = tf.extractfile("scripts/start-stop-status").read().decode("utf-8")
    check("control script uses helper for chroot", '"$HELPER" chroot' in ctl)
    check("control script has no raw chroot", "nohup chroot " not in ctl)
    for n, m in names.items():
        if n.startswith("scripts/"):
            check(f"mode {n}", m.mode == 0o755)
    data = tf.extractfile("package.tgz").read()
    check("package.tgz non-trivial", len(data) > 100 * 1024 * 1024)

with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as pf:
    pn = {m.name for m in pf.getmembers()}
    for n in ("rootfs/opt/venv/bin/python", "rootfs/public/index.html",
              "rootfs/app/version.py", "rootfs/usr/bin/tini",
              "bin/mp-helper", "usr/local/bin/moviepilot"):
        check(f"payload {n}", n in pn)
    helper = pf.getmember("bin/mp-helper")
    check("payload helper mode 0700", helper.mode == 0o700)

print("RESULT:", "ALL PASS" if not failures else f"{len(failures)} FAILURES")
raise SystemExit(1 if failures else 0)
