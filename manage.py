"""CLI quản lý ứng dụng & jobs (tương tự cdp/manage.py)."""

import sys
from datetime import datetime, timedelta, timezone
from os.path import abspath, dirname, join

sys.path.insert(0, dirname(abspath(__file__)))

import click
import uvicorn

from application import database as db_module
from application.config import BASE_DIR, Config
from application.database import create_all_tables, init_database


@click.group()
def cli():
    """ECG Edge Alert Management CLI."""


@cli.command("run")
@click.option("--host", default=Config.APP_HOST, help="Bind host")
@click.option("--port", default=Config.APP_PORT, type=int, help="Bind port")
@click.option("--reload", is_flag=True, default=False, help="Enable auto-reload")
def run_server(host: str, port: int, reload: bool):
    """Chạy FastAPI Cloud API & Realtime Dashboard."""
    uvicorn.run("application.server:app", host=host, port=port, reload=reload, proxy_headers=False)


@cli.command("migrate")
@click.option("--remove-clinic-data", is_flag=True, help="After backup, explicitly allow deletion of obsolete clinic records")
def migrate(remove_clinic_data: bool):
    """Nâng schema ECG; xóa dữ liệu phòng khám cũ cần cờ xác nhận sau sao lưu."""
    from alembic import command
    from alembic.config import Config as AlembicConfig

    config = AlembicConfig(join(BASE_DIR, "alembic.ini"))
    config.set_main_option("script_location", join(BASE_DIR, "alembic"))
    config.set_main_option("sqlalchemy.url", Config.SQLALCHEMY_DATABASE_URI.replace("%", "%%"))
    from types import SimpleNamespace
    config.cmd_opts = SimpleNamespace(x=["remove_clinic_data=true"] if remove_clinic_data else [])
    command.upgrade(config, "head")
    click.echo("OK: ECG schema upgraded; ECG records preserved.")


