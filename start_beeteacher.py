"""
Linux launcher for BeeTeacher.

It starts the Flask Mini App, creates an HTTPS tunnel when possible, and then
starts the Telegram bot with WEBAPP_URL already configured.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import os
import platform
import re
import io
import tarfile
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import importlib
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DEPS_DIR = BASE_DIR / ".deps"
REQUIREMENTS_FILE = BASE_DIR / "requirements-linux.txt"
PIP_ZIPAPP = BASE_DIR / "pip.pyz"
CLOUDFLARED_PATH = BASE_DIR / "cloudflared"
NGROK_PATH = BASE_DIR / "ngrok"
NGROK_API = "http://127.0.0.1:4040/api/tunnels"
WEBAPP_PORT = 5000

PROCESSES: list[subprocess.Popen] = []
_RUN_LOCK_FP: object | None = None

REQUIRED_MODULES = {
    "aiogram": "aiogram",
    "sqlalchemy": "sqlalchemy",
    "aiohttp": "aiohttp",
    "aiofiles": "aiofiles",
    "flask": "flask",
    "aiohttp-socks": "aiohttp_socks",
}


def load_local_env() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def print_header() -> None:
    print("=" * 58)
    print("  BeeTeacher: запуск бота + Mini App")
    print("=" * 58)


def stop_existing_beeteacher_processes() -> None:
    """Stop stale project processes before starting a single clean instance."""
    current_pid = os.getpid()
    targets: list[tuple[int, str]] = []
    project_path = str(BASE_DIR)

    proc_root = Path("/proc")
    if not proc_root.exists():
        return

    for proc_dir in proc_root.iterdir():
        if not proc_dir.name.isdigit():
            continue
        pid = int(proc_dir.name)
        if pid == current_pid:
            continue
        try:
            raw_cmd = (proc_dir / "cmdline").read_bytes()
            command = raw_cmd.replace(b"\0", b" ").decode("utf-8", errors="replace").strip()
            if not command:
                continue
            try:
                cwd = str((proc_dir / "cwd").resolve())
            except OSError:
                cwd = ""
        except (OSError, PermissionError):
            continue

        belongs_to_project = cwd == project_path or project_path in command
        if not belongs_to_project:
            continue
        is_target = (
            command.endswith(" start_beeteacher.py")
            or "python3 -u start_beeteacher.py" in command
            or f" {BASE_DIR / 'start_beeteacher.py'}" in command
            or f" {BASE_DIR / 'bot.py'}" in command
            or f" {BASE_DIR / 'webapp' / 'app_simple.py'}" in command
            or ("cloudflared" in command and " tunnel " in command)
            or " a.pinggy.io" in command
            or " nokey@localhost.run" in command
            or " serveo.net" in command
            or ("localtunnel" in command and f"--port {WEBAPP_PORT}" in command)
            or ("ngrok" in command and f"http://127.0.0.1:{WEBAPP_PORT}" in command)
        )
        if is_target:
            targets.append((pid, command))

    if not targets:
        return

    print()
    print("Останавливаю старые процессы BeeTeacher...")
    for pid, command in targets:
        print(f"  PID {pid}: {command[:100]}")
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except PermissionError as exc:
            print(f"    не удалось остановить SIGTERM: {exc}")

    deadline = time.time() + 5
    while time.time() < deadline:
        if all(not Path(f"/proc/{pid}").exists() for pid, _ in targets):
            return
        time.sleep(0.3)

    for pid, _ in targets:
        if not Path(f"/proc/{pid}").exists():
            continue
        try:
            os.kill(pid, signal.SIGKILL)
            print(f"  PID {pid}: принудительно остановлен")
        except ProcessLookupError:
            pass
        except PermissionError as exc:
            print(f"  PID {pid}: не удалось остановить даже SIGKILL: {exc}")


def acquire_run_lock() -> bool:
    """Один живой start_beeteacher на машине — иначе два bot.py дают TelegramConflictError."""
    global _RUN_LOCK_FP
    try:
        import fcntl
    except ImportError:
        return True

    lock_path = BASE_DIR / ".beeteacher.run.lock"
    try:
        fp = open(lock_path, "w")
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print()
        print("❌ Уже запущен другой экземпляр BeeTeacher (lock занят).")
        print("   Закрой второй терминал с ./start_with_proxy.sh или ./run_forever.sh,")
        print("   либо выполни: pkill -f start_beeteacher.py  &&  pkill -f 'webapp/app_simple.py'")
        print(f"   Lock-файл: {lock_path}")
        return False
    except OSError as exc:
        print(f"Не удалось взять lock: {exc}")
        return False

    _RUN_LOCK_FP = fp
    try:
        fp.write(str(os.getpid()) + "\n")
        fp.flush()
    except OSError:
        pass
    return True


def release_run_lock() -> None:
    global _RUN_LOCK_FP
    if _RUN_LOCK_FP is None:
        return
    try:
        import fcntl

        fcntl.flock(_RUN_LOCK_FP.fileno(), fcntl.LOCK_UN)
    except Exception:
        pass
    try:
        _RUN_LOCK_FP.close()
    except Exception:
        pass
    _RUN_LOCK_FP = None


def extend_pythonpath(env: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if env is None else env)
    current = env.get("PYTHONPATH", "")
    paths = [str(DEPS_DIR)]
    if current:
        paths.append(current)
    env["PYTHONPATH"] = os.pathsep.join(paths)
    return env


def deps_available() -> bool:
    deps_path = str(DEPS_DIR)
    if deps_path not in sys.path:
        sys.path.insert(0, deps_path)
    importlib.invalidate_caches()

    missing = []
    for module_name in REQUIRED_MODULES.values():
        try:
            __import__(module_name)
        except ImportError:
            missing.append(module_name)

    if missing:
        print("Не хватает Python-зависимостей:", ", ".join(missing))
        return False

    print("Python-зависимости найдены.")
    return True


def run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=BASE_DIR, check=True, **kwargs)


def find_pip_command() -> list[str] | None:
    checks = [
        [sys.executable, "-m", "pip"],
        ["pip3"],
        ["pip"],
    ]
    for command in checks:
        try:
            subprocess.run(
                command + ["--version"],
                cwd=BASE_DIR,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            return command
        except (OSError, subprocess.CalledProcessError):
            continue

    if PIP_ZIPAPP.exists():
        return [sys.executable, str(PIP_ZIPAPP)]

    pip_url = "https://bootstrap.pypa.io/pip/pip.pyz"
    print(f"pip не найден. Пытаюсь скачать автономный pip.pyz: {pip_url}")
    try:
        urllib.request.urlretrieve(pip_url, PIP_ZIPAPP)
        return [sys.executable, str(PIP_ZIPAPP)]
    except Exception as exc:
        print(f"Не удалось скачать pip.pyz: {exc}")

    return None


def install_dependencies() -> bool:
    if deps_available():
        return True

    pip_command = find_pip_command()
    if not pip_command:
        print()
        print("На системе нет pip, а без него я не могу поставить зависимости.")
        print("Один раз выполни в терминале:")
        print("  sudo apt update && sudo apt install -y python3-pip")
        print()
        print("Если хочешь именно venv, можно сразу так:")
        print("  sudo apt update && sudo apt install -y python3-pip python3.12-venv")
        print()
        print("После этого запусти снова:")
        print("  ./start.sh")
        return False

    print("Ставлю зависимости локально в .deps ...")
    DEPS_DIR.mkdir(exist_ok=True)
    try:
        run(pip_command + ["install", "--upgrade", "--target", str(DEPS_DIR), "-r", str(REQUIREMENTS_FILE)])
    except subprocess.CalledProcessError:
        print("Не удалось поставить зависимости через pip.")
        return False

    return deps_available()


def local_webapp_ready() -> bool:
    base = f"http://127.0.0.1:{WEBAPP_PORT}"
    if health_endpoint_ok(base):
        return True
    return url_is_alive(base + "/", require_webapp_signature=True)


def wait_for_webapp(timeout: int = 20) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if local_webapp_ready():
            return True
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1)
            sock.connect_ex(("127.0.0.1", WEBAPP_PORT))
        time.sleep(1)
    return False


def start_webapp() -> subprocess.Popen | None:
    print()
    print("Запускаю WebApp: http://localhost:5000")
    if local_webapp_ready():
        print("WebApp уже запущен, использую текущий процесс.")
        return None

    env = extend_pythonpath()
    env["WEBAPP_HOST"] = "127.0.0.1"
    app_path = BASE_DIR / "webapp" / "app_simple.py"
    proc = subprocess.Popen(
        [sys.executable, str(app_path)],
        cwd=BASE_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    PROCESSES.append(proc)

    if wait_for_webapp():
        print("WebApp запущен.")
        return proc

    print("WebApp не ответил на порту 5000. Последний вывод:")
    show_process_output(proc, max_lines=20)
    return proc


def show_process_output(proc: subprocess.Popen, max_lines: int = 20) -> None:
    if not proc.stdout:
        return

    lines: list[str] = []

    def reader() -> None:
        try:
            for _ in range(max_lines):
                line = proc.stdout.readline()
                if not line:
                    break
                lines.append(line.rstrip())
        except Exception:
            pass

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    thread.join(timeout=2)
    for line in lines:
        print("  " + line)


def cloudflared_download_url() -> str | None:
    machine = platform.machine().lower()
    system = platform.system().lower()
    if system != "linux":
        return None
    if machine in {"x86_64", "amd64"}:
        return "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
    if machine in {"aarch64", "arm64"}:
        return "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64"
    return None


def prepare_cloudflared() -> Path | None:
    system_path = shutil.which("cloudflared")
    if system_path:
        return Path(system_path)

    if CLOUDFLARED_PATH.exists():
        CLOUDFLARED_PATH.chmod(0o755)
        return CLOUDFLARED_PATH

    url = cloudflared_download_url()
    if not url:
        return None

    print()
    print("cloudflared не найден. Пытаюсь скачать Linux-версию...")
    try:
        urllib.request.urlretrieve(url, CLOUDFLARED_PATH)
        CLOUDFLARED_PATH.chmod(0o755)
        print("cloudflared скачан.")
        return CLOUDFLARED_PATH
    except Exception as exc:
        print(f"Не удалось скачать cloudflared: {exc}")
        return None


def url_is_alive(url: str, require_webapp_signature: bool = False) -> bool:
    request = urllib.request.Request(url, headers={"User-Agent": "BeeTeacher/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=7) as response:
            status = getattr(response, "status", 200)
            body = response.read(8192).decode("utf-8", errors="ignore")
            if status >= 500:
                return False
            if "Error 1033" in body or "cloudflare tunnel error" in body.lower():
                return False
            lowered = body.lower()
            if "waiting for config" in lowered or "waiting for configuration" in lowered:
                return False
            if require_webapp_signature:
                if "beeteacher - mini app" not in lowered and "beeteacher" not in lowered:
                    return False
            return True
    except Exception:
        return False


def health_endpoint_ok(base_url: str) -> bool:
    health = base_url.rstrip("/") + "/health"
    request = urllib.request.Request(health, headers={"User-Agent": "BeeTeacher/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            if getattr(response, "status", 200) >= 500:
                return False
            body = response.read(64).decode("utf-8", errors="ignore").strip()
            return body == "ok"
    except Exception:
        return False


def webapp_public_ok(public_url: str) -> bool:
    """Проверка снаружи: сначала лёгкий /health, потом главная с подписью BeeTeacher."""
    base = public_url.strip().rstrip("/")
    if not base:
        return False
    if health_endpoint_ok(base):
        return True
    return url_is_alive(base + "/", require_webapp_signature=True)


def wait_for_url(url: str, timeout: int = 45) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if webapp_public_ok(url):
            return True
        time.sleep(2)
    return False


def ngrok_download_url() -> str | None:
    machine = platform.machine().lower()
    if machine in {"x86_64", "amd64"}:
        return "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-amd64.tgz"
    if machine in {"aarch64", "arm64"}:
        return "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-arm64.tgz"
    return None


def ensure_ngrok_binary() -> Path | None:
    system = shutil.which("ngrok")
    if system:
        return Path(system)
    if NGROK_PATH.exists():
        NGROK_PATH.chmod(0o755)
        return NGROK_PATH
    url = ngrok_download_url()
    if not url:
        return None
    print()
    print("Скачиваю ngrok (нужен для стабильного HTTPS Mini App)...")
    try:
        with urllib.request.urlopen(url, timeout=120) as response:
            data = response.read()
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for member in archive.getmembers():
                if member.isdir():
                    continue
                basename = member.name.rsplit("/", 1)[-1]
                if basename != "ngrok":
                    continue
                extracted = archive.extractfile(member)
                if not extracted:
                    continue
                NGROK_PATH.write_bytes(extracted.read())
                NGROK_PATH.chmod(0o755)
                print("ngrok сохранён в папку проекта.")
                return NGROK_PATH
    except Exception as exc:
        print(f"Не удалось скачать ngrok: {exc}")
    return None


def _read_ngrok_public_url() -> str | None:
    try:
        with urllib.request.urlopen(NGROK_API, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None
    for tunnel in payload.get("tunnels", []):
        public = tunnel.get("public_url", "")
        if public.startswith("https://"):
            return public.rstrip("/")
    return None


def start_ngrok_tunnel() -> str | None:
    token = os.environ.get("NGROK_AUTHTOKEN", "").strip()
    if not token:
        return None

    binary = ensure_ngrok_binary()
    if not binary:
        return None

    print()
    print("Запускаю ngrok (рекомендовано для Mini App; нужен NGROK_AUTHTOKEN в .env)...")
    env = os.environ.copy()
    env["PYTHONPATH"] = extend_pythonpath().get("PYTHONPATH", "")
    env["NGROK_AUTHTOKEN"] = token
    proc = subprocess.Popen(
        [
            str(binary),
            "http",
            f"http://127.0.0.1:{WEBAPP_PORT}",
            "--log=stdout",
        ],
        cwd=BASE_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    PROCESSES.append(proc)

    def drain_output() -> None:
        if not proc.stdout:
            return
        try:
            for _line in proc.stdout:
                pass
        except Exception:
            pass

    threading.Thread(target=drain_output, daemon=True).start()

    deadline = time.time() + 70
    while time.time() < deadline:
        if proc.poll() is not None:
            print("ngrok завершился неожиданно. Проверь NGROK_AUTHTOKEN и вывод выше.")
            return None
        public = _read_ngrok_public_url()
        if public and wait_for_url(public, timeout=25):
            print(f"ngrok готов: {public}")
            return public
        time.sleep(1)

    print("ngrok не выдал рабочий HTTPS URL за отведённое время.")
    return None


def extract_trycloudflare_url(line: str) -> str | None:
    for match in re.finditer(r"https://([a-zA-Z0-9-]+)\.trycloudflare\.com", line):
        subdomain = match.group(1).lower()
        if subdomain in {"api", "www"}:
            continue
        if "-" not in subdomain:
            continue
        return match.group(0)
    return None


def get_manual_webapp_url() -> str | None:
    manual_url = os.environ.get("WEBAPP_URL", "").strip()
    placeholder_domains = ("example.trycloudflare.com", "example.ngrok.io", "example.loca.lt")
    if any(domain in manual_url for domain in placeholder_domains):
        return None
    if manual_url and "trycloudflare.com" in manual_url:
        # trycloudflare очень часто отваливается и не подходит как постоянный WEBAPP_URL
        return None
    if manual_url:
        normalized = manual_url.strip().rstrip("/")
        if not webapp_public_ok(normalized):
            print(f"WEBAPP_URL недоступен ({manual_url}), игнорирую и ищу другой туннель...")
            return None
        print(f"Использую WEBAPP_URL из окружения: {normalized}")
        return normalized
    return None


def write_webapp_url_to_env(webapp_url: str) -> None:
    os.environ["WEBAPP_URL"] = webapp_url
    env_path = BASE_DIR / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    result = []
    updated = False
    for line in lines:
        if line.startswith("WEBAPP_URL="):
            result.append(f"WEBAPP_URL={webapp_url}")
            updated = True
        else:
            result.append(line)
    if not updated:
        result.append(f"WEBAPP_URL={webapp_url}")
    env_path.write_text("\n".join(result).rstrip() + "\n", encoding="utf-8")


def start_tunnel(attempt: int = 1) -> str | None:
    cloudflared = prepare_cloudflared()
    if not cloudflared:
        print()
        print("HTTPS-туннель не запущен: cloudflared не найден.")
        print("Mini App в Telegram требует HTTPS. Варианты:")
        print("  1. установить cloudflared и снова запустить ./start.sh")
        print("  2. запустить любой туннель вручную и передать URL так:")
        print("     WEBAPP_URL=https://example.trycloudflare.com ./start.sh")
        return None

    print()
    print("Запускаю HTTPS-туннель через cloudflared...")
    proc = subprocess.Popen(
        [
            str(cloudflared),
            "tunnel",
            "--protocol",
            "http2",
            "--url",
            f"http://localhost:{WEBAPP_PORT}",
        ],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    PROCESSES.append(proc)

    tunnel_url = None
    output_lines: list[str] = []

    def read_output() -> None:
        if not proc.stdout:
            return
        for line in proc.stdout:
            line = line.rstrip()
            output_lines.append(line)

    thread = threading.Thread(target=read_output, daemon=True)
    thread.start()

    deadline = time.time() + 60
    while time.time() < deadline:
        for line in output_lines:
            candidate = extract_trycloudflare_url(line)
            if candidate:
                tunnel_url = candidate
                break
        if tunnel_url:
            break
        time.sleep(1)

    if tunnel_url:
        if proc.poll() is None and wait_for_url(tunnel_url, timeout=45):
            print(f"Туннель готов: {tunnel_url}")
            return tunnel_url
        print(f"Туннель поднялся, но URL недоступен: {tunnel_url}")
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                pass
        if attempt < 3:
            print(f"Повторяю запуск туннеля (попытка {attempt + 1}/3)...")
            return start_tunnel(attempt + 1)
        print("Не удалось получить стабильный URL туннеля после 3 попыток.")
        return None

    print("Не удалось автоматически получить URL туннеля.")
    for line in output_lines[-15:]:
        print("  " + line)
    return None


def start_localtunnel() -> str | None:
    npx_path = shutil.which("npx")
    if not npx_path:
        return None

    print()
    print("Пробую альтернативный туннель: localtunnel (npx)...")
    proc = subprocess.Popen(
        [npx_path, "--yes", "localtunnel", "--port", str(WEBAPP_PORT)],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    PROCESSES.append(proc)

    output_lines: list[str] = []

    def read_output() -> None:
        if not proc.stdout:
            return
        for line in proc.stdout:
            output_lines.append(line.rstrip())

    thread = threading.Thread(target=read_output, daemon=True)
    thread.start()

    deadline = time.time() + 35
    url = None
    while time.time() < deadline:
        for line in output_lines:
            match = re.search(r"https://[a-zA-Z0-9-]+\.loca\.lt", line)
            if match:
                url = match.group(0)
                break
            match = re.search(r"your url is:\s*(https://[^\s]+)", line, flags=re.IGNORECASE)
            if match:
                url = match.group(1)
                break
        if url:
            break
        time.sleep(1)

    if url and url_is_alive(url, require_webapp_signature=True):
        print(f"LocalTunnel готов: {url}")
        return url

    print("LocalTunnel не дал рабочий URL.")
    for line in output_lines[-10:]:
        print("  " + line)
    return None


def start_pinggy_tunnel() -> str | None:
    ssh_path = shutil.which("ssh")
    if not ssh_path:
        return None

    print()
    print("Пробую HTTPS-туннель: Pinggy (ssh)...")
    proc = subprocess.Popen(
        [
            ssh_path,
            "-p",
            "443",
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "ServerAliveInterval=15",
            "-R0:localhost:5000",
            "a.pinggy.io",
        ],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    PROCESSES.append(proc)

    output_lines: list[str] = []

    def read_output() -> None:
        if not proc.stdout:
            return
        for line in proc.stdout:
            output_lines.append(line.rstrip())

    thread = threading.Thread(target=read_output, daemon=True)
    thread.start()

    deadline = time.time() + 35
    url = None
    while time.time() < deadline:
        for line in output_lines:
            match = re.search(r"https://[a-zA-Z0-9-]+\.run\.pinggy-free\.link", line)
            if match:
                url = match.group(0)
                break
        if url:
            break
        time.sleep(1)

    if url and wait_for_url(url, timeout=45):
        print(f"Pinggy туннель готов: {url}")
        return url

    print("Pinggy не дал рабочий URL.")
    for line in output_lines[-10:]:
        print("  " + line)
    return None


def start_serveo_tunnel() -> str | None:
    ssh_path = shutil.which("ssh")
    if not ssh_path:
        return None

    print()
    print("Пробую HTTPS-туннель: Serveo (ssh)...")
    proc = subprocess.Popen(
        [
            ssh_path,
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "ServerAliveInterval=15",
            "-R",
            f"80:localhost:{WEBAPP_PORT}",
            "serveo.net",
        ],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    PROCESSES.append(proc)

    output_lines: list[str] = []

    def read_output() -> None:
        if not proc.stdout:
            return
        for line in proc.stdout:
            output_lines.append(line.rstrip())

    thread = threading.Thread(target=read_output, daemon=True)
    thread.start()

    deadline = time.time() + 45
    url = None
    while time.time() < deadline:
        for line in output_lines:
            match = re.search(r"https://[a-zA-Z0-9.-]+\.serveousercontent\.com", line)
            if match:
                url = match.group(0)
                break
        if url:
            break
        time.sleep(1)

    if url and wait_for_url(url, timeout=30):
        print(f"Serveo туннель готов: {url}")
        return url

    print("Serveo не дал рабочий URL.")
    for line in output_lines[-10:]:
        print("  " + line)
    return None


def start_localhost_run_tunnel() -> str | None:
    ssh_path = shutil.which("ssh")
    if not ssh_path:
        return None

    print()
    print("Пробую альтернативный туннель: localhost.run (ssh)...")
    proc = subprocess.Popen(
        [
            ssh_path,
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "ServerAliveInterval=30",
            "-R",
            f"80:localhost:{WEBAPP_PORT}",
            "nokey@localhost.run",
        ],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    PROCESSES.append(proc)

    output_lines: list[str] = []

    def read_output() -> None:
        if not proc.stdout:
            return
        for line in proc.stdout:
            output_lines.append(line.rstrip())

    thread = threading.Thread(target=read_output, daemon=True)
    thread.start()

    deadline = time.time() + 35
    url = None
    while time.time() < deadline:
        for line in output_lines:
            match = re.search(r"https://[a-zA-Z0-9.-]+\.lhr\.life", line)
            if match:
                url = match.group(0)
                break
            match = re.search(r"https://[a-zA-Z0-9.-]+\.localhost\.run", line)
            if match:
                candidate = match.group(0)
                if "admin.localhost.run" not in candidate.lower():
                    url = candidate
                break
        if url:
            break
        time.sleep(1)

    if url and url_is_alive(url, require_webapp_signature=True):
        print(f"localhost.run туннель готов: {url}")
        return url

    print("localhost.run не дал рабочий URL.")
    for line in output_lines[-10:]:
        print("  " + line)
    return None


def init_database() -> bool:
    print()
    print("Инициализирую базу данных...")
    env = extend_pythonpath()
    try:
        run([sys.executable, str(BASE_DIR / "models.py")], env=env)
        return True
    except subprocess.CalledProcessError:
        print("Не удалось инициализировать БД.")
        return False


def start_bot(webapp_url: str | None) -> subprocess.Popen:
    print()
    print("Запускаю Telegram-бота...")
    env = extend_pythonpath()
    env["WEBAPP_URL"] = webapp_url or ""
    proc = subprocess.Popen([sys.executable, str(BASE_DIR / "bot.py")], cwd=BASE_DIR, env=env)
    PROCESSES.append(proc)
    return proc


async def _publish_telegram_webapp_async(webapp_url: str) -> bool:
    from aiogram import Bot, types
    from aiogram.client.default import DefaultBotProperties
    from aiogram.client.session.aiohttp import AiohttpSession
    from aiogram.enums import ParseMode

    from config import BOT_TOKEN, TELEGRAM_PROXY_URL

    webapp_url = webapp_url.strip().rstrip("/")

    if not BOT_TOKEN:
        print("BOT_TOKEN не задан, не могу обновить кнопку Mini App.")
        return False

    session = AiohttpSession(proxy=TELEGRAM_PROXY_URL) if TELEGRAM_PROXY_URL else None
    bot = Bot(BOT_TOKEN, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    try:
        await bot.delete_webhook(drop_pending_updates=False)
        menu = types.MenuButtonWebApp(text="Mini App", web_app=types.WebAppInfo(url=webapp_url))
        await bot.set_chat_menu_button(menu_button=menu)

        keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    types.InlineKeyboardButton(
                        text="🌐 Открыть Mini App",
                        web_app=types.WebAppInfo(url=webapp_url),
                    )
                ]
            ]
        )
        reply_keyboard = types.ReplyKeyboardMarkup(
            keyboard=[
                [
                    types.KeyboardButton(
                        text="🌐 Открыть Mini App",
                        web_app=types.WebAppInfo(url=webapp_url),
                    )
                ]
            ],
            resize_keyboard=True,
            is_persistent=True,
        )

        db_path = BASE_DIR / "bot_database.db"
        chat_ids: list[int] = []
        if db_path.exists():
            try:
                conn = sqlite3.connect(db_path)
                cursor = conn.cursor()
                cursor.execute("SELECT telegram_id FROM users")
                chat_ids = [int(row[0]) for row in cursor.fetchall() if int(row[0]) > 100000]
                conn.close()
            except sqlite3.Error as exc:
                print(f"Не смог прочитать пользователей из БД: {exc}")

        for chat_id in chat_ids:
            try:
                await bot.set_chat_menu_button(chat_id=chat_id, menu_button=menu)
                await bot.send_message(
                    chat_id,
                    f"Mini App запущен и проверен:\n{webapp_url}",
                    reply_markup=keyboard,
                )
                await bot.send_message(
                    chat_id,
                    "Кнопка Mini App также добавлена снизу.",
                    reply_markup=reply_keyboard,
                )
            except Exception as exc:
                print(f"Не смог отправить кнопку пользователю {chat_id}: {exc}")

        print("✅ Кнопка Mini App обновлена в Telegram.")
        return True
    except Exception as exc:
        print(f"Не удалось обновить кнопку Mini App в Telegram: {exc}")
        return False
    finally:
        await bot.session.close()


def publish_telegram_webapp(webapp_url: str) -> bool:
    return asyncio.run(_publish_telegram_webapp_async(webapp_url))


def cleanup(signum: int | None = None, frame=None) -> None:
    print()
    print("Останавливаю процессы...")
    for proc in reversed(PROCESSES):
        if proc.poll() is None:
            try:
                proc.terminate()
            except PermissionError:
                # На некоторых окружениях (песочница/ограничения ОС) SIGTERM может
                # быть запрещён, поэтому не падаем при очистке.
                continue
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    print("Готово.")
    release_run_lock()


def main() -> int:
    print_header()
    load_local_env()
    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)
    stop_existing_beeteacher_processes()
    if not acquire_run_lock():
        return 1

    try:
        if not install_dependencies():
            return 1

        if not init_database():
            return 1

        start_webapp()
        tunnel_url = get_manual_webapp_url()
        if not tunnel_url:
            tunnel_url = start_ngrok_tunnel()
        if not tunnel_url:
            tunnel_url = start_pinggy_tunnel()
        if not tunnel_url:
            tunnel_url = start_serveo_tunnel()
        if not tunnel_url:
            tunnel_url = start_localhost_run_tunnel()
        if not tunnel_url:
            tunnel_url = start_localtunnel()
        if not tunnel_url:
            print()
            print("Пробую резервный Cloudflare Tunnel.")
            tunnel_url = start_tunnel()
        if not tunnel_url:
            print()
            print("❌ Не удалось получить рабочий HTTPS URL для Mini App.")
            print("Бот не запускаю, потому что без HTTPS кнопка Mini App снова будет отсутствовать.")
            print()
            print("Самый устойчивый вариант: добавь в .env строку NGROK_AUTHTOKEN=... (ngrok.com → Authtoken).")
            cleanup()
            return 2

        tunnel_url = tunnel_url.strip().rstrip("/")
        write_webapp_url_to_env(tunnel_url)
        publish_telegram_webapp(tunnel_url)

        bot_proc = start_bot(tunnel_url)
        time.sleep(2)
        if bot_proc.poll() is not None:
            print("⚠️ Бот завершился сразу после запуска. Посмотри ошибки выше.")
            print("🌐 WebApp остаётся запущенным. Можно продолжать работать через браузер/mini app URL.")
            print("Для остановки WebApp нажми Ctrl+C.")
            while True:
                time.sleep(1)

        print()
        print("=" * 58)
        print("Запуск выполнен.")
        print("WebApp в браузере: http://localhost:5000")
        if tunnel_url:
            print(f"Mini App URL для Telegram: {tunnel_url}")
            print("В боте нажми /start, должна появиться кнопка 'Открыть Mini App'.")
        else:
            print("Mini App в Telegram без HTTPS-туннеля не появится, но WebApp открыт локально.")
        print("Для остановки нажми Ctrl+C.")
        print("=" * 58)

        try:
            return bot_proc.wait()
        finally:
            cleanup()
    finally:
        release_run_lock()


if __name__ == "__main__":
    raise SystemExit(main())
