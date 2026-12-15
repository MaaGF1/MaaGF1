# tools/hack/speedhack/mk/build.py
"""Build the standalone speedhack worker for MFAAvalonia integration."""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build"),
        str(ROOT / "mk" / "build.spec"),
    ]
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=str(ROOT / "mk"))

    exe = ROOT / "dist" / "maa_speedhack.exe"
    if not exe.is_file():
        print(f"Error: build output not found: {exe}")
        return 1
    shutil.copy2(ROOT / "speedog.conf", ROOT / "dist" / "speedog.conf")
    print(f"[OK] Built speedhack worker: {exe}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
