"""Private local PostgreSQL snapshot + referenced immutable files, never reset/drop."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from application.config import Config
from scripts.local_runtime import atomic_json, private_directory, local_database_url


def safe_path(root, relative):
    rel = PurePosixPath(relative)
    if not relative or rel.is_absolute() or any(part in (".", "..", "") for part in relative.split("/")) or "\\" in relative:
        raise ValueError("Unsafe bundle path")
    path = Path(root) / relative
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("Symlink or escaped bundle path")
    return path


def digest(path):
    sha = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(block)
            sha.update(block)
    return {"sha256": sha.hexdigest(), "size": size}


def local_url(uri):
    return local_database_url(uri)


def pg_environment(url):
    env = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
    env.update({"PGDATABASE": url.database, "PGHOST": url.host or url.query.get("host", ""),
        "PGPORT": str(url.port or url.query.get("port", 5432)), "PGUSER": url.username or os.environ.get("USER", ""),
        "PGPASSWORD": url.password or "", "PGCONNECT_TIMEOUT": "5"})
    return env


def pg_tool(name, args, url):
    binary = Path("/usr/lib/postgresql/16/bin") / name
    executable = str(binary) if binary.exists() else shutil.which(name)
    if not executable:
        raise ValueError("PostgreSQL client tools required")
    result = subprocess.run([executable, *args], env=pg_environment(url), capture_output=True, timeout=180)
    if result.returncode:
        raise ValueError("PostgreSQL operation failed; target left intact for inspection")


def backup(output, database_name):
    from sqlalchemy import create_engine, text
    url = local_url(Config.SQLALCHEMY_DATABASE_URI)
    if Config.ENVIRONMENT not in ("demo", "test", "development") or database_name != url.database:
        raise ValueError("Explicit local source database confirmation required")
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Backup output must be new")
    private_directory(output)
    manifest = {"version": 1, "format": "ecg-local-private-v1", "consistency": "PostgreSQL exported repeatable-read snapshot; immutable referenced files; SQLite backup API at independent local instant", "files": {}, "models": {}, "missing": [], "sqlite": []}

    def include(source_root, relative, destination, expected=None):
        source = safe_path(source_root, relative)
        target = safe_path(output, destination)
        target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        before = digest(source)
        if expected and before["sha256"] != expected:
            raise ValueError("Referenced file checksum mismatch")
        if destination not in manifest["files"]:
            with source.open("rb") as src, target.open("xb") as dst:
                target.chmod(0o600)
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())
        if digest(target) != before or digest(source) != before:
            raise ValueError("Source changed during backup")
        manifest["files"][destination] = before

    engine = create_engine(url, isolation_level="REPEATABLE READ")
    try:
        with engine.connect() as connection, connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            if connection.execute(text("SHOW server_version_num")).scalar_one()[:2] != "16":
                raise ValueError("PostgreSQL16 required for this restore protocol")
            snapshot = connection.execute(text("SELECT pg_export_snapshot()")).scalar_one()
            pg_tool("pg_dump", ["--format=custom", "--no-owner", "--no-acl", "--snapshot=" + snapshot, "--file=" + str(output / "database.dump")], url)
            (output / "database.dump").chmod(0o600)
            manifest["files"]["database.dump"] = digest(output / "database.dump")
            for row in connection.execute(text("SELECT id, state, file_ref, checksum FROM ecg_segments")).mappings():
                if row["state"] == "ready":
                    if row["file_ref"] != row["id"] + ".f32":
                        raise ValueError("Invalid ECG reference")
                    include(Config.ECG_STORAGE_PATH, row["file_ref"], "ecg/" + row["file_ref"], row["checksum"])
                else:
                    manifest["missing"].append({"kind": "ecg", "id": row["id"], "state": row["state"]})
            for row in connection.execute(text("SELECT id, precision, provenance_json, file_path FROM ai_models")).mappings():
                provenance = row["provenance_json"]
                if isinstance(provenance, dict) and provenance.get("status") == "verified":
                    run = provenance.get("run_id", "")
                    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", run) or row["precision"] not in ("FP32", "INT8"):
                        raise ValueError("Invalid model provenance")
                    run_root = safe_path(Config.MODEL_RESEARCH_DIR, run)
                    relative = run + "/model_" + row["precision"].lower() + ".onnx"
                    if digest(safe_path(Config.MODEL_RESEARCH_DIR, relative))["sha256"] != provenance.get("artifact_sha256"):
                        raise ValueError("Model checksum mismatch")
                    for source in sorted(run_root.rglob("*")):
                        if source.is_symlink():
                            raise ValueError("Model symlink forbidden")
                        if source.is_file():
                            rel = source.relative_to(Path(Config.MODEL_RESEARCH_DIR)).as_posix()
                            include(Config.MODEL_RESEARCH_DIR, rel, "research/" + rel)
                    manifest["models"][row["id"]] = "research/" + relative
                elif row["file_path"]:
                    raise ValueError("Legacy model file requires explicit provenance reconciliation")
            for row in connection.execute(text("SELECT id, input_json FROM ai_analysis_jobs")).mappings():
                metadata = row["input_json"]
                include(Config.AI_JOB_STORAGE_PATH, row["id"] + "/input.npy", "ai_jobs/" + row["id"] + "/input.npy", metadata["sha256"])
                if metadata["model"].get("backend") == "onnxruntime":
                    include(Config.AI_JOB_STORAGE_PATH, row["id"] + "/model.onnx", "ai_jobs/" + row["id"] + "/model.onnx", metadata["model"]["checksum"])
                # Authoritative completed results live in PostgreSQL; runner scratch result.json is omitted.
        sqlite_sources = [Path(Config.EDGE_OFFLINE_DB_PATH), Path(Config.WEARABLE_STATE_DB_PATH)] + list(Path(Config.WEARABLE_STATE_DB_PATH).parent.glob(Path(Config.WEARABLE_STATE_DB_PATH).name + ".*"))
        for source in sqlite_sources:
            if not source.exists() or source.name.endswith(("-wal", "-shm")):
                continue
            safe_path(source.parent, source.name)
            destination = "sqlite/" + source.name
            target = safe_path(output, destination)
            target.parent.mkdir(mode=0o700, exist_ok=True)
            with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as src, sqlite3.connect(target) as dst:
                src.backup(dst)
            target.chmod(0o600)
            manifest["files"][destination] = digest(target)
            manifest["sqlite"].append(destination)
        atomic_json(output / "manifest.json", manifest)
        print("Backup complete: PostgreSQL snapshot and referenced private files verified.")
    finally:
        engine.dispose()


def verify_bundle(bundle):
    bundle = Path(bundle).absolute()
    manifest_path = safe_path(bundle, "manifest.json")
    if manifest_path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Manifest exceeds limit")
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("version") != 1 or manifest.get("format") != "ecg-local-private-v1" or not isinstance(manifest.get("files"), dict) or "database.dump" not in manifest["files"]:
        raise ValueError("Invalid backup manifest")
    for relative, expected in manifest["files"].items():
        if relative != "database.dump" and relative.split("/")[0] not in ("ecg", "research", "ai_jobs", "sqlite"):
            raise ValueError("Unknown backup file kind")
        path = safe_path(bundle, relative)
        if not path.is_file() or digest(path) != expected:
            raise ValueError("Backup integrity verification failed")
    actual = set()
    for path in bundle.rglob("*"):
        if path.is_symlink():
            raise ValueError("Bundle symlinks forbidden")
        if path.is_file() and path.name != "manifest.json":
            actual.add(path.relative_to(bundle).as_posix())
    if actual != set(manifest["files"]):
        raise ValueError("Unlisted backup files")
    for model_id, relative in manifest.get("models", {}).items():
        if not re.fullmatch(r"[a-f0-9-]{36}", model_id) or relative not in manifest["files"] or not relative.startswith("research/"):
            raise ValueError("Invalid restored model mapping")
    return manifest


def restore(bundle, target_root, target_uri):
    from sqlalchemy import create_engine, text
    url = local_url(target_uri)
    if not re.fullmatch(r"ecg_restore_[a-z0-9_]+", url.database) or url.database == local_url(Config.SQLALCHEMY_DATABASE_URI).database:
        raise ValueError("Target requires distinct temporary database named ecg_restore_*")
    target = Path(target_root).absolute()
    if target.exists() or not target.is_relative_to(Path(tempfile.gettempdir())):
        raise ValueError("Restore root must be new and under system temporary directory")
    manifest = verify_bundle(bundle)
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            if connection.execute(text("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'")).scalar_one():
                raise ValueError("Restore database must be empty; never drop/reset")
            if connection.execute(text("SHOW server_version_num")).scalar_one()[:2] != "16":
                raise ValueError("PostgreSQL16 target required")
        private_directory(target)
        for relative in manifest["files"]:
            if relative == "database.dump":
                continue
            source, destination = safe_path(bundle, relative), safe_path(target, relative)
            destination.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            with source.open("rb") as src, destination.open("xb") as dst:
                destination.chmod(0o600)
                shutil.copyfileobj(src, dst)
            if digest(destination) != manifest["files"][relative]:
                raise ValueError("Restore file verification failed")
        pg_tool("pg_restore", ["--exit-on-error", "--single-transaction", "--no-owner", "--no-acl", "--dbname=" + url.database, str(Path(bundle) / "database.dump")], url)
        with engine.begin() as connection:
            for model_id, relative in manifest.get("models", {}).items():
                connection.execute(text("UPDATE ai_models SET file_path=:path WHERE id=:id"), {"path": str(safe_path(target, relative)), "id": model_id})
        atomic_json(target / "restore.json", {"version": 1, "ecg_storage": str(target / "ecg"), "research_storage": str(target / "research"), "ai_job_storage": str(target / "ai_jobs"), "sqlite": manifest["sqlite"], "database_name": url.database, "activation": "none; restore does not start workers or providers"})
        print("Restore complete: new temporary database/private root; no application started.")
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    save = sub.add_parser("backup")
    save.add_argument("--output", required=True)
    save.add_argument("--database-name", required=True)
    load = sub.add_parser("restore")
    load.add_argument("--bundle", required=True)
    load.add_argument("--target-root", required=True)
    args = parser.parse_args()
    try:
        if args.command == "backup":
            backup(args.output, args.database_name)
        else:
            restore(args.bundle, args.target_root, os.environ.get("ECG_RESTORE_DATABASE_URI", ""))
    except Exception:
        print("Backup/restore failed validation or I/O; no drop/reset performed. Incomplete new output retained for inspection.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
