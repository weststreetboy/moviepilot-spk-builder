#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build a DSM 7 native SPK for MoviePilot v3.3.9 from the official OCI image.

The image runtime is Debian trixie / Python 3.14.7. DSM ships an older glibc,
so binaries cannot be executed directly. The SPK therefore installs a private
rootfs and starts it with a statically linked proot(1): the process sees the
image's own glibc, Python 3.14.7, nginx, supervisor and ffmpeg, while /config,
media and the browser profile are mapped from a DSM volume for persistence.

This is a native Package Center package: no Docker, no Container Manager, and
no kernel privileges. conf/privilege declares only run-as=package; there are
no tool entries and no file capabilities. DSM 7 refuses to install third-party
packages that ask for run-as=root ("由于MoviePilot以 root 权限运行，因此无法安装"),
so the service account stays unprivileged.

The upstream image is a root container: its entrypoint chowns /config, /app and
/run, rewrites the moviepilot account and execs gosu. Four things make that
work without real root:
  * postinst hands the data tree and the writable rootfs subtrees to the
    package uid/gid taken from $SYNOPKG_PKGHOME (numeric, so no account name
    lookup - r7's chown to SYNOPKG_PKGUSER silently did nothing);
  * start-stop-status writes private passwd/group files that map "moviepilot"
    to that same uid/gid, so the entrypoint's chown calls become no-ops on the
    package's own files instead of EPERM;
  * the gosu binary in the rootfs is replaced by a shim (and the CI step also
    defines gosu()/chown() as shell no-ops in entrypoint.sh);
  * proot runs without -0, so nginx still sees a non-root master process.

proot is started with -r plus explicit binds instead of -R: -R also binds the
NAS's own /etc/passwd, /etc/group and /etc/hosts into the guest, which hides
the image's "moviepilot" account (r7: groupmod/usermod "does not exist") and
would let the guest chown the NAS' real /etc/hosts.

Host and guest paths are kept in separate variables. /config, /media and the
browser profile have a host location (on the volume) and a guest location
(inside the rootfs); exporting the guest value over the host value makes the
bind point at the NAS' own path - r9 shipped exactly that bug, so "-b
/config:/config" mapped the NAS' root-owned /config and the entrypoint died on
"mkdir: cannot create directory '/config/.cache': Permission denied".

Input : payload/rootfs  (docker export of ghcr.io/jxxghp/moviepilot:3.3.9)
Output: dist/MoviePilot-3.3.9-1.spk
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
OUT = DIST / "MoviePilot-3.3.9-1.spk"
ICON_SRC = ROOT / "assets" / "package_icon.png"

PKG = "MoviePilot"
VERSION = "3.3.9-1"
# The DSM package version of MoviePilot keeps port 3000 declared, so this one
# takes 13000 (see CHANGELOG 3.3.1-15).
WEB_PORT = "13010"


def write(path: Path, content: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    os.chmod(path, mode)


# adminport is declared so Package Center shows the URL row and an Open button.
# 13010, not 13000: with the package fully uninstalled and nothing listening, DSM
# still answered the 13000 upload with "port 13000 is used by another service or
# reserved by the system", so the port itself is off limits here. 13010 is neither
# declared by any installed package nor known to DSM.
INFO = f'''package="{PKG}"
displayname="MoviePilot"
displayname_chs="MoviePilot"
version="{VERSION}"
description="MoviePilot是新一代智能化个人媒体库管理工具，基于前后端分离设计架构，拥有丰富的插件生态系统。"
description_chs="MoviePilot是新一代智能化个人媒体库管理工具，基于前后端分离设计架构，拥有丰富的插件生态系统。"
description_enu="MoviePilot is a next-generation media library manager with a decoupled frontend/backend architecture and a rich plugin ecosystem."
maintainer="jXxghp"
maintainer_url="https://github.com/jxxghp/MoviePilot"
distributor="Angel Studio"
distributor_url="https://github.com/weststreetboy/moviepilot-spk-builder"
arch="x86_64"
adminport="{WEB_PORT}"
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
package_icon="PACKAGE_ICON.PNG"
package_icon_256="PACKAGE_ICON_256.PNG"
'''

LICENSE = """MoviePilot v3.3.9 - Synology DSM 7 native SPK

Upstream: https://github.com/jxxghp/MoviePilot
The upstream project is provided for study and personal exchange only.
No commercial use. See the upstream repository for full terms.

This package redistributes the upstream application together with its
official runtime layout extracted from ghcr.io/jxxghp/moviepilot:3.3.9.
"""

CHANGELOG = """3.3.9-1
  - Upstream 3.3.9 (2026-12-23): 2026 annual automation report with three
    visual themes and browser-side export, PWA icon/cache loading optimisation,
    XBTIT site support (user profile, ratio, seeding and download stats).
  - Runtime layout verified compatible: entrypoint.sh, supervisord.conf and
    docker/nginx.template.conf are unchanged from 3.3.1; Python 3.14.7 base.
  - Same package id (MoviePilot) and adminport 13010 as 3.3.3-1, so Package
    Center treats this as an in-place upgrade and keeps @appdata config.
3.3.3-1
  - Upstream 3.3.3: Synology Chat notifications gain a "view details" link
    switch (off = no link preview), music settings keep site check-in / account
    refresh after the music feature is disabled, failed DM delivery reasons are
    preserved and deduplicated per scheduled task, AI assistant buttons stop
    firing spurious "callback data format" errors.
  - Media matching: no longer caches TMDB fallback identifications with a
    mismatching year; sequel resources without a year are no longer excluded
    over differing first-air years across sources, valid alias matches are kept.
  - Popular / shared subscriptions apply the custom TMDB image domain, Emby
    episode queries are scoped to the configured user (same-name libraries no
    longer collide), site refresh and candidate handling reuse unchanged
    torrent cache snapshots.
  - Memory: idle thread pools release allocator caches, AI chat cache is
    bounded by session count and memory budget. Vulnerable JSON dependency
    replaced while keeping SDK/plugin import compatibility.
  - Packaging unchanged from 3.3.2-22: package id MoviePilot (in-place
    upgrade), runs as the unprivileged package user through static proot,
    adminport 13010.
3.3.2-22
  - Web moves 13000 -> 13010, and adminport follows. Package Center rejected the
    r21 upload on 13000 with "port 13000 is used by another service or reserved
    by the system" while the package was NOT installed (synopkg: non_installed)
    and nothing was listening - so that port is reserved on this NAS, and the
    stop-before-install trick cannot help. 13010 is declared by no package.
  - Everything else is r21: upstream 3.3.2, adminport declared so Package Center
    shows the URL and an Open button.
3.3.2-21
  - Upstream 3.3.2: channel management, per-channel notification rules,
    approval-driven downloads, the music master switch, queue-wide stop, 115
    resumable upload, AMLL lyrics, wallpaper rotation, plus the agent fix.
  - INFO declares adminport="13000" again, so Package Center shows the URL row
    and an Open button instead of leaving the package with no entry point.
    Install with the package stopped (synopkg stop, install, start): DSM's
    prepare_install check rejects the port while our own nginx still holds it,
    which is exactly what happened to 3.3.1-15.
  - Package revision 21 on top of 3.3.1-20; proot runtime, bindings and stop
    logic are unchanged from r20.
3.3.1-20
  - Stop/start cover the API port as well, and identify process owners through
    /proc/<pid>/exe instead of the command line. proot children can show up as a
    bare "MoviePilot" with no path, so the rootfs path match missed one: it kept
    3001, every freshly spawned backend exited with
      [Errno 98] error while attempting to bind on address ('0.0.0.0', 3001)
    (supervisord respawned it every ~70 s) and the browser kept talking to the
    stale backend, whose /api/v1/login/initialization answered 500 forever.
  - Stop sweeps the rootfs process tree (proot, tini, supervisord, nginx) and
    waits for the ports to be released; before, only the pidfile pid was killed,
    the orphans kept 13000 open and nginx answered 500 from a half-dead tree.
  - Start refuses to launch when the port is held by a process that is not ours
    (clear error instead of a silent respawn loop).
  - Every /volumeN is bound into the guest at the same path, so host paths typed
    into the web UI (media dirs such as /volume7/media5) exist inside proot.
  - postinst chowns the runtime subtrees (.browser, cache, logs, plugins, nginx)
    again after the recursive pass: an in-place upgrade changes the package
    account, and one unreadable directory used to abort the whole chown with
      [ERROR] → CloakBrowser 缓存目录不可读写：/config/.browser/cloakbrowser
3.3.1-19
  - Add scripts/preupgrade and scripts/postupgrade. DSM refuses an in-place
    upgrade unless the SPK carries both hooks:
      error 261 "package does not have preupgrade / postupgrade script"
    The old package is installed under the same id, so r18 was treated as an
    upgrade and stopped at prepare_install. preupgrade stops a leftover instance;
    postupgrade is the same body as postinst, which is what runs on an upgrade.
3.3.1-18
  - Package ID is MoviePilot again (it was MoviePilotNative7 since r9). DSM now
    treats this SPK as an in-place upgrade of the DSM package version 3.1.5
    instead of a second package: one entry in Package Center, the old program
    files are replaced, and <vol>/@appdata/MoviePilot/config - user.db,
    plugins/, plugins/AutoBackup/*.zip - is kept by DSM, untouched.
    Consequences handled here:
    a) An upgrade replaces target/ wholesale, taking the old package's
       target/config -> @appdata/MoviePilot/config symlink with it. postinst
       recreates it, and load_settings also resolves the appdata path directly
       (appdata_config), so the config root survives even if the symlink is
       recreated late.
    b) run-as username is MoviePilot, the account the old package used, so the
       existing files are already owned by the service account - the r17 chown
       dance is no longer load-bearing.
    c) WEB_PORT stays 13000 and INFO still declares no adminport (r15/r16).
    The old package's dependent suites (Node.js, FFmpeg, Python) stay installed
    but unused; the old SPK can be reinstalled from the imnks source if a
    rollback is needed.
3.3.1-17
  - postinst now adopts the legacy config root before chowning it. r16 installed
    cleanly (r15's adminport check is gone) but the service died on
      chown: changing ownership of '/config/agent/...': Operation not permitted
      mkdir: cannot create directory '/config/.browser': Permission denied
    because on a fresh install settings.conf does not exist yet, so
    load_settings had no MP_CONFIG_ROOT and the chown ran against our own
    data/config while /volume6/@appdata/MoviePilot/config stayed owned by the
    other package's account. main() now switches CONFIG_DIR to LEGACY_CONFIG
    when that directory exists, so the recursive chown covers it.
3.3.1-16
  - Drop adminport from INFO. r15 declared adminport="13000" and DSM still
    refused the install at prepare_install:
    error 283 "package port conflicts with others", port 13000
    although no /var/packages/*/INFO declares 13000 and no process listens on
    it (checked with grep over every INFO and netstat -ltnp), while port 3000
    did have a live listener - the old package's python3. The check therefore
    cannot be satisfied by choosing a quieter number, so the package declares
    no port at all and nginx listens on 13000 regardless.
    Consequence: Package Center shows no "打开" entry; open
    http://<NAS>:13000 manually.
3.3.1-15
  - Web UI moved from port 3000 to 13000. On the NAS that already runs the DSM
    package version of MoviePilot (id "MoviePilot", 3.1.5 from the imnks
    source) the r14 install failed at prepare_install with
    error 283 "package port conflicts with others", port 3000.
    The upstream nginx config is docker/nginx.template.conf rendered through
    envsubst, so the build bakes 13000 into the template and start-stop-status
    exports NGINX_PORT="$WEB_PORT"; postinst rewrites a stale WEB_PORT="3000"
    line in settings.conf (r14 wrote that) because load_settings sources the
    file after the defaults.
    The API port stays 3001 - nginx proxies 127.0.0.1:$PORT and only the NAS
    itself reaches it. Consequence: the old package must stay stopped; two
    stacks on 3001 would clash, and both would write the same user.db anyway.
3.3.1-14
  - Optional config root: MP_CONFIG_ROOT in settings.conf moves the guest /config
    onto a directory that already belongs to another MoviePilot package. On the
    DS1821+ this is /var/packages/MoviePilot/target/config, which holds user.db,
    plugins/ and plugins/AutoBackup/*.zip, so existing accounts, plugin settings
    and backup archives are used in place without copying anything.
    postinst records the path only when it exists; if the old package is removed
    later, load_settings falls back to our own data/config with a WARN instead of
    writing into an empty recreated tree.
  - postinst chowns the config root as well, since it may live outside our data
    directory (the old package owned it before).
3.3.1-13
  - Package metadata refresh: description now uses the upstream wording, the
    developer field reads jXxghp, and a distributor (Angel Studio) is declared,
    so Package Center shows developer and publisher separately.
  - Package icon comes from assets/package_icon.png (1024x1024 source) scaled to
    72x72 and 256x256 with LANCZOS, replacing the drawn placeholder.
3.3.1-12
  - Fix the backend crash loop "table _alembic_tmp_transferpending already
    exists": r10 killed the backend in the middle of an Alembic batch migration,
    which left the scratch table _alembic_tmp_transferpending behind in
    /config/user.db. Every later start then failed at that migration, the
    backend exited with status 3, supervisord respawned it, 3001 never opened
    and the UI stayed on "正在启动" (DS1821+, 17:17).
    start-stop-status now runs a small helper before launch, inside the same
    rootfs, that drops leftover _alembic_tmp_* tables from user.db. Those
    tables only exist while a batch migration runs, so dropping them is what
    lets the interrupted migration re-run.
3.3.1-11
  - Fix r10 "service not ready" on a stack that was actually healthy: the start
    script waited 90s for /health/ready and then killed the process tree while
    supervisord was up and the backend was in the middle of its database
    migrations (the 3.0.0 notification-template migration was still running at
    the moment of the kill). Cold boot is ~100s, so the window is now 240s, a
    dead proot fails fast, and a slow boot is left running instead of killed.
  - tini now runs with -s (child subreaper), so supervisord children are reaped
    instead of warning about zombies.
3.3.1-10
  - Fix r9 startup failure "mkdir: cannot create directory '/config/.cache':
    Permission denied" (DS1821+, DSM 7, run-as package):
    start-stop-status exported CONFIG_DIR=/config over the host-side variable
    of the same name, so the bind became "-b /config:/config" and mapped the
    NAS' own root-owned /config over the guest config dir. The host path is now
    kept in _config_host and bound with -b "$_config_host:/config"; the
    preflight line also prints that host path, so the next regression is one
    line away.
  - preflight now shows the real host config dir next to data and rootfs/app.
3.3.1-9
  - Fix r8 install refusal: DSM 7 rejects third-party packages that request
    run-as=root ("由于MoviePilot以 root 权限运行，因此无法安装"). Back to
    run-as=package with username MoviePilot.
  - Fix r7 startup failure without root:
    a) proot -R bound the NAS' own /etc/passwd, /etc/group and /etc/hosts into
       the guest, so the image's moviepilot account vanished (groupmod /
       usermod / chown "does not exist"). -R is replaced with -r plus explicit
       binds for /dev, /proc, /sys, resolv.conf, nsswitch.conf and localtime.
    b) postinst makes the writable parts of the rootfs (app, etc, home, opt,
       public, tmp, run, var) and the whole data tree "a+rwX". It needs no
       account lookup, unlike r7's chown to SYNOPKG_PKGUSER which silently
       failed (that is why /config stayed root-owned and unwritable).
    c) proot runs without -0: faking uid 0 makes nginx believe it may setuid
       to www-data, which cannot work under ptrace.
  - start-stop-status logs uid/gid and the modes of rootfs/app and the data
    tree before launch, so a permission regression is visible in one line.
  - Fix r6 startup failure: DSM mounts /tmp with noexec, so proot could not
    create/execute its ptrace helpers before guest path translation started.
    PROOT_TMP_DIR points to a writable executable directory on the volume.
  - Fix r5 startup failure: proot's short "-k" means --kernel-release and
    consumed "-R"; use --kill-on-exit so the rootfs path is parsed correctly.
  - No privileged declarations beyond run-as=package: no tool entries, no Linux
    capabilities, no setuid helpers (DSM 7 install succeeds).
  - Static proot v5.5.0 provides userspace rootfs isolation without
    mount(2)/chroot(2).
  - Package ID is MoviePilot (same id as the DSM package version, so this is an in-place upgrade).
  - Native DSM 7 package built from ghcr.io/jxxghp/moviepilot:3.3.3.
  - Private rootfs with Python 3.14.7, nginx, supervisor, ffmpeg and rclone.
"""

PRIVILEGE = """{
    "defaults": {
        "run-as": "package"
    },
    "username": "MoviePilot",
    "join-groupname": "system"
}
"""

HELPERS = r'''
PKG="MoviePilot"
TARGET="/var/packages/${PKG}/target"
ROOTFS="$TARGET/rootfs"
PROOT="$TARGET/bin/proot"
RUN_DIR="${SYNOPKG_PKGVAR:-${SYNOPKG_PKGHOME:-/tmp}}"
PIDFILE="$RUN_DIR/${PKG}.pid"
LOG="$RUN_DIR/${PKG}.log"
# Config directory of the DSM "套件版" MoviePilot package (Docker-style SPK).
# It holds user.db, plugins/ and plugins/AutoBackup/*.zip. Since 3.3.1-20 this
# package carries the same id, so this is our own target dir; the old package
# reached its data through target/config -> <vol>/@appdata/MoviePilot/config,
# and an in-place upgrade replaces target, so postinst recreates that symlink
# and load_settings can also fall back to the appdata path directly.
LEGACY_CONFIG="/var/packages/${PKG}/target/config"

# <volume>/@appdata/<pkg>/config, derived from where DSM actually stores target.
appdata_config() {
    _t="$(readlink -f "$TARGET" 2>/dev/null)"
    [ -n "$_t" ] || return 1
    printf '%s' "$(dirname "$(dirname "$_t")")/@appdata/${PKG}/config"
}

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
    # Web port 13010, not 3000: the DSM package version of MoviePilot (id
    # "MoviePilot") stays installed on this NAS and declares 3000, so DSM
    # rejects our install with
    #   error code 283 "package port conflicts with others", port 3000
    # The upstream nginx config is a template rendered by entrypoint.sh with
    # envsubst, so NGINX_PORT is all that has to move. The API port stays 3001
    # (nginx proxies 127.0.0.1:$PORT); it is only reached from inside.
    WEB_PORT="13010"
    API_PORT="3001"
    TZ_VALUE="Asia/Shanghai"
    if [ -f "$CFG" ]; then
        . "$CFG" >/dev/null 2>&1
    fi
    # Optional: keep the guest's /config on a directory that already belongs to
    # another MoviePilot package (DSM 套件版 keeps user.db, plugins and the
    # AutoBackup zips under /var/packages/MoviePilot/target/config). If that path
    # disappears - for example because the old package was uninstalled - fall
    # back to our own $ROOT/config and say so, instead of writing into a
    # recreated empty tree.
    if [ -n "${MP_CONFIG_ROOT:-}" ]; then
        if [ -d "$MP_CONFIG_ROOT" ]; then
            CONFIG_DIR="$MP_CONFIG_ROOT"
        else
            log "WARN: MP_CONFIG_ROOT=$MP_CONFIG_ROOT not found, falling back to $CONFIG_DIR"
        fi
    fi
    # 3.3.1-20: same package id as the DSM version, so an upgrade replaces
    # target/ and takes the target/config symlink with it. The data itself
    # lives in <vol>/@appdata/MoviePilot/config; use it directly when the
    # symlink (or MP_CONFIG_ROOT) is gone.
    if [ "$CONFIG_DIR" = "$ROOT/config" ]; then
        _ad="$(appdata_config 2>/dev/null)"
        if [ -n "$_ad" ] && [ -d "$_ad" ]; then
            CONFIG_DIR="$_ad"
            log "config root: using $CONFIG_DIR (package appdata)"
        fi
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

# PIDs listening on the web port, whoever they belong to. The control script
# also runs as the unprivileged package account, whose PATH does not always
# carry netstat, so resolve the binary up front.
NETSTAT=""
for _n in /bin/netstat /usr/bin/netstat /usr/sbin/netstat /usr/syno/bin/netstat; do
    if [ -x "$_n" ]; then NETSTAT="$_n"; break; fi
done
[ -n "$NETSTAT" ] || NETSTAT="netstat"

# Listeners on one TCP port, whoever they belong to (prints bare PIDs).
port_pids_for() {
    "$NETSTAT" -tlnp 2>/dev/null \
        | grep -E "[:.]$1[[:space:]]" \
        | awk '{print $7}' | cut -d/ -f1 | grep -E '^[0-9]+$' | sort -u
}

port_pids() {
    port_pids_for "$WEB_PORT"
}

# Is this pid running out of our private rootfs? Matching the command line is
# not enough: proot's children can show up with a bare package name ("MoviePilot")
# and no path at all, which is how a stale backend kept port 3001 for an hour
# while every freshly spawned backend died with
#   [Errno 98] error while attempting to bind on address ('0.0.0.0', 3001)
# and the web UI kept talking to a half-initialised old process. Ask the kernel
# where the executable actually lives instead.
owned_by_us() {
    _e="$(readlink "/proc/$1/exe" 2>/dev/null)"
    case "$_e" in "$TARGET"/*) return 0 ;; esac
    _c="$(readlink "/proc/$1/cwd" 2>/dev/null)"
    case "$_c" in "$TARGET"/*) return 0 ;; esac
    return 1
}

# Everything that runs out of our private rootfs: proot, tini, supervisord,
# nginx and the python backend. Killing only the pidfile pid leaves that tree
# orphaned - nginx kept the web port and the next start died in a respawn loop
# with "bind() to 0.0.0.0:13010 failed (98: Address already in use)".
kill_stack() {
    _victims="$(pgrep -f "$TARGET/rootfs" 2>/dev/null) $(pgrep -f "$TARGET/bin/proot" 2>/dev/null)"
    # Plus whoever holds our two ports and really runs out of the rootfs.
    for _port in "$WEB_PORT" "$API_PORT"; do
        for _p in $(port_pids_for "$_port"); do
            if owned_by_us "$_p"; then
                _victims="$_victims $_p"
            fi
        done
    done
    [ -n "$_victims" ] || return 0
    for _p in $_victims; do
        [ "$_p" = "$$" ] && continue
        kill -TERM "$_p" 2>/dev/null
    done
    sleep 2
    for _p in $_victims; do
        [ "$_p" = "$$" ] && continue
        kill -9 "$_p" 2>/dev/null
    done
    return 0
}

# Block until both ports are free of our own processes. A port held by a foreign
# process is reported, not killed.
wait_port_free() {
    _i=0
    while [ "$_i" -lt 15 ]; do
        _busy=""
        for _port in "$WEB_PORT" "$API_PORT"; do
            for _p in $(port_pids_for "$_port"); do
                owned_by_us "$_p" && _busy="$_busy $_p"
            done
        done
        [ -z "$_busy" ] && return 0
        kill_stack
        _i=$((_i + 1))
    done
    return 1
}
'''

START_STOP_STATUS = r'''#!/bin/sh
# DSM 7 control script for MoviePilot (start | stop | status | killall | log)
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

    # A leftover tree from an earlier run (or a stop that only killed the proot
    # parent) still holds the web or API port. Clear our own stale instances;
    # refuse to start over somebody else's process instead of looping on bind()
    # failures - the backend exits with status 3 and supervisord respawns it
    # every ~70s while the UI talks to the stale process and answers 500.
    _foreign=""
    for _port in "$WEB_PORT" "$API_PORT"; do
        for _p in $(port_pids_for "$_port"); do
            if owned_by_us "$_p"; then
                log "start: port $_port held by our stale pid $_p - clearing"
            else
                _foreign="$_foreign $_port:$_p"
            fi
        done
    done
    if [ -n "$(port_pids)" ] || [ -n "$_foreign" ]; then
        wait_port_free || true
        if [ -n "$_foreign" ]; then
            log "ERROR: ports occupied by foreign processes:$_foreign"
            echo "ERROR: port occupied by another process:$_foreign" >&2
            return 1
        fi
        if ! wait_port_free; then
            log "ERROR: our own processes still hold $WEB_PORT/$API_PORT"
            echo "ERROR: ports still busy after cleanup" >&2
            return 1
        fi
        log "start: ports $WEB_PORT/$API_PORT free"
    fi

    # entrypoint.sh reads these variables. proot keeps the guest filesystem
    # view, so absolute guest paths (/config, /opt/venv) remain valid.
    export NGINX_PORT="$WEB_PORT"
    export PORT="$API_PORT"
    export TZ="$TZ_VALUE"
    export HOME=/home/moviepilot
    export PUID="$(id -u)"
    export PGID="$(id -g)"
    export UMASK=000
    # CONFIG_DIR is the guest path the app writes to. Its host location
    # ($ROOT/config) must survive in a separate variable: r9 exported the guest
    # value over it, so the bind mapped the NAS' own root-owned /config into the
    # guest instead of the volume directory.
    _config_host="$CONFIG_DIR"
    if [ -z "$_config_host" ] || [ "$_config_host" = "/config" ]; then
        log "ERROR: host config dir unresolved ($_config_host)"
        echo "ERROR: host config dir unresolved" >&2
        return 1
    fi
    mkdir -p "$_config_host" 2>/dev/null
    export CONFIG_DIR=/config
    export VENV_PATH=/opt/venv
    export MOVIEPILOT_DOCKER_SUPERVISOR=true
    # 3.3.1 ignores START_NOGOSU (grep it in entrypoint.sh: no hit), so gosu is
    # handled by the rootfs shim instead. Kept out on purpose.
    export MOVIEPILOT_SUPERVISOR_PASSWORD="moviepilot-$(date +%s)"
    # DSM's /tmp is mounted noexec; proot creates and executes helper ELFs
    # there before the guest /tmp bind takes effect. Use a volume directory.
    export PROOT_TMP_DIR="$ROOT/run/proot-tmp"

    # Never use -R here: it also binds the NAS' own /etc/passwd, /etc/group and
    # /etc/hosts into the guest. -r keeps the image's accounts and leaves the
    # host /etc untouched.
    #
    # The entrypoint chowns everything to "moviepilot". As the unprivileged
    # service account that only works when moviepilot resolves to this very
    # account, so build private passwd/group files mapping moviepilot to
    # $(id -u):$(id -g) and bind them over the guest ones.
    mkdir -p "$ROOT/etc"
    _uid="$(id -u)"; _gid="$(id -g)"
    sed '/^moviepilot:/d' "$ROOTFS/etc/passwd" > "$ROOT/etc/passwd"
    printf 'moviepilot:x:%s:%s::/home/moviepilot:/bin/sh\n' "$_uid" "$_gid" >> "$ROOT/etc/passwd"
    sed '/^moviepilot:/d' "$ROOTFS/etc/group" > "$ROOT/etc/group"
    printf 'moviepilot:x:%s:\n' "$_gid" >> "$ROOT/etc/group"
    chmod 644 "$ROOT/etc/passwd" "$ROOT/etc/group" 2>/dev/null

    log "preflight: uid=$_uid gid=$_gid user=$(id -un)"
    log "preflight: rootfs/app $(ls -ld "$ROOTFS/app" 2>&1)"
    log "preflight: data $(ls -ld "$ROOT" 2>&1)"
    log "preflight: host-config $_config_host $(ls -ld "$_config_host" 2>&1)"
    # An interrupted first boot leaves SQLite scratch tables behind (an Alembic
    # batch migration creates _alembic_tmp_<table> and drops it on success). The
    # next start then dies with
    #   sqlite3.OperationalError: table _alembic_tmp_transferpending already exists
    # and the backend respawns in a loop, so nginx answers but 3001 never opens
    # and the UI sits on "正在启动" forever. Drop those scratch tables before
    # launch: nothing else uses the database at this point.
    if [ -f "$_config_host/user.db" ]; then
        mkdir -p "$ROOT/tools"
        cat > "$ROOT/tools/heal_db.py" <<'HEALDBEOF'
import sqlite3

con = sqlite3.connect("/config/user.db")
con.execute("PRAGMA journal_mode=WAL")
rows = [r[0] for r in con.execute(
    "select name from sqlite_master where type='table' and name like '_alembic_tmp_%'")]
for name in rows:
    con.execute('DROP TABLE IF EXISTS "%s"' % name)
con.commit()
con.close()
print("heal_db: dropped %d stale alembic scratch table(s): %s" % (len(rows), rows))
HEALDBEOF
        chmod 644 "$ROOT/tools/heal_db.py" 2>/dev/null
        log "heal_db: checking $_config_host/user.db for stale alembic tables"
        "$PROOT" --kill-on-exit -r "$ROOTFS" -w / \
            -b /dev -b /proc \
            -b "$_config_host:/config" \
            -b "$ROOT/tools/heal_db.py:/heal_db.py" \
            /opt/venv/bin/python /heal_db.py >> "$LOG" 2>&1 || log "heal_db: skipped (helper failed)"
    fi
    log "Starting userspace rootfs via proot: $ROOTFS (tmp=$PROOT_TMP_DIR)"
    # The DSM version let users type host paths straight into the web UI
    # ("/volume7/media5" for the directory monitor). Those paths do not exist in
    # the guest unless the volumes are visible under the same names, so bind each
    # /volumeN at its own path. Unset/absent volumes are skipped.
    _vbinds=""
    for _v in /volume1 /volume2 /volume3 /volume4 /volume5 /volume6 /volume7 \
              /volume8 /volume9 /volume10 /volume11 /volume12 /volumeUSB1 /volumeUSB2; do
        [ -d "$_v" ] && _vbinds="$_vbinds -b $_v"
    done
    # Keep the invocation inline (no shell function): nohup execs an external
    # command, and function-local positional parameters would be lost.
    nohup "$PROOT" --kill-on-exit -r "$ROOTFS" \
        -b /dev -b /proc -b /sys \
        -b /etc/resolv.conf -b /etc/nsswitch.conf -b /etc/localtime \
        -b "$ROOT/etc/passwd:/etc/passwd" \
        -b "$ROOT/etc/group:/etc/group" \
        -b "$_config_host:/config" \
        -b "$CORE_DIR:/moviepilot/.cloakbrowser" \
        -b "$MEDIA_DIR:/media" \
        -b "$ROOT/tmp:/tmp" \
        -b "$ROOT/run:/run/moviepilot" \
        -b "$ROOT/nginx/log:/var/log/nginx" \
        -b "$ROOT/nginx/lib:/var/lib/nginx" \
        $_vbinds \
        -w / \
        /usr/bin/tini -g -s -- /entrypoint.sh >> "$LOG" 2>&1 &
    _pid=$!
    echo "$_pid" > "$PIDFILE"

    # r10 waited 90s and then killed the stack, which was still running the
    # database migrations (supervisord was up, nginx and the backend were
    # RUNNING, the 3.0.0 notification-template migration was in flight). Cold
    # boot needs entrypoint ~30s + backend import + migrations, so the window is
    # 240s and a slow boot is no longer punished with a kill: that only threw
    # the work away and started over on the next attempt.
    _i=0
    while [ "$_i" -lt 80 ]; do
        if running; then
            if curl -fsS "http://127.0.0.1:${API_PORT}/health/ready" >/dev/null 2>&1; then
                log "Started OK. Web: http://<NAS>:${WEB_PORT}  API: ${API_PORT}"
                return 0
            fi
        else
            log "ERROR: proot exited during startup. Check $LOG"
            rm -f "$PIDFILE"
            return 1
        fi
        _i=$((_i + 1))
        sleep 3
    done
    if running; then
        log "WARN: backend still warming up after 240s, left running. Check $LOG"
        log "WARN: if /health/ready never answers, look for the last migration line"
        return 0
    fi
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
    # proot dying does not take tini/supervisord/nginx with it: they survive as
    # orphans, keep the web and API ports open and make the next start fail on
    # bind(). Sweep the whole tree and only return once both ports are free.
    kill_stack
    if ! wait_port_free; then
        log "WARN: our processes still hold ports after stop: $(port_pids_for "$WEB_PORT" | tr '\n' ' ') $(port_pids_for "$API_PORT" | tr '\n' ' ')"
    else
        log "stop: ports $WEB_PORT/$API_PORT released"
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
    # In-place upgrade: DSM replaces target/ wholesale, so the symlink the old
    # package exposed its data through (target/config -> @appdata/<pkg>/config)
    # is gone. Recreate it, then adopt the directory for the chown below.
    _ad="$(appdata_config 2>/dev/null)"
    if [ -n "$_ad" ] && [ -d "$_ad" ] && [ ! -e "$LEGACY_CONFIG" ]; then
        ln -s "$_ad" "$LEGACY_CONFIG" 2>/dev/null && log "postinst: relinked $LEGACY_CONFIG -> $_ad"
    fi
    # Adopt the other package's config directory before the chown below. On a
    # fresh install settings.conf does not exist yet, so load_settings never saw
    # MP_CONFIG_ROOT and the chown used to land on our own data/config only -
    # the legacy tree stayed owned by MoviePilot and the entrypoint died with
    # "mkdir: cannot create directory '/config/.browser': Permission denied".
    if [ -d "$LEGACY_CONFIG" ]; then
        CONFIG_DIR="$LEGACY_CONFIG"
    fi
    # postinst runs as root, the service runs as the unprivileged package
    # account. That account's name is not usable here (r7's chown to
    # SYNOPKG_PKGUSER silently did nothing, so /config stayed root-owned and
    # the entrypoint hit "Permission denied"). The package home created by DSM
    # is owned by that account, so take the numeric uid/gid from it.
    mkdir -p "$CONFIG_DIR" "$CORE_DIR" "$MEDIA_DIR" \
             "$ROOT/tmp" "$ROOT/run" "$ROOT/run/proot-tmp" \
             "$ROOT/nginx/log" "$ROOT/nginx/lib" "$ROOT/etc" 2>/dev/null
    _ug="$(stat -c '%u:%g' "${SYNOPKG_PKGHOME:-$(dirname "$ROOT")}" 2>/dev/null)"
    [ -n "$_ug" ] || _ug="$(stat -c '%u:%g' "$(dirname "$ROOT")" 2>/dev/null)"
    _dirs="$ROOT $CONFIG_DIR $ROOTFS/app $ROOTFS/etc $ROOTFS/home $ROOTFS/opt $ROOTFS/public $ROOTFS/tmp $ROOTFS/run $ROOTFS/var"
    if [ -n "$_ug" ] && [ "$_ug" != "0:0" ] && chown -R "$_ug" $_dirs 2>/dev/null; then
        log "postinst: chown -R $_ug ok"
    else
        # No usable owner: open the same trees up so the service can still write.
        for _d in $_dirs; do
            [ -d "$_d" ] && chmod -R a+rwX "$_d" 2>/dev/null
        done
        log "postinst: chown skipped (ug=$_ug), chmod a+rwX fallback"
    fi
    # The trees that only ever grow at runtime (browser cache, plugin caches,
    # logs) bite hardest: an in-place upgrade changes the package account, so
    # files created by the previous package stay owned by the previous uid and
    # the entrypoint dies on
    #   [ERROR] → CloakBrowser 缓存目录不可读写：/config/.browser/cloakbrowser
    # Do a second targeted pass so one unreadable corner of the config tree
    # cannot make the whole recursive chown bail out.
    for _d in "$CONFIG_DIR/.browser" "$CONFIG_DIR/cache" "$CONFIG_DIR/logs" \
              "$CONFIG_DIR/temp" "$CONFIG_DIR/plugins" "$CONFIG_DIR/plugins_backup" \
              "$ROOT/nginx" "$ROOT/tmp" "$ROOT/run"; do
        [ -e "$_d" ] && chown -R "${_ug:-$(id -u):$(id -g)}" "$_d" 2>/dev/null
    done
    log "postinst: runtime dirs chowned"
    log "postinst done, root=$ROOT uid=$(id -u) config=$(ls -ld "$CONFIG_DIR" 2>&1)"
    # Reuse the config directory of the DSM package version when it is present,
    # so an existing user.db, plugins/ and plugins/AutoBackup/*.zip keep working
    # without any copying. Only recorded when the directory really exists.
    if [ -d "$LEGACY_CONFIG" ]; then
        if [ ! -f "$CFG" ]; then
            cat > "$CFG" <<EOF
# MoviePilot native SPK settings (shell syntax)
MP_CONFIG_ROOT="$LEGACY_CONFIG"
CORE_DIR="$CORE_DIR"
MEDIA_DIR="$MEDIA_DIR"
WEB_PORT="13010"
API_PORT="3001"
TZ_VALUE="Asia/Shanghai"
EOF
            chmod 644 "$CFG"
            log "postinst: config root -> $LEGACY_CONFIG (package-version layout)"
        elif ! grep -q '^MP_CONFIG_ROOT=' "$CFG" 2>/dev/null; then
            printf '\n# reuse the DSM package version config dir (user.db, plugins, backups)\nMP_CONFIG_ROOT="%s"\n' \
                "$LEGACY_CONFIG" >> "$CFG"
            log "postinst: added MP_CONFIG_ROOT=$LEGACY_CONFIG to existing settings.conf"
        fi
    elif [ ! -f "$CFG" ]; then
        cat > "$CFG" <<EOF
# MoviePilot native SPK settings (shell syntax)
CORE_DIR="$CORE_DIR"
MEDIA_DIR="$MEDIA_DIR"
WEB_PORT="13010"
API_PORT="3001"
TZ_VALUE="Asia/Shanghai"
EOF
        chmod 644 "$CFG"
    fi
    # WEB_PORT defaults to 13010, but a settings.conf written by r14 still says
    # 3000 and would win (load_settings sources the file after setting the
    # defaults). Force the line on every install/upgrade.
    if [ -f "$CFG" ] && grep -q '^WEB_PORT=' "$CFG" 2>/dev/null; then
        sed -i 's/^WEB_PORT=.*/WEB_PORT="13010"/' "$CFG" 2>/dev/null && \
            log "postinst: WEB_PORT=13010 in $CFG"
    fi
    echo "MoviePilot 3.3.9 native SPK installed. Data: $ROOT  Web: http://<NAS>:13010" \
        >> "${SYNOPKG_TEMP_LOGFILE:-/dev/null}" 2>/dev/null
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
# DSM refuses an in-place upgrade of an installed package unless the SPK carries
# both hooks (error 261 "package does not have preupgrade / postupgrade script").
# preupgrade only has to stop what we may still be running; postupgrade runs in
# place of postinst on an upgrade, so it is the very same script.
PREUPGRADE = r'''#!/bin/sh
# preupgrade - stop the old instance before DSM replaces target/
''' + HELPERS + r'''
main() {
    if [ -f "$PIDFILE" ]; then
        _pid="$(cat "$PIDFILE" 2>/dev/null)"
        [ -n "$_pid" ] && kill -TERM "$_pid" 2>/dev/null
        rm -f "$PIDFILE"
    fi
    echo "MoviePilot preupgrade: stopped old instance (if any)." >> "${SYNOPKG_TEMP_LOGFILE:-/dev/null}" 2>/dev/null
    exit 0
}
main "$@"
'''
POSTUNINST = r'''#!/bin/sh
exit 0
'''
START_SH = '#!/bin/sh\nexec /var/packages/MoviePilot/scripts/start-stop-status start "$@"\n'
STOP_SH = '#!/bin/sh\nexec /var/packages/MoviePilot/scripts/start-stop-status stop "$@"\n'
WRAPPER = '#!/bin/sh\nexec /var/packages/MoviePilot/scripts/start-stop-status "$@"\n'


def make_icons() -> None:
    from PIL import Image
    if not ICON_SRC.is_file():
        raise SystemExit(f"missing package icon source: {ICON_SRC}")
    with Image.open(ICON_SRC) as src:
        base = src.convert("RGBA")
        for size, name in ((72, "PACKAGE_ICON.PNG"), (256, "PACKAGE_ICON_256.PNG")):
            base.resize((size, size), Image.LANCZOS).save(
                STAGE / name, format="PNG", optimize=True)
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


GOSU_SHIM = """#!/bin/sh
# DSM 7 native SPK replacement for gosu: the service already runs as the
# package account, so there is no uid to switch to. Drop the "user:group"
# argument and run the command.
shift
exec "$@"
"""

GOSU_PATHS = ("usr/local/bin/gosu", "usr/local/sbin/gosu", "usr/bin/gosu",
              "usr/sbin/gosu", "bin/gosu", "sbin/gosu", "opt/venv/bin/gosu")


def patch_gosu() -> None:
    """Replace the image's gosu binary with a no-op shim.

    The upstream entrypoint runs as root and drops to the moviepilot account
    through gosu. As an unprivileged DSM service account setuid() fails, and
    the entrypoint calls gosu from sourced sub-scripts too, where the shell
    function override injected by CI does not apply.
    """
    for rel in GOSU_PATHS:
        p = SRC / rel
        if p.is_file() and not p.is_symlink():
            p.unlink()
            p.write_text(GOSU_SHIM, encoding="utf-8", newline="\n")
            os.chmod(p, 0o755)
            print(f"gosu shim: {rel}")


def patch_nginx_port() -> None:
    """Bake the web port into the nginx template.

    docker/nginx.template.conf says "listen ${NGINX_PORT}", and entrypoint.sh
    renders it with envsubst, so exporting NGINX_PORT would normally be enough.
    Do it here as well: the rendered file then listens on 13010 no matter what
    the entrypoint does with the variable, which is the whole point of r15 -
    the DSM package version still owns 3000.
    """
    hits = 0
    for conf in sorted((SRC / "etc" / "nginx").glob("*template*.conf")):
        text = conf.read_text(encoding="utf-8", errors="surrogateescape")
        new = text.replace("${NGINX_PORT}", WEB_PORT)
        new = new.replace("listen 3000;", f"listen {WEB_PORT};")
        if new != text:
            conf.write_text(new, encoding="utf-8", errors="surrogateescape")
            hits += text.count("${NGINX_PORT}") + text.count("listen 3000;")
            print(f"nginx port: {conf.name} -> {WEB_PORT}")
    if not hits:
        raise SystemExit("nginx template has no ${NGINX_PORT}/listen 3000 to patch")
    print(f"nginx port: {hits} listen directive(s) moved to {WEB_PORT}")


def build() -> None:
    if not SRC.is_dir():
        raise SystemExit(f"payload rootfs missing: {SRC}")
    required = [SRC / "opt/venv/bin/python", SRC / "public/index.html",
                SRC / "app/version.py", SRC / "usr/bin/tini"]
    for p in required:
        # accept dangling absolute symlinks (venv python) - they resolve in chroot
        if not (p.exists() or p.is_symlink()):
            raise SystemExit(f"required path missing: {p}")

    patch_gosu()
    patch_nginx_port()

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
        "preupgrade": PREUPGRADE,
        "postupgrade": POSTINST,
        "install.sh": POSTINST,
        "uninstall.sh": PREUNINST,
        "start.sh": START_SH,
        "stop.sh": STOP_SH,
    }
    for name, body in scripts.items():
        write(STAGE / "scripts" / name, body, 0o755)

    make_icons()

    # package.tgz: payload installed into /var/packages/MoviePilot/target/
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
