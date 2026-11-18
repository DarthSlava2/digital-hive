"""HTTP smoke checks for production-rendered Next.js pages (no browser driver)."""

import os
import shutil
import socket
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest


ROOT = Path(__file__).resolve().parents[3]
WEB = Path(os.environ.get("DIGITAL_HIVE_WEB_DIR", ROOT / "apps" / "web"))
NEXT = WEB / "node_modules" / "next" / "dist" / "bin" / "next"


@pytest.mark.skipif(not NEXT.exists(), reason="install apps/web dependencies to run the SSR smoke test")
def test_production_pages_respond_with_rendered_html():
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        pytest.skip("npm is required to build the production web app")
    build = subprocess.run(
        [npm, "run", "build"], cwd=WEB, capture_output=True, text=True, timeout=300
    )
    assert build.returncode == 0, build.stdout + build.stderr

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    env = os.environ.copy()
    env["NEXT_PUBLIC_API_BASE_URL"] = "http://127.0.0.1:8000"
    process = subprocess.Popen(
        ["node", str(NEXT), "start", "--hostname", "127.0.0.1", "--port", str(port)],
        cwd=WEB,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                pytest.fail(f"next start exited with code {process.returncode}")
            try:
                with urlopen(base, timeout=2) as response:
                    assert response.status == 200
                    html = response.read().decode("utf-8")
                break
            except (URLError, TimeoutError, OSError):
                time.sleep(0.25)
        else:
            pytest.fail("next start did not become ready within 30 seconds")

        assert "Мониторинг" in html
        for path in ("/tasks", "/journal", "/risks", "/rentals", "/mercury", "/label"):
            with urlopen(f"{base}{path}", timeout=5) as response:
                body = response.read().decode("utf-8")
                assert response.status == 200
                assert "<html lang=\"ru\">" in body
                assert "Цифровой улей" in body
    finally:
        if os.name == "nt":
            if process.poll() is None:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                    timeout=10,
                )
            process.wait(timeout=5)
        else:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
