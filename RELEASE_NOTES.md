# MoviePilot 3.3.1 原生 SPK r11（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r11 修复：起得慢，被自己杀了

r10 其实已经把整套东西跑起来了——真机日志里能看到：

```
INFO: supervisord started with pid 4015
INFO success: moviepilot-nginx entered RUNNING state
INFO success: moviepilot-backend entered RUNNING state
INFO:    [moviepilot] lifecycle - 启动文件日志完成，耗时=1.99ms
INFO:    4dadad1d161a_3_0_0.py - 即将使用 V3 默认通知模板覆盖用户现有通知模板…
[2026-12-07 16:11:08] ERROR: service not ready
```

后端正在跑数据库迁移（3.0.0 通知模板那一步），而控制脚本只给了 90 秒，超时就把整棵进程树杀了。冷启动实际约 100 秒（entrypoint 的 CloakBrowser 预检 30 秒 + 后端装配 + 迁移），每次都被打断、下次重头再来，永远走不完。

r11 的改动：

- 健康检查窗口 90s → **240s**（80 次 × 3s）；
- proot 真死了立刻失败（`proot exited during startup`），不再空等；
- 240s 还没 ready 就**保留进程不再杀**，只写一行 `WARN: backend still warming up after 240s`，让迁移能跑完；
- tini 加 `-s`（child subreaper），supervisord 的子进程会被回收，不再出现 zombie 警告。

## 沿用 r10 的路径拆分（r9 绑定错到 NAS 的 /config）

`load_settings` 的 `CONFIG_DIR` 是宿主路径，`do_start` 又把它覆盖成 guest 的 `/config`，导致绑定变成 `-b /config:/config`——映射的是 NAS 根目录下那个 root 所有的系统目录。r10 起宿主路径保存在 `_config_host`，绑定用 `-b "$_config_host:/config"`，preflight 会打出真实宿主路径。

## 沿用 r9 的权限模型（DSM 不允许三方套件 root）

仍是 `run-as: package`：`postinst` 用数字 uid/gid chown 数据与 rootfs 可写子树；每次启动生成私有 `passwd`/`group` 把 `moviepilot` 映射到服务账号；rootfs 里的 `gosu` 替换成 shell 垫片；proot 用 `-r` + 显式绑定，不用 `-R`、不用 `-0`。

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative7-3.3.1-11.spk`
2. 卸载旧版（权限模型变过，不建议原地升级），再手动安装该 SPK
3. 首次启动会跑数据库迁移，**要等 1~2 分钟**，期间页面打不开是正常的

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
sudo grep -E 'preflight|postinst: |Started OK|WARN|ERROR' /var/packages/MoviePilotNative7/var/MoviePilotNative7.log | tail -20
```

## 校验

GitHub Actions 云端执行 65+ 项字节级校验；本轮新增四项：健康窗口必须是 80 次循环、必须保留 `left running` 的慢启动分支、`proot exited during startup` 快速失败分支存在、tini 带 `-s`。原有断言仍覆盖 `run-as=package` + `username`、无 `tool` 段、无 `cap_*`、绑定走 `_config_host`、不用 `-R` / `-0`、私有 passwd/group、`gosu` 垫片、`bin/proot` 为 ELF 且 0755、脚本权限正确。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许执行。r1–r10 包均已废弃，勿再使用。