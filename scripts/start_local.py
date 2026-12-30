"""Start the local fictional API and console. No mic, provider or external data."""

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--no-browser", action="store_true")
    p.add_argument(
        "--local-speech",
        action="store_true",
        help="Enable installed local ASR; browser mic remains off",
    )
    p.add_argument(
        "--live-llm",
        action="store_true",
        help="Explicitly enable configured external Groq inference",
    )
    p.add_argument(
        "--fixture", action="store_true", help="Disposable, uniquely named browser-test database"
    )
    p.add_argument(
        "--cloud-speech",
        action="store_true",
        help="Enable external Groq audio; browser requires separate consent",
    )
    p.add_argument(
        "--espeak",
        action="store_true",
        help="Use installed local eSpeak PCM instead of system browser voice",
    )
    p.add_argument(
        "--service-calendar",
        action="store_true",
        help="Use configurable rolling calendar instead of fixed demo slots",
    )
    p.add_argument(
        "--sarvam-speech", action="store_true", help="Enable consent-gated Sarvam streaming speech"
    )
    p.add_argument(
        "--managed-auth",
        action="store_true",
        help="Require locally provisioned passwords; no demo accounts",
    )
    args = p.parse_args()
    if args.sarvam_speech and (args.local_speech or args.cloud_speech or args.fixture):
        p.error(
            "Sarvam uses separate STT/TTS and cannot be enabled with another speech mode or fixtures."
        )
    if args.local_speech and args.cloud_speech:
        p.error("Choose only one speech backend.")
    node = shutil.which("node")
    vite = ROOT / "console" / "node_modules" / "vite" / "bin" / "vite.js"
    if not node:
        raise SystemExit("Install Node.js first.")
    if not vite.is_file():
        raise SystemExit("Run npm ci inside console first.")
    for port in (8012, 5179):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(
                    f"Port {port} is already running; stop the other VoxPilot terminal first."
                )
    env = dict(
        os.environ,
        VOXPILOT_PROFILE="persistent",
        VOXPILOT_AUTH_MODE="managed" if args.managed_auth else "demo",
        VOXPILOT_PROVIDER="rules",
        VOXPILOT_SCHEDULE_MODE="service" if args.service_calendar else "demo",
        VOXPILOT_ALLOW_EXTERNAL="false",
        VOXPILOT_STT="off",
        VOXPILOT_TTS="espeak" if args.espeak else "local_browser",
        VOXPILOT_ALLOW_EXTERNAL_AUDIO="false",
        VOXPILOT_STORE_AUDIO="false",
        VOXPILOT_ALLOWED_ORIGIN="http://127.0.0.1:8012",
    )
    if args.sarvam_speech:
        env["VOXPILOT_STT"] = "sarvam"
        env["VOXPILOT_TTS"] = "sarvam"
        env["VOXPILOT_ALLOW_EXTERNAL_AUDIO"] = "true"
    if args.cloud_speech:
        if args.fixture:
            raise SystemExit("Cloud audio is forbidden in browser test fixtures.")
        env["VOXPILOT_STT"] = "groq"
        env["VOXPILOT_ALLOW_EXTERNAL_AUDIO"] = "true"
    if args.local_speech:
        env["VOXPILOT_STT"] = "local"
    if args.live_llm:
        if args.fixture:
            raise SystemExit("External inference is not allowed in browser test fixtures.")
        env["VOXPILOT_PROVIDER"] = "groq"
        env["VOXPILOT_ALLOW_EXTERNAL"] = "true"
    if args.fixture:
        import uuid

        env["VOXPILOT_PERSISTENT_DB"] = str(ROOT / "var" / f"browser-{uuid.uuid4().hex}.sqlite")
    elif "VOXPILOT_PERSISTENT_DB" not in env:
        env["VOXPILOT_PERSISTENT_DB"] = str(
            ROOT
            / "var"
            / (
                "service-center-managed.sqlite"
                if args.managed_auth and args.service_calendar
                else "managed.sqlite"
                if args.managed_auth
                else "service-center.sqlite"
                if args.service_calendar
                else "persistent.sqlite"
            )
        )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True
    )
    procs = []
    try:
        procs.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "voxpilot.api.app:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8012",
                    "--no-access-log",
                    "--log-level",
                    "warning",
                    "--ws-max-size",
                    "4096",
                    "--ws-max-queue",
                    "25",
                ],
                cwd=ROOT,
                env=env,
            )
        )
        procs.append(subprocess.Popen([node, str(vite)], cwd=ROOT / "console", env=env))
        for _ in range(100):
            if any(x.poll() is not None for x in procs):
                raise SystemExit("A server stopped. Check the terminal output.")
            try:
                with urlopen("http://127.0.0.1:5179/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(0.2)
        else:
            raise SystemExit("Servers failed to become ready.")
        print(
            "Operator: http://127.0.0.1:5179/ | Audio: http://127.0.0.1:8012/audio-demo", flush=True
        )
        if not args.no_browser:
            webbrowser.open("http://127.0.0.1:8012/audio-demo")
        while all(x.poll() is None for x in procs):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for proc in reversed(procs):
            if proc.poll() is None:
                proc.terminate()
        for proc in procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    main()
