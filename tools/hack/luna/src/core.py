import frida
import time
import os
import sys
import threading
from ipc import NamedPipeServer

# The game ships with two different exe spellings:
#   Epic  : GirlsFrontLine.exe
#   Steam : GrilsFrontLine.exe (upstream typo that has never been fixed)
# Auto mode tries both names so the daemon works with either store version.
DEFAULT_TARGET_PROCESSES = ("GirlsFrontLine.exe", "GrilsFrontLine.exe")


def expand_target_processes(target_process):
    """Resolve a configured target into the ordered list of process names to try."""
    raw = (target_process or "").strip()
    if not raw or raw.lower() == "auto":
        return list(DEFAULT_TARGET_PROCESSES)

    names = [part.strip() for part in raw.replace(";", ",").split(",") if part.strip()]
    if not names:
        return list(DEFAULT_TARGET_PROCESSES)

    # If one of the game exe names is configured, keep the other spelling as a
    # fallback so a Steam/Epic switch does not require editing the config.
    lowered = {name.lower() for name in names}
    if any(name.lower() in {candidate.lower() for candidate in DEFAULT_TARGET_PROCESSES} for name in names):
        for candidate in DEFAULT_TARGET_PROCESSES:
            if candidate.lower() not in lowered:
                names.append(candidate)
                lowered.add(candidate.lower())
    return names


def get_resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(os.path.dirname(__file__))
    return os.path.join(base_path, relative_path)

class LunaService:
    def __init__(self, target_process, pipe_name, daemon=False):
        self.target_process = target_process or "auto"
        self.target_processes = expand_target_processes(target_process)
        self.attached_process = None
        self.pipe_name = pipe_name
        self.server = None
        self.session = None
        self.global_script = None
        self.running = False
        self.daemon = daemon
        self.script_path = get_resource_path("hook.js")
        self._update_lock = threading.Lock()
        self._ack_lock = threading.Lock()
        self._pending_ack = None
        self._ack_seq = 0
        self._first_move_logged = False

    def _on_frida_message(self, message, data):
        if message['type'] == 'send':
            payload = message['payload']
            if isinstance(payload, dict) and payload.get('type') == 'ack':
                try:
                    ack_seq = int(payload.get('seq', -1))
                except Exception:
                    ack_seq = -1
                with self._ack_lock:
                    pending = self._pending_ack
                    if pending is not None and pending[0] == ack_seq:
                        pending[1].set()
                return
            if isinstance(payload, dict) and payload.get('type') == 'error':
                 print(f"[!] Hook Error: {payload.get('stack')}")
            else:
                 print(f"[*] Frida: {payload}")
        elif message['type'] == 'error':
            print(f"[!] Frida Error: {message['stack']}")

    def _update_pos(self, x, y, timeout=0.25):
        """Post UPDATE_POS and wait until the Frida script confirms it applied.

        Waiting for the JS-side ack closes the race where MAA already posts
        WM_MOUSEMOVE/WM_LBUTTONDOWN before Frida has processed the updated
        coordinates (which would make the game read the previous position,
        initially (0, 0)).
        """
        script = self.global_script
        if not script:
            return False
        with self._update_lock:
            event = threading.Event()
            with self._ack_lock:
                self._ack_seq += 1
                seq = self._ack_seq
                self._pending_ack = (seq, event)
            try:
                script.post({'type': 'UPDATE_POS', 'x': x, 'y': y, 'seq': seq})
            except Exception as e:
                with self._ack_lock:
                    self._pending_ack = None
                print(f"[!] Failed to post UPDATE_POS: {e}")
                return False
            acked = event.wait(timeout)
            with self._ack_lock:
                self._pending_ack = None
            return acked

    def _pipe_handler(self, msg):
        script = self.global_script

        try:
            parts = msg.split()
            if not parts:
                return "ERR_EMPTY"

            cmd = parts[0]
            if cmd == 'PING':
                # Health check used by MaaGF1: answer as soon as the daemon's pipe
                # is alive, even before the game is attached (script is None).
                return "OK"

            if not script:
                return "ERR_NO_SCRIPT"

            if cmd == 'MOVE' and len(parts) == 3:
                x, y = int(parts[1]), int(parts[2])
                acked = self._update_pos(x, y)
                if not self._first_move_logged:
                    self._first_move_logged = True
                    print(f"[+] First MOVE received: ({x}, {y}), ack={acked}")
                return "OK" if acked else "ERR_ACK_TIMEOUT"
                
            elif cmd == 'WHEEL' and len(parts) >= 4:
                delta = int(parts[1])
                x = int(parts[2])
                y = int(parts[3])
                acked = self._update_pos(x, y)
                try:
                    script.post({'type': 'SIMULATE_WHEEL', 'delta': delta})
                except Exception as e:
                    print(f"[!] Failed to post SIMULATE_WHEEL: {e}")
                return "OK" if acked else "ERR_ACK_TIMEOUT"

            elif cmd == 'LOCK':
                # MAA task started / heartbeat: keep coordinate spoofing active and
                # ignore physical mouse input inside the game process only.
                try:
                    script.post({'type': 'LOCK'})
                except Exception as e:
                    print(f"[!] Failed to post LOCK: {e}")
                    return "ERR_POST"
                return "OK"

            elif cmd == 'UNLOCK':
                # MAA task ended / stopped: immediately restore normal game input.
                try:
                    script.post({'type': 'UNLOCK'})
                except Exception as e:
                    print(f"[!] Failed to post UNLOCK: {e}")
                    return "ERR_POST"
                return "OK"

            elif cmd == 'RESET':
                # Manual reclaim: drop lock, spoofing and wheel blocking completely.
                try:
                    script.post({'type': 'RESET'})
                except Exception as e:
                    print(f"[!] Failed to post RESET: {e}")
                    return "ERR_POST"
                return "OK"

            else:
                return "ERR_INVALID_CMD"
        except Exception as e:
            print(f"[!] Handler Exception: {e}")
            return "ERR_EXCEPTION"

    def _attach_and_inject(self):
        """Attach to the target process and load the hook script.

        Returns True on success, False if the process is not available or
        injection failed. Kept as a single unit so the daemon loop can retry
        the whole attach->inject sequence after a game restart.
        """
        last_error = None
        for process_name in self.target_processes:
            try:
                session = frida.attach(process_name)
            except Exception as e:
                last_error = e
                continue

            try:
                with open(self.script_path, "r", encoding="utf-8") as f:
                    jscode = f.read()
                script = session.create_script(jscode)
                script.on('message', self._on_frida_message)
                script.load()
            except Exception:
                try:
                    session.detach()
                except Exception:
                    pass
                raise

            self.session = session
            self.global_script = script
            self.attached_process = process_name
            return True

        raise RuntimeError(
            f"no target process found (tried: {', '.join(self.target_processes)}): {last_error}"
        )

    def _clear_session(self):
        """Drop references to a dead session/script without stopping the pipe."""
        if self.session:
            try:
                self.session.detach()
            except Exception:
                pass
        self.session = None
        self.global_script = None
        self.attached_process = None

    def _daemon_loop(self):
        """Run forever: attach when the game appears, re-inject after restart."""
        retry = 0
        detached = threading.Event()

        def on_detached(reason, data):
            print(f"[!] Game detached ({reason}); will re-inject when it is back.")
            detached.set()

        while self.running:
            if not self.session:
                try:
                    if self._attach_and_inject():
                        self.session.on('detached', on_detached)
                        retry = 0
                        detached.clear()
                        print(f"[+] Attached to {self.attached_process or self.target_process}, hook loaded.")
                        print(f"[+] Pipe '\\\\.\\pipe\\{self.pipe_name}' ready.")
                    else:
                        raise RuntimeError("injection returned False")
                except Exception as e:
                    retry += 1
                    if retry == 1 or retry % 15 == 0:
                        print(f"[.] Waiting for {' / '.join(self.target_processes)}... ({e})")
                    time.sleep(2)
                continue

            # Session alive: wait for the game to exit, then loop back to attach.
            detached.wait(timeout=1)
            if detached.is_set() or not self.session:
                self._clear_session()
                detached.clear()

    def start_blocking(self):
        """Start the service and block until stop() is called (daemon mode).

        Unlike start(), this never gives up looking for the game and survives
        game restarts by re-attaching and re-injecting automatically.
        """
        self.server = NamedPipeServer(self.pipe_name, self._pipe_handler)
        self.server.start()
        self.running = True
        print(f"[*] Luna daemon starting. Target: {' / '.join(self.target_processes)}")
        try:
            self._daemon_loop()
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()
        return True

    def start(self):
        print(f"[*] Luna Service Starting...")
        print(f"[*] Target Process: {' / '.join(self.target_processes)}")

        self.server = NamedPipeServer(self.pipe_name, self._pipe_handler)
        self.server.start()

        self.running = True
        retry_count = 0

        while self.running:
            try:
                if self._attach_and_inject():
                    print(f"[+] Attached to {self.attached_process or self.target_process}")
                    break
                raise RuntimeError("injection returned False")
            except Exception as e:
                retry_count += 1
                print(f"[.] Waiting for process... ({e})")
                time.sleep(2)
                if retry_count > 10:
                    print("[!] Process not found after retries.")
                    self.stop()
                    return False

        if not self.running:
            return False

        print(f"[+] Hook loaded. Pipe '\\\\.\\pipe\\{self.pipe_name}' ready.")
        return True

    def stop(self):
        print("[*] Stopping Luna Service...")
        self.running = False
        if self.server:
            self.server.stop()
        if self.session:
            try:
                self.session.detach()
            except Exception:
                pass
        self.global_script = None
        print("[*] Service Stopped.")