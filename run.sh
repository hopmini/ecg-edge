#!/usr/bin/env bash
# ponytail: native installer targets Ubuntu 24.04/WSL2; add other OS support when tested there.
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

die() { printf '%s\n' "$*" >&2; exit 1; }
[[ ${1:-start} == start || ${1:-start} == stop ]] || die 'Dùng: bash run.sh [start|stop]'
[[ $EUID != 0 ]] || die 'Chạy bằng tài khoản thường, không dùng sudo bash run.sh. Script chỉ gọi sudo khi cần cài gói.'
[[ -r /etc/os-release ]] || die 'Cần Ubuntu 24.04 hoặc Ubuntu 24.04 trong WSL2.'
. /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || die 'Bản cài tự động hỗ trợ Ubuntu 24.04/WSL2 Ubuntu 24.04. OS khác xem docs/INSTALL.md.'
unset PGHOSTADDR PGSERVICE PGSERVICEFILE PGOPTIONS PGUSER PGPASSWORD PGPASSFILE REDIS_URI

runtime="$PWD/.local-runtime"
[[ ! -L $runtime ]] || die 'Runtime không được là symlink.'
mkdir -p -- "$runtime"
[[ -O $runtime && $(stat -c %a "$runtime") == 700 ]] || die 'Runtime phải thuộc tài khoản hiện tại, quyền 0700.'
exec 9>"$runtime/setup.lock"
flock -n 9 || die 'Một lượt cài/chạy khác đang hoạt động.'
config="$runtime/setup.env"
pg_bin=/usr/lib/postgresql/16/bin
[[ -e $config || ! -e $runtime/processes.json ]] || die 'Runtime có tiến trình từ bộ chạy thủ công; dùng scripts/stop_all.sh với cấu hình gốc trước.'

if [[ ${1:-start} == stop ]]; then
  [[ -f $config && ! -L $config && -O $config ]] || die 'Chưa có cấu hình do run.sh tạo.'
  set -a; . "$config"; set +a
  bash scripts/stop_all.sh
  if "$pg_bin/pg_ctl" -D "$runtime/postgres" status >/dev/null 2>&1; then
    "$pg_bin/pg_ctl" -D "$runtime/postgres" -m fast -w stop
  fi
  exit
fi

missing=()
for package in python3.12 python3.12-venv postgresql-16 postgresql-client-16 redis-server ca-certificates git; do
  if [[ $(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true) != 'install ok installed' ]]; then
    missing+=("$package")
  fi
done
if ((${#missing[@]})); then
  command -v sudo >/dev/null || die 'Cần quản trị máy cài sudo trước.'
  printf 'Cài gói còn thiếu: %s\n' "${missing[*]}"
  sudo apt-get update
  sudo apt-get install -y --no-install-recommends "${missing[@]}"
else
  printf 'Gói hệ thống đã đủ, bỏ qua cài đặt.\n'
fi

if [[ ! -e .venv ]]; then
  python3.12 -m venv .venv
fi
[[ -x .venv/bin/python ]] || die '.venv không hợp lệ; giữ nguyên để kiểm tra, không tự xóa.'
.venv/bin/python -c 'import sys; assert sys.version_info[:2] == (3, 12), "Cần venv Python 3.12"'
fingerprint=$(cat requirements.txt requirements-local-constraints.txt | sha256sum | cut -d ' ' -f 1)
if [[ ! -f .venv/.runtime-requirements || $(cat .venv/.runtime-requirements) != "$fingerprint" ]] || ! .venv/bin/python -m pip check >/dev/null 2>&1; then
  .venv/bin/python -m pip install -r requirements.txt -c requirements-local-constraints.txt
  .venv/bin/python -m pip check
  printf '%s\n' "$fingerprint" > .venv/.runtime-requirements
else
  printf 'Thư viện Python đã đủ, bỏ qua cài đặt.\n'
fi

if [[ ! -e $config ]]; then
  # Keep the PostgreSQL socket short even when the checkout path is long or contains spaces.
  socket_dir="/tmp/ecg-$(id -u)-$(printf '%s' "$PWD" | sha256sum | cut -c 1-12)"
  read -r app_port edge_port < <(.venv/bin/python - <<'PY'
import socket
sockets = []
try:
    for preferred in (8088, 8787):
        sock = socket.socket()
        try:
            sock.bind(('127.0.0.1', preferred))
        except OSError:
            sock.bind(('127.0.0.1', 0))
        sockets.append(sock)
    print(*(sock.getsockname()[1] for sock in sockets))
finally:
    for sock in sockets:
        sock.close()
PY
  )
  {
    printf 'ENVIRONMENT=demo\nLOCAL_DATABASE_NAME=ecg_demo\n'
    printf 'SQLALCHEMY_DATABASE_URI=%q\n' "postgresql+psycopg2:///ecg_demo?host=$socket_dir&port=5432"
    printf 'RUNTIME_DIR=%q\n' "$runtime"
    printf 'APP_PORT=%q\nEDGE_STATUS_PORT=%q\n' "$app_port" "$edge_port"
    printf 'DEMO_QUICK_LOGIN=false\nNOTIFICATION_MODE=sink\nNOTIFICATION_ALLOW_EXTERNAL=false\n'
    printf 'ECG_SETUP_SOCKET=%q\n' "$socket_dir"
    printf 'ECG_STORAGE_PATH=%q\nAI_JOB_STORAGE_PATH=%q\n' "$runtime/ecg" "$runtime/ai_jobs"
    printf 'EDGE_OFFLINE_DB_PATH=%q\nWEARABLE_STATE_DB_PATH=%q\n' "$runtime/edge.db" "$runtime/wearable.db"
  } > "$config.tmp"
  mv -- "$config.tmp" "$config"
fi
[[ -f $config && ! -L $config && -O $config && $(stat -c %a "$config") == 600 ]] || die 'Cấu hình phải thuộc tài khoản hiện tại, quyền 0600, không là symlink.'
set -a; . "$config"; set +a
[[ ! -L $ECG_SETUP_SOCKET ]] || die 'Socket directory không được là symlink.'
mkdir -p -- "$ECG_SETUP_SOCKET"
[[ -O $ECG_SETUP_SOCKET && $(stat -c %a "$ECG_SETUP_SOCKET") == 700 ]] || die 'Socket directory phải thuộc tài khoản hiện tại, quyền 0700.'
[[ ! -L $runtime/postgres ]] || die 'PostgreSQL data không được là symlink.'
if [[ ! -d $runtime/postgres ]]; then
  "$pg_bin/initdb" -D "$runtime/postgres" --auth-local=peer --auth-host=reject --encoding=UTF8 --locale=C.UTF-8 > "$runtime/postgres-init.log" 2>&1
fi
if ! "$pg_bin/pg_ctl" -D "$runtime/postgres" status >/dev/null 2>&1; then
  "$pg_bin/pg_ctl" -D "$runtime/postgres" -l "$runtime/postgres.log" -o "-k $ECG_SETUP_SOCKET -p 5432 -h ''" -w start 9>&-
fi
db_exists=$("$pg_bin/psql" -X -h "$ECG_SETUP_SOCKET" -p 5432 -d postgres -Atqc "SELECT 1 FROM pg_database WHERE datname='ecg_demo'")
if [[ $db_exists != 1 ]]; then
  "$pg_bin/createdb" -h "$ECG_SETUP_SOCKET" -p 5432 ecg_demo
fi
bash scripts/start_all.sh 9>&-
printf '\nMở http://localhost:%s/dashboard — admin / admin123 (chỉ demo local).\nDừng: bash run.sh stop\n' "$APP_PORT"
