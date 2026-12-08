#!/bin/sh
# 在 DS1821+ (DSM 7) 上执行：下载 MoviePilot 3.3.1 原生 SPK 并安装
# 用法: sudo sh install-on-nas.sh
# 3.3.1-20 起包 ID 是 MoviePilot，与套件版同名：老 3.1.5 会被原地升级，
# 数据目录 <卷>/@appdata/MoviePilot/config 由 DSM 保留。
set -eu

RELEASE="v3.3.2-native-r21"
FILE="MoviePilot-3.3.2-21.spk"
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

# 之前几轮的独立包 ID，留着会和 MoviePilot 抢同一个配置目录，先干净卸掉
echo "==> 清理旧包 MoviePilotNative7（若存在）"
if [ -d /var/packages/MoviePilotNative7 ]; then
    synopkg stop MoviePilotNative7 >/dev/null 2>&1 || true
    synopkg uninstall MoviePilotNative7 >/dev/null 2>&1 || true
fi

echo "==> 备份老套件配置目录（升级前）"
if [ -d /var/packages/MoviePilot/target/config ] && [ -d /volume1 ]; then
    BKDIR="/volume1/backup/MoviePilot-config-$(date +%Y%m%d-%H%M%S)"
    mkdir -p /volume1/backup
    if cp -a /var/packages/MoviePilot/target/config "$BKDIR"; then
        echo "    OK: $BKDIR"
    else
        echo "    WARN: 备份失败，继续（升级不会动 @appdata，但建议先手工确认）"
    fi
fi

echo "==> 安装套件（对 MoviePilot 3.1.5 是原地升级）"
synopkg install "$DEST"

echo "==> 启动套件"
synopkg start MoviePilot

echo "==> 状态"
synopkg status MoviePilot || true

echo ""
echo "完成。浏览器访问 http://<NAS>:13000"
echo "配置与数据目录: /var/packages/MoviePilot/target/config (-> <卷>/@appdata/MoviePilot/config)"
echo "日志: /var/packages/MoviePilot/var/MoviePilot.log"
echo "卸载: synopkg stop MoviePilot && synopkg uninstall MoviePilot"