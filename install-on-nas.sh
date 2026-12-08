#!/bin/sh
# 在 DS1821+ (DSM 7) 上执行：下载 MoviePilot 3.3.1 原生 SPK 并安装
# 用法: sudo sh install-on-nas.sh
set -eu

RELEASE="v3.3.1-native-r16"
FILE="MoviePilotNative7-3.3.1-16.spk"
URL="https://github.com/weststreetboy/moviepilot-spk-builder/releases/download/${RELEASE}/${FILE}"
DEST="/tmp/${FILE}"

echo "==> 下载 SPK (约 737 MB): $URL"
if [ ! -f "$DEST" ]; then
    curl -fL --retry 3 -o "$DEST" "$URL"
fi
ls -lh "$DEST"

echo "==> 校验 SPK 结构 (tar)"
tar -tf "$DEST" >/dev/null
echo "    OK: 有效 SPK 归档"

echo "==> 归档 r7/r8 数据（若有），并按新的权限模型干净重装"
if [ -d /var/packages/MoviePilotNative7 ] && [ ! -d /var/packages/MoviePilotNative7/home/data.backup-r7 ]; then
    cp -a /var/packages/MoviePilotNative7/home/data \
          /var/packages/MoviePilotNative7/home/data.backup-r7 2>/dev/null || true
fi
synopkg stop MoviePilotNative7 >/dev/null 2>&1 || true
synopkg uninstall MoviePilotNative7 >/dev/null 2>&1 || true

echo "==> 安装套件"
synopkg install "$DEST"

echo "==> 启动套件"
synopkg start MoviePilotNative7

echo "==> 状态"
synopkg status MoviePilotNative7 || true

echo ""
echo "完成。浏览器访问 http://<NAS>:13000 初始化管理员。"
echo "配置与数据目录: /var/packages/MoviePilotNative7/home/data"
echo "日志: /var/packages/MoviePilotNative7/var/MoviePilotNative7.log"
echo "卸载: synopkg stop MoviePilotNative7 && synopkg uninstall MoviePilotNative7 (数据保留)"