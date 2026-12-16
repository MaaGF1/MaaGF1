[![Docs](https://img.shields.io/badge/User%20Manual-8CA1AF?logo=readthedocs&logoColor=fff)](https://github.com/MaaGF1/docs) [![Wiki](https://img.shields.io/badge/Wiki-018EF5?logo=readme&logoColor=fff)](https://github.com/MaaGF1/MaaGF1/wiki)

<p align="center">
  <img src="pic/logo.png" width="200" height="200" alt="LOGO">
</p>
<h1 align="center">MaaGF1 - Girls' Frontline Automation Assistant</h1>

MaaGF1 is an automation tool for the game "Girls' Frontline" based on [MaaFramework](https://github.com/MaaXYZ/MaaFramework).

## 1. Disclaimer

- [Disclaimer and License Agreement](disclaimer.en.md)

## 2. How to Use

### 2.1 Quick Start

1. [Download and Run](https://github.com/MaaGF1/MaaGF1/wiki/Tutorial-Begin-V2)
2. [User Manual](https://github.com/MaaGF1/docs)

### 2.2 Internationalization

1. [CN Server](https://store.steampowered.com/app/3347970/_/) and its corresponding Epic version
2. [US Server](https://store.steampowered.com/app/3887700/_/), partial functionality available

### 2.3 Key Features (v2.1.2, from the `dev` branch)

> `v2.1.2` comes from the `dev` branch (`main` is still at v2.1.0). The features below correspond to the `dev` branch update.

- **Background click (Luna)**: enable "后台点击（Luna）" in **Settings → Experimental Features** (accept the experimental-feature disclaimer on first use), then select the "桌面端-后台点击(需Luna)" controller to run tasks in the background without affecting normal computer use. The default Desktop controller keeps foreground clicking. During a task MaaGF1 only exclusively locks the game window in the background (no system mouse capture, no focus stealing) and restores it automatically when the task ends or stops; the option "任务运行时独占游戏窗口" can be disabled in settings.
- **Luna stability**: added a Luna health check with automatic restart (logs an alarm and tries to recover when Luna drops or stops responding), plus a one-click "一键回收 Luna / 拿回游戏控制权" button in settings to immediately stop `luna.exe` and restore game window control.
- **Handle watchdog (auto-restart game)**: enable it in **Settings → Experimental Features** to monitor the game's handle count. When a threshold is reached, the task stops, the game and MaaGF1 restart, and the current task continues automatically. Requires running as administrator.
- **Task folders**: the task list supports folder grouping.
- **Experimental features page**: manages background click (Luna), speedhack and the handle watchdog. They are disabled by default and require accepting the disclaimer before first use; enabling speedhack for the first time additionally requires a separate 5-second risk notice and typing a confirmation phrase.
- **Renamed executable & icon**: the main program is renamed to `MaaGF1.exe`, with the "丹德莱" icon used for the executable, window title bar and taskbar; the updater remains compatible with the old `MFAAvalonia.exe` name.
- **Tasks & resources**: merged community fix packs, updated task resources and pipelines, and adjusted descriptions of some tasks.

See [CHANGES.md](../CHANGES.md) and [Releases](https://github.com/MaaGF1/MaaGF1/releases) for the full changelog.

### 2.4 Background Click (Luna) Tutorial

1. Make sure you are using a `-Luna` release package (e.g. `MaaGF1-GUI-v2.1.2-x86_64-Luna.zip`); it contains `luna.exe`.
2. Open **Settings → Experimental Features** and enable "后台点击（Luna）". Accept the experimental-feature disclaimer on first use; the program then starts `luna.exe --daemon` automatically, with no manual script required.
3. Select "桌面端-后台点击(需Luna)" in **Controller type**. The default "桌面端(Win32)" controller keeps foreground clicking; you can switch between them at any time.
4. Select the Girls' Frontline window in **Current controller** and start the task. The game window can stay in the background or be moved to another desktop.
5. If the game runs as administrator, run MaaGF1 as administrator too; otherwise background clicking will not work.
6. While a task is running, MaaGF1 only exclusively locks the game window in the background: it does not capture the system mouse/keyboard or steal focus, so you can keep using your computer. Clicking, moving or resizing the game window is ignored during a task; stop the task first if you need to operate it manually, and control is restored automatically. Luna reconnects and restores background clicking after the game restarts; if Luna misbehaves, click "一键回收 Luna / 拿回游戏控制权" on the settings page.

See the [Background Click (Luna) Guide](https://maagf1.github.io/docs/advanced/后台点击/) (Chinese) for details and FAQ.

## 3. Other Tools

1. [MaaGF1 Org](https://github.com/MaaGF1)
2. [GFL Maps](https://github.com/MaaGF1/maps)
	- [zh-CN](https://maagf1.github.io/maps/)
	- [en-US](https://randomqwerty.github.io/gflmaps/)
3. [MaaFramework Watchdog](https://github.com/MaaGF1/logdog)

## 4. Feedback & Contributions

- [Submit Issues](https://github.com/MaaGF1/MaaGF1/issues)
- QQ Group: `720731834`

## 5. Acknowledgments

### 5.1 Open Source Projects

1. [MaaFramework](https://github.com/MaaXYZ/MaaFramework)
2. [MFAAvalonia](https://github.com/MaaXYZ/MFAAvalonia)
3. [FMddl-MAAutoGirlsFrontLine](https://github.com/Fufu-OuO/FMddl-MAAutoGirlsFrontLine)

### 5.2 Contributors

Thanks to all contributors and users who participated in development and testing.

[![Contributors](https://contrib.rocks/image?repo=MaaGF1/MaaGF1&show_noncode=true)](https://github.com/MaaGF1/MaaGF1/graphs/contributors)