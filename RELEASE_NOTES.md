# MoviePilot 3.3.1 原生 SPK r15（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r15：Web 端口从 3000 改成 13000

r14 在真机上装不进去，卡在 `prepare_install`：

```json
"error":{"code":283,"description":"package port conflicts with others","port":3000}
```

原因是另一套 DSM 套件版 MoviePilot（id `MoviePilot`，3.1.5，矿神源）还装着——只是停了——它在 INFO 里声明了 3000，DSM 就认为端口被占。要腾出 3000 只能卸载它，代价是 `/volume6/@appstore/MoviePilot` 连同配置一起被删。

r15 换成绕开：**只动 Web 端口，不动数据目录**。

- `INFO` 里 `adminport="13000"`，套件中心不会再有端口冲突。
- 上游 `docker/nginx.template.conf` 是 `listen ${NGINX_PORT}`，由 `entrypoint.sh` 用 `envsubst` 渲染。r15 两头都做了：构建时直接把模板里的 `${NGINX_PORT}` 烤成 `13000`，运行时不依赖渲染结果；同时 `export NGINX_PORT="$WEB_PORT"` 保持变量一致。`listen [::]` 那行也随之改。
- `postinst` 会把 `settings.conf` 里的 `WEB_PORT=` 强制改成 13000——r14 写过的文件里是 3000，而 `load_settings` 是先设默认值再 source 这个文件，不覆盖就会被旧值顶回去。
- API 端口仍是 3001。它是 `nginx → 127.0.0.1:$PORT` 的内部端口，只有本机能到，不影响使用。

**代价**：

1. 老套件必须保持**停用**。不是端口 3000 的问题了，而是它的 3001 会和我们的撞；更关键的是两边指向同一个 `user.db`，同时跑等于两个进程同写一个 SQLite 库，必坏。
2. 访问地址变成 `http://<NAS>:13000`，套件中心"打开"按钮已经按 13000 配好。

## 沿用 r14：配置目录指向套件版老目录

`settings.conf` 里的 `MP_CONFIG_ROOT` 把 guest 的 `/config` 直接挂到：

```
/var/packages/MoviePilot/target/config
```

里面本来就有 `user.db`、`plugins/`、`plugins/AutoBackup/*.zip`，账号、插件配置、备份包全部原地复用。目录不存在时 `postinst` 不写这一行，`start-stop-status` 启动时也会退回 `data/config` 并写 `WARN: ... falling back to ...`。

## 沿用 r13：套件信息与图标

描述用上游原文，`maintainer=jXxghp`（开发者），`distributor=Angel Studio`（发布者），图标由 `assets/package_icon.png` 生成 72×72 与 256×256。

## 沿用 r12 / r11 / r10 / r9

- 启动前清掉 `user.db` 里残留的 `_alembic_tmp_*` 表。
- 健康窗口 240s、超时不杀、proot 死了快速失败、tini 带 `-s`。
- 宿主路径与 guest 路径分离（`_config_host` / `CONFIG_DIR=/config`）。
- `run-as: package`：数字 uid/gid chown、私有 passwd/group、gosu 垫片、proot `-r` + 显式绑定。

## 安装

```bash
sudo curl -fsSL -o /tmp/install-mp.sh https://raw.githubusercontent.com/weststreetboy/moviepilot-spk-builder/main/install-on-nas.sh && sudo sh /tmp/install-mp.sh
```

装完看这两行，确认端口和配置目录都对：

```bash
sudo grep -E 'WEB_PORT|postinst: config root|preflight: host-config|Started OK' /var/packages/MoviePilotNative7/var/MoviePilotNative7.log | tail -5
```

期望 `Started OK. Web: http://<NAS>:13000`，并且 `postinst: WEB_PORT=13000 in ...` 出现。

## 校验

GitHub Actions 云端 70+ 项断言；本轮新增：`INFO adminport="13000"` 且不再出现 `adminport="3000"`、控制脚本必须写 `export NGINX_PORT="$WEB_PORT"` 且默认 `WEB_PORT="13000"`、不得残留 `export NGINX_PORT=3000`、`postinst` 必须包含 `WEB_PORT="13000"` 与 `sed -i 's/^WEB_PORT=.*/WEB_PORT="13000"/'`，并直接解包 `package.tgz` 断言镜像里的 `nginx.template.conf` 确实是 `listen ${NGINX_PORT}`、`entrypoint.sh` 确实读 `NGINX_PORT`——端口真能挪走才算通过。

## 说明

r1–r14 包均已废弃。proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许执行。