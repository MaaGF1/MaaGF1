#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MAA 安全版变速脚本：同一游戏进程只注入一次 DLL，异常时优先复用已有管道。

自动模式：
    读取 speedog.conf，从文件末尾开始监控 MAA 的 maa.log。
    仅响应 MAA 实际进入/完成 pipeline 节点的日志，不会响应启动时
    对全部节点定义的解析日志。

手动模式：
    使用命令 s / r / i / q 随时设置、重置和查看游戏速度。

运行中可用 m 在自动模式和手动模式之间切换。

安全策略：
    1. 同一 PID + 进程创建时间只允许注入一次 DLL。
    2. 管道异常时优先重连已有管道。
    3. 只有检测到新的游戏进程时才重新注入。
    4. 新进程注入之间有冷却时间。
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Set, Tuple


for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

SCRIPT_DIR = Path(__file__).resolve().parent
# PyInstaller onefile 解包后 __file__ 在临时目录，而外部配置/日志应放在 exe 旁边。
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else SCRIPT_DIR
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", SCRIPT_DIR))
VENDOR_DIR = SCRIPT_DIR / "_vendor"
PYWIN32_DIR = VENDOR_DIR / "pywin32_system32"
STATUS_PREFIX = "@@MAAEXT@@"
DEFAULT_PROCESS_NAME = "GrilsFrontLine.exe"
DEFAULT_PROCESS_ARCH = "x64"
DEFAULT_MANUAL_SPEED = 10.0


def _ensure_vendor_paths() -> None:
    """仅当便携 Python 自带依赖缺失时，才启用 _vendor 回退。"""
    for candidate in (VENDOR_DIR, PYWIN32_DIR):
        if candidate.is_dir():
            candidate_text = str(candidate)
            if candidate_text not in sys.path:
                sys.path.insert(0, candidate_text)
    if PYWIN32_DIR.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(PYWIN32_DIR))
        except OSError:
            pass


def _import_xspeedhack():
    """导入 xspeedhack；若本机未安装，则尝试从 speedog 的 _internal 目录导入。"""
    try:
        import xspeedhack  # type: ignore
        return xspeedhack
    except ModuleNotFoundError:
        candidates = [BUNDLE_DIR, SCRIPT_DIR, SCRIPT_DIR.parent]
        try:
            candidates.append(
                SCRIPT_DIR.parents[3] / "speedog-win-x86_64" / "_internal"
            )
        except IndexError:
            pass
        for candidate in candidates:
            try:
                if (candidate / "xspeedhack" / "__init__.py").is_file():
                    sys.path.insert(0, str(candidate))
                    import xspeedhack  # type: ignore

                    return xspeedhack
            except IndexError:
                continue
        raise


try:
    import psutil
    import win32file
    xsh = _import_xspeedhack()
except ModuleNotFoundError:
    # 便携 Python 自带 site-packages 优先；只有缺包时才回退到 _vendor，
    # 避免同名的 psutil/pywin32/xspeedhack 在两套目录之间混用。
    _ensure_vendor_paths()
    try:
        import importlib
        psutil = importlib.import_module("psutil")
        win32file = importlib.import_module("win32file")
        xsh = importlib.import_module("xspeedhack")
    except ModuleNotFoundError as exc:
        print(f"缺少依赖: {exc.name}")
        print("请先安装依赖: python -m pip install psutil pywin32 xspeedhack")
        raise SystemExit(1)


NODE_START_PATTERN = re.compile(
    r"\[pipeline_data\.name=(.*?)\]\s*\|\s*enter", re.IGNORECASE
)
NODE_COMPLETE_PATTERN = re.compile(
    r"\[pipeline_data\.name=(.*?)\]\s*\|\s*complete", re.IGNORECASE
)
NODE_GENERAL_PATTERN = re.compile(
    r"(?:node_name|pipeline_data\.name)=(.*?)(?:\]|\s|$)", re.IGNORECASE
)
NODE_PATTERNS = (
    NODE_START_PATTERN,
    NODE_COMPLETE_PATTERN,
    NODE_GENERAL_PATTERN,
)


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1].strip()
    return value


def _resolve_path(value: str, base_dir: Path) -> Optional[Path]:
    value = _unquote(value)
    if not value:
        return None

    path = Path(os.path.expandvars(os.path.expanduser(value)))
    if not path.is_absolute():
        path = base_dir / path
    return path.resolve()


def extract_node_name(line: str) -> Optional[str]:
    """从 MAA 日志行中提取实际运行的节点名。"""
    line = line.strip()
    if not line:
        return None

    lower_line = line.lower()
    if "pipeline_data.name" not in lower_line and "node_name" not in lower_line:
        return None

    for pattern in NODE_PATTERNS:
        match = pattern.search(line)
        if match:
            try:
                node_name = match.group(1).strip()
            except IndexError:
                continue
            if node_name:
                return node_name
    return None


