# MoviePilot 3.3.1 原生 SPK r4（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r4 修复：彻底移除特权声明

- DSM 7 拒绝 r1（`run-as: root`）以及 r2/r3（`tool[].capabilities: cap_sys_admin,cap_sys_chroot`）。
- r4 的 `conf/privilege` **只有 `run-as: package`**：无 `tool` 段、无文件能力、无 setuid。
- rootfs 隔离改用**静态链接 proot v5.5.0**，纯用户态 ptrace 路径转换：不使用 `mount(2)`、`chroot(2)`，不需要任何内核特权。
- 套件 ID 改为 `MoviePilotNative4`，版本 `3.3.1-4`。

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative4-3.3.1-4.spk`
2. DSM 套件中心 → 手动安装 → 选择该 SPK
3. 访问 `http://<NAS>:3000` 初始化管理员
4. 一键命令（SSH）：

```bash
sudo curl -fsSL -o /tmp/install-mp.sh \
  https://raw.githubusercontent.com/weststreetboy/moviepilot-spk-builder/main/install-on-nas.sh
sudo sh /tmp/install-mp.sh
```

## 数据与日志

- 数据：`/var/packages/MoviePilotNative4/home/data`（config、core、media、tmp、nginx 日志）
- 日志：`/var/packages/MoviePilotNative4/var/MoviePilotNative4.log`
- 启停：`synopkg start|stop MoviePilotNative4`

## 校验

GitHub Actions 云端执行 40+ 项字节级校验：`run-as=package`、无 `tool` 段、无 `cap_*`、控制脚本无 `chroot`、`bin/proot` 为 ELF 且权限 0755、载荷完整、脚本权限正确。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许非特权用户执行。若启动失败请查看上述日志。r1/r2/r3 包均已废弃，勿再使用。