@cli.command("init_db")
@click.option("--reset", is_flag=True, default=False, help="Drop & recreate tables (dev only)")
@click.option("--yes", is_flag=True, help="Confirm reset of the configured demo/test database")
def init_db(reset: bool, yes: bool):
    """Khởi tạo bảng và dữ liệu demo; không tạo số liệu đánh giá AI giả."""
    if Config.ENVIRONMENT not in ("development", "test", "demo"):
        raise click.ClickException("Demo seed/reset is restricted to development, test or demo environments")
    if reset and not yes:
        click.confirm("This deletes every table and record in the configured demo database. Continue?", abort=True)
    init_database()
    if reset:
        import application.models  # noqa: F401
        from application.database import Base

        Base.metadata.drop_all(bind=db_module.engine)
    create_all_tables()

    from application.models.model_device import EdgeNode, WearableDevice
    from application.models.model_monitoring import DeviceAssignment, MonitoringSession
    from application.models.base import utcnow
    from application.models.model_wearer import Wearer
    from application.models.model_user import AuditLog, WearerAccess, User
    from application.services.auth_service import hash_password

    db = db_module.SessionLocal()
    try:
        # Local synthetic accounts only.
        seed_users = [
            ("admin", "admin123", "Quản trị hệ thống", "admin@ecg-edge.local", "admin"),
            ("monitor", "monitor123", "Người giám sát demo", "monitor@ecg-edge.local", "monitor"),
            ("viewer", "viewer123", "Nguyễn Thị Lan (Người thân BN-001)", "viewer@ecg-edge.local", "viewer"),
            ("wearer1", "wearer123", "Nguyễn Văn An", "wearer1@ecg-edge.local", "wearer"),
            ("wearer2", "wearer123", "Trần Thị Bích", "wearer2@ecg-edge.local", "wearer"),
            ("wearer3", "wearer123", "Lê Hoàng Nam", "wearer3@ecg-edge.local", "wearer"),
        ]
        user_objs = {}
        for uname, pwd, fname, email, role in seed_users:
            u = db.query(User).filter(User.username == uname).first()
            if not u:
                u = User(username=uname, email=email, full_name=fname, password_hash=hash_password(pwd), role=role)
                db.add(u)
                db.flush()
            elif u.role != role or u.deleted or not u.is_active:
                raise click.ClickException(f"Demo account {uname} conflicts with existing account state; reconcile explicitly")
            if not db.query(AuditLog.id).filter_by(action="demo.account_seed", resource_id=u.id).first():
                db.add(AuditLog(actor_username="local_seed", actor_role="admin", action="demo.account_seed",
                    resource_type="user", resource_id=u.id, metadata_json={"synthetic": True}))
            user_objs[uname] = u

        # 2. Seed Edge Node
        edge = db.query(EdgeNode).filter(EdgeNode.node_code == Config.EDGE_NODE_ID).first()
        if not edge:
            edge = EdgeNode(
                node_code=Config.EDGE_NODE_ID,
                name="Edge local demo (phần cứng mô phỏng)",
                location="Local demo",
                mode="edge",
                model_version="heuristic_v1",
                api_key=Config.EDGE_API_KEY,
                hardware_info={"seed": "synthetic", "hardware": "local_host_unmeasured"},
            )
            db.add(edge)
            db.flush()

        # 3. Seed 3 bệnh nhân + 3 thiết bị đeo
        seed_patients = [
            ("BN-001", "Nguyễn Văn An", 58, "male", None, 50, 120, "Synthetic demo; not a real person", "WEAR-ECG-01", "Vòng đeo ngực AD8232 #01"),
            ("BN-002", "Trần Thị Bích", 67, "female", None, 55, 115, "Synthetic demo; not a real person", "WEAR-ECG-02", "Áo cảm biến ECG-Patch #02"),
            ("BN-003", "Lê Hoàng Nam", 45, "male", None, 50, 125, "Synthetic demo; not a real person", "WEAR-ECG-03", "Đồng hồ ECG Wearable #03"),
        ]
        patient_objs = {}
        for index, (pcode, pname, age, gender, contact, low, high, notes, dcode, dname) in enumerate(seed_patients, 1):
            p = db.query(Wearer).filter(Wearer.patient_code == pcode).first()
            if not p:
                p = Wearer(
                    patient_code=pcode, full_name=pname, age=age, gender=gender,
                    emergency_contact=contact, bpm_low_threshold=low, bpm_high_threshold=high, medical_notes=notes,
                )
                db.add(p)
                db.flush()
            if p.deleted:
                raise click.ClickException(f"Demo patient {pcode} is deleted; reconcile explicitly")
            patient_user = user_objs[f"wearer{index}"]
            if p.user_id is None:
                p.user_id = patient_user.id
            elif p.user_id != patient_user.id:
                raise click.ClickException(f"Demo patient {pcode} already has another account; reconcile explicitly")
            if p.assigned_doctor_id is None:
                p.assigned_doctor_id = user_objs["monitor"].id
            patient_objs[pcode] = p
            if not db.query(WearerAccess).filter_by(user_id=user_objs["admin"].id, patient_id=p.id).first():
                db.add(WearerAccess(user_id=user_objs["admin"].id, patient_id=p.id, access_level="monitor"))

            dev = db.query(WearableDevice).filter(WearableDevice.device_code == dcode).first()
            if not dev:
                dev = WearableDevice(
                    device_code=dcode, name=dname, sensor_type="AD8232-ECG",
                    sample_rate_hz=Config.ECG_SAMPLE_RATE, patient_id=p.id, edge_node_id=edge.id, battery_level=94.0,
                    inventory_status="assigned",
                )
                db.add(dev)
                db.flush()
            # Initialize known demo ownership now; never fabricate a past assigning time.
            if dev.patient_id == p.id and not dev.deleted and not db.query(DeviceAssignment).filter_by(device_id=dev.id).first():
                if dev.inventory_status not in ("available", "assigned") or dev.edge_node_id != edge.id:
                    raise click.ClickException("Demo device state requires explicit reconciliation")
                dev.inventory_status = "assigned"
                assignment = DeviceAssignment(device_id=dev.id, patient_id=p.id,
                    doctor_id=user_objs["monitor"].id, assigned_at=utcnow()-timedelta(days=2), notes="Synthetic demo assignment; not an actual historical operation")
                db.add(assignment)
                db.flush()
                db.add(MonitoringSession(patient_id=p.id, device_id=dev.id, edge_node_id=edge.id,
                    assignment_id=assignment.id, started_at=assignment.assigned_at,
                    sample_rate_hz=360, source="synthetic", config_json={"demo": True}))

        if not db.query(WearableDevice).filter_by(device_code="WEAR-ECG-04").first():
            db.add(WearableDevice(device_code="WEAR-ECG-04", name="Thiết bị ECG dự phòng #04",
                edge_node_id=edge.id, inventory_status="available", sample_rate_hz=360))

        # Gán quyền xem BN-001 cho tài khoản người thân (relative)
        rel_user = user_objs["viewer"]
        p1 = patient_objs["BN-001"]
        if not db.query(WearerAccess).filter(WearerAccess.user_id == rel_user.id, WearerAccess.patient_id == p1.id).first():
            db.add(WearerAccess(user_id=rel_user.id, patient_id=p1.id, access_level="viewer"))

        db.flush()
        from application.services.demo_seed_service import seed_monitoring_examples
        seed_monitoring_examples(db, user_objs, patient_objs)
        db.commit()
        click.echo("OK: Demo accounts, wearers, devices and monitoring sessions initialized. Model metrics require a real evaluation.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@cli.command("run_edge")
@click.option("--mode", type=click.Choice(["edge", "cloud_only"]), default=Config.EDGE_MODE)
def run_edge(mode: str):
    """Chạy Edge Worker (SQI + HRV + ONNX OTA + Offline Store-and-Forward)."""
    from jobs.edge_worker import run_edge_worker

    run_edge_worker(mode=mode)


@cli.command("run_simulator")
@click.option("--device", default="WEAR-ECG-01", help="Mã thiết bị đeo")
@click.option("--scenario", type=click.Choice(["mixed", "normal", "arrhythmia", "mitbih"]), default="mixed")
@click.option("--record", default="100", help="Mã bản ghi MIT-BIH (khi scenario=mitbih)")
@click.option("--rate", default=1.0, type=float, help="Tốc độ phát >0, tối đa 20x (1.0 realtime, >1 replay từ đầu session); giữ clock 360Hz, tự chờ khi cuối packet vượt thời gian hiện tại +295s.")
@click.option("--multi", is_flag=True, default=False, help="Chạy đồng thời 3 thiết bị đeo cho 3 bệnh nhân")
def run_simulator(device: str, scenario: str, record: str, rate: float, multi: bool):
    """Chạy giả lập thiết bị đeo phát luồng ECG 360Hz."""
    from jobs.wearable_simulator import run_wearable_simulator

    run_wearable_simulator(device_code=device, scenario=scenario, mitbih_record=record, speed_factor=rate, multi=multi)


@cli.command("train_model")
@click.option("--records", default=None, help="Optional comma-separated cached records; default all nonpaced records")
@click.option("--epochs", default=12, type=click.IntRange(1, 100), show_default=True)
@click.option("--dataset-dir", type=click.Path(exists=True, file_okay=False), default=join(BASE_DIR, "data", "mitbih"))
@click.option("--output-dir", type=click.Path(file_okay=False), default=join(BASE_DIR, "data", "research"))
@click.option("--seed", default=42, type=click.IntRange(0, 2**32 - 1), show_default=True)
@click.option("--split-manifest", type=click.Path(exists=True, dir_okay=False), default=None)
@click.option("--threads", default=2, type=click.IntRange(1, 32), show_default=True)
@click.option("--run-id", default=None, help="New immutable research directory name")
@click.option("--prepare-only", is_flag=True, help="Verify/extract and lock split without fitting")
def train_model(records, epochs, dataset_dir, output_dir, seed, split_manifest, threads, run_id, prepare_only):
    """Wearer-disjoint cached MIT-BIH research; no database/model activation."""
    import json
    from jobs.train_model import train_and_export_onnx

    rec_list = [r.strip() for r in records.split(",")] if records is not None else None
    result = train_and_export_onnx(records=rec_list, epochs=epochs, dataset_dir=dataset_dir,
        output_dir=output_dir, seed=seed, split_manifest=split_manifest, threads=threads,
        run_id=run_id, prepare_only=prepare_only)
    click.echo(json.dumps(result, indent=2))


@cli.command("run_benchmark")
@click.option("--windows", default=20, type=int, help="Số cửa sổ ECG mỗi chế độ")
@click.option("--wan-rtt", default=0.0, type=float, help="Controlled loopback delay label (ms)")
@click.option("--repetitions", default=5, type=click.IntRange(1, 10), show_default=True)
@click.option("--source", type=click.Choice(["synthetic", "mitbih"]), default="synthetic")
@click.option("--record", default="101")
@click.option("--precision", type=click.Choice(["FP32", "INT8"]), default="INT8")
@click.option("--outage-seconds", default=0.0, type=float)
@click.option("--outage-after-seconds", default=3.0, type=float)
@click.option("--devices", default=1, type=click.IntRange(1, 10))
@click.option("--scenario", default="clean", type=click.Choice(["clean", "noise", "lead_off", "tachycardia"]))
@click.option("--protocol", default="offline_replay_compute_only", type=click.Choice(["offline_replay_compute_only", "realtime_acquisition"]))
@click.option("--preview/--no-preview", default=True)
@click.option("--sqi-gate/--no-sqi-gate", default=True)
@click.option("--run-id", default=None)
@click.option("--database-uri", default=None, help="Explicit dedicated local research PostgreSQL; default private disposable SQLite")
@click.option("--smoke", is_flag=True, help="Allow fewer than five repetitions; not thesis evidence")
@click.option("--snapshots", is_flag=True, help="Two isolated real 20-second snapshot requests; requires 5 warmup and at least 8 measured windows")
@click.option("--warmup-windows", default=1, type=click.IntRange(1, 5))
def run_bench(windows, wan_rtt, repetitions, source, record, precision, outage_seconds, outage_after_seconds, devices, scenario, protocol, preview, sqi_gate, run_id, database_uri, smoke, snapshots, warmup_windows):
    """Chạy benchmark Edge/Cloud bằng hai process HTTP cô lập."""
    import json
    from jobs.run_benchmark import run_benchmark

    res = run_benchmark(windows=windows, simulated_wan_rtt_ms=wan_rtt, repetitions=repetitions,
                        source=source, record=record, precision=precision, outage_seconds=outage_seconds,
                        outage_after_seconds=outage_after_seconds, smoke=smoke, devices=devices, scenario=scenario,
                        protocol=protocol, preview=preview, sqi_gate=sqi_gate, run_id=run_id, database_uri=database_uri,
                        snapshots=snapshots, warmup_windows=warmup_windows)
    click.echo(json.dumps({key: res[key] for key in ("run_id", "status", "evidence_class", "modes", "savings_pct")}, indent=2, ensure_ascii=False))


@cli.command("run_scanner")
@click.option("--interval", default=10, type=int, help="Chu kỳ quét (giây)")
def run_scanner(interval: int):
    """Quét định kỳ thiết bị đeo offline & leo thang cảnh báo critical chưa ACK."""
    from jobs.device_health_scanner import run_scanner_loop

    run_scanner_loop(interval_seconds=interval)


if __name__ == "__main__":
    cli()
