"""Record the boarddiff terminal demo through OBS WebSocket."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import ctypes
from pathlib import Path

import cv2
import obsws_python as obs

ROOT = Path(__file__).resolve().parent
OBS_EXE = Path(r"C:\Program Files\obs-studio\bin\64bit\obs64.exe")
OBS_PASSWORD = "gENhhceV9W6LDWVF"
DEMO_SCRIPT = ROOT / "boarddiff_demo.ps1"
OUTPUT = ROOT / "boarddiff_demo.mp4"
THUMB = ROOT / "boarddiff_demo_thumb.png"
DONE = ROOT / "demo_done.txt"
VIDEO_DIR = Path.home() / "Videos"
POWERSHELL = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")
WT = Path.home() / "AppData" / "Local" / "Microsoft" / "WindowsApps" / "wt.exe"


def connect_obs() -> obs.ReqClient:
    if not OBS_EXE.is_file():
        raise SystemExit(f"OBS 未安装：{OBS_EXE}")
    running = "obs64.exe" in subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq obs64.exe"],
        capture_output=True,
        text=True,
        encoding="mbcs",
        errors="replace",
    ).stdout.lower()
    if not running:
        subprocess.Popen(
            [str(OBS_EXE), "--minimize-to-tray"],
            cwd=str(OBS_EXE.parent),
        )
    last_error: Exception | None = None
    for _ in range(30):
        try:
            return obs.ReqClient(
                host="127.0.0.1",
                port=4455,
                password=OBS_PASSWORD,
                timeout=3,
            )
        except Exception as exc:
            last_error = exc
            time.sleep(1)
    raise SystemExit(f"无法连接 OBS WebSocket：{last_error}")


def newest_video(before: set[Path]) -> Path:
    for _ in range(20):
        candidates = [
            path
            for path in VIDEO_DIR.glob("*.mp4")
            if path not in before
        ]
        if candidates:
            return max(candidates, key=lambda path: path.stat().st_mtime)
        time.sleep(0.5)
    raise SystemExit("OBS 没有生成新的 MP4 文件")


def main() -> None:
    client = connect_obs()
    old_audio: dict[str, bool] = {}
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

        if DONE.exists():
            DONE.unlink()
        process = subprocess.Popen(
            [
                str(WT),
                "-w",
                "new",
                "-F",
                "--title",
                "boarddiff 项目演示",
                str(POWERSHELL),
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(DEMO_SCRIPT),
            ],
            cwd=str(ROOT),
        )
        before = set(VIDEO_DIR.glob("*.mp4"))
        time.sleep(1.5)
        note = (
            "$ws=New-Object -ComObject WScript.Shell;"
            "$ws.AppActivate('boarddiff 项目演示')"
        )
        subprocess.run(
            [str(POWERSHELL), "-NoProfile", "-Command", note],
            capture_output=True,
        )
        client.start_record()
        print("OBS 开始录制")
        for _ in range(5):
            ctypes.windll.user32.ShowCursor(False)
        for _ in range(240):
            if DONE.exists():
                break
            time.sleep(0.5)
        else:
            raise SystemExit("等待演示完成超时")
        time.sleep(2)

        client.stop_record()
        recorded = newest_video(before)
        time.sleep(1)
        shutil.copy2(recorded, OUTPUT)

        capture = cv2.VideoCapture(str(OUTPUT))
        fps = capture.get(cv2.CAP_PROP_FPS) or 30
        frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        capture.set(cv2.CAP_PROP_POS_FRAMES, min(int(fps * 5), max(frames - 1, 0)))
        ok, frame = capture.read()
        if ok:
            cv2.imwrite(str(THUMB), frame)
        capture.release()

        print(f"视频：{OUTPUT}")
        print(f"时长：{frames / fps:.1f} 秒")
        print(f"分辨率：{width}x{height}")
        print(f"大小：{OUTPUT.stat().st_size / 1024 / 1024:.1f} MB")
        if THUMB.is_file():
            print(f"缩略图：{THUMB}")
        subprocess.run(
            [
                str(POWERSHELL),
                "-NoProfile",
                "-Command",
                "Get-Process WindowsTerminal -ErrorAction SilentlyContinue | "
                "Where-Object { $_.MainWindowTitle -eq 'boarddiff 项目演示' } | "
                "Stop-Process -Force",
            ],
            capture_output=True,
        )
    finally:
        for _ in range(5):
            ctypes.windll.user32.ShowCursor(True)
        for name, muted in old_audio.items():
            try:
                client.set_input_mute(name, muted)
            except Exception:
                pass
        try:
            client.ws.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