@dataclass
class SpeedogConfig:
    process_name: str = DEFAULT_PROCESS_NAME
    process_arch: str = DEFAULT_PROCESS_ARCH
    log_file_path: Optional[Path] = None
    monitor_interval: float = 1.0
    speed_rules: Dict[str, float] = field(default_factory=dict)


def load_speedog_config(config_path: Path) -> Optional[SpeedogConfig]:
    """按原 speedog.conf 格式读取配置。"""
    if not config_path.is_file():
        return None

    config = SpeedogConfig()
    current_section = ""

    try:
        with config_path.open("r", encoding="utf-8-sig") as file:
            for line_num, raw_line in enumerate(file, 1):
                line = raw_line.strip()
                if not line or line.startswith("#") or line.startswith(";"):
                    continue

                if line.startswith("[") and line.endswith("]"):
                    current_section = line[1:-1].strip().lower()
                    continue

                if "=" not in line:
                    continue

                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                key_lower = key.lower()

                if current_section == "game":
                    if key_lower == "process_name":
                        config.process_name = value
                    elif key_lower == "process_arch":
                        config.process_arch = value.lower()

                elif current_section == "monitoring":
                    if key_lower == "log_file_path":
                        config.log_file_path = _resolve_path(value, config_path.parent)
                    elif key_lower == "monitor_interval":
                        try:
                            interval = float(value)
                            config.monitor_interval = interval if interval > 0 else 1.0
                        except ValueError:
                            print(f"警告: 第 {line_num} 行 Monitor_Interval 不是有效数字，已使用 1.0")

                elif current_section == "nodes":
                    raw_value = value
                    if raw_value.startswith("{") and raw_value.endswith("}"):
                        raw_value = raw_value[1:-1]
                    parts = [part.strip() for part in raw_value.split(",", 1)]
                    if len(parts) < 2:
                        print(f"警告: 第 {line_num} 行节点规则格式错误，已忽略")
                        continue
                    try:
                        speed = float(parts[1])
                    except ValueError:
                        print(f"警告: 第 {line_num} 行节点倍速不是有效数字，已忽略")
                        continue
                    if speed <= 0:
                        print(f"警告: 第 {line_num} 行节点倍速必须大于 0，已忽略")
                        continue
                    config.speed_rules[parts[0]] = speed

    except Exception as exc:
        logging.error("读取配置文件失败: %s", exc)
        return None

    return config


class ManagedSpeedHackClient(xsh.Client):
    """xspeedhack 客户端包装：构造时不会自动注入 DLL。"""

    def __init__(self, pid: int, arch: str):
        self.pid = pid
        self.arch = arch
        self.pipe = None

    def close_pipe(self) -> None:
        if self.pipe is not None:
            try:
                win32file.CloseHandle(self.pipe)
            except Exception:
                pass
            self.pipe = None

    def connect_pipe(self) -> None:
        self.close_pipe()
        self.pipe = self._connect_pipe()

    def inject_dll_once(self) -> None:
        self.inject_dll(self.pid)


