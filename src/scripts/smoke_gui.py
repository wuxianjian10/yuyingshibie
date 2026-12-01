"""Launch a packaged LunaTranslator GUI in an isolated profile.

This is intentionally a small Windows-only smoke test.  It checks the real
launcher, embedded Python runtime, integrity verification, native DLL loading,
and Qt window creation without touching a user's normal configuration.
"""

from __future__ import annotations

import argparse
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def _window_for_process(pid: int) -> int | None:
    user32 = ctypes.windll.user32
    enum_windows = user32.EnumWindows
    enum_windows.argtypes = [ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p), ctypes.c_void_p]
    enum_windows.restype = ctypes.c_bool
    visible = user32.IsWindowVisible
    get_pid = user32.GetWindowThreadProcessId
    found: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd: int, _lparam: int) -> bool:
        if not visible(hwnd):
            return True
        owner_pid = ctypes.c_ulong()
        get_pid(hwnd, ctypes.byref(owner_pid))
        if owner_pid.value == pid:
            found.append(hwnd)
            return False
        return True

    enum_windows(callback, 0)
    return found[0] if found else None


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    subprocess.run(
        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)


def run_smoke(executable: Path, timeout: float) -> None:
    if os.name != "nt":
        raise RuntimeError("the packaged GUI smoke test requires Windows")
    executable = executable.resolve()
    if not executable.is_file():
        raise FileNotFoundError(executable)

    with tempfile.TemporaryDirectory(prefix="luna-smoke-") as profile:
        profile_path = Path(profile)
        import json
        report = profile_path / "gui-report.json"
        process = subprocess.Popen(
            [str(executable), "--userconfig", str(profile_path / "userconfig"), "--smoke-report", str(report)],
            cwd=executable.parent,
            stdin=subprocess.DEVNULL,
            # Keep the launcher traceback visible in the Actions log.  The
            # packaged launcher redirects Python errors to its inherited console.
            stdout=None,
            stderr=None,
        )
        try:
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if report.exists():
                    result = json.loads(report.read_text(encoding="utf-8"))
                    if not result.get("ok"):
                        raise RuntimeError(result.get("error", "GUI verification failed"))
                    print("GUI verified:", json.dumps(result))
                    return
                if process.poll() is not None:
                    raise RuntimeError("GUI exited without a verification report: {}".format(process.returncode))
                time.sleep(0.25)
            raise TimeoutError("GUI produced no verification report; warning dialogs do not count as success")
        finally:
            _stop_process(process)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args()
    run_smoke(args.executable, args.timeout)
    return 0


if __name__ == "__main__":
    sys.exit(main())