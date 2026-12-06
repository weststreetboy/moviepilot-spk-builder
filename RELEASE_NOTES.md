# MoviePilot 3.3.1 原生 SPK r2（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r2 修复

- DSM 7 拒绝 `run-as: root` 套件（安装时提示「以 root 权限运行，无法安装」）。
- r2 改为 `run-as: package`，符合 DSM 7 权限机制。
- 新增 `bin/mp-helper`，通过 `conf/privilege` 声明 `cap_sys_admin` + `cap_sys_chroot`，
  仅用于 `mount --bind` / `umount` / `chroot` 三个固定操作，不提供任意 root shell。
- 数据目录改到套件私有 `home/data`（服务用户可写），不再尝试在卷根目录创建 `docker/moviepilot-v3`。

## 特点

- **无需 Docker / Container Manager**，套件中心直接安装
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone（私有 rootfs + chroot 运行）
- 前端 dist、插件、站点资源与官方镜像一致
- 配置与数据保存在套件的 `home` 目录，卸载不删除

## 安装

1. 下载 `MoviePilotNative-3.3.1-2.spk`
2. DSM 套件中心 → 手动安装 → 选择该 SPK
3. 安装完成后访问 `http://<NAS>:3000` 初始化管理员（API 端口 3001）
4. 数据与配置目录：套件 `home/data`（可通过 SSH 在
   `/var/packages/MoviePilotNative/home/data/settings.conf` 修改端口与时区）

## 端口

- Web：3000
- API：3001

## 排障

- 启动失败先看 `/var/packages/MoviePilotNative/var/MoviePilotNative.log`
- 若出现 `bind mount failed`，说明 DSM 未授予 helper 文件能力，检查
  `/var/packages/MoviePilotNative/conf/privilege` 是否含 `cap_sys_admin,cap_sys_chroot`