class GameSpeedController:
    """安全版 xspeedhack 控制器。

    规则：
    1. 同一个游戏进程身份（PID + 进程创建时间）只注入一次 DLL。
    2. 连接异常时优先复用游戏内已有的命名管道。
    3. 只有检测到新的游戏进程时才允许重新注入。
    4. 注入之间有冷却时间，避免进程反复重启时连续注入。
    """

    def __init__(
        self,
        process_name: str,
        arch: str,
        injection_cooldown: float = 10.0,
        pipe_connect_retries: int = 2,
        pipe_retry_delay: float = 0.3,
        injection_wait: float = 1.0,
    ):
        self.process_name = process_name
        self.arch = arch
        self.client: Optional[ManagedSpeedHackClient] = None
        self.current_speed = 1.0
        self._speed_identity = None
        self.is_connected = False
        self.injection_cooldown = max(0.0, float(injection_cooldown))
        self.pipe_connect_retries = max(1, int(pipe_connect_retries))
        self.pipe_retry_delay = max(0.0, float(pipe_retry_delay))
        self.injection_wait = max(0.0, float(injection_wait))
        self._lock = threading.RLock()
        self._client_identity: Optional[Tuple[int, float]] = None
        self._dll_ready_identities: Set[Tuple[int, float]] = set()
        self._inject_attempted_identities: Set[Tuple[int, float]] = set()
        self._last_injection_monotonic = 0.0

    def find_process_identity(self) -> Optional[Tuple[int, float]]:
        """返回 (PID, 进程创建时间)，用于避免 PID 被系统复用后误判。"""
        for proc in psutil.process_iter(["pid", "name", "create_time"]):
            try:
                name = proc.info.get("name")
                if name and name.lower() == self.process_name.lower():
                    return int(proc.info["pid"]), float(proc.info.get("create_time") or 0.0)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return None

    def find_process_pid(self) -> Optional[int]:
        identity = self.find_process_identity()
        return identity[0] if identity else None

    def is_process_running(self) -> bool:
        return self.find_process_identity() is not None

    def _close_client(self) -> None:
        if self.client is not None:
            self.client.close_pipe()
        self.client = None
        self._client_identity = None
        self.is_connected = False

    def _create_client(self, identity: Tuple[int, float]) -> None:
        pid, _ = identity
        self._close_client()
        self.client = ManagedSpeedHackClient(pid, self.arch)
        self._client_identity = identity

    def _try_existing_pipe(
        self,
        identity: Tuple[int, float],
        reason: str,
    ) -> bool:
        """优先连接游戏进程内已经存在的 speedhack 管道，不执行注入。"""
        pid, _ = identity
        if self.client is None or self._client_identity != identity:
            self._create_client(identity)

        if self.client is None:
            return False

        last_error = None
        for attempt in range(1, self.pipe_connect_retries + 1):
            try:
                self.client.connect_pipe()
                self.is_connected = True
                self._dll_ready_identities.add(identity)
                message = (
                    f"[变速] 复用已有管道成功 PID={pid} "
                    f"({reason}, 第 {attempt} 次)"
                )
                print(message)
                logging.info(message)
                return True
            except Exception as exc:
                last_error = exc
                self.client.close_pipe()
                self.is_connected = False
                if attempt < self.pipe_connect_retries:
                    time.sleep(self.pipe_retry_delay)

        logging.warning(
            "复用已有管道失败 PID=%s (%s): %s",
            pid,
            reason,
            last_error,
        )
        return False

    def _cooldown_remaining(self) -> float:
        if self._last_injection_monotonic <= 0:
            return 0.0
        elapsed = time.monotonic() - self._last_injection_monotonic
        return max(0.0, self.injection_cooldown - elapsed)

    def _can_inject(self, identity: Tuple[int, float]) -> bool:
        pid, _ = identity
        if identity in self._inject_attempted_identities:
            logging.warning(
                "PID=%s 已经尝试过 DLL 注入，按策略不再重复注入",
                pid,
            )
            print(f"[变速] PID={pid} 已尝试过注入，不再重复注入")
            return False

        if identity in self._dll_ready_identities:
            logging.warning(
                "PID=%s 的 DLL 通道已建立，按策略不重新注入",
                pid,
            )
            print(f"[变速] PID={pid} 已有 DLL 通道，不重新注入")
            return False

        remaining = self._cooldown_remaining()
        if remaining > 0:
            logging.warning(
                "PID=%s 需要注入，但仍在冷却中，剩余 %.1f 秒",
                pid,
                remaining,
            )
            print(f"[变速] 注入冷却中，剩余 {remaining:.1f} 秒")
            return False

        return True

    def _inject_for_identity(self, identity: Tuple[int, float]) -> bool:
        pid, _ = identity
        if self.client is None or self._client_identity != identity:
            self._create_client(identity)

        if self.client is None:
            return False

        self._inject_attempted_identities.add(identity)
        self._last_injection_monotonic = time.monotonic()
        message = f"[变速] 检测到新游戏进程，首次注入 DLL PID={pid}"
        print(message)
        logging.info(message)

        try:
            self.client.inject_dll_once()
        except Exception as exc:
            self.is_connected = False
            self.client.close_pipe()
            logging.error("DLL 注入失败 PID=%s: %s", pid, exc)
            print(f"[变速] DLL 注入失败 PID={pid}: {exc}")
            return False

        if self.injection_wait > 0:
            time.sleep(self.injection_wait)

        return self._try_existing_pipe(identity, "注入后连接")

    def connect(self) -> bool:
        with self._lock:
            identity = self.find_process_identity()
            if identity is None:
                self.is_connected = False
                return False

            if self.is_connected and self._client_identity == identity:
                return True

            # 关键策略：先尝试复用已有管道，不会因此重复注入。
            if self._try_existing_pipe(identity, "优先复用"):
                return True

            if not self._can_inject(identity):
                self.is_connected = False
                return False

            return self._inject_for_identity(identity)

    def apply_speed(self, speed: float) -> bool:
        with self._lock:
            if speed <= 0:
                print("倍速必须大于 0")
                return False

            identity = self.find_process_identity()
            if identity is None:
                self.is_connected = False
                return False

            if (
                self.is_connected
                and self._client_identity == identity
                and self.current_speed == speed
                and self._speed_identity == identity
            ):
                return True

            if not self.is_connected or self._client_identity != identity:
                if not self.connect():
                    return False

            try:
                if self.client is None:
                    return False
                self.client.set_speed(speed)
                self.current_speed = speed
                self._speed_identity = identity
                logging.info("倍速写入成功 PID=%s speed=%sx", identity[0], speed)
                print(f"[变速] 当前速度: {speed}x")
                return True
            except Exception as exc:
                logging.error("设置倍速失败: %s", exc)
                if self.client is not None:
                    self.client.close_pipe()
                self.is_connected = False

            # 写入异常后只重连管道；同一进程不会因为写入异常而重新注入。
            if self.connect():
                try:
                    if self.client is None:
                        return False
                    self.client.set_speed(speed)
                    self.current_speed = speed
                    self._speed_identity = identity
                    logging.info("重连后倍速写入成功 PID=%s speed=%sx", identity[0], speed)
                    print(f"[变速] 管道重连后设置速度: {speed}x")
                    return True
                except Exception as exc:
                    logging.error("管道重连后仍无法设置倍速: %s", exc)
                    if self.client is not None:
                        self.client.close_pipe()
                    self.is_connected = False
            return False

    def reset_speed(self) -> bool:
        return self.apply_speed(1.0)


