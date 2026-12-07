#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build a DSM 7 native SPK for MoviePilot v3.3.1 from the official OCI image.

The image runtime is Debian trixie / Python 3.14.7. DSM ships an older glibc,
so binaries cannot be executed directly. The SPK therefore installs a private
rootfs and starts it with a statically linked proot(1): the process sees the
image's own glibc, Python 3.14.7, nginx, supervisor and ffmpeg, while /config,
media and the browser profile are mapped from a DSM volume for persistence.

This is a native Package Center package: no Docker, no Container Manager, and
no kernel privileges. conf/privilege declares only run-as=root; there are no
tool entries and no file capabilities, which is what DSM 7 rejects.

The upstream image is a root container: its entrypoint chowns /config, /app and
/run, rewrites the moviepilot account and execs gosu. A run-as=package service
account cannot do any of that (r7 failure: "Permission denied" on /config and
"chown: invalid user: moviepilot"), so the package runs as root. That is the
same privilege the official container has.

proot is started with -r plus explicit binds instead of -R: -R also binds the
NAS's own /etc/passwd, /etc/group and /etc/hosts into the guest, which hides
the image's "moviepilot" account (r7: groupmod/usermod "does not exist") and
would let the guest chown the NAS' real /etc/hosts.

Input : payload/rootfs  (docker export of ghcr.io/jxxghp/moviepilot:3.3.1)
Output: dist/MoviePilotNative7-3.3.1-8.spk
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
OUT = DIST / "MoviePilotNative7-3.3.1-8.spk"

PKG = "MoviePilotNative7"
VERSION = "3.3.1-8"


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

CHANGELOG = """3.3.1-8
  - Fix r7 startup failure: two independent permission problems.
    a) conf/privilege ran the service as the package account, but the upstream
       entrypoint assumes a root container: it chowns /config, /home and /app,
       rewrites the moviepilot account and execs gosu. Unprivileged those all
       fail ("Permission denied", "chown: invalid user"). The package now
       declares run-as=root, the same privilege as the official container.
    b) proot was started with -R, which binds the NAS' own /etc/passwd,
       /etc/group and /etc/hosts into the guest. The image's moviepilot account
       disappeared ("groupmod: group 'moviepilot' does not exist") and the
       guest would have chowned the NAS' real /etc/hosts. -R is replaced with
       -r plus explicit binds for /dev, /proc, /sys, resolv.conf, nsswitch.conf
       and localtime.
  - postinst keeps creating the data tree; ownership is no longer delegated to
    SYNOPKG_PKGUSER (the account name is not stable at install time).
  - Fix r6 startup failure: DSM mounts /tmp with noexec, so proot could not
    create/execute its ptrace helpers before guest path translation started.
    PROOT_TMP_DIR points to a writable executable directory on the volume.
  - Fix r5 startup failure: proot's short "-k" means --kernel-release and
    consumed "-R"; use --kill-on-exit so the rootfs path is parsed correctly.
  - No privileged declarations beyond run-as: no tool entries, no Linux
    capabilities, no setuid helpers (DSM 7 install succeeds).
  - Static proot v5.5.0 provides userspace rootfs isolation without
    mount(2)/chroot(2).
  - Package ID is MoviePilotNative7 (fresh install, no stale DSM state).
  - Native DSM 7 package built from ghcr.io/jxxghp/moviepilot:3.3.1.
  - Private rootfs with Python 3.14.7, nginx, supervisor, ffmpeg and rclone.
"""

PRIVILEGE = """{
    "defaults": {
        "run-as": "root"
    },
    "join-groupname": "system"
}
"""

HELPERS = r'''
PKG="MoviePilotNative7"
TARGET="/var/packages/${PKG}/target"
ROOTFS="$TARGET/rootfs"
PROOT="$TARGET/bin/proot"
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

check_proot() {
    if [ ! -x "$PROOT" ]; then
        echo "ERROR: proot missing: $PROOT" >&2
        log "ERROR: proot missing"
        return 1
    fi
    return 0
}

prepare_dirs() {
    # Host-side persistent directories; all files are owned by the service user.
    mkdir -p "$CONFIG_DIR" "$CORE_DIR" "$MEDIA_DIR" \
             "$ROOT/tmp" "$ROOT/run" "$ROOT/run/proot-tmp" \
             "$ROOT/nginx/log" "$ROOT/nginx/lib" 2>/dev/null
    # DSM mounts /tmp noexec. proot needs an executable scratch directory for
    # its ptrace helpers before guest path translation is active.
    chmod 700 "$ROOT/run/proot-tmp" 2>/dev/null || true
    # Guest mount points are created at build time in the private rootfs.
}

umount_host() {
    # proot uses ptrace path translation; there are no kernel mounts to undo.
    return 0
}

running() {
    [ -f "$PIDFILE" ] || return 1
    _pid="$(cat "$PIDFILE" 2>/dev/null)"
    [ -n "$_pid" ] && kill -0 "$_pid" 2>/dev/null
}
'''

START_STOP_STATUS = r'''#!/bin/sh
# DSM 7 control script for MoviePilotNative7 (start | stop | status | killall | log)
''' + HELPERS + r'''
do_start() {
    load_settings
    if running; then log "Already running"; return 0; fi
    if [ ! -x "$ROOTFS/usr/bin/tini" ]; then
        echo "ERROR: rootfs missing at $ROOTFS" >&2
        log "ERROR: rootfs missing"
        return 1
    fi
    check_proot || return 1
    prepare_dirs

    # entrypoint.sh reads these variables. proot keeps the guest filesystem
    # view, so absolute guest paths (/config, /opt/venv) remain valid.
    export NGINX_PORT=3000
    export PORT=3001
    export TZ="$TZ_VALUE"
    export HOME=/home/moviepilot
    export PUID="$(id -u)"
    export PGID="$(id -g)"
    export UMASK=000
    export CONFIG_DIR=/config
    export VENV_PATH=/opt/venv
    export MOVIEPILOT_DOCKER_SUPERVISOR=true
    # Upstream entrypoint/backend assume a root container user. The DSM
    # service account is non-root; skip gosu and the root-only chown pass.
    export START_NOGOSU=true
    export MOVIEPILOT_SUPERVISOR_PASSWORD="moviepilot-$(date +%s)"
    # DSM's /tmp is mounted noexec; proot creates and executes helper ELFs
    # there before the guest /tmp bind takes effect. Use a volume directory.
    export PROOT_TMP_DIR="$ROOT/run/proot-tmp"

    # Never use -R here: it also binds the NAS' own /etc/passwd, /etc/group and
    # /etc/hosts into the guest. The image expects its own "moviepilot" account
    # and would chown the host /etc/hosts. -r + explicit binds keeps the guest
    # accounts from the image and leaves host files untouched.
    log "Starting userspace rootfs via proot: $ROOTFS (tmp=$PROOT_TMP_DIR)"
    # Keep the invocation inline (no shell function): nohup execs an external
    # command, and function-local positional parameters would be lost.
    nohup "$PROOT" --kill-on-exit -r "$ROOTFS" \
        -b /dev -b /proc -b /sys \
        -b /etc/resolv.conf -b /etc/nsswitch.conf -b /etc/localtime \
        -b "$CONFIG_DIR:/config" \
        -b "$CORE_DIR:/moviepilot/.cloakbrowser" \
        -b "$MEDIA_DIR:/media" \
        -b "$ROOT/tmp:/tmp" \
        -b "$ROOT/run:/run/moviepilot" \
        -b "$ROOT/nginx/log:/var/log/nginx" \
        -b "$ROOT/nginx/lib:/var/lib/nginx" \
        -w / \
        /usr/bin/tini -g -- /entrypoint.sh >> "$LOG" 2>&1 &
    _pid=$!
    echo "$_pid" > "$PIDFILE"

    _i=0
    while [ "$_i" -lt 45 ]; do
        if running; then
            if curl -fsS "http://127.0.0.1:3001/health/ready" >/dev/null 2>&1; then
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
    # Install scripts and the service both run as root (conf/privilege), so the
    # data tree stays root-owned and entrypoint can create /config/.cache,
    # /config/.browser, /app/app/plugins, ... at runtime.
    mkdir -p "$CONFIG_DIR" "$CORE_DIR" "$MEDIA_DIR" \
             "$ROOT/tmp" "$ROOT/run" "$ROOT/run/proot-tmp" \
             "$ROOT/nginx/log" "$ROOT/nginx/lib" "$ROOT/etc" 2>/dev/null
    chmod 700 "$ROOT/run/proot-tmp" 2>/dev/null || true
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
START_SH = '#!/bin/sh\nexec /var/packages/MoviePilotNative7/scripts/start-stop-status start "$@"\n'
STOP_SH = '#!/bin/sh\nexec /var/packages/MoviePilotNative7/scripts/start-stop-status stop "$@"\n'
WRAPPER = '#!/bin/sh\nexec /var/packages/MoviePilotNative7/scripts/start-stop-status "$@"\n'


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

    # package.tgz: payload installed into /var/packages/MoviePilotNative7/target/
    payload = STAGE / "package.tgz"
    with tarfile.open(payload, "w:gz", compresslevel=6) as tf:
        # rootfs (exclude volatile dirs; guest mount points are added below)
        skip = {f"rootfs/{d}" for d in ("proc", "sys", "dev", "run", "tmp", "var/run")}
        for entry in sorted((SRC).iterdir(), key=lambda p: p.as_posix()):
            rel = f"rootfs/{entry.name}"
            if rel in skip:
                continue
            tar_add(tf, entry, rel)
        # proot needs these guest paths to exist for -R and -b mapping.
        for d in ("proc", "sys", "dev", "tmp", "run", "run/moviepilot",
                  "var/log/nginx", "var/lib/nginx"):
            ti = tarfile.TarInfo(f"rootfs/{d}/")
            ti.type = tarfile.DIRTYPE
            ti.mode = 0o755; ti.mtime = 0
            ti.uid = 0; ti.gid = 0; ti.uname = "root"; ti.gname = "root"
            tf.addfile(ti)
        # statically linked proot v5.5.0 - no file capabilities, no setuid.
        proot_bin = ROOT / "helper" / "proot"
        if not proot_bin.is_file():
            raise SystemExit(f"static proot binary missing: {proot_bin}")
        data = proot_bin.read_bytes()
        ti = tarfile.TarInfo("bin/proot")
        ti.size = len(data); ti.mode = 0o755; ti.mtime = 0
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
