# MoviePilot 3.3.1 原生 SPK r9（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r9 修复：DSM 不允许三方套件以 root 运行

r8 打出的包在套件中心被直接拦下：

```
由于MoviePilot以 root 权限运行，因此无法安装。具有 root 权限的套件可能会以 root
用户身份执行命令，并危害系统安全。请联系套件开发人员以更改套件的权限设置。
```

DSM 7 对第三方套件强制最小权限，`run-as: root` 这条路不通。r9 回到 `run-as: package`，用四个改动让官方 entrypoint 在非 root 下正常跑起来：

1. **数据与 rootfs 归属**：`postinst` 以 root 运行，从 `$SYNOPKG_PKGHOME` 取**数字** uid/gid（不做账号名查找，r7 用 `SYNOPKG_PKGUSER` 静默失败就是这个原因），把 `data` 树和 rootfs 里需要写的位置（`app`、`etc`、`home`、`opt`、`public`、`tmp`、`run`、`var`）chown 过去；取不到归属时退回 `chmod -R a+rwX`。
2. **guest 里的 moviepilot 账号**：`start-stop-status` 每次启动生成私有 `passwd`/`group`，把 `moviepilot` 映射到服务账号自己的 uid/gid 并绑定覆盖 guest 的同名文件。于是 entrypoint 的 `chown moviepilot:moviepilot` 变成“给自己 chown”，是合法空操作，不再是 `invalid user` 或 `EPERM`。
3. **ugo 垫片**：构建时把 rootfs 里的 `gosu` 替换成 shell 垫片（`shift; exec "$@"`）。entrypoint 只在主脚本里被 CI 注入 `gosu()` 空函数，sourced 子脚本里调用的是真二进制，垫片覆盖这种情况。
4. **proot 不用 `-R`、也不加 `-0`**：`-R` 会把 NAS 自己的 `/etc/passwd`、`/etc/group`、`/etc/hosts` 绑进 guest（r7 的 `groupmod: group 'moviepilot' does not exist` 就来自这里）；`-0` 会伪造 uid 0，让 nginx 以为自己能 setuid 到 www-data，在 ptrace 下必然 EPERM。改用 `-r` + 显式绑定 `/dev`、`/proc`、`/sys`、`resolv.conf`、`nsswitch.conf`、`localtime`。

另外 `start-stop-status` 启动前会往日志写一行 preflight：`uid`、`gid`、`rootfs/app` 的权限、`data`/`config` 的权限。下次再出权限问题，一行就能定位，不用再猜。

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative7-3.3.1-9.spk`
2. 卸载 r8 / r7（权限模型变了，不建议原地升级），再手动安装该 SPK
3. 访问 `http://<NAS>:3000` 初始化管理员

一键命令（SSH，会自动备份 data 并卸载旧版本）：

```bash
sudo curl -fsSL -o /tmp/install-mp.sh \
  https://raw.githubusercontent.com/weststreetboy/moviepilot-spk-builder/main/install-on-nas.sh
sudo sh /tmp/install-mp.sh
```

## 数据与日志

- 数据：`/var/packages/MoviePilotNative7/home/data`（config、core、media、tmp、nginx 日志）
- 日志：`/var/packages/MoviePilotNative7/var/MoviePilotNative7.log`
- 启停：`synopkg start|stop MoviePilotNative7`

出问题时先看这三行：

```bash
grep -E 'preflight|chown -R|chmod a\+rwX|Started OK|ERROR' \
  /var/packages/MoviePilotNative7/var/MoviePilotNative7.log
```

## 校验

GitHub Actions 云端执行 60+ 项字节级校验，包括 `run-as=package` + `username`、无 `tool` 段、无 `cap_*`、控制脚本不用 `-R` / 不用 `-0`、生成并绑定私有 passwd/group、`postinst` 取 `$SYNOPKG_PKGHOME` 的数字归属并保留 chmod 兜底、`gosu` 已替换为 shell 垫片、`bin/proot` 为 ELF 且 0755、载荷完整、脚本权限正确。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许执行。r1–r8 包均已废弃，勿再使用。