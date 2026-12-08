#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Byte-level verification of the generated native SPK (r10, proot/no-capability)."""
import io
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPK = ROOT / "dist" / "MoviePilot-3.3.1-20.spk"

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
              "scripts/preupgrade", "scripts/postupgrade",
              "PACKAGE_ICON.PNG", "PACKAGE_ICON_256.PNG"):
        check(f"member {n}", n in names)
    preup = tf.extractfile("scripts/preupgrade").read().decode("utf-8")
    check("preupgrade stops the old instance", "kill -TERM" in preup)
    postup = tf.extractfile("scripts/postupgrade").read().decode("utf-8")
    check("postupgrade is the postinst body",
          "postinst: relinked" in postup and "MP_CONFIG_ROOT" in postup)
    info = tf.extractfile("INFO").read().decode("utf-8")
    for field in ('package=\"MoviePilot\"', 'version="3.3.1-20"',
                  'arch="x86_64"', 'firmware="7.0"', 'thirdparty="yes"',
                  'maintainer="jXxghp"', 'distributor="Angel Studio"',
                  'description_chs="MoviePilot是新一代智能化个人媒体库管理工具'):
        check(f"INFO {field}", field in info)
    check("INFO declares no adminport (DSM port check rejects every port here)",
          "adminport=" not in info)
    for name, want in (("PACKAGE_ICON.PNG", 72), ("PACKAGE_ICON_256.PNG", 256)):
        blob = tf.extractfile(name).read()
        check(f"{name} is PNG", blob[:8] == b"\x89PNG\r\n\x1a\n")
        w = int.from_bytes(blob[16:20], "big")
        h = int.from_bytes(blob[20:24], "big")
        check(f"{name} is {want}x{want}", (w, h) == (want, want))
    privilege = tf.extractfile("conf/privilege").read().decode("utf-8")
    check("privilege run-as package", '"run-as": "package"' in privilege)
    check("privilege has no root declaration", '"run-as": "root"' not in privilege)
    check("privilege declares username", '"username": "MoviePilot"' in privilege)
    check("privilege has no tool entries", '"tool"' not in privilege)
    check("privilege has no capabilities", "cap_" not in privilege)
    check("privilege has no helper reference", "mp-helper" not in privilege)
    ctl = tf.extractfile("scripts/start-stop-status").read().decode("utf-8")
    check("control script launches proot", 'nohup "$PROOT" --kill-on-exit -r "$ROOTFS"' in ctl)
    check("control script does not use -R bindings", '-R "$ROOTFS"' not in ctl)
    check("control script does not fake uid 0", '"$PROOT" -0' not in ctl)
    check("control script maps moviepilot to the service account",
          '-b "$ROOT/etc/passwd:/etc/passwd"' in ctl and '-b "$ROOT/etc/group:/etc/group"' in ctl)
    check("control script writes a private moviepilot entry", 'moviepilot:x:%s:%s' in ctl)
    check("control script logs preflight uid", 'log "preflight: uid=$_uid' in ctl)
    check("control script has no ambiguous -k flag", " -k " not in ctl)
    check("control script exports PROOT_TMP_DIR",
          'export PROOT_TMP_DIR="$ROOT/run/proot-tmp"' in ctl)
    check("control script creates proot scratch dir", '"$ROOT/run/proot-tmp"' in ctl and 'chmod 700' in ctl)
    check("control script maps persistent dirs", '-b "$_config_host:/config"' in ctl and '-w /' in ctl)
    check("control script keeps the host config path before exporting the guest one",
          '_config_host="$CONFIG_DIR"' in ctl and 'export CONFIG_DIR=/config' in ctl)
    live = "\n".join(l for l in ctl.splitlines() if not l.strip().startswith("#"))
    check("control script never binds /config onto itself",
          '-b "$CONFIG_DIR:/config"' not in live and '-b /config:' not in live)
    check("control script refuses an unresolved host config dir",
          '[ "$_config_host" = "/config" ]' in ctl)
    check("control script logs the host config dir", 'preflight: host-config' in ctl)
    check("control script waits 240s for cold boot", 'while [ "$_i" -lt 80 ]' in ctl)
    check("control script does not kill a slow boot", 'left running' in ctl)
    check("control script fails fast on a dead proot", 'proot exited during startup' in ctl)
    check("tini is a child subreaper", '/usr/bin/tini -g -s -- /entrypoint.sh' in ctl)
    check("control script heals stale alembic scratch tables",
          'heal_db.py' in ctl and '_alembic_tmp_%' in ctl and 'DROP TABLE IF EXISTS' in ctl)
    check("heal helper runs inside the rootfs before launch",
          ctl.index("heal_db.py") < ctl.index("nohup \"$PROOT\""))
    postinst = tf.extractfile("scripts/postinst").read().decode("utf-8")
    check("postinst creates data tree", '"$ROOT/nginx/lib" "$ROOT/etc"' in postinst)
    check("postinst derives numeric owner from package home",
          'stat -c \'%u:%g\' "${SYNOPKG_PKGHOME' in postinst)
    check("postinst has chmod fallback", 'chmod -R a+rwX' in postinst)
    check("postinst can reuse the package-version config dir",
          'LEGACY_CONFIG="/var/packages/${PKG}/target/config"' in postinst
          and 'MP_CONFIG_ROOT' in postinst)
    check("control script honours MP_CONFIG_ROOT with a fallback",
          'if [ -n "${MP_CONFIG_ROOT:-}" ]' in ctl and 'falling back to' in ctl)
    check("postinst chowns the config root", '_dirs="$ROOT $CONFIG_DIR' in postinst)
    check("postinst adopts the legacy config root before chowning",
          postinst.index('CONFIG_DIR="$LEGACY_CONFIG"') < postinst.index('_dirs="$ROOT $CONFIG_DIR'))
    check("postinst relinks target/config after an in-place upgrade",
          'ln -s "$_ad" "$LEGACY_CONFIG"' in postinst)
    check("helpers derive the appdata config path",
          'appdata_config()' in postinst and '/@appdata/${PKG}/config' in postinst)
    check("control script falls back to the appdata config path",
          'package appdata' in ctl and 'appdata_config 2>/dev/null' in ctl)
    check("postinst forces WEB_PORT to 13000", 'WEB_PORT="13000"' in postinst)
    check("postinst rewrites a stale WEB_PORT line",
          "sed -i 's/^WEB_PORT=.*/WEB_PORT=\"13000\"/'" in postinst)
    check("control script derives NGINX_PORT from settings",
          'export NGINX_PORT="$WEB_PORT"' in ctl)
    check("control script defaults the web port to 13000", 'WEB_PORT="13000"' in ctl)
    check("control script no longer hardcodes port 3000", 'export NGINX_PORT=3000' not in ctl)
    check("control script has no chroot", "chroot " not in ctl)
    check("control script has no helper", "mp-helper" not in ctl)
    check("control script sweeps the rootfs process tree",
          'pgrep -f "$TARGET/rootfs"' in ctl)
    check("control script waits for the web port to be released",
          'wait_port_free' in ctl and 'netstat -tlnp' in ctl)
    check("control script refuses a port held by a foreign process",
          'is occupied by another process' in ctl)
    check("control script resolves process owners via /proc/<pid>/exe",
          'owned_by_us' in ctl and '/proc/$1/exe' in ctl)
    check("control script covers the API port in cleanup",
          'port_pids_for "$API_PORT"' in ctl)
    check("control script clears its own stale instance before launching",
          'held by our stale pid' in ctl)
    check("control script binds every volume at its own path",
          'for _v in /volume1' in ctl and '_vbinds' in ctl)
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
    # The web port only moves if the image really renders its listen directive
    # from NGINX_PORT (docker/nginx.template.conf does: listen ${NGINX_PORT}).
    ngx = [n for n in pn if n.startswith("rootfs/etc/nginx/") and n.endswith("template.conf")]
    check("payload ships the nginx template", bool(ngx))
    ngx_text = "".join(pf.extractfile(n).read().decode("utf-8", "replace") for n in ngx)
    check("nginx template listens on 13000", "listen 13000;" in ngx_text)
    check("nginx template no longer defers the port to NGINX_PORT",
          "${NGINX_PORT}" not in ngx_text)
    check("nginx template dropped the old 3000", "listen 3000;" not in ngx_text)
    with pf.extractfile("bin/proot") as fh:
        check("payload proot is ELF", fh.read(4) == b"\x7fELF")
    gosu_members = [n for n in pn if n.endswith("/gosu") and not pn[n].isdir()]
    check("payload gosu was shimmed", bool(gosu_members))
    for n in gosu_members:
        m = pn[n]
        if m.issym():
            check(f"payload {n} is a symlink", True)
            continue
        fh = pf.extractfile(n)
        head = fh.read(2) if fh is not None else b""
        check(f"payload {n} is a shell shim", head == b"#!")

print("RESULT:", "ALL PASS" if not failures else f"{len(failures)} FAILURES")
raise SystemExit(1 if failures else 0)