class MaaLogMonitor:
    """短暂打开日志，按文件身份及偏移读取，支持轮转、截断和半行。"""
    def __init__(self, config, controller, exit_event):
        self.config = config
        self.controller = controller
        self.exit_event = exit_event
        self._lock = threading.Lock()
        self._stop_event = None
        self._thread = None
        self._is_running = False
        self._file_id = None
        self._offset = 0
        self._pending_speed = None

    @property
    def is_running(self):
        with self._lock:
            return self._is_running

    def start(self):
        if not self.config.log_file_path:
            return False
        with self._lock:
            if self._is_running:
                return True
            self._stop_event = threading.Event()
            self._open_log_source()
            self._is_running = True
            self._thread = threading.Thread(target=self._monitor_loop, name="MaaLogMonitor", daemon=True)
            self._thread.start()
        return True

    def stop(self):
        if self._stop_event:
            self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        with self._lock:
            self._is_running = False

    def _open_log_source(self):
        path = self.config.log_file_path
        try:
            with path.open("rb") as file:
                stat = os.fstat(file.fileno())
                self._file_id = (stat.st_dev, stat.st_ino)
                self._offset = stat.st_size
            logging.info("日志监听就绪 path=%s offset=%s", path, self._offset)
            return True
        except FileNotFoundError:
            logging.info("等待新 MAA 日志 path=%s", path)
            return False

    def _read_new_log_lines(self):
        try:
            with self.config.log_file_path.open("rb") as file:
                stat = os.fstat(file.fileno())
                identity = (stat.st_dev, stat.st_ino)
                if identity != self._file_id or stat.st_size < self._offset:
                    logging.info("日志轮转或截断，从头读取 path=%s", self.config.log_file_path)
                    self._file_id = identity
                    self._offset = 0
                file.seek(self._offset)
                data = file.read()
                complete = data.rfind(b"\n") + 1
                self._offset += complete
            return [line.decode("utf-8", errors="replace").strip() for line in data[:complete].splitlines() if line.strip()]
        except FileNotFoundError:
            self._file_id = None
            self._offset = 0
            return []

    def _process_log_line(self, line):
        node = extract_node_name(line)
        target = self.config.speed_rules.get(node)
        if target is None:
            return
        if target != self._pending_speed:
            logging.info("命中变速节点 node=%s target=%sx", node, target)
        self._pending_speed = target

    def _monitor_loop(self):
        logging.info("自动变速监听线程启动")
        try:
            while not self.exit_event.is_set() and not self._stop_event.wait(self.config.monitor_interval):
                try:
                    for line in self._read_new_log_lines():
                        self._process_log_line(line)
                    if self._pending_speed is not None:
                        if self.controller.apply_speed(self._pending_speed):
                            logging.info("自动倍速已应用 speed=%sx", self._pending_speed)
                            self._pending_speed = None
                            self._emit_status("倍速")
                        else:
                            logging.warning("倍速写入失败，将重试 target=%sx", self._pending_speed)
                except Exception:
                    logging.exception("自动变速监听本轮异常，将重试")
        finally:
            self._is_running = False
            logging.info("自动变速监听线程退出")


