# MoviePilot 3.3.1 原生 SPK r13（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r13：套件信息与图标

- 描述改为上游原文：`MoviePilot是新一代智能化个人媒体库管理工具，基于前后端分离设计架构，拥有丰富的插件生态系统。`
- 开发者字段 `maintainer=jXxghp`（这是 INFO 里 Package Center 显示“开发者”的那个字段）。
- 新增 `distributor="Angel Studio"`，Package Center 会把它显示在“发布者”，与开发者分开。
- 图标改由 `assets/package_icon.png`（1024×1024 源图）缩放生成 `PACKAGE_ICON.PNG`（72×72）和 `PACKAGE_ICON_256.PNG`（256×256），替换掉之前程序画的占位图标。

关于“从属套件”里的 Node.js v22 / FFmpeg_8 / Python 3.14：那些是矿神从属套件方案声明的依赖（`install_dep_packages`），因为它的包只带代码、运行时向系统借。**这个原生包自带 Python 3.14.7、nginx、ffmpeg、rclone 的完整 rootfs，不声明任何依赖**——一旦声明，套件中心会先要求安装那几个从属套件，缺一个就拒绝安装。所以这一栏在本包上保持为空是对的。

## 沿用 r12：被中断的迁移自愈

启动前用同一份 rootfs 里的 Python 清掉 `user.db` 里残留的 `_alembic_tmp_*` 表。r10 那次 90 秒超时把后端杀死在 `transferpending` 迁移中间，留下的临时表会让之后每次启动都报 `table _alembic_tmp_transferpending already exists`，后端 exit 3 无限重启、3001 不开、页面永远“正在启动”。真机已验证自愈生效。

## 沿用 r11 / r10 / r9

- 健康窗口 240s（80×3s），超时但不死就保留进程、不再杀；proot 死后快速失败；tini 带 `-s`。
- 宿主路径 `_config_host` 与 guest 的 `CONFIG_DIR=/config` 分离（r9 曾绑到 NAS 自己的 `/config`）。
- `run-as: package`：数字 uid/gid chown、私有 passwd/group、gosu 垫片、proot `-r` + 显式绑定（不用 `-R`、不用 `-0`）。

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative7-3.3.1-13.spk`
2. 卸载旧版再安装（权限模型变过，不建议原地升级）
3. 首次启动跑数据库迁移，**1~2 分钟**内页面一直在“正在启动”是正常的

一键命令（SSH，会自动备份 data 并卸载旧版本）：

```bash
sudo curl -fsSL -o /tmp/install-mp.sh https://raw.githubusercontent.com/weststreetboy/moviepilot-spk-builder/main/install-on-nas.sh && sudo sh /tmp/install-mp.sh
```

## 数据与日志

- 数据：`/var/packages/MoviePilotNative7/home/data`（config、core、media、tmp、nginx 日志）
- 日志：`/var/packages/MoviePilotNative7/var/MoviePilotNative7.log`
- 启停：`synopkg start|stop MoviePilotNative7`

## 校验

GitHub Actions 云端执行 70+ 项字节级校验；本轮新增：INFO 的 `maintainer="jXxghp"`、`distributor="Angel Studio"`、`description_chs` 原文，以及两张图标必须是 PNG 且尺寸分别为 72×72、256×256。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许执行。r1–r12 包均已废弃，勿再使用。