# MoviePilot 3.3.1 原生 SPK r8（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r8 修复：两个权限问题同时存在

r7 已进入 proot 并执行 entrypoint，但启动仍然失败，日志同时出现两类错误：

```
mkdir: cannot create directory '/config/.cache': Permission denied
groupmod: group 'moviepilot' does not exist
usermod: user 'moviepilot' does not exist
chown: invalid user: 'moviepilot:moviepilot'
[ERROR] → 无法创建 CloakBrowser 缓存目录：/config/.browser/cloakbrowser
```

根因一：`run-as: package` 下服务以普通账号运行，而官方 entrypoint 是**按 root 容器**写的 —— 它要 `chown` `/config`、`/home/moviepilot`、`/app`，要 `usermod` 改账号，最后 `exec gosu`。普通账号做不了这些，于是 `/config` 建不了子目录。

根因二：proot 用的是 `-R`，而 `-R` 会把宿主的 `/etc/passwd`、`/etc/group`、`/etc/hosts` 一并绑进 guest。镜像里的 `moviepilot` 账号被宿主 passwd 顶掉，所以 `groupmod` / `usermod` / `chown` 全都报“用户不存在”；如果继续跑下去，它还会把 NAS 真实的 `/etc/hosts` 属主改掉。

r8 修复：

- `conf/privilege` 改为 `run-as: root`（与官方容器同样的权限级别），entrypoint 的 chown / usermod / gosu 全部按预期工作
- proot 启动参数 `-R` 换成 `-r` + 显式绑定（`/dev`、`/proc`、`/sys`、`resolv.conf`、`nsswitch.conf`、`localtime`），guest 使用镜像自带的 passwd/group，宿主 `/etc` 不被污染
- `postinst` 只负责建数据目录，不再依赖 `SYNOPKG_PKGUSER`（安装阶段该账号名不稳定，r7 的 chown 因此静默失败）
- 版本 `3.3.1-8`，套件 ID 仍为 `MoviePilotNative7`

此前修复均保留：r6 的 `PROOT_TMP_DIR`（`/tmp` noexec）、r5 的 `--kill-on-exit`、r4 去除 chroot / 特权声明。

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative7-3.3.1-8.spk`
2. **先卸载 r7**（权限模型变了，不建议原地升级），再手动安装该 SPK
3. 访问 `http://<NAS>:3000` 初始化管理员
4. 一键命令（SSH，会自动卸载旧版本）：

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

GitHub Actions 云端执行 50+ 项字节级校验，包括 `run-as=root`、无 `username`、无 `tool` 段、无 `cap_*`、控制脚本无 `chroot` / 无 ` -k ` / 不再使用 `-R` 且不把宿主 `/etc/passwd` 绑进 guest、正确导出 `PROOT_TMP_DIR`、`bin/proot` 为 ELF 且权限 0755、载荷完整、脚本权限正确。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许执行。r8 起套件以 root 运行（与 Docker 版一致），若你希望回到最小权限，需要额外把 rootfs 里 `/app`、`/home` 交给服务账号并给 `gosu` 做垫片，属于另一套改法。r1–r7 包均已废弃，勿再使用。