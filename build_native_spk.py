#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build a DSM 7 native SPK for MoviePilot v3.3.1 from the official OCI image.

The image runtime is Debian trixie / Python 3.14.7. DSM ships an older glibc,
so binaries cannot be executed directly. The SPK therefore installs a private
rootfs and starts it with chroot(2): the process sees the image's own glibc,
Python 3.14.7, nginx, supervisor and ffmpeg, while /config, media and the
browser profile are bind-mounted from a DSM volume for persistence.

This is a native Package Center package: no Docker, no Container Manager.
Input : payload/rootfs  (docker export of ghcr.io/jxxghp/moviepilot:3.3.1)
Output: dist/MoviePilotNative3-3.3.1-3.spk

DSM 7 refuses packages that declare run-as=root. This build therefore declares
run-as=package and ships a tiny capability-enabled helper (bin/mp-helper) for
the only privileged operations needed: bind mounts and chroot(2).
"""
from __future__ import annotations

import io
import os
import shutil
import stat
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "payload" / "rootfs"
STAGE = ROOT / "staging"
DIST = ROOT / "dist"
OUT = DIST / "MoviePilotNative3-3.3.1-3.spk"

PKG = "MoviePilotNative3"
VERSION = "3.3.1-3"


def write(path: Path, content: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    os.chmod(path, mode)


INFO = f'''package="{PKG}"
displayname="MoviePilot"
displayname_chs="MoviePilot"
version="{VERSION}"
description="MoviePilot v3.3.1 - 新一代智能个人媒体库管理工具，前后端分离架构，拥有丰富插件生态。原生套件，自带 Python 3.14 运行时，无需 Docker。"
description_chs="MoviePilot v3.3.1 - 新一代智能个人媒体库管理工具，前后端分离架构，拥有丰富插件生态。原生套件，自带 Python 3.14 运行时，无需 Docker。"
description_enu="MoviePilot v3.3.1 media automation. Native DSM package with a private Python 3.14 runtime; no Docker required."
maintainer="jxxghp / WorkBuddy SPK"
maintainer_url="https://github.com/jxxghp/MoviePilot"
arch="x86_64"
firmware="7.0"
os_min_ver="7.0-40000"
thirdparty="yes"
startable="yes"
ctl_stop="yes"
silent_install="yes"
silent_upgrade="yes"
silent_uninstall="yes"
support_center="no"
reloadui="no"
adminport="3000"
package_icon="PACKAGE_ICON.PNG"
package_icon_256="PACKAGE_ICON_256.PNG"
'''

LICENSE = """MoviePilot v3.3.1 - Synology DSM 7 native SPK

Upstream: https://github.com/jxxghp/MoviePilot
The upstream project is provided for study and personal exchange only.
No commercial use. See the upstream repository for full terms.

This package redistributes the upstream application together with its
official runtime layout extracted from ghcr.io/jxxghp/moviepilot:3.3.1.
"""

CHANGELOG = """3.3.1-3
  - Package ID renamed to MoviePilotNative3 to avoid stale DSM privilege state.
  - DSM 7 compliant: run-as=package instead of root (fixes install rejection).
  - Adds bin/mp-helper with declared cap_sys_admin + cap_sys_chroot for
    bind mounts and chroot; no arbitrary root shell.
  - Data moved to the package home/var directory (writable by service user).
  - Native DSM 7 package built from ghcr.io/jxxghp/moviepilot:3.3.1.
  - Private rootfs with Python 3.14.7, nginx and supervisor; runs via chroot.
  - Package Center start/stop/status integration; no Docker dependency.