class SpeedhackApp:
    def __init__(
        self,
        config: SpeedogConfig,
        mode: str,
        manual_speed: float = DEFAULT_MANUAL_SPEED,
        status_interval: float = 10.0,
        injection_cooldown: float = 10.0,
        pipe_connect_retries: int = 2,
        pipe_retry_delay: float = 0.3,
        injection_wait: float = 1.0,
    ):
        self.config = config
        self.mode = mode
        self.manual_speed = manual_speed
        self.status_interval = status_interval
        self.controller = GameSpeedController(
            config.process_name,
            config.process_arch,
            injection_cooldown=injection_cooldown,
            pipe_connect_retries=pipe_connect_retries,
            pipe_retry_delay=pipe_retry_delay,
            injection_wait=injection_wait,
        )
        self.exit_event = threading.Event()
        self.mode_lock = threading.RLock()
        self.monitor = MaaLogMonitor(config, self.controller, self.exit_event)
        self.status_thread: Optional[threading.Thread] = None
        self.control_thread: Optional[threading.Thread] = None
        self.supervise_thread: Optional[threading.Thread] = None
        self.headless = False
        self.control_stdin = False
        self.ready_file: Optional[Path] = None
        self.started_at = datetime.now()

    def run(self) -> int:
        print("=" * 60)
        print(f"进程: {self.config.process_name} ({self.config.process_arch})")
        print(f"模式: {self.mode}")
        print("DLL 策略: 同一游戏进程只注入一次，异常优先复用已有管道")
        if self.mode == "auto":
            print(f"MAA 日志: {self.config.log_file_path}")
            print(f"节点规则: {len(self.config.speed_rules)} 条")
        print("=" * 60)

        # GUI 托管模式下，先启动控制线程：
        # - 立即读取 speed/manual/auto/quit 命令
        # - 父进程退出导致 stdin EOF 时自动恢复 1.0x 并退出
        if self.control_stdin:
            self.control_thread = threading.Thread(
                target=self._stdin_control_loop,
                name="StdinControl",
                daemon=True,
            )
            self.control_thread.start()

        if not self._connect_with_wait():
            if self.exit_event.is_set():
                self._cleanup()
                return 0
            print(f"无法连接到游戏进程: {self.config.process_name}")
            print("请先启动游戏，再运行本脚本。")
            return 1

        if not self._initialize_mode():
            self.controller.reset_speed()
            return 1

        if self.status_interval > 0:
            self.status_thread = threading.Thread(
                target=self._status_loop,
                name="SpeedStatus",
                daemon=True,
            )
            self.status_thread.start()

        if self.control_stdin:
            self.supervise_thread = threading.Thread(
                target=self._manual_supervise_loop,
                name="ManualSupervise",
                daemon=True,
            )
            self.supervise_thread.start()

        if self.ready_file:
            try:
                self.ready_file.parent.mkdir(parents=True, exist_ok=True)
                self.ready_file.write_text(
                    json.dumps(
                        {
                            "pid": os.getpid(),
                            "game_pid": self.controller.find_process_pid(),
                            "mode": self.mode,
                        }
                    ),
                    encoding="utf-8",
                )
            except Exception:
                logging.exception("写入 ready 文件失败")
        logging.info("变速程序就绪 PID=%s game_pid=%s mode=%s", os.getpid(), self.controller.find_process_pid(), self.mode)
        self._emit_status("就绪")
        if self.headless:
            try:
                self.exit_event.wait()
            except KeyboardInterrupt:
                pass
            finally:
                self._cleanup()
            return 0
        self._print_commands()
        try:
            while not self.exit_event.is_set():
                try:
                    command = input(self._prompt()).strip().lower()
                except EOFError:
                    print("\n输入已结束，准备退出")
                    break
                self._handle_command(command)
        except KeyboardInterrupt:
            print("\n收到 Ctrl+C，准备退出")
        finally:
            self._cleanup()

        return 0

    def _connect_with_wait(self) -> bool:
        """GUI/无界面模式下等待游戏启动，而不是直接失败退出。"""
        if not (self.headless or self.control_stdin):
            return self.controller.connect()

        waiting_announced = False
        while not self.exit_event.is_set():
            if self.controller.connect():
                return True
            if not waiting_announced:
                print(f"等待游戏进程 {self.config.process_name} 启动...")
                waiting_announced = True
                self._emit_status("等待游戏")
            self.exit_event.wait(2.0)
        return False

    def _emit_status(self, tag: str = "状态") -> None:
        """向 GUI 输出一行人类可读状态（带固定前缀，避免日志中误匹配）。"""
        try:
            pid = self.controller.find_process_pid()
            if self.mode == "auto":
                mode_text = "自动（按节点变速）" if self.monitor.is_running else "自动（等待日志）"
            else:
                mode_text = f"固定 {self.manual_speed:g}x"
            if pid is None:
                game_text = "等待游戏"
            elif self.controller.is_connected:
                game_text = f"已连接 PID={pid}"
            else:
                game_text = f"发现游戏 PID={pid}（未注入）"
            print(
                f"{STATUS_PREFIX}{tag} | {mode_text} | 游戏: {game_text} | 当前速度: {self.controller.current_speed:g}x",
                flush=True,
            )
        except Exception:
            logging.exception("输出状态失败")

    def _stdin_control_loop(self) -> None:
        try:
            for raw in sys.stdin:
                command = raw.strip()
                if not command:
                    continue
                logging.info("控制命令: %s", command)
                self._handle_control_command(command)
                if self.exit_event.is_set():
                    break
        except Exception:
            logging.exception("读取控制命令失败")
        finally:
            if not self.exit_event.is_set():
                logging.info("控制流结束，恢复 1.0x 并退出")
                self.exit_event.set()

    def _handle_control_command(self, command: str) -> None:
        low = command.strip().lower()
        if low in ("q", "quit", "exit"):
            self.exit_event.set()
        elif low in ("auto", "a"):
            self._switch_mode("auto")
        elif low in ("manual", "m"):
            self._switch_mode("manual")
        elif low in ("reset", "r"):
            self._set_manual_speed(1.0)
        elif low.startswith("speed") or low.startswith("manual ") or low.startswith("s "):
            parts = low.replace("=", " ").split()
            try:
                value = float(parts[-1])
            except (ValueError, IndexError):
                print(f"[变速] 无效倍速命令: {command}")
                return
            if value <= 0:
                print("[变速] 倍速必须大于 0")
                return
            if value > 10:
                print("[变速] 提示: 倍速超过 10 可能造成点击、识别或结算异常。")
            self._set_manual_speed(value)
        elif low in ("status", "i"):
            self._emit_status("状态")
        else:
            print(f"[变速] 未知控制命令: {command}")

    def _set_manual_speed(self, speed: float) -> bool:
        with self.mode_lock:
            if self.mode == "auto":
                self.monitor.stop()
            self.mode = "manual"
            self.manual_speed = float(speed)

        if self.controller.find_process_pid() is not None and self.controller.apply_speed(speed):
            self._emit_status("倍速")
            return True
        print(f"[变速] 已设置固定倍速 {speed:g}x，等待游戏进程...")
        self._emit_status("等待游戏")
        return False

    def _manual_supervise_loop(self) -> None:
        """固定倍速模式下，游戏重启/稍后启动时自动重连并重新应用倍速。"""
        while not self.exit_event.wait(2.0):
            with self.mode_lock:
                mode = self.mode
                speed = self.manual_speed
            if mode != "manual" or self.controller.is_connected:
                continue
            if self.controller.find_process_pid() is not None and self.controller.apply_speed(speed):
                self._emit_status("自动重连")

    def _initialize_mode(self) -> bool:
        """启动时按照已选择的模式完成首次设置。"""
        if self.mode == "auto":
            if not self.config.log_file_path:
                print("自动模式需要在 speedog.conf 中配置 Log_File_Path")
                return False
            if not self.controller.reset_speed():
                logging.error("初始化 1 倍速度失败")
                return False
            return self.monitor.start()

        self.controller.apply_speed(self.manual_speed)
        return True

    def _prompt(self) -> str:
        return f"[{self.mode}] 命令 (m/a/s/r/i/h/q): "

    def _print_commands(self) -> None:
        print("=" * 60)
        print("命令说明:")
        print("  m / 切换模式 : 自动模式 与 手动模式 相互切换")
        print("  a          : 切换到自动模式（监控 MAA 日志）")
        print("  s          : 设置倍速（仅手动模式）")
        print("  r          : 恢复 1.0x（仅手动模式）")
        print("  i          : 查看当前状态")
        print("  h          : 再次显示帮助")
        print("  q          : 退出并恢复 1.0x")
        print("=" * 60)

    def _handle_command(self, command: str) -> None:
        if command in ("q", "quit", "exit"):
            self.exit_event.set()
        elif command in ("m", "mode", "switch", "切换"):
            target = "manual" if self.mode == "auto" else "auto"
            self._switch_mode(target)
        elif command in ("a", "1", "auto", "自动"):
            self._switch_mode("auto")
        elif command in ("2", "manual", "手动"):
            self._switch_mode("manual")
        elif command in ("s", "speed", "倍速"):
            self._input_speed()
        elif command in ("r", "reset", "重置"):
            if self.mode != "manual":
                print("当前是自动模式。请先用 m 切换到手动模式。")
            elif self.controller.reset_speed():
                print("速度已恢复为 1.0x")
        elif command in ("i", "status", "状态"):
            self._print_status()
        elif command in ("h", "help", "?", "帮助"):
            self._print_commands()
        elif command:
            print("未知命令，请输入 m/a/s/r/i/h/q")

    def _input_speed(self) -> None:
        if self.mode != "manual":
            print("当前是自动模式。请先用 m 切换到手动模式。")
            return

        try:
            value = input("请输入新的速度倍数: ").strip()
            speed = float(value)
        except (EOFError, KeyboardInterrupt):
            print("\n已取消输入")
            return
        except ValueError:
            print("请输入有效数字")
            return

        if speed <= 0:
            print("速度必须大于 0")
            return
        if speed > 10:
            print("提示: 倍速超过 10 可能造成点击、识别或结算异常。")
        with self.mode_lock:
            self.manual_speed = speed
        if self.controller.apply_speed(speed):
            self._emit_status("倍速")

    def _switch_mode(self, target: str, announce: bool = True) -> bool:
        target = target.lower()
        if target not in ("auto", "manual"):
            return False

        with self.mode_lock:
            if self.mode == target and self.monitor.is_running == (target == "auto"):
                if announce:
                    print(f"当前已经是{self._mode_name(target)}")
                return True

            old_mode = self.mode
            if old_mode == "auto":
                self.monitor.stop()

            self.mode = target

        if target == "auto":
            if not self.config.log_file_path:
                print("自动模式需要配置 [Monitoring] Log_File_Path")
                with self.mode_lock:
                    self.mode = "manual"
                self.controller.apply_speed(self.manual_speed)
                return False

            self.controller.reset_speed()
            if not self.monitor.start():
                with self.mode_lock:
                    self.mode = "manual"
                self.controller.apply_speed(self.manual_speed)
                return False
        else:
            self.monitor.stop()
            self.controller.apply_speed(self.manual_speed)

        if announce:
            print(f"已切换到{self._mode_name(target)}")
        self._emit_status("模式")
        return True

    @staticmethod
    def _mode_name(mode: str) -> str:
        return "自动模式" if mode == "auto" else "手动模式"

    def _status_loop(self) -> None:
        while not self.exit_event.wait(self.status_interval):
            elapsed = str(datetime.now() - self.started_at).split(".")[0]
            pid = self.controller.find_process_pid()
            process_status = "运行中" if pid else "未找到"
            connection_status = "已连接" if self.controller.is_connected else "未连接"
            print(
                f"\n[状态] 运行时间: {elapsed} | 模式: {self._mode_name(self.mode)} | "
                f"进程: {process_status} | 连接: {connection_status} | "
                f"当前速度: {self.controller.current_speed}x"
            )

            if not pid and self.controller.is_connected:
                self.controller.is_connected = False
                print("[状态] 游戏进程已结束，下次倍速操作时会尝试重新连接。")
            self._emit_status("状态")

    def _print_status(self) -> None:
        pid = self.controller.find_process_pid()
        print("\n" + "=" * 50)
        print(f"进程名称: {self.config.process_name}")
        print(f"进程架构: {self.config.process_arch}")
        print(f"进程 PID : {pid if pid else '未找到'}")
        print(f"当前模式: {self._mode_name(self.mode)}")
        print(f"连接状态: {'已连接' if self.controller.is_connected else '未连接'}")
        print(f"当前速度: {self.controller.current_speed}x")
        if self.config.log_file_path:
            print(f"MAA 日志: {self.config.log_file_path}")
        print(f"节点规则: {len(self.config.speed_rules)} 条")
        print("=" * 50 + "\n")

    def _cleanup(self) -> None:
        print("正在退出...")
        self.exit_event.set()
        self.monitor.stop()
        # 仅在实际注入过或当前不是 1.0x 时才需要恢复，避免退出阶段对未连接的游戏做无意义注入。
        if self.controller.is_connected or self.controller.current_speed != 1.0:
            if self.controller.reset_speed():
                print("已恢复游戏速度到 1.0x")
            else:
                print("恢复速度失败，请手动确认")
        self._emit_status("已停止")
        if self.status_thread and self.status_thread.is_alive():
            self.status_thread.join(timeout=2.0)
        print("已退出")


def choose_mode(mode: str) -> Optional[str]:
    if mode in ("auto", "manual"):
        return mode

    print("请选择运行模式:")
    print("  1. 自动模式（监控 MAA 日志自动变速）")
    print("  2. 手动模式（输入命令手动变速）")
    print("  q. 退出")
    while True:
        try:
            choice = input("请输入 1 / 2 (直接回车默认 2): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n未选择模式，已退出")
            return None

        if choice in ("1", "a", "auto", "自动"):
            return "auto"
        if choice in ("2", "m", "manual", "手动", ""):
            return "manual"
        if choice in ("q", "quit", "exit"):
            return None
        print("输入无效，请输入 1、2 或 q")


def setup_logging() -> None:
    handlers = [logging.StreamHandler()]
    try:
        handlers.insert(
            0,
            logging.FileHandler(
                APP_DIR / "speedhack.log",
                encoding="utf-8",
            ),
        )
    except Exception:
        pass

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=handlers,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="MAA 安全版变速脚本：同 PID 只注入一次，异常优先复用管道",
    )
    parser.add_argument(
        "--mode",
        choices=("menu", "auto", "manual"),
        default="menu",
        help="启动模式；menu 为显示模式选择菜单（默认）",
    )
    parser.add_argument(
        "-c",
        "--config",
        help="speedog.conf 路径，默认使用脚本同目录下的 speedog.conf",
    )
    parser.add_argument("--log", help="覆盖配置中的 MAA 日志文件路径")
    parser.add_argument(
        "--speed",
        type=float,
        default=DEFAULT_MANUAL_SPEED,
        help=f"手动模式初始倍速（默认 {DEFAULT_MANUAL_SPEED}）",
    )
    parser.add_argument(
        "--status-interval",
        type=float,
        default=10.0,
        help="状态输出间隔秒数，设为 0 可关闭（默认 10）",
    )
    parser.add_argument(
        "--injection-cooldown",
        type=float,
        default=10.0,
        help="不同游戏进程之间重新注入 DLL 的最短冷却秒数（默认 10）",
    )
    parser.add_argument(
        "--pipe-retries",
        type=int,
        default=2,
        help="复用已有管道时的尝试次数（默认 2）",
    )
    parser.add_argument(
        "--pipe-retry-delay",
        type=float,
        default=0.3,
        help="管道重连失败后的等待秒数（默认 0.3）",
    )
    parser.add_argument(
        "--injection-wait",
        type=float,
        default=1.0,
        help="DLL 注入后等待管道出现的秒数（默认 1.0）",
    )
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="只检查并显示配置，不连接游戏",
    )
    parser.add_argument("--headless", action="store_true", help="监控程序使用的后台模式")
    parser.add_argument(
        "--control-stdin",
        action="store_true",
        help="从标准输入读取 auto/manual/speed/quit 控制命令；stdin 关闭时自动恢复 1.0x 退出",
    )
    parser.add_argument("--ready-file", type=Path, help="初始化成功后写入就绪信号")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    setup_logging()

    if args.config:
        config_path = Path(args.config).expanduser().resolve()
    else:
        external_config = APP_DIR / "speedog.conf"
        bundled_config = BUNDLE_DIR / "speedog.conf"
        config_path = external_config if external_config.is_file() else bundled_config
    config = load_speedog_config(config_path)
    if config is None:
        if args.check_config or args.mode == "auto" or args.config:
            print(f"无法读取配置文件: {config_path}")
            return 1
        config = SpeedogConfig()

    if args.log:
        config.log_file_path = _resolve_path(args.log, Path.cwd())

    if args.speed <= 0:
        print("--speed 必须大于 0")
        return 1

    if args.check_config:
        print(f"Python: {sys.version.split()[0]} ({sys.executable})")
        print(f"psutil: {Path(psutil.__file__).resolve()}")
        print(f"win32file: {Path(win32file.__file__).resolve()}")
        print(f"xspeedhack: {Path(xsh.__file__).resolve()}")
        print(f"配置文件: {config_path}")
        print(f"游戏进程: {config.process_name} ({config.process_arch})")
        print(f"MAA 日志: {config.log_file_path or '未配置'}")
        print(f"监控间隔: {config.monitor_interval} 秒")
        print(f"节点规则: {len(config.speed_rules)} 条")
        for node_name, speed in config.speed_rules.items():
            print(f"  {node_name} => {speed}x")
        return 0

    mode = choose_mode(args.mode)
    if mode is None:
        return 0

    if mode == "auto":
        if not config.log_file_path:
            print("自动模式需要在 speedog.conf 中配置 Log_File_Path")
            return 1
        if not config.speed_rules:
            print("警告: 自动模式没有加载到任何节点规则，将不会自动变速。")

    app = SpeedhackApp(
        config=config,
        mode=mode,
        manual_speed=args.speed,
        status_interval=args.status_interval,
        injection_cooldown=args.injection_cooldown,
        pipe_connect_retries=args.pipe_retries,
        pipe_retry_delay=args.pipe_retry_delay,
        injection_wait=args.injection_wait,
    )
    app.headless = args.headless
    app.control_stdin = args.control_stdin
    app.ready_file = args.ready_file
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())