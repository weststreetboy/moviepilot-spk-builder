# MoviePilot 3.3.1 原生 SPK r14（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r14：配置目录可以指向套件版的老目录

新增 `settings.conf` 里的 `MP_CONFIG_ROOT`：把 guest 的 `/config` 直接挂到别的 MoviePilot 套件已有目录上。DS1821+ 上就是：

```
/var/packages/MoviePilot/target/config
```

这个目录里本来就有 `user.db`、`plugins/`、`plugins/AutoBackup/*.zip`，所以**账号、插件配置、四个备份包全部原地复用，一个字节都不用拷**。

行为细节：

- `postinst` 只在这个目录**真实存在**时才写进 `settings.conf`；不存在就按老样子用 `data/config`，不会去凭空造一个 `/var/packages/MoviePilot/target/config`。
- `start-stop-status` 启动时再确认一次：目录没了（比如老套件被卸载）就退回 `data/config` 并写一行 `WARN: MP_CONFIG_ROOT=... not found, falling back to ...`，不会把数据写进一个空壳目录还装作没事。
- `postinst` 的 chown 列表加上了配置目录本身——它在我们的数据目录之外，原来属主是 `MoviePilot`。

**代价必须说清楚**：

1. 这个目录属于老套件，`synopkg uninstall MoviePilot` 会连同四个备份包一起删掉。想长期留着，先 `cp` 到共享文件夹。
2. 装完后该目录的属主会被改成 `MoviePilotNative7`，老套件再启动会因为写不了自己的 `user.db` 而异常，两边只能留一个在跑。
3. 老套件插件里那些依赖矿神 Node.js / 系统 Python 的，在原生包里加载不了（原生包用自带 Python 3.14）。

## 沿用 r13：套件信息与图标

描述用上游原文，`maintainer=jXxghp`（开发者），`distributor=Angel Studio`（发布者），图标由 `assets/package_icon.png` 生成 72×72 与 256×256。

## 沿用 r12 / r11 / r10 / r9

- 启动前清掉 `user.db` 里残留的 `_alembic_tmp_*` 表（r10 超时杀进程的遗留）。
- 健康窗口 240s、超时不杀、proot 死了快速失败、tini 带 `-s`。
- 宿主路径与 guest 路径分离（`_config_host` / `CONFIG_DIR=/config`）。
- `run-as: package`：数字 uid/gid chown、私有 passwd/group、gosu 垫片、proot `-r` + 显式绑定。

## 安装

```bash
sudo curl -fsSL -o /tmp/install-mp.sh https://raw.githubusercontent.com/weststreetboy/moviepilot-spk-builder/main/install-on-nas.sh && sudo sh /tmp/install-mp.sh
```

装完看这两行确认走的是老目录：

```bash
sudo grep -E 'postinst: config root|preflight: host-config' /var/packages/MoviePilotNative7/var/MoviePilotNative7.log | tail -3
```

## 校验

GitHub Actions 云端 70+ 项断言；本轮新增：`postinst` 必须包含 `LEGACY_CONFIG=/var/packages/MoviePilot/target/config` 与 `MP_CONFIG_ROOT` 写入、控制脚本必须带 `MP_CONFIG_ROOT` 判断和 `falling back` 回退、`_dirs` 必须包含 `$CONFIG_DIR`。

## 说明

r1–r13 包均已废弃。proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许执行。