"""

PRIVILEGE = """{
    "defaults": {
        "run-as": "package"
    },
    "username": "MoviePilotNative3",
    "tool": [
        {
            "relpath": "bin/mp-helper",
            "user": "package",
            "group": "package",
            "capabilities": "cap_sys_admin,cap_sys_chroot",
            "permission": "0700"
        }
    ]
}
"""

HELPERS = r'''
PKG="MoviePilotNative3"
TARGET="/var/packages/${PKG}/target"
ROOTFS="$TARGET/rootfs"
HELPER="$TARGET/bin/mp-helper"
RUN_DIR="${SYNOPKG_PKGVAR:-${SYNOPKG_PKGHOME:-/tmp}}"
PIDFILE="$RUN_DIR/${PKG}.pid"
LOG="$RUN_DIR/${PKG}.log"

log() {
    printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$LOG" 2>/dev/null
    return 0
}

find_volume() {
    if [ -n "${SYNOPKG_PKGDEST_VOL:-}" ]; then
        printf '%s' "$SYNOPKG_PKGDEST_VOL"
        return 0
    fi
    for v in /volume1 /volume2 /volume3 /volume4 /volume5 /volume6 /volume7 /volume8 /volume9 /volume10; do
        if [ -d "$v" ]; then printf '%s' "$v"; return 0; fi
    done
    printf '/volume1'
}

load_settings() {
    VOL="$(find_volume)"
    if [ -n "${SYNOPKG_PKGHOME:-}" ]; then
        BASE="$SYNOPKG_PKGHOME"
    elif [ -n "${SYNOPKG_PKGVAR:-}" ]; then
        BASE="$SYNOPKG_PKGVAR"
    else
        BASE="$VOL/docker/moviepilot-v3"
    fi
    ROOT="${MP_ROOT:-$BASE/data}"
    CFG="$ROOT/settings.conf"
    CONFIG_DIR="$ROOT/config"
    CORE_DIR="$ROOT/core"
    MEDIA_DIR="$ROOT/media"
    WEB_PORT="3000"
    API_PORT="3001"
    TZ_VALUE="Asia/Shanghai"
    if [ -f "$CFG" ]; then
        . "$CFG" >/dev/null 2>&1
    fi
}

check_helper() {
    if [ ! -x "$HELPER" ]; then
        echo "ERROR: privilege helper missing: $HELPER" >&2
        log "ERROR: privilege helper missing"
        return 1
    fi
    return 0
}

is_mounted() {
    [ -n "${1:-}" ] || return 1
    grep -F -q " $1 " /proc/self/mountinfo 2>/dev/null
}

mount_host() {
    # Bind persistent host directories into the private rootfs.
    check_helper || return 1
    mkdir -p "$CONFIG_DIR" "$CORE_DIR" "$MEDIA_DIR" 2>/dev/null
    mkdir -p "$ROOTFS/config" "$ROOTFS/moviepilot/.cloakbrowser" "$ROOTFS/media" 2>/dev/null
    mkdir -p "$ROOTFS/run/moviepilot" "$ROOTFS/var/log/nginx" "$ROOTFS/var/lib/nginx" 2>/dev/null
    "$HELPER" mount "$CONFIG_DIR" "$ROOTFS/config" || true
    "$HELPER" mount "$CORE_DIR" "$ROOTFS/moviepilot/.cloakbrowser" || true
    "$HELPER" mount "$MEDIA_DIR" "$ROOTFS/media" || true
    if ! is_mounted "$ROOTFS/config"; then
        log "ERROR: bind mount failed. Check helper file capabilities."
        return 1
    fi
    return 0
}

umount_host() {
    for p in "$ROOTFS/media" "$ROOTFS/moviepilot/.cloakbrowser" "$ROOTFS/config"; do
        if is_mounted "$p"; then "$HELPER" umount "$p" 2>/dev/null; fi
    done
}

running() {
    [ -f "$PIDFILE" ] || return 1
    _pid="$(cat "$PIDFILE" 2>/dev/null)"
    [ -n "$_pid" ] && kill -0 "$_pid" 2>/dev/null
}
'''

START_STOP_STATUS = r'''#!/bin/sh
# DSM 7 control script for MoviePilotNative3 (start | stop | status | killall | log)
''' + HELPERS + r'''
do_start() {
    load_settings
    if running; then log "Already running"; return 0; fi
    if [ ! -x "$ROOTFS/usr/bin/tini" ]; then
        echo "ERROR: rootfs missing at $ROOTFS" >&2
        log "ERROR: rootfs missing"
        return 1
    fi
    mount_host || return 1

    # Set up environment inside the chroot via env(1); entrypoint.sh reads these.
    export NGINX_PORT=3000
    export PORT=3001
    export TZ="$TZ_VALUE"
    export HOME=/home/moviepilot
    export PUID="$(id -u)"
    export PGID="$(id -g)"
    export UMASK=000
    export CONFIG_DIR=/config
    export VENV_PATH=/opt/venv
    export LD_PRELOAD=/usr/local/lib/libjemalloc.so
    export MALLOC_CONF="narenas:8,dirty_decay_ms:5000,muzzy_decay_ms:0"
    export MOVIEPILOT_DOCKER_SUPERVISOR=true
    # Upstream entrypoint/backend assume a root container user. The DSM
    # service account is non-root; skip gosu and the root-only chown pass.
    export START_NOGOSU=true
    export MOVIEPILOT_SUPERVISOR_PASSWORD="moviepilot-$(date +%s)"

    log "Starting chroot: $ROOTFS"
    nohup "$HELPER" chroot "$ROOTFS" /usr/bin/tini -g -- /entrypoint.sh >> "$LOG" 2>&1 &
    _pid=$!
    echo "$_pid" > "$PIDFILE"

    _i=0
    while [ "$_i" -lt 30 ]; do
        if running; then
            if "$HELPER" chroot "$ROOTFS" /usr/bin/curl -fsS "http://127.0.0.1:3001/health/ready" >/dev/null 2>&1; then
                log "Started OK. Web: http://<NAS>:${WEB_PORT}  API: ${API_PORT}"
                return 0
            fi
        fi
        _i=$((_i + 1))
        sleep 2
    done
    log "ERROR: service not ready. Check $LOG"
    return 1
}

do_stop() {
    if [ -f "$PIDFILE" ]; then
        _pid="$(cat "$PIDFILE" 2>/dev/null)"
        if [ -n "$_pid" ]; then
            log "Stopping pid $_pid"
            kill -TERM "$_pid" 2>/dev/null
            _i=0
            while [ "$_i" -lt 60 ] && kill -0 "$_pid" 2>/dev/null; do _i=$((_i+1)); sleep 1; done
            kill -KILL "$_pid" 2>/dev/null
        fi
        rm -f "$PIDFILE"
    fi
    umount_host
    return 0
}

case "${1:-}" in
    start)   do_start; exit $? ;;
    stop)    do_stop;  exit $? ;;
    status)  if running; then exit 0; else exit 1; fi ;;
    killall) do_stop;  exit 0 ;;
    log)
        if [ -n "${SYNOPKG_TEMP_LOGFILE:-}" ] && [ -f "$LOG" ]; then
            tail -n 200 "$LOG" > "$SYNOPKG_TEMP_LOGFILE" 2>/dev/null
        fi
        exit 0 ;;
    *)
        echo "Usage: $0 {start|stop|status|killall|log}" >&2
        exit 1 ;;
esac
'''

POSTINST = r'''#!/bin/sh
# postinst - create persistent directories and settings
''' + HELPERS + r'''
main() {
    load_settings
    mkdir -p "$CONFIG_DIR" "$CORE_DIR" "$MEDIA_DIR" 2>/dev/null
    if [ ! -f "$CFG" ]; then
        cat > "$CFG" <<EOF
# MoviePilot native SPK settings (shell syntax)
CONFIG_DIR="$CONFIG_DIR"
CORE_DIR="$CORE_DIR"
MEDIA_DIR="$MEDIA_DIR"
WEB_PORT="3000"
API_PORT="3001"
TZ_VALUE="Asia/Shanghai"
EOF
        chmod 644 "$CFG"
    fi
    echo "MoviePilot 3.3.1 native SPK installed. Data: $ROOT  Web: http://<NAS>:3000" \
        >> "${SYNOPKG_TEMP_LOGFILE:-/dev/null}" 2>/dev/null
    log "postinst done, root=$ROOT"
    exit 0
}
main "$@"
'''

PREUNINST = r'''#!/bin/sh
# preuninst - stop service, unmount, keep data
''' + HELPERS + r'''
main() {
    if [ -f "$PIDFILE" ]; then
        _pid="$(cat "$PIDFILE" 2>/dev/null)"
        [ -n "$_pid" ] && kill -TERM "$_pid" 2>/dev/null
        rm -f "$PIDFILE"
    fi
    umount_host
    echo "MoviePilot stopped. Config/data kept at: $ROOT" >> "${SYNOPKG_TEMP_LOGFILE:-/dev/null}" 2>/dev/null
    exit 0
}
main "$@"
'''

PREINST = r'''#!/bin/sh
exit 0
'''
POSTUNINST = r'''#!/bin/sh
exit 0
'''
START_SH = '#!/bin/sh\nexec /var/packages/MoviePilotNative3/scripts/start-stop-status start "$@"\n'
STOP_SH = '#!/bin/sh\nexec /var/packages/MoviePilotNative3/scripts/start-stop-status stop "$@"\n'
WRAPPER = '#!/bin/sh\nexec /var/packages/MoviePilotNative3/scripts/start-stop-status "$@"\n'


def make_icons() -> None:
    from PIL import Image, ImageDraw
    for size, name in ((72, "PACKAGE_ICON.PNG"), (256, "PACKAGE_ICON_256.PNG")):
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((2, 2, size - 3, size - 3), radius=max(6, size // 7),
                            fill=(24, 24, 32, 255))
        cx, cy = size * 0.5, size * 0.52
        h = size * 0.34
        d.polygon([(cx - h * 0.36, cy - h * 0.6), (cx - h * 0.36, cy + h * 0.6),
                   (cx + h * 0.64, cy)], fill=(124, 92, 255, 255))
        img.save(STAGE / name, format="PNG")
        os.chmod(STAGE / name, 0o644)


def tar_add(tf: tarfile.TarFile, path: Path, arcname: str) -> None:
    ti = tf.gettarinfo(str(path), arcname=arcname)
    ti.uid = 0; ti.gid = 0; ti.uname = "root"; ti.gname = "root"; ti.mtime = 0
    if path.is_symlink():
        ti.mode = 0o777
        tf.addfile(ti)
    elif path.is_file():
        ti.mode = stat.S_IMODE(path.stat().st_mode)
        with path.open("rb") as fh:
            tf.addfile(ti, fh)
    elif path.is_dir():
        ti.mode = 0o755
        tf.addfile(ti)
        for child in sorted(path.iterdir(), key=lambda p: p.as_posix()):
            tar_add(tf, child, f"{arcname}/{child.name}")


def build() -> None:
    if not SRC.is_dir():
        raise SystemExit(f"payload rootfs missing: {SRC}")
    required = [SRC / "opt/venv/bin/python", SRC / "public/index.html",
                SRC / "app/version.py", SRC / "usr/bin/tini"]
    for p in required:
        # accept dangling absolute symlinks (venv python) - they resolve in chroot
        if not (p.exists() or p.is_symlink()):
            raise SystemExit(f"required path missing: {p}")

    if STAGE.exists():
        shutil.rmtree(STAGE)
    DIST.mkdir(parents=True, exist_ok=True)
    STAGE.mkdir(parents=True)

    write(STAGE / "INFO", INFO)
    write(STAGE / "LICENSE", LICENSE)
    write(STAGE / "CHANGELOG", CHANGELOG)
    write(STAGE / "conf" / "privilege", PRIVILEGE)

    scripts = {
        "start-stop-status": START_STOP_STATUS,
        "preinst": PREINST,
        "postinst": POSTINST,
        "preuninst": PREUNINST,
        "postuninst": POSTUNINST,
        "install.sh": POSTINST,
        "uninstall.sh": PREUNINST,
        "start.sh": START_SH,
        "stop.sh": STOP_SH,
    }
    for name, body in scripts.items():
        write(STAGE / "scripts" / name, body, 0o755)

    make_icons()

    # package.tgz: payload installed into /var/packages/MoviePilotNative3/target/
    payload = STAGE / "package.tgz"
    with tarfile.open(payload, "w:gz", compresslevel=6) as tf:
        # rootfs (exclude volatile dirs that must be recreated at runtime)
        skip = {f"rootfs/{d}" for d in ("proc", "sys", "dev", "run", "tmp", "var/run")}
        for entry in sorted((SRC).iterdir(), key=lambda p: p.as_posix()):
            rel = f"rootfs/{entry.name}"
            if rel in skip:
                continue
            tar_add(tf, entry, rel)
        # capability-enabled helper (DSM chowns/chmods it per conf/privilege)
        helper = ROOT / "helper" / "mp-helper"
        if not helper.is_file():
            raise SystemExit(f"privilege helper missing: {helper}")
        data = helper.read_bytes()
        ti = tarfile.TarInfo("bin/mp-helper")
        ti.size = len(data); ti.mode = 0o700; ti.mtime = 0
        ti.uid = 0; ti.gid = 0; ti.uname = "root"; ti.gname = "root"
        tf.addfile(ti, io.BytesIO(data))
        # wrapper CLI
        data = WRAPPER.encode("utf-8")
        ti = tarfile.TarInfo("usr/local/bin/moviepilot")
        ti.size = len(data); ti.mode = 0o755; ti.mtime = 0
        ti.uid = 0; ti.gid = 0; ti.uname = "root"; ti.gname = "root"
        tf.addfile(ti, io.BytesIO(data))
    os.chmod(payload, 0o644)
    print(f"package.tgz: {payload.stat().st_size:,} bytes")

    with tarfile.open(OUT, "w", format=tarfile.USTAR_FORMAT) as tf:
        for p in sorted(STAGE.rglob("*")):
            rel = p.relative_to(STAGE).as_posix()
            ti = tf.gettarinfo(str(p), arcname=rel)
            ti.uid = 0; ti.gid = 0; ti.uname = "root"; ti.gname = "root"; ti.mtime = 0
            if p.is_file():
                ti.mode = 0o755 if rel.startswith("scripts/") else 0o644
                with p.open("rb") as fh:
                    tf.addfile(ti, fh)
            elif p.is_dir():
                ti.mode = 0o755
                tf.addfile(ti)
    print(f"SPK: {OUT} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
