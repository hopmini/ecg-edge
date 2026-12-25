"""Linux local supervisor: bounded probes, private state, exact pidfd termination."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import secrets
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def private_directory(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise RuntimeError("Runtime symlinks are forbidden")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise RuntimeError("Runtime directory requires current ownership and mode 0700")
    return path


def atomic_json(path, value):
    temporary = path.with_name(path.name + "." + secrets.token_hex(8))
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        fd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        temporary.unlink(missing_ok=True)


def identify(pid):
    if type(pid) is not int or pid <= 1:
        raise RuntimeError("Invalid process identity")
    proc = Path("/proc") / str(pid)
    try:
        stat = (proc / "stat").read_text().rsplit(")", 1)[1].split()
        if stat[0] == "Z":
            return None
        return {"pid": pid, "start_ticks": int(stat[19]), "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            "executable": str((proc / "exe").resolve(strict=True)),
            "command": (proc / "cmdline").read_bytes().decode().rstrip("\0").split("\0"),
            "cwd": str((proc / "cwd").resolve(strict=True))}
    except FileNotFoundError:
        return None


def same_process(record):
    actual = identify(record.get("pid"))
    if actual is None:
        return False
    if any(actual[key] != record.get(key) for key in actual):
        raise RuntimeError("Process identity mismatch; manifest preserved and PID not signaled")
    return True


def stop_process(record, timeout=8):
    try:
        fd = os.pidfd_open(record["pid"])
    except ProcessLookupError:
        return
    try:
        if not same_process(record):
            return
        signal.pidfd_send_signal(fd, signal.SIGTERM)
        if not select.select([fd], [], [], timeout)[0]:
            signal.pidfd_send_signal(fd, signal.SIGKILL)
            if not select.select([fd], [], [], 2)[0]:
                raise RuntimeError("Owned process stop deadline exceeded")
    finally:
        os.close(fd)


def stop_child(child):
    # Direct unreaped child ownership survives argv/cwd changes without PID reuse.
    child.terminate()
    try:
        child.wait(timeout=8)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=2)


@contextmanager
def runtime_lock(runtime):
    fd = os.open(runtime / "control.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    except BlockingIOError:
        raise RuntimeError("Another start/stop operation holds runtime lock") from None
    finally:
        os.close(fd)


def read_manifest(runtime):
    path = runtime / "processes.json"
    if not path.exists():
        return None
    if path.is_symlink():
        raise RuntimeError("Unsafe manifest")
    try:
        value = json.loads(path.read_text())
        if (not isinstance(value, dict) or type(value.get("version")) is not int or value["version"] != 1
                or value.get("workspace") != str(ROOT) or not isinstance(value.get("attempt"), str)
                or not re.fullmatch(r"[a-f0-9]{24}", value["attempt"])
                or not isinstance(value.get("processes"), list)):
            raise ValueError()
        names = set()
        for row in value["processes"]:
            if not isinstance(row, dict) or any(key not in row for key in ("name", "pid", "start_ticks", "boot_id", "executable", "command", "cwd")):
                raise ValueError()
            if row["name"] not in {"redis", "server", "edge", "scanner", "simulator"} or row["name"] in names:
                raise ValueError()
            names.add(row["name"])
            if row["name"] != "redis" and row["cwd"] != str(ROOT):
                raise ValueError()
            if row["name"] == "redis" and row["cwd"] != str(runtime / "redis"):
                raise ValueError()
            if (not isinstance(row["command"], list) or not row["command"] or not all(isinstance(arg, str) and "\0" not in arg for arg in row["command"])
                    or type(row["start_ticks"]) is not int or row["start_ticks"] <= 0
                    or not isinstance(row["boot_id"], str) or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", row["boot_id"])
                    or not isinstance(row["executable"], str) or not Path(row["executable"]).is_absolute()):
                raise ValueError()
            if row["name"] != "redis" and (row["command"][:2] != [str(ROOT / ".venv/bin/python"), str(ROOT / "manage.py")] or row["command"][2] != {"server": "run", "edge": "run_edge", "scanner": "run_scanner", "simulator": "run_simulator"}[row["name"]]):
                raise ValueError()
            if row["name"] == "redis" and Path(row["executable"]).name not in ("redis-server", "redis-check-rdb"):
                raise ValueError()
            if type(row["pid"]) is not int or row["pid"] <= 1:
                raise ValueError()
        return value
    except (ValueError, KeyError, TypeError, IndexError):
        raise RuntimeError("Malformed manifest; no process touched") from None


def wait_until(probe, children, timeout=35):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if any(p.poll() is not None for p in children):
            raise RuntimeError("Owned child exited before readiness")
        try:
            if probe():
                return
        except (OSError, ValueError):
            pass
        time.sleep(.1)
    raise RuntimeError("Readiness deadline exceeded")


def http_ready(url):
    with urlopen(url, timeout=2) as response:
        return response.status == 200


def local_database_url(uri):
    from sqlalchemy.engine import make_url
    try:
        if any(os.environ.get(key) for key in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE")):
            raise ValueError()
        url = make_url(uri)
        if url.drivername not in ("postgresql", "postgresql+psycopg2") or set(url.query) - {"host", "port"}:
            raise ValueError()
        if url.host is not None and "host" in url.query or url.port is not None and "port" in url.query:
            raise ValueError()
        host = url.query.get("host", url.host)
        port = url.query.get("port", url.port or 5432)
        if not isinstance(host, str) or not isinstance(port, (str, int)) or isinstance(port, bool):
            raise ValueError()
        if host not in ("localhost", "127.0.0.1", "::1") and not (host.startswith("/") and "," not in host and not any(c.isspace() for c in host)):
            raise ValueError()
        if not url.database or "\0" in url.database or not 1 <= int(port) <= 65535:
            raise ValueError()
        if host.startswith("/"):
            return url.set(host=None, port=None, query={"host": host, "port": str(int(port))})
        return url.set(host=host, port=int(port), query={})
    except Exception:
        raise RuntimeError("Unambiguous local PostgreSQL connection required; query overrides/services forbidden") from None


def configured_environment(runtime):
    env = os.environ.copy()
    if env.get("ENVIRONMENT") not in ("demo", "test", "development"):
        raise RuntimeError("Explicit local ENVIRONMENT=demo/test/development required")
    try:
        url = local_database_url(env.get("SQLALCHEMY_DATABASE_URI", ""))
        if url.database != env.get("LOCAL_DATABASE_NAME"):
            raise ValueError()
    except Exception:
        raise RuntimeError("Explicit local PostgreSQL URI and matching LOCAL_DATABASE_NAME required") from None
    env["SQLALCHEMY_DATABASE_URI"] = url.render_as_string(hide_password=False)
    private = runtime / "credentials.json"
    if private.is_symlink():
        raise RuntimeError("Unsafe credentials file")
    if not private.exists():
        atomic_json(private, {name: secrets.token_urlsafe(32) for name in ("JWT_SECRET_KEY", "EDGE_API_KEY", "EDGE_STATUS_TOKEN")})
    for name, value in json.loads(private.read_text()).items():
        env.setdefault(name, value)
    env.update({"RUNTIME_DIR": str(runtime), "APP_HOST": "127.0.0.1", "STREAM_TRANSPORT": "redis", "NOTIFICATION_MODE": "sink", "NOTIFICATION_ALLOW_EXTERNAL": "false", "TELEGRAM_BOT_TOKEN": "", "SMTP_HOST": "", "GEMINI_API_KEY": ""})
    for name, relative in {"ECG_STORAGE_PATH": "ecg", "AI_JOB_STORAGE_PATH": "ai_jobs", "EDGE_OFFLINE_DB_PATH": "edge.db", "WEARABLE_STATE_DB_PATH": "wearable.db"}.items():
        env.setdefault(name, str(runtime / relative))
    env.setdefault("APP_PORT", "8088")
    env.setdefault("EDGE_STATUS_PORT", "8787")
    env["CLOUD_API_URL"] = "http://127.0.0.1:" + env["APP_PORT"]
    return env


def start(runtime):
    old = read_manifest(runtime)
    if old and any([same_process(row) for row in old["processes"]]):
        print("Already managed; no duplicate processes started. Check ops health for capability.")
        return
    env = configured_environment(runtime)
    for port in (int(env["APP_PORT"]), int(env["EDGE_STATUS_PORT"])):
        with socket.socket() as check:
            check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            check.bind(("127.0.0.1", port))
    children, records = [], []
    manifest = {"version": 1, "workspace": str(ROOT), "attempt": secrets.token_hex(12), "processes": records}
    attempt = private_directory(runtime / manifest["attempt"])
    python = str(ROOT / ".venv/bin/python")

    def launch(name, command):
        fd = os.open(attempt / (name + ".log"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            child_env = env.copy()
            if name != "server":
                child_env.pop("GROQ_API_KEY", None)
            child = subprocess.Popen(command, cwd=ROOT, env=child_env, stdin=subprocess.DEVNULL, stdout=fd, stderr=fd, start_new_session=True)
        finally:
            os.close(fd)
        try:
            record = identify(child.pid)
            if record is None:
                raise RuntimeError("Owned child exited during launch")
            records.append({"name": name, **record})
            atomic_json(runtime / "processes.json", manifest)
        except BaseException:
            stop_child(child)
            if records and records[-1].get("pid") == child.pid:
                records.pop()
            raise
        children.append(child)
        return child

    try:
        import redis
        if not env.get("REDIS_URI"):
            binary = shutil.which("redis-server")
            if not binary:
                raise RuntimeError("Install Redis explicitly before startup")
            redis_dir = private_directory(runtime / "redis")
            redis_socket = redis_dir / "broker.sock"
            if redis_socket.exists():
                raise RuntimeError("Existing broker socket requires operator reconciliation")
            env["REDIS_URI"] = "unix://" + str(redis_socket) + "?db=0"
            launch("redis", [binary, "--port", "0", "--unixsocket", str(redis_socket), "--unixsocketperm", "700", "--dir", str(redis_dir), "--appendonly", "yes", "--appendfsync", "always", "--save", ""])
        broker = redis.Redis.from_url(env["REDIS_URI"], socket_timeout=1, socket_connect_timeout=1)
        def ping():
            try:
                return broker.ping()
            except redis.RedisError:
                return False
        wait_until(ping, children)
        if records and records[0]["name"] == "redis":
            records[0].update(identify(children[0].pid))
            atomic_json(runtime / "processes.json", manifest)
        try:
            info = broker.info("persistence")
            durable = info.get("aof_enabled") and info.get("aof_last_write_status") == "ok"
        except redis.RedisError:
            durable = False
        print("Broker persistence: " + ("AOF enabled" if durable else "degraded/unverified"))
        for command in ("migrate", "init_db"):
            with (attempt / (command + ".log")).open("xb") as log:
                Path(log.name).chmod(0o600)
                result = subprocess.run([python, str(ROOT / "manage.py"), command], cwd=ROOT, env=env, stdout=log, stderr=log, timeout=90)
            if result.returncode:
                raise RuntimeError("Migration/seed failed; private attempt logs retained")
        launch("server", [python, str(ROOT / "manage.py"), "run"])
        wait_until(lambda: http_ready(env["CLOUD_API_URL"] + "/readycheck"), children)
        launch("edge", [python, str(ROOT / "manage.py"), "run_edge"])
        wait_until(lambda: http_ready("http://127.0.0.1:" + env["EDGE_STATUS_PORT"] + "/health"), children)
        launch("scanner", [python, str(ROOT / "manage.py"), "run_scanner", "--interval", "2"])
        launch("simulator", [python, str(ROOT / "manage.py"), "run_simulator", "--multi", "--scenario", "normal"])
        def fresh():
            for row in records:
                if row["name"] in ("edge", "scanner", "simulator"):
                    value = json.loads((runtime / (row["name"] + ".heartbeat")).read_text())
                    if value["pid"] != row["pid"] or time.time() - value["observed_at"] > 15:
                        return False
            return True
        wait_until(fresh, children)
        print("Managed API/dependencies/workers ready: " + env["CLOUD_API_URL"])
        print("ECG/model/data freshness remains separate: /api/v1/ops/health (admin).")
    except BaseException:
        failures = []
        for child in reversed(children):
            try:
                stop_child(child)
            except Exception:
                failures.append(child.pid)
        if failures:
            atomic_json(runtime / "processes.json", manifest)
            raise RuntimeError("Partial startup cleanup failed; manifest retained") from None
        (runtime / "processes.json").unlink(missing_ok=True)
        raise


def stop(runtime):
    manifest = read_manifest(runtime)
    if manifest is None:
        print("No managed manifest; no process touched.")
        return
    for row in manifest["processes"]:
        same_process(row)
    for row in reversed(manifest["processes"]):
        stop_process(row)
    (runtime / "processes.json").unlink()
    print("Managed processes stopped; data and private logs preserved.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("start", "stop"))
    args = parser.parse_args()
    try:
        runtime = private_directory(os.environ.get("RUNTIME_DIR", str(ROOT / ".local-runtime")))
        with runtime_lock(runtime):
            (start if args.action == "start" else stop)(runtime)
    except Exception as exc:
        print("Local operation failed: " + (str(exc) if type(exc) is RuntimeError else type(exc).__name__), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
