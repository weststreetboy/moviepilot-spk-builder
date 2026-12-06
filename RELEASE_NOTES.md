# MoviePilot 3.3.1 原生 SPK r5（群晖 DS1821+ / DSM 7）

从官方镜像 `ghcr.io/jxxghp/moviepilot:3.3.1` 提取完整运行时打包的原生套件。

## r5 修复：proot 参数错误

r4 实机安装成功（root 权限拦截已解决），但启动失败。日志：

```
proot error: '/var/packages/MoviePilotNative4/target/rootfs' is not a regular file
```

根因：proot 的短参数 `-k` 是 **--kernel-release**，需要跟一个字符串；它把后面的 `-R` 吃掉了，于是 rootfs 路径被当成要执行的命令。r5 改为长参数 **`--kill-on-exit`**，并新增校验禁止控制脚本出现 ` -k `。

r4 其余合规改造保持不变：

- `conf/privilege` 只有 `run-as: package`，**无 `tool` 段、无 capabilities、无 setuid**
- 静态链接 proot v5.5.0，纯用户态 ptrace 路径转换，不使用 `mount(2)` / `chroot(2)`
- 套件 ID 改为 `MoviePilotNative5`，版本 `3.3.1-5`

## 特点

- **无需 Docker / Container Manager，也无需矿神 Python / Node / FFMpeg 从属套件**
- 自带 Python 3.14.7、nginx、supervisor、ffmpeg、rclone、前端 dist、插件与资源
- Web 端口 3000，API 端口 3001

## 安装

1. 下载 `MoviePilotNative5-3.3.1-5.spk`
2. DSM 套件中心 → 手动安装 → 选择该 SPK
3. 访问 `http://<NAS>:3000` 初始化管理员
4. 一键命令（SSH，会自动卸载启动失败的 r4）：

```bash
sudo curl -fsSL -o /tmp/install-mp.sh \
  https://raw.githubusercontent.com/weststreetboy/moviepilot-spk-builder/main/install-on-nas.sh
sudo sh /tmp/install-mp.sh
```

## 数据与日志

- 数据：`/var/packages/MoviePilotNative5/home/data`（config、core、media、tmp、nginx 日志）
- 日志：`/var/packages/MoviePilotNative5/var/MoviePilotNative5.log`
- 启停：`synopkg start|stop MoviePilotNative5`

## 校验

GitHub Actions 云端执行 40+ 项字节级校验，包括 `run-as=package`、无 `tool` 段、无 `cap_*`、控制脚本无 `chroot` / 无 ` -k `、`bin/proot` 为 ELF 且权限 0755、载荷完整、脚本权限正确。

## 说明

本机无 DS1821+ 真机；proot 依赖 `ptrace`，对自身子进程附加在标准 Linux 内核下允许非特权用户执行。若启动失败请查看上述日志。r1/r2/r3/r4 包均已废弃，勿再使用。
