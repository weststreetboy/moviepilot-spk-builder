# MoviePilot 3.3.1 原生 SPK（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## 特点

- **无需 Docker / Container Manager**，套件中心直接安装
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone（私有 rootfs + chroot 运行）
- 前端 dist、插件、站点资源与官方镜像一致
- 配置与数据保存在 `/volumeN/docker/moviepilot-v3`，卸载不删除

## 安装

1. 下载 `MoviePilotNative-3.3.1-1.spk`
2. DSM 套件中心 → 手动安装 → 选择该 SPK
3. 安装完成后访问 `http://<NAS>:3000` 初始化管理员（API 端口 3001）
4. 数据与配置目录：`/volumeN/docker/moviepilot-v3`

## 端口

- Web：3000
- API：3001

如需修改端口或时区，编辑 `/volumeN/docker/moviepilot-v3/settings.conf`。
