# Local operation (Linux / WSL2)

Requires Python 3.12, PostgreSQL 16 client/server, Redis server and Linux pidfd support.
Quick setup on Ubuntu 24.04/WSL2: `bash run.sh`; stop with `bash run.sh stop`.
It installs missing apt packages with sudo, prepares a venv and owns a private PostgreSQL cluster in `.local-runtime`.
The manual supervisor below does not install OS packages or provision databases. Neither path resets existing data.

## Fresh environment

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -c requirements-local-constraints.txt
.venv/bin/python -m pip check
cp .env.example .env
```

Base runtime excludes Torch training. Optional research uses `requirements-research.txt` separately;
starting demonstration never trains or selects a model. Constraints capture installed runtime dependency
versions, not a claim of a fresh installation test. Fresh installation verification is reported separately in IMPLEMENTATION_STATUS.md.

Edit `.env` for your local PostgreSQL socket/user/port and newly provisioned database. No secrets in example.
Do not use `PGHOSTADDR`, `PGSERVICE`, `PGSERVICEFILE` or multihost/connection query overrides.
Set exactly matching `LOCAL_DATABASE_NAME`. Create runtime directory mode 0700.

```bash
createdb -h /var/run/postgresql -p 5432 ecg_local_demo
mkdir -m 700 /tmp/ecg-local-demo
set -a
. ./.env
set +a
bash scripts/start_all.sh
bash scripts/start_all.sh
bash scripts/stop_all.sh
```

Second start reports already managed and creates no duplicate. Partial managed instance requires stop
then start. Stop validates whole manifest before signals; malformed/reused identities preserve manifest
for operator inspection. Never repair identity manually to point at an unrelated PID. Existing `logs/*.pid`
are ignored. Logs, credentials and SQLite/ECG data remain in private runtime after stop.

Startup migrates before idempotent seed. Clinic application features were removed in revision0008.
Populated clinic tables require verified backup and explicit `migrate --remove-clinic-data`; ECG data is preserved.
Seed creates six accounts: admin/admin123, monitor/monitor123, viewer/viewer123,
wearer1..3/wearer123; three wearers, four devices (three assigned), three sessions,
three synthetic ECG segments; no new symptom/SOS records. Existing passwords remain unchanged. Demo admin receives explicit monitor grants only for these fixtures; existing grants/revocations remain authoritative. Use `/dashboard` for all five areas.
No booking, service, encounter or prescription seed remains. See [INSTALL](INSTALL.md) for full setup.

`DEMO_QUICK_LOGIN=true` additionally enables `POST /api/v1/auth/demo-login` with `{"username":"monitor"}`
only in `ENVIRONMENT=demo`, direct loopback, active seeded account. Never trust forwarded headers.
Normal JWT expiry/revocation remains. No clinical role or patient ID accepted in this request.

API binds loopback. Generated independent keys stay in mode0600 `RUNTIME_DIR/credentials.json`.
Supervisor forces notification sink/external disabled. It starts its own Redis AOF/always Unix socket
unless `REDIS_URI` is explicitly provided. Existing broker is read-only probed, never configured/flushed/stopped.
AOF enabled is configuration evidence, not unlimited durability or exactly-once delivery assurance.

`/healthcheck` is process liveness. `/readycheck` needs current DB and Redis; no full ECG capability claim.
Admin `GET /api/v1/ops/health` gives model fallback/limits, worker heartbeat versus ingest freshness,
broker persistence/queue, disk limits and configured providers (not probed or delivered).

## Demo and local diagnostics

Monitor/admin `POST /api/v1/demo/inject` accepts device/session, `event_type` in `normal,pvc,tachycardia,
bradycardia,lead_off,noise,battery,disconnect`, integer duration1-120s, optional noise0-2 and battery0-100.
Example: `{"device_code":"WEAR-ECG-01","session_id":"<active-session-id>","event_type":"pvc","duration_seconds":30}`.
Omitted session resolves current authorized active session once when requested for legacy UI compatibility.
Monitor needs current permitted patient; admin infrastructure control does not grant clinical waveform read.
MIT-BIH sessions reject synthetic scenario substitution. Request is `requested`, never publish-as-success.
`GET /api/v1/ops/demo/{session_id}` shows desired/report/history. Simulator processed-source report uses
node key, generation and original session; stale/new-session replay rejected. Cached intent expires by UTC
end time across restart/offline and resumes normal synthetic signal. Config polling up to5s; very short
intent may expire unapplied. Cloud data-plane simulation intentionally keeps control plane polling available;
it is not actual HTTP outage evidence.

Open `http://127.0.0.1:8787/` (or configured diagnostic port) locally. OS operator enters separate diagnostic
token from private credentials file into password field; token never embedded, exposed via product API,
stored in browser persistence or equal to ingest key. Page requests same-origin `/status` and `/ecg` with
Authorization header, no cross-origin permission. Local waveform/alert survives simulated data-plane outage.
This is infrastructure diagnostics, not product-admin clinical bypass. Normal API clinical scopes unchanged.

## Backup and restore

Stop managed instance for quiescent all-component checkpoint. PostgreSQL backup also supports online
read-only exported REPEATABLE READ snapshot: pg_dump and referenced immutable files share that snapshot.
No file-retention/deletion concurrently. SQLite copies use backup API, each at its own instant; they do not
claim atomic distributed time with PostgreSQL/Redis. Redis AOF remains in runtime and is not in bundle;
stop producer/worker before backup when unconsumed broker packets must not be omitted. Credentials are
not bundled; PostgreSQL metadata naturally includes auth hashes/node keys, so bundle is sensitive mode0700.
Backup covers ready ECG, registry-approved run files, pinned AI-job input/model, Edge and wearable SQLite
(including base and per-device). Pending/missing ECG is listed honestly. Legacy model file without verified
provenance fails rather than silently omitting it. Registry artifacts copied, never activated or rewritten.

```bash
bash scripts/stop_all.sh
export ECG_STORAGE_PATH="$RUNTIME_DIR/ecg"
export AI_JOB_STORAGE_PATH="$RUNTIME_DIR/ai_jobs"
export EDGE_OFFLINE_DB_PATH="$RUNTIME_DIR/edge.db"
export WEARABLE_STATE_DB_PATH="$RUNTIME_DIR/wearable.db"
.venv/bin/python scripts/backup_restore.py backup \
  --database-name "$LOCAL_DATABASE_NAME" --output /tmp/ecg-demo-backup-new
createdb -h /var/run/postgresql -p 5432 ecg_restore_local_check
export ECG_RESTORE_DATABASE_URI='postgresql+psycopg2:///ecg_restore_local_check?host=/var/run/postgresql&port=5432'
.venv/bin/python scripts/backup_restore.py restore \
  --bundle /tmp/ecg-demo-backup-new --target-root /tmp/ecg-demo-restore-new
```

Output/bundle names must be new. Restore refuses configured source database name, nonempty database,
nonlocal/ambiguous URI, target outside `/tmp`, existing root, symlinks, traversal, checksum/size mismatch,
unlisted files. No archive extraction. On failure, retains new output for inspection; never drops/resets.
Use only trusted locally produced bundles: SHA-256 checks accidental corruption, not malicious DB dump SQL.
`restore.json` gives restored roots. API read verification uses restored URI, `ECG_STORAGE_PATH=<root>/ecg`,
`MODEL_RESEARCH_DIR=<root>/research`, `AI_JOB_STORAGE_PATH=<root>/ai_jobs`; no auto worker/provider activation.
Restored SQLite stays under `<root>/sqlite` until operator explicitly selects appropriate paths.

## Safe OpenAPI export

Configure private test URI, provider sink and private directories before importing server. `create_app`
builds engine/client objects but no migrations/seed; `app.openapi()` does not run lifespan/AI runner.

```bash
ENVIRONMENT=test SQLALCHEMY_DATABASE_URI=sqlite:// \
  .venv/bin/python -c 'import json; from application.server import app; print(json.dumps(app.openapi()))' \
  > /tmp/ecg-openapi.json
```
