# MoviePilot 3.3.1 原生 SPK r7（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r7 修复：`/config` 权限不足

r6 已成功进入 proot 并执行 entrypoint（`/tmp noexec` 问题已解决），但后端启动失败，日志：

```
mkdir: cannot create directory '/config/.cache': Permission denied
mkdir: cannot create directory '/config/.browser': Permission denied
[ERROR] → 无法创建 CloakBrowser 缓存目录：/config/.browser/cloakbrowser
```

根因：DSM 的安装脚本（postinst）以 **root** 运行，创建的数据目录属主是 root；而服务按 `conf/privilege` 的 `run-as: package` 以**服务账号**运行，无法在 root 拥有的 `/config` 下创建子目录。

r7 修复：

- `postinst` 在创建数据目录后执行 `chown -R "$SYNOPKG_PKGUSER" "$ROOT"`（回退到套件 ID），把整个数据树交给服务账号
- `mkdir` 同时覆盖 `tmp`、`run`、`run/proot-tmp`、`nginx/log`、`nginx/lib`，避免运行时再遇到同类问题
- 套件 ID 改为 `MoviePilotNative7`，版本 `3.3.1-7`

`groupmod`/`usermod`/`chown moviepilot` 的报错是 entrypoint 按 root 容器假设做的用户修正，在非 root 服务账号下无害，不影响启动。

此前修复均保留：r6 的 `PROOT_TMP_DIR`、r5 的 `--kill-on-exit`、r4 的无特权声明。

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative7-3.3.1-7.spk`
2. DSM 套件中心 → 手动安装 → 选择该 SPK
3. 访问 `http://<NAS>:3000` 初始化管理员
4. 一键命令（SSH，会自动卸载启动失败的 r6）：

```bash
sudo curl -fsSL -o /tmp/install-mp.sh \
  https://raw.githubusercontent.com/weststreetboy/moviepilot-spk-builder/main/install-on-nas.sh
sudo sh /tmp/install-mp.sh
```

## 数据与日志

- 数据：`/var/packages/MoviePilotNative7/home/data`（config、core、media、tmp、nginx 日志）
- 日志：`/var/packages/MoviePilotNative7/var/MoviePilotNative7.log`
- 启停：`synopkg start|stop MoviePilotNative7`

## 校验

GitHub Actions 云端执行 50+ 项字节级校验，包括 `run-as=package`、无 `tool` 段、无 `cap_*`、控制脚本无 `chroot` / 无 ` -k `、正确导出 `PROOT_TMP_DIR`、`postinst` 将所有权交给服务账号、`bin/proot` 为 ELF 且权限 0755、载荷完整、脚本权限正确。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许非特权用户执行。若启动失败请查看上述日志。r1–r6 包均已废弃，勿再使用。
