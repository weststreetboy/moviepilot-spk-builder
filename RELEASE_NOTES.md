# MoviePilot 3.3.1 原生 SPK r10（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r10 修复：/config 根本没绑到数据目录

r9 在真机上装上了、也起来了，但挂在同一处：

```
mkdir: cannot create directory '/config/.cache': Permission denied
[ERROR] → 无法创建 CloakBrowser 缓存目录：/config/.browser/cloakbrowser
ERROR: service not ready
```

r9 的 preflight 行直接指认了原因——`data` 已经归服务账号（`drwxr-xr-x MoviePilotNative7`），可 `config` 却是 `drwxr-xr-x 7 root root 0 Jan  1  2014 /config`：那是 **NAS 自己的 `/config`**，不是卷上的数据目录。

代码里的错法很典型：`load_settings` 把 `CONFIG_DIR` 设为宿主路径 `$ROOT/config`，`do_start` 后面又为了给 guest 传环境变量写了 `export CONFIG_DIR=/config`，于是绑定语句变成 `-b /config:/config`——把 NAS 根下的 `/config` 映射进了 guest。r7 的 `chown: invalid user` 掩盖了它，r9 修好 chown 之后它才浮出来。

r10 把两个语义拆开：宿主路径留在 `_config_host`，`CONFIG_DIR` 只作为 guest 的 `/config` 导出；绑定改为 `-b "$_config_host:/config"`，并在宿主路径解析异常（为空或等于 `/config`）时直接报错退出。preflight 现在多打一行真实宿主路径：

```
preflight: host-config /volume1/@apphome/MoviePilotNative7/data/config drwxr-xr-x ...
```

## 沿用 r9 的权限模型（DSM 不允许三方套件 root）

r8 打出的包在套件中心被直接拦下：

```
由于MoviePilot以 root 权限运行，因此无法安装。具有 root 权限的套件可能会以 root
用户身份执行命令，并危害系统安全。请联系套件开发人员以更改套件的权限设置。
```

所以仍然是 `run-as: package`，靠四件事让官方 root 容器的 entrypoint 在非 root 下成立：

1. **数据与 rootfs 归属**：`postinst` 以 root 运行，从 `$SYNOPKG_PKGHOME` 取**数字** uid/gid（不做账号名查找），把 `data` 树和 rootfs 里需要写的位置（`app`、`etc`、`home`、`opt`、`public`、`tmp`、`run`、`var`）chown 过去；取不到归属时退回 `chmod -R a+rwX`。
2. **guest 里的 moviepilot 账号**：`start-stop-status` 每次启动生成私有 `passwd`/`group`，把 `moviepilot` 映射到服务账号自己的 uid/gid 并绑定覆盖 guest 的同名文件。entrypoint 的 `chown moviepilot:moviepilot` 于是变成“给自己 chown”。
3. **gosu 垫片**：构建时把 rootfs 里的 `gosu` 换成 shell 垫片（`shift; exec "$@"`）。
4. **proot 不用 `-R`、也不加 `-0`**：`-R` 会把 NAS 的 `/etc/passwd`、`/etc/group`、`/etc/hosts` 绑进 guest；`-0` 会伪造 uid 0，让 nginx 以为自己能 setuid 到 www-data。改用 `-r` + 显式绑定。

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative7-3.3.1-10.spk`
2. 卸载旧版（权限模型变过，不建议原地升级），再手动安装该 SPK
3. 访问 `http://<NAS>:3000` 初始化管理员

一键命令（SSH，会自动备份 data 并卸载旧版本）：

```bash
sudo curl -fsSL -o /tmp/install-mp.sh https://raw.githubusercontent.com/weststreetboy/moviepilot-spk-builder/main/install-on-nas.sh && sudo sh /tmp/install-mp.sh
```

## 数据与日志

- 数据：`/var/packages/MoviePilotNative7/home/data`（config、core、media、tmp、nginx 日志）
- 日志：`/var/packages/MoviePilotNative7/var/MoviePilotNative7.log`
- 启停：`synopkg start|stop MoviePilotNative7`

出问题时先看这几行：

```bash
sudo grep -E 'preflight|postinst: |Started OK|ERROR' /var/packages/MoviePilotNative7/var/MoviePilotNative7.log | tail -40
```

## 校验

GitHub Actions 云端执行 60+ 项字节级校验，新增三条针对本次回归的断言：绑定必须是 `-b "$_config_host:/config"`、控制脚本里不允许出现 `-b "$CONFIG_DIR:/config"`、必须保留 `_config_host="$CONFIG_DIR"` 的取值与 `/config` 兜底判断。其余仍包括 `run-as=package` + `username`、无 `tool` 段、无 `cap_*`、不用 `-R` / `-0`、私有 passwd/group、`gosu` 垫片、`bin/proot` 为 ELF 且 0755、脚本权限正确。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许执行。r1–r9 包均已废弃，勿再使用。