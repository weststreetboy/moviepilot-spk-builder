# MoviePilot 3.3.1 原生 SPK r3（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r3 修复

- **套件 ID 改为 `MoviePilotNative3`**。r2 虽已声明 `run-as: package`，但 DSM 仍可能读取上次失败安装遗留的同名套件权限记录而继续报 root 拒绝；新 ID 为全新安装记录。
- 保持 r2 的 DSM 7 合规改造：`run-as: package`、能力助手 `bin/mp-helper`（`cap_sys_admin` + `cap_sys_chroot`）、入口 `chown()`/`gosu()` 空实现、supervisor 去 `user=root`。
- 数据目录：套件私有 `home/data`。

## 特点

- **无需 Docker / Container Manager**，套件中心直接安装
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone（私有 rootfs + chroot 运行）
- 前端 dist、插件、站点资源与官方镜像一致

## 安装

1. 下载 `MoviePilotNative3-3.3.1-3.spk`
2. DSM 套件中心 → 手动安装 → 选择该 SPK
3. 安装完成后访问 `http://<NAS>:3000` 初始化管理员（API 端口 3001）
4. 配置：`/var/packages/MoviePilotNative3/home/data/settings.conf`

## 端口

- Web：3000
- API：3001

## 排障

- 启动失败先看 `/var/packages/MoviePilotNative3/var/MoviePilotNative3.log`
- 若出现 `bind mount failed`，检查 `/var/packages/MoviePilotNative3/conf/privilege` 是否含 `cap_sys_admin,cap_sys_chroot`
