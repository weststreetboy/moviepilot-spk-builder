# MoviePilot 3.3.3 原生 SPK r1（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.3` 提取完整运行时打包的原生套件，是 3.3.2-22 的原地升级：包 id 仍是 `MoviePilot`，数据、插件、配置全部保留。

## r1：上游升到 3.3.3

打包层一行没动（proot 私有 rootfs、run-as package、13010/adminport、启停与 preupgrade/postupgrade 全部继承 r22），只换了上游镜像并重打。上游 3.3.3 的改动：

- **群晖 Chat 通知**：连接配置新增「查看详情」链接开关，默认开启；关掉后消息里不再附带跳转链接，避免群晖生成链接预览。
- **音乐设置**：高级设置补齐「关闭音乐后保留站点访问」，关掉音乐功能后仍可按需保留音乐站点签到和账号状态刷新。
- **通知失败提示**：保留私聊投递失败的具体原因，合并重复的定时任务结果投递失败提示，不再把通知发送失败误报成任务执行异常。
- **AI 助手**：修复选择按钮失效、重复点击、助手未就绪时额外弹「回调数据格式错误」。
- **识别与订阅**：不再缓存年份不符的 TMDB 回退识别结果；无年份续集不再因跨来源首播年份差异被误排除，有效别名匹配保留。
- **热门/共享订阅**：图片地址正确套用 TMDB 自定义图片域名。
- **Emby 剧集查询**：按配置用户查询可见剧集，修掉多个媒体库同名剧集查询失败。
- **性能与内存**：站点刷新与订阅候选复用未变化的种子缓存快照；线程池空闲释放分配器线程缓存，AI 对话缓存加了会话数与内存预算上限；替换有已知漏洞的 JSON 序列化依赖，SDK 与插件导入保持兼容。

安装：套件中心手动安装 `MoviePilot-3.3.3-1.spk` 直接覆盖升级，装完访问 `http://192.168.50.4:13010`。

## 3.3.2 r22：Web 端口从 13000 挪到 13010

（3.3.2 归档说明，端口约定沿用）

r21 被套件中心拒了：`此套件所需的 13000 端口已用于另一个服务，或是已被系统保留`。当时 MoviePilot 已经是 `non_installed`（`synopkg status` 返回 `No such package`），13000 上也没有任何进程。查了全部 17 个套件的 INFO，没有一个声明 13000（TrackFerry 18561、crabapple-panel 13800、MyTVAdmin 28800、resiliosync 28888……），说明 13000 在 DSM 的保留范围内，停进程之类的办法无效。

所以这一版把 Web 端口整体移到 **13010**：

- `INFO` 的 `adminport="13010"`，套件中心会显示 `URL: http://<NAS>:13010`。
- nginx 模板烘焙、`settings.conf` 的 `WEB_PORT`、启停脚本的健康检查全部跟着变；`/api` 仍然是 `127.0.0.1:3001`，对外不可见。
- 你机器上如果还有旧的 `settings.conf` 写着 `WEB_PORT="13000"`，`postinst` 会把它改成 13010，不会出现“配置把端口顶回去”。

装完访问 `http://192.168.50.4:13010`。**13000 从此不再使用**，之前收藏的地址要换掉。
## r21：上游升到 3.3.2，并把 adminport 加回来

上游 3.3.2 的更新都在应用层：消息渠道统一入口、按消息类型/对象/群组细分通知规则、渠道审批与按渠道自动下载、音乐功能总开关、整理队列「全部停止」、115 分片断点续传、AMLL 逐词歌词、壁纸轮换，以及网页端流式对话的话题修复。运行层（proot、绑定、启停脚本）一行没动，r20 的三处修复原样继承。

这一版还补了 r16 当初被 DSM 逼着去掉的东西：`INFO` 里重新声明 `adminport="13000"`。没有它，套件中心详情页不显示 URL 行、也没有「打开」按钮——OpenList 那行 `http://192.168.50.4:5244` 就是它的 adminport 带来的。

r15 当年报 `error 283 package port conflicts with others, port: 13000` 不是幽灵端口：当时机器上装的正是 r14，它的 nginx 正在 13000 上监听着，DSM 在 `prepare_install` 阶段看到了占用。所以正确装法是**先停再装**：

```bash
sudo synopkg stop MoviePilot && sudo synopkg install /path/MoviePilot-3.3.2-21.spk && sudo synopkg start MoviePilot
```

停掉之后端口空出来，检查无话可说；装完 `URL` 行出现，指向 `http://<NAS>:13000`。要是你跳过 stop 直接装又撞上 283，就是这个原因，不是包坏了。
## r20：清端口、把宿主机卷带进 guest、补运行期目录归属

r19 装上去能起来，但真机暴露三个问题，全部在这一版修掉：

- **僵尸实例占着 3001**。`stop` 只杀了 pidfile 里那个 proot 父进程，里面的 tini/supervisord/nginx/backend 被孤儿化。其中一个 proot 子进程在 `ps` 里显示为纯 `MoviePilot`、cmdline 里根本没有 rootfs 路径，所以按路径扫不到它——它一直占着 3001，新后端每次启动都 `[Errno 98] bind 3001 failed`，supervisord 每 72 秒重拉一次，浏览器始终连到这个半死的旧后端，`/api/v1/login/initialization` 永远 500。现在 `stop`/`start` 同时看 13000 和 3001，并用 `/proc/<pid>/exe` 反查进程归属，属于本套件的才杀；别人的进程只报错不杀。`stop` 会等到端口真正释放才返回。
- **宿主机绝对路径在 guest 里不存在**。日志里 `启动本地目录监控失败: /volume7/media5`，因为之前只绑了 `/media`。现在把 `/volume1`…`/volume12`、`/volumeUSB1/2` 按同路径绑进 proot，配置里写的路径直接生效。
- **升级后运行期目录归属不对**。原地升级换了套件账号，`.browser`、`cache`、`logs`、`plugins` 这些运行期才长出来的目录还归旧 uid，entrypoint 报 `CloakBrowser 缓存目录不可读写`。`postinst` 在递归 chown 之后再单独补一遍这些目录，一个坏目录不会拖垮整棵树。
## r19：补 preupgrade / postupgrade，升级才被 DSM 接受

r18 装不上，DSM 直接拒绝：

```json
{"code":261,"description":"package does not have preupgrade / postupgrade script","stage":"prepare_install"}
```

因为包 ID 和老套件相同，DSM 走的是**升级**流程，而升级流程要求 SPK 必须带这两个钩子（r9 之后一直是独立包 ID，走的是全新安装，所以从没触发过）。

修法：

- `scripts/preupgrade`：升级前把可能还活着的旧进程停掉，别无他事。
- `scripts/postupgrade`：升级流程里顶替 `postinst` 的那一步，内容与 `postinst` 完全相同（建目录、重建 `target/config` 软链、chown、写 `settings.conf`、强制 `WEB_PORT=13000`）。

校验里加了两条断言：`preupgrade` 必须含 `kill -TERM`，`postupgrade` 必须含 `postinst: relinked` 与 `MP_CONFIG_ROOT`，防止以后有人只改一个。
## r18：包 ID 改回 MoviePilot，对老套件是原地升级

从 r9 起包 ID 一直是 `MoviePilotNative7`（为了避开老套件）。现在改回 `MoviePilot`：

- 套件中心只有一个 MoviePilot，装 r18 就是对 3.1.5 的**原地升级**，不是新增一个包。
- 升级时 DSM 会整体替换 `target/`（程序文件），但 `<卷>/@appdata/MoviePilot/config` 是数据目录，DSM 保留不动——`user.db`、`plugins/`、`plugins/AutoBackup/*.zip` 都在里面。
- 老套件原来靠 `target/config -> @appdata/MoviePilot/config` 这个软链访问数据，升级会把软链连 `target/` 一起换掉。所以 `postinst` 会重建这个软链；`load_settings` 还会直接用 `appdata_config` 从 `target` 的真实路径推算出 `<卷>/@appdata/MoviePilot/config`，软链晚到一步也不会用错目录。
- 服务账号也变成 `MoviePilot`，跟老套件是同一个账号，老文件本来就属于它，r17 那个 chown 兜底不再是关键路径。
- Web 仍是 13000，INFO 仍不声明 adminport。

**代价**：

1. 升级会覆盖程序文件，回退只能用矿神源重装 3.1.5，`@appdata` 里的数据还在。
2. 老套件的从属套件（Node.js v22 / FFmpeg_8 / Python 3.14）会留着，但不再被使用。
3. 升级前建议先把配置目录复制一份，别只依赖昨晚那个 573 MB 的 tar。
## r17：postinst 先把老配置目录接管下来

r17 装机时 `postinst` 的 chown 落在了我们自己刚建的 `data/config` 上——首次安装时 `settings.conf` 还不存在，`load_settings` 里 `MP_CONFIG_ROOT` 是空的，于是老目录 `/volume6/@appdata/MoviePilot/config` 仍属于 `MoviePilot` 账号，服务启动后：

```
chown: changing ownership of '/config/agent/...': Operation not permitted
mkdir: cannot create directory '/config/.browser': Permission denied
[ERROR] → 无法创建 CloakBrowser 缓存目录：/config/.browser/cloakbrowser
ERROR: proot exited during startup
```

修法：`postinst` 的 `main()` 在 `load_settings` 之后立刻判断 `LEGACY_CONFIG` 是否存在，存在就把 `CONFIG_DIR` 指过去，然后再 mkdir/chown，接管就发生在启动之前。

已经装了 r16 的机器不必重装，root 手动接管一次即可（属主换成服务账号 uid/gid，`postinst` 里用的就是这个）：

```bash
sudo chown -R $(stat -c '%u:%g' /volume6/@apphome/MoviePilotNative7) /volume6/@appdata/MoviePilot/config && sudo synopkg start MoviePilotNative7
```
## r16：去掉 adminport 声明，Web 仍然在 13000

r14 卡在 3000，r15 把端口改成 13000 之后又卡在 13000：

```json
{"code":283,"description":"package port conflicts with others","port":13000}
```

但 NAS 上查过了：`/var/packages/*/INFO` 里没有任何套件声明 13000，`netstat -ltnp` 也没有进程监听 13000；而 3000 那次确实有真进程在听（`0.0.0.0:3000 python3`，老套件的后端）。也就是说 DSM 的这个端口检查不是"换一个没人用的号码"能过关的。

r17 干脆**不声明端口**：INFO 里的 `adminport` 整行删掉，检查没有可比对的值，安装不再卡在 `prepare_install`。

- nginx 仍监听 13000，靠的是两处硬保证：构建时把 `docker/nginx.template.conf` 里的 `listen ${NGINX_PORT}` 直接写成 `listen 13000`，运行时再 `export NGINX_PORT="$WEB_PORT"`。`listen [::]` 那行一起改。
- `postinst` 会把 `settings.conf` 里的 `WEB_PORT=` 强制改成 13000（r14 写的文件里是 3000，`load_settings` 是设完默认值才 source，旧值会顶回来）。
- API 端口仍是 3001，`nginx → 127.0.0.1:$PORT`，只有本机可达。

**代价**：

1. 套件中心不再有"打开"按钮，直接访问 `http://<NAS>:13000`。
2. 老套件必须保持**停用**。它现在其实还在跑（3000 上那个 `python3`），必须停——它的 3001 会和我们的撞，而且两边指向同一个 `user.db`，同时跑就是两个进程同写一个 SQLite 库。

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

装完确认启动正常：

```bash
sudo grep -E 'Started OK|port occupied|still hold ports' /volume6/@appdata/MoviePilot/MoviePilot.log | tail -5 && sudo curl -s http://127.0.0.1:3001/health/ready
```

期望看到 `Started OK. Web: http://<NAS>:13000`，`/health/ready` 返回 `{"status":"ok"}`。

## 校验

GitHub Actions 云端 70+ 项断言；本轮新增：`INFO adminport="13000"` 且不再出现 `adminport="3000"`、控制脚本必须写 `export NGINX_PORT="$WEB_PORT"` 且默认 `WEB_PORT="13000"`、不得残留 `export NGINX_PORT=3000`、`postinst` 必须包含 `WEB_PORT="13000"` 与 `sed -i 's/^WEB_PORT=.*/WEB_PORT="13000"/'`，并直接解包 `package.tgz` 断言镜像里的 `nginx.template.conf` 确实是 `listen ${NGINX_PORT}`、`entrypoint.sh` 确实读 `NGINX_PORT`——端口真能挪走才算通过。

## 说明

r1–r14 包均已废弃。proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许执行。