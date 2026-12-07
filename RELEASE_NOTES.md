# MoviePilot 3.3.1 原生 SPK r12（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r12 修复：被中断的迁移把数据库卡死了

r11 之后页面能打开，但永远停在 MoviePilot 自己的“正在启动 / 正在检测服务连接”，3001 拒绝连接。日志里是这一句：

```
sqlalchemy.exc.OperationalError: (sqlite3.OperationalError)
table _alembic_tmp_transferpending already exists
ERROR:    Application startup failed. Exiting.
WARN exited: moviepilot-backend (exit status 3; not expected)
```

Alembic 的批处理迁移会在 SQLite 里建 `_alembic_tmp_<表名>`、迁完再删。r10 那次 90 秒超时把这个进程杀了，正好停在 `transferpending` 迁移中间，临时表留在 `user.db` 里；之后每次启动都在同一条迁移上撞车，后端 exit 3，supervisord 无限重启，nginx 正常但 3001 永远不开。

r12 在启动前加了一步自愈：同一份 rootfs 里的 `/opt/venv/bin/python` 跑一个小助手，把 `user.db` 里所有 `_alembic_tmp_*` 残留表删掉。这类表只在批迁移进行中存在，删掉正是让被中断的迁移重新执行，真实数据表不受影响。

日志里会出现：

```
heal_db: checking /volume1/@apphome/MoviePilotNative7/data/config/user.db for stale alembic tables
heal_db: dropped 1 stale alembic scratch table(s): ['_alembic_tmp_transferpending']
```

## 沿用 r11：给冷启动 240 秒，不再杀掉正在迁移的进程

健康检查窗口 240s（80×3s）；proot 真死了立刻失败；超时但进程还活着就保留并写 `WARN: backend still warming up after 240s, left running`。tini 带 `-s` 回收子进程。

## 沿用 r10 / r9

- 宿主路径 `_config_host` 与 guest 的 `CONFIG_DIR=/config` 分离，绑定为 `-b "$_config_host:/config"`（r9 曾绑到 NAS 自己的 `/config`）。
- `run-as: package`：`postinst` 用数字 uid/gid chown 数据与 rootfs 可写子树；每次启动生成私有 `passwd`/`group`；rootfs 的 `gosu` 换成 shell 垫片；proot 用 `-r` + 显式绑定，不用 `-R`、不用 `-0`。

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative7-3.3.1-12.spk`
2. 卸载旧版（权限模型变过，不建议原地升级），再安装该 SPK
3. 首次启动跑数据库迁移，**1~2 分钟**内页面一直在“正在启动”是正常的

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
sudo grep -E 'preflight|heal_db|postinst: |Started OK|WARN|ERROR' /var/packages/MoviePilotNative7/var/MoviePilotNative7.log | tail -12
```

## 校验

GitHub Actions 云端执行 65+ 项字节级校验；本轮新增两项：控制脚本必须包含 `heal_db.py` 与 `DROP TABLE IF EXISTS`，且自愈调用必须出现在 `nohup "$PROOT"` 之前。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许执行。r1–r11 包均已废弃，勿再使用。