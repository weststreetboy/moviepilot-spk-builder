#!/bin/sh
# 在 DS1821+ (DSM 7) 上执行：下载 MoviePilot 3.3.1 原生 SPK 并安装
# 用法: sudo sh install-on-nas.sh
set -eu

RELEASE="v3.3.1-native-r3"
FILE="MoviePilotNative3-3.3.1-3.spk"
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

echo "==> 安装套件"
synopkg install "$DEST"

echo "==> 启动套件"
synopkg start MoviePilotNative3

echo "==> 状态"
synopkg status MoviePilotNative3 || true

echo ""
echo "完成。浏览器访问 http://<NAS>:3000 初始化管理员。"
echo "配置与数据目录: /var/packages/MoviePilotNative3/home/data"
echo "日志: /var/packages/MoviePilotNative3/var/MoviePilotNative3.log"
echo "卸载: synopkg stop MoviePilotNative3 && synopkg uninstall MoviePilotNative3 (数据保留)"
