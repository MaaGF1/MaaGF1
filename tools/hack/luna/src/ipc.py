import ctypes
from ctypes import wintypes
import threading
import time

# Windows Named Pipe Constants
PIPE_ACCESS_DUPLEX = 0x00000003
PIPE_TYPE_MESSAGE = 0x00000004
PIPE_READMODE_MESSAGE = 0x00000002
PIPE_WAIT = 0x00000000
PIPE_UNLIMITED_INSTANCES = 255
BUFSIZE = 512
ERROR_PIPE_CONNECTED = 535

INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

kernel32.CreateNamedPipeW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
]
kernel32.CreateNamedPipeW.restype = ctypes.c_void_p

kernel32.ConnectNamedPipe.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
kernel32.ConnectNamedPipe.restype = wintypes.BOOL

kernel32.ReadFile.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
kernel32.ReadFile.restype = wintypes.BOOL

kernel32.WriteFile.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
kernel32.WriteFile.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.CallNamedPipeW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.DWORD,
]
kernel32.CallNamedPipeW.restype = wintypes.BOOL


class NamedPipeServer:
    """Named pipe server that accepts multiple concurrent clients.

    MaaFramework may keep more than one controller alive at the same time and
    each controller opens its own connection to ``\\\\.\\pipe\\MaaLunaPipe``.
    The previous implementation handled only one client per server instance,
    so the task controller could end up connected to a pipe that was never
    read (MOVE/UPDATE_POS messages were silently dropped). Every accepted
    client is now served on its own thread.
    """

    def __init__(self, pipe_name, handler_func):
        self.pipe_name = "\\\\.\\pipe\\" + pipe_name
        self.handler_func = handler_func
        self.running = False
        self.thread = None
        self.h_pipe = None
        self._lock = threading.Lock()

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._server_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        # Create a dummy client connection to unblock ConnectNamedPipe
        try:
            quit_buf = ctypes.create_string_buffer(b"QUIT", 4)
            out_buf = ctypes.create_string_buffer(128)
            written = wintypes.DWORD()
            kernel32.CallNamedPipeW(
                self.pipe_name,
                quit_buf,
                4,
                out_buf,
                128,
                ctypes.byref(written),
                200,
            )
        except Exception:
            pass

        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2.0)

    def _server_loop(self):
        print(f"[*] Pipe Server listening on {self.pipe_name}")
        while self.running:
            h_pipe = kernel32.CreateNamedPipeW(
                self.pipe_name,
                PIPE_ACCESS_DUPLEX,
                PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE | PIPE_WAIT,
                PIPE_UNLIMITED_INSTANCES,
                BUFSIZE,
                BUFSIZE,
                0,
                None,
            )

            if not h_pipe or h_pipe == INVALID_HANDLE_VALUE:
                err = ctypes.get_last_error()
                print(f"[!] Failed to create pipe. Error: {err}")
                time.sleep(1)
                continue

            with self._lock:
                self.h_pipe = h_pipe

            connected = kernel32.ConnectNamedPipe(h_pipe, None)
            if not connected and ctypes.get_last_error() == ERROR_PIPE_CONNECTED:
                connected = True

            with self._lock:
                if self.h_pipe == h_pipe:
                    self.h_pipe = None

            if connected and self.running:
                # Hand this pipe instance to a worker and immediately create the
                # next listening instance so additional clients can connect.
                worker = threading.Thread(
                    target=self._client_thread,
                    args=(h_pipe,),
                    daemon=True,
                )
                worker.start()
            else:
                kernel32.CloseHandle(h_pipe)

    def _client_thread(self, h_pipe):
        try:
            self._handle_client(h_pipe)
        except Exception as e:
            print(f"[!] Pipe client handler error: {e}")
        finally:
            kernel32.CloseHandle(h_pipe)

    def _handle_client(self, h_pipe):
        buffer = ctypes.create_string_buffer(BUFSIZE)
        bytes_read = wintypes.DWORD()

        while self.running:
            success = kernel32.ReadFile(
                h_pipe,
                buffer,
                BUFSIZE,
                ctypes.byref(bytes_read),
                None,
            )

            if not success or bytes_read.value == 0:
                break  # Client disconnected

            raw = buffer.raw[: bytes_read.value]
            message = raw.decode("ascii", errors="ignore").strip("\x00\r\n")

            if not message:
                continue
            if message == "QUIT":
                break

            try:
                response = self.handler_func(message)
            except Exception as e:
                print(f"[!] Pipe handler exception: {e}")
                response = "ERR_EXCEPTION"

            if response:
                bytes_written = wintypes.DWORD()
                to_write = response.encode("ascii", errors="ignore")
                kernel32.WriteFile(
                    h_pipe,
                    to_write,
                    len(to_write),
                    ctypes.byref(bytes_written),
                    None,
                )
