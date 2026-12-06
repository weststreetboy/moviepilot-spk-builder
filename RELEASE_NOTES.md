# MoviePilot 3.3.1 原生 SPK r6（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r6 修复：DSM `/tmp` 为 noexec

r5 安装成功但启动失败，日志：

```
proot error: it seems the current temporary directory (/tmp) is mounted with no execution permission.
proot info: Please set PROOT_TMP_DIR env. variable to an alternate location ...
proot error: execve("/usr/bin/tini"): No such file or directory
proot error: can't chmod '/tmp/proot-4685-xUdQhW': No such file or directory
```

根因：proot 在 guest 路径转换生效**之前**，就要在宿主机 `/tmp` 创建并执行 ptrace 辅助 ELF；DSM 的 `/tmp` 挂载了 `noexec`，初始化即失败，后面的 `tini` 找不到只是连带反应。

r6 修复：

- `prepare_dirs()` 创建 `$ROOT/run/proot-tmp` 并 `chmod 700`
- 启动前 `export PROOT_TMP_DIR="$ROOT/run/proot-tmp"`，该目录位于存储卷，可写且可执行
- 套件 ID 改为 `MoviePilotNative6`，版本 `3.3.1-6`，避免 DSM 缓存 r5 的失败状态

r5/r4 其余合规改造保持不变：

- `conf/privilege` 只有 `run-as: package`，**无 `tool` 段、无 capabilities、无 setuid**
- 静态链接 proot v5.5.0，纯用户态 ptrace 路径转换，不使用 `mount(2)` / `chroot(2)`
- 使用长参数 `--kill-on-exit`（短参数 `-k` 是 `--kernel-release`，会吃掉 `-R`）

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative6-3.3.1-6.spk`
2. DSM 套件中心 → 手动安装 → 选择该 SPK
3. 访问 `http://<NAS>:3000` 初始化管理员
4. 一键命令（SSH，会自动卸载启动失败的 r5）：

```bash
sudo curl -fsSL -o /tmp/install-mp.sh \
  https://raw.githubusercontent.com/weststreetboy/moviepilot-spk-builder/main/install-on-nas.sh
sudo sh /tmp/install-mp.sh
```

## 数据与日志

- 数据：`/var/packages/MoviePilotNative6/home/data`（config、core、media、tmp、nginx 日志）
- 日志：`/var/packages/MoviePilotNative6/var/MoviePilotNative6.log`
- 启停：`synopkg start|stop MoviePilotNative6`

## 校验

GitHub Actions 云端执行 40+ 项字节级校验，包括 `run-as=package`、无 `tool` 段、无 `cap_*`、控制脚本无 `chroot` / 无 ` -k `、正确导出 `PROOT_TMP_DIR` 并创建 scratch 目录、`bin/proot` 为 ELF 且权限 0755、载荷完整、脚本权限正确。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许非特权用户执行。若启动失败请查看上述日志。r1–r5 包均已废弃，勿再使用。
