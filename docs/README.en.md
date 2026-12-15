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

### 2.3 Key Features

- **Background click (Luna)**: enable "后台点击（Luna）" in **Settings → Extensions** (accept the experimental-feature disclaimer on first use), then select the "桌面端-后台点击(需Luna)" controller to run tasks while the game window is unfocused. The default Desktop controller keeps foreground clicking. While enabled, Luna takes over input control of the game window; do not operate the game manually during a task — control is returned after the task stops.
- **Handle watchdog (auto-restart game)**: enable it in **Settings → Extensions** to monitor the game's handle count. When a threshold is reached, the task stops, the game and MaaGF1 restart, and the current task continues automatically. Requires running as administrator.
- **Task folders**: the task list supports folder grouping.
- **Extensions page**: manages experimental features such as background click (Luna) and the handle watchdog. They are disabled by default and require accepting the disclaimer before first use.
- **Renamed executable & icon**: the main program is renamed to `MaaGF1.exe`, with the "丹德莱" icon used for the executable, window title bar and taskbar; the updater remains compatible with the old `MFAAvalonia.exe` name.
- **Tasks & resources**: merged community fix packs, updated task resources and pipelines, and adjusted descriptions of some tasks.

See [CHANGES.md](../CHANGES.md) and [Releases](https://github.com/MaaGF1/MaaGF1/releases) for the full changelog.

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