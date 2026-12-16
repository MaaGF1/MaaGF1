[![English](https://img.shields.io/badge/English-README-blue)](docs/README.en.md) [![Docs_Repo](https://img.shields.io/badge/文档仓库-8CA1AF?logo=readthedocs&logoColor=fff)](https://github.com/MaaGF1/docs) [![Docs_Onlie](https://img.shields.io/badge/在线手册-FFAA00?logo=readthedocs&logoColor=fff)](https://maagf1.github.io/docs/) [![Wiki](https://img.shields.io/badge/Wiki-018EF5?logo=readme&logoColor=fff)](https://github.com/MaaGF1/MaaGF1/wiki)

<p align="center">
  <img src="docs/pic/logo.png" width="200" height="200" alt="LOGO">
</p>
<h1 align="center">MaaGF1 - 少女前线自动化助手</h1>

MaaGF1 是基于 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 的、适用于游戏《少女前线》的自动化工具。

## 一、免责声明

- [免责声明与许可协议](docs/disclaimer.md)

## 二、如何使用

### 2.1 快速上手

1. [下载并运行](https://github.com/MaaGF1/MaaGF1/wiki/Tutorial-Begin-V2)
2. [文档仓库](https://github.com/MaaGF1/docs)
3. [在线手册](https://maagf1.github.io/docs/) 

### 2.2 国际化

1. [国服](https://store.steampowered.com/app/3347970/_/)，及对应的Epic版本
2. [美服](https://store.steampowered.com/app/3887700/_/)，部分功能适用

### 2.3 主要功能与更新亮点（v2.1.2，来自 `dev` 分支）

> `v2.1.2` 来自 `dev` 分支（`main` 分支当前仍为 v2.1.0），以下内容对应 `dev` 分支的更新。

- **后台点击（Luna）**：在 **设置 → 实验性功能** 中开启「后台点击（Luna）」（首次启用需阅读并同意实验性功能免责声明），然后在控制器列表选择「桌面端-后台点击(需Luna)」，即可在后台运行任务而不影响电脑正常使用；默认的 Desktop 控制器仍为前台点击。任务运行时仅在后台独占游戏窗口（不占用系统鼠标、不抢焦点），任务结束或停止后自动恢复；可在设置中关闭「任务运行时独占游戏窗口」。
- **Luna 稳定性**：新增 Luna 健康检查与自动重启（掉线或无响应时自动报警并尝试恢复）；设置页新增「一键回收 Luna / 拿回游戏控制权」按钮，可在异常时立即结束 `luna.exe` 并恢复游戏窗口操作。
- **句柄看护（自动重启游戏）**：在 **设置 → 实验性功能** 中开启后持续监控游戏句柄数，达到阈值时自动停止任务、重启游戏与程序，并在重启后继续当前任务；需要以管理员身份运行。
- **任务文件夹（任务分组）**：任务列表支持按文件夹分组管理，任务更清晰。
- **实验性功能页**：集中管理后台点击（Luna）、变速、句柄看护等实验性功能，默认关闭，首次启用任一功能前需阅读并同意免责声明；首次启用变速还需单独完成 5 秒风险告知并手动输入确认词。
- **程序更名与图标**：主程序更名为 `MaaGF1.exe`，资源管理器文件图标、窗口标题栏与任务栏统一使用“丹德莱”图标；更新流程兼容旧版 `MFAAvalonia.exe`。
- **任务与资源**：合并群友修复包，更新多项任务资源与 pipeline，并修改了部分任务的描述。

完整更新内容见 [CHANGES.md](CHANGES.md) 与 [Releases](https://github.com/MaaGF1/MaaGF1/releases)。

### 2.4 后台点击（Luna）使用教程

1. 确认使用的是带 `-Luna` 后缀的发行包（如 `MaaGF1-GUI-v2.1.2-x86_64-Luna.zip`），包内应包含 `luna.exe`。
2. 打开 **设置 → 实验性功能**，开启「后台点击（Luna）」。首次启用需阅读并同意实验性功能免责声明；开启后程序会自动运行 `luna.exe --daemon`，无需手动运行启动脚本。
3. 在 **控制器类型** 中选择「桌面端-后台点击(需Luna)」。默认的「桌面端(Win32)」仍为前台点击，两者可随时切换。
4. 在 **当前控制器** 中选择《少女前线》窗口并启动任务。游戏窗口可置于后台，也可放到「桌面 2」或其他位置。
5. 若游戏以管理员身份运行，MaaGF1 也需要以管理员身份运行，否则后台点击无法生效。
6. 任务运行期间 MaaGF1 仅后台独占游戏窗口：不占用系统鼠标和键盘，也不抢焦点，可正常使用电脑；任务期间无法点击、移动或缩放游戏窗口，需要手动操作时请先停止任务，停止后会自动恢复。游戏重启后会自动重新连接并恢复后台点击；如 Luna 异常可在设置页点击「一键回收 Luna / 拿回游戏控制权」。

详细说明与常见问题见 [后台点击（Luna）使用指南](https://maagf1.github.io/docs/advanced/后台点击/)。

## 三、其他工具

1. [MaaGF1主页](https://github.com/MaaGF1)
2. [少女前线地图](https://github.com/MaaGF1/maps)
	- [zh-CN](https://maagf1.github.io/maps/)
	- [en-US](https://randomqwerty.github.io/gflmaps/)
3. [MaaFramework Watchdog](https://github.com/MaaGF1/logdog)

## 四、反馈与贡献

- [提交 Issue](https://github.com/MaaGF1/MaaGF1/issues)
- QQ交流群：`720731834`

## 五、致谢

### 5.1 开源项目

1. [MaaFramework](https://github.com/MaaXYZ/MaaFramework)
2. [MFAAvalonia](https://github.com/MaaXYZ/MFAAvalonia)
3. [FMddl-MAAutoGirlsFrontLine](https://github.com/Fufu-OuO/FMddl-MAAutoGirlsFrontLine)

### 5.2 贡献者墙

感谢所有参与开发、测试的贡献者和用户。

特别感谢 **MaaGF1 开发交流群** 的各位群友：没有他们的反馈、测试与分享，就不会有这个版本。

[![Contributors](https://contrib.rocks/image?repo=MaaGF1/MaaGF1&show_noncode=true)](https://github.com/MaaGF1/MaaGF1/graphs/contributors)