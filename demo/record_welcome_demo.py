"""Record an authentic CLI walkthrough starting from the welcome page."""

from __future__ import annotations

import ctypes
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import pyperclip
import win32com.client

from record_with_obs import (
    OUTPUT,
    THUMB,
    VIDEO_DIR,
    WT,
    connect_obs,
    newest_video,
)

ROOT = Path(__file__).resolve().parent
TITLE = "boarddiff 项目演示"
WORKSPACE = ROOT / "workspace_final"

user32 = ctypes.windll.user32
shell = win32com.client.Dispatch("WScript.Shell")


def find_window(title: str) -> int:
    hwnd = user32.FindWindowW(None, title)
    if hwnd:
        return hwnd
    found: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if title in buffer.value:
                found.append(hwnd)
                return False
        return True

    user32.EnumWindows(callback, 0)
    return found[0] if found else 0


def focus_terminal() -> None:
    hwnd = find_window(TITLE)
    if not hwnd:
        raise SystemExit("找不到全屏终端窗口")
    user32.ShowWindow(hwnd, 3)
    user32.SetForegroundWindow(hwnd)
    shell.AppActivate(TITLE)
    time.sleep(0.25)


def run_line(text: str, *, wait: float) -> None:
    focus_terminal()
    pyperclip.copy(text)
    shell.SendKeys("^v")
    time.sleep(0.6)
    focus_terminal()
    shell.SendKeys("{ENTER}")
    time.sleep(0.35)
    shell.SendKeys("{ENTER}")
    time.sleep(wait)


def main() -> None:
    client = connect_obs()
    old_audio: dict[str, bool] = {}
    hidden = 0
    try:
        client.set_current_program_scene("场景")
        client.set_video_settings(30, 1, 1920, 1200, 1920, 1200)
        for item in client.get_scene_item_list("场景").scene_items:
            if item.get("sourceName") == "显示器采集":
                client.set_scene_item_transform(
                    "场景",
                    item["sceneItemId"],
                    {
                        "positionX": 0.0,
                        "positionY": 0.0,
                        "scaleX": 1.0,
                        "scaleY": 1.0,
                    },
                )
        for name in ("桌面音频", "麦克风/Aux"):
            try:
                old_audio[name] = client.get_input_mute(name).input_muted
                client.set_input_mute(name, True)
            except Exception:
                pass

        subprocess.Popen(
            [
                str(WT),
                "-w",
                "new",
                "-F",
                "--title",
                TITLE,
                "-d",
                str(WORKSPACE),
                r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                "-NoLogo",
                "-NoExit",
            ],
            cwd=str(ROOT),
        )
        time.sleep(2.5)
        focus_terminal()
        run_line("clear", wait=0.8)
        run_line("boarddiff", wait=3)

        before = set(VIDEO_DIR.glob("*.mp4"))
        client.start_record()
        print("OBS 开始录制")
        hidden = 0
        while user32.ShowCursor(False) >= 0 and hidden < 20:
            hidden += 1
        time.sleep(5)
        run_line("/exit", wait=1.2)
        run_line("boarddiff projects", wait=3.5)
        run_line("boarddiff extract 1 --list", wait=4)
        run_line(
            "boarddiff extract 1 --uuid c910f0828196201c --name "
            "stopwatch_orig --out tmp_compare --force",
            wait=2.5,
        )
        run_line(
            "boarddiff extract 1 --uuid 1d2468fa027b4c18 --name "
            "stopwatch_mod --out tmp_compare --force",
            wait=2.5,
        )
        run_line("clear", wait=0.8)
        run_line("boarddiff", wait=4)
        run_line(
            "/diff tmp_compare\\stopwatch_orig tmp_compare\\stopwatch_mod",
            wait=10,
        )
        run_line("/show pcb", wait=5)
        run_line("/show risks", wait=8)

        client.stop_record()
        recorded = newest_video(before)
        time.sleep(1)
        shutil.copy2(recorded, OUTPUT)

        capture = cv2.VideoCapture(str(OUTPUT))
        fps = capture.get(cv2.CAP_PROP_FPS) or 30
        frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        capture.set(
            cv2.CAP_PROP_POS_FRAMES,
            min(int(fps * max(frames / fps - 4, 0)), max(frames - 1, 0)),
        )
        ok, frame = capture.read()
        if ok:
            cv2.imwrite(str(THUMB), frame)
        capture.release()

        print(f"视频：{OUTPUT}")
        print(f"时长：{frames / fps:.1f} 秒")
        print(f"分辨率：{width}x{height}")
        print(f"大小：{OUTPUT.stat().st_size / 1024 / 1024:.1f} MB")
    finally:
        for _ in range(max(hidden, 1)):
            user32.ShowCursor(True)
        for name, muted in old_audio.items():
            try:
                client.set_input_mute(name, muted)
            except Exception:
                pass
        subprocess.run(
            [
                r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                "-NoProfile",
                "-Command",
                "Get-Process WindowsTerminal -ErrorAction SilentlyContinue | "
                "Where-Object { $_.MainWindowTitle -eq 'boarddiff 项目演示' } | "
                "Stop-Process -Force",
            ],
            capture_output=True,
        )
        try:
            client.ws.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
