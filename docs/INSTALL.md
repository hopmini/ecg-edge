# Cài đặt, chuyển máy và chuẩn bị Git

## Cài và chạy một lệnh — Ubuntu 24.04 / WSL2

Tải ZIP từ https://github.com/hopmini/ecg-edge hoặc clone repo. Mở terminal Ubuntu trong thư mục có `run.sh`:

```bash
bash run.sh
```

Chạy bằng tài khoản thường có quyền sudo, không dùng `sudo bash run.sh`. Lần đầu cần Internet; script chỉ gọi apt để cài gói còn thiếu: Python 3.12, venv/pip, PostgreSQL 16 server/client, Redis, CA certificates và Git. Thư viện ứng dụng cài riêng vào `.venv`, giữ phiên bản trong requirements/constraints. Lần sau kiểm fingerprint requirements và `pip check`, bỏ qua cài lại khi hợp lệ.

Script khởi tạo cluster PostgreSQL riêng trong `.local-runtime/postgres`, chỉ nhận Unix socket riêng, không mở cổng DB TCP hoặc sửa DB/service PostgreSQL có sẵn. Redis riêng chạy qua Unix socket/AOF. `.local-runtime/setup.env` giữ cấu hình, không đọc/ghi đè `.env` thủ công. Supervisor tạo secret riêng, migrate/seed rồi chạy API, Edge, scanner và simulator. Grant đã thu hồi/mật khẩu đã sửa không bị seed khôi phục.

Mở URL script in ra, thường `http://localhost:8088/dashboard`; cổng bận thì chọn cổng trống. Đăng nhập demo `admin/admin123`. Chạy lại `bash run.sh` không tạo thêm tiến trình nếu runtime đang chạy. Dừng cả ứng dụng và PostgreSQL riêng:

```bash
bash run.sh stop
```

Không xóa `.local-runtime`: thư mục chứa DB, ECG, credentials và bộ đệm. Không đưa `.env`, `.venv`, `.local-runtime`, dữ liệu hoặc secret lên Git. Script không reset dữ liệu để sửa lỗi; khi port đã lưu bị ứng dụng khác chiếm, dừng ứng dụng đó hoặc chỉnh đúng port trong cấu hình riêng rồi chạy lại. PostgreSQL đã khởi động có thể còn chạy khi bước ứng dụng lỗi; dùng lệnh stop ở trên sau khi kiểm log.

Demo kèm model CNN INT8 trong `models/`, có checksum và model card. Không cần dataset, Torch, Node.js, API key AI hoặc thiết bị ECG để suy luận. Thiếu/hỏng artifact thì UI/API ghi heuristic fallback. Huấn luyện và benchmark theo RESEARCH là bước riêng; model hiện có recall S/F/Q bằng 0 trên đánh giá cũ, không đủ tin cậy lâm sàng. Windows chưa có WSL2: cài Ubuntu 24.04 bằng WSL và hoàn tất reboot/tạo tài khoản Ubuntu trước. macOS/Windows thuần không được script tự chuyển đổi OS.

Các mục bên dưới là cách cài **thủ công**, dành cho người muốn quản lý DB và môi trường riêng.

## 1. Phạm vi hỗ trợ

Bộ chạy local hiện dành cho **Linux / WSL2**, Python **3.12**, PostgreSQL **16** (server và client), Redis server, Linux có `pidfd`. Windows thuần và macOS chưa có bộ supervisor tương thích; dùng WSL2/Linux thay vì sửa lệnh ngẫu nhiên. Máy mới cần Internet cho cài dependency lần đầu; demo tổng hợp không cần provider AI hoặc thiết bị ECG.

Giao diện dùng Inter 4.1 (đủ dấu tiếng Việt) và Font Awesome Free 6.7.2, phục vụ local từ `static/fonts/inter/` và `static/vendor/fontawesome/`. License đi kèm từng thư mục. Giữ các file này khi chuyển máy; trình duyệt không cần tải font/icon từ CDN.

Đây là hướng dẫn demo local. Chưa có bộ triển khai production trọn gói gồm TLS, domain, service manager, backup schedule và giám sát máy chủ. Không mở port local ra Internet với tài khoản demo.

## 2. Chuẩn bị source và môi trường

Clone repository mà bạn đã đưa lên Git, rồi đứng trong thư mục có `manage.py`. Không chép `.venv` từ máy cũ. Cài PostgreSQL16, `postgresql-client-16`, `redis-server`, Python3.12 và module venv bằng package manager phù hợp bản OS; tên package có thể khác giữa distro. Không chạy script tải về không rõ nguồn để cài.

```bash
python3.12 --version
psql --version
redis-server --version
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -c requirements-local-constraints.txt
.venv/bin/python -m pip check
cp .env.example .env
chmod 600 .env
```

Constraints ghi phiên bản môi trường phát triển, không phải cam kết mọi OS/CPU đều có wheel. Nếu bản Python khác 3.12, hãy tạo lại đúng venv; không bỏ constraint hàng loạt để ép cài. Runtime không cần Torch. Chỉ khi chạy test đầy đủ hoặc tái lập huấn luyện:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt -c requirements-local-constraints.txt
.venv/bin/python -m pip install -r requirements-research.txt
.venv/bin/python -m pip check
```

`requirements-research.txt` có thể tải nhiều GB. Không chạy train khi khởi động demo. Thực nghiệm thật cần MIT-BIH hợp lệ và artifact theo `RESEARCH.md`, không có trong Git mặc định.

## 3. Tạo DB mới

PostgreSQL phải đang chạy; tài khoản OS hiện tại cần role PostgreSQL tương ứng có quyền tạo DB qua Unix socket. Nếu chưa có, nhờ quản trị máy cấp role/quyền phù hợp. Không dùng tài khoản hoặc DB đang chứa dữ liệu người khác.

```bash
createdb -h /var/run/postgresql -p 5432 ecg_local_demo
mkdir -m 700 /tmp/ecg-local-demo
```

Nếu tên đã tồn tại, dừng để xác minh; không drop/reset cho tiện. Sửa `.env`:

```dotenv
ENVIRONMENT=demo
LOCAL_DATABASE_NAME=ecg_local_demo
SQLALCHEMY_DATABASE_URI=postgresql+psycopg2:///ecg_local_demo?host=/var/run/postgresql&port=5432
APP_HOST=127.0.0.1
APP_PORT=8088
EDGE_STATUS_PORT=8787
RUNTIME_DIR=/tmp/ecg-local-demo
DEMO_QUICK_LOGIN=false
NOTIFICATION_MODE=sink
NOTIFICATION_ALLOW_EXTERNAL=false
```

Chọn port khác nếu đã có ứng dụng, chẳng hạn 8099/8799. Runtime phải là đường dẫn tuyệt đối, thuộc user hiện tại, mode0700, không symlink. `/tmp` có thể bị dọn sau reboot: muốn giữ demo lâu dài, chọn thư mục riêng ngoài Git, ví dụ `/home/<user>/.local/state/ecg-demo`, rồi tạo mode0700. Không đặt thư mục runtime vào `static/`.

Config chỉ đọc **biến môi trường process**; không tự nạp `.env`, không tự đọc `env/devenv` của tác giả. Nạp trước mỗi terminal thao tác:

```bash
set -a
. ./.env
set +a
bash scripts/start_all.sh
```

Supervisor tự chạy migration trước seed, khởi động Redis AOF Unix socket riêng rồi API, Edge, scanner, simulator. Nó tạo JWT/Edge/diagnostic key riêng trong `RUNTIME_DIR/credentials.json` mode0600; không in hoặc đưa file này lên Git. Local supervisor ép notification sink. Riêng Groq là tùy chọn gọi ra ngoài khi người dùng bấm **Phân tích bằng Groq** và backend có `GROQ_API_KEY`; xem [AI_DETECTION](AI_DETECTION.md#groq-api-tùy-chọn). Key Groq không được chuyển cho Redis/Edge/scanner/simulator.

Không đặt `REDIS_URI` nếu muốn Redis riêng. Nếu cố ý dùng Redis có sẵn, script chỉ probe, không đổi cấu hình/flush/dừng broker đó. Không dùng `PGSERVICE`, `PGHOSTADDR` hoặc URI nhiều host để lách kiểm DB local.

## 4. Xác nhận khởi động

```bash
curl --fail http://127.0.0.1:8088/healthcheck
curl --fail http://127.0.0.1:8088/readycheck
```

- `/healthcheck`: API sống.
- `/readycheck`: DB và Redis sẵn sàng, chưa chứng minh có ECG mới hoặc model đúng.
- `/dashboard` → Vận hành: heartbeat từng worker, tuổi dữ liệu ingest, model/fallback, hàng đợi, dung lượng và trạng thái persistence.
- `/guide`: tải mẫu và cách thử; `/dashboard`: theo dõi; `/docs`: contract API.

Chạy `bash scripts/start_all.sh` lần nữa phải báo đang được quản lý, không sinh worker trùng. Khi cần dừng:

```bash
bash scripts/stop_all.sh
```

Dừng chỉ tác động process khớp manifest/identity của runtime này; giữ log/ECG/SQLite. Không dùng `pkill python`, không sửa PID trong manifest để ép dừng process khác. Khởi động lỗi giữ log riêng dưới runtime để tra cứu; không đăng log thô chứa thông tin riêng lên issue công khai.

## 5. Dữ liệu và tài khoản local

Seed lặp không reset và không đổi mật khẩu đã sửa. Seed mới có:

| User | Mật khẩu local | Quyền |
|---|---|---|
| `admin` | `admin123` | Vận hành 5 mục; được seed grant monitor rõ ràng trên 3 hồ sơ demo |
| `monitor` | `monitor123` | Giám sát ba người đeo được seed gán/cấp quyền |


Đây là tài khoản thử nghiệm công khai, chỉ dùng local. Trước khi mở mạng phải bỏ/đổi tài khoản demo và cấp quyền thực tế. `DEMO_QUICK_LOGIN=true` chỉ mở tùy chọn đăng nhập nhanh trong môi trường demo qua loopback; mặc định tắt.

Seed tạo ba người đeo, bốn thiết bị (ba đã gắn), ba phiên và ba đoạn ECG synthetic. Không tạo triệu chứng/SOS. User/grant cũ được giữ để tương thích DB và kiểm quyền; wearer/viewer không có cổng sản phẩm. Seed không khôi phục grant đã bị thu hồi. Cảnh báo lịch sử không tính là bằng chứng Edge vừa phát hiện.

## 6. Nâng DB cũ có phần phòng khám

Không sao chép DB cũ chỉ để chạy demo máy mới. Nếu thực sự cần nâng dữ liệu:

1. Dừng producer/worker của đúng instance và sao lưu DB cùng các file ECG/artifact liên quan. Bản dump chứa dữ liệu nhạy cảm, phải giữ riêng.
2. Phục hồi thử vào DB mới, kiểm tra đọc ECG/phiên và hash file trước khi sửa DB gốc.
3. Chạy `manage.py migrate` trên đúng DB đã chọn. Bản0008 tự đi tiếp nếu bốn bảng phòng khám đều trống; còn bản ghi thì dừng trước khi xóa.
4. Chỉ khi đã chấp nhận mất vĩnh viễn dữ liệu đặt lịch, dịch vụ, lượt khám và đơn thuốc, chạy lệnh sau trên bản phục hồi kiểm thử trước:

```bash
.venv/bin/python manage.py migrate --remove-clinic-data
```

5. Kiểm schema16 bảng, dữ liệu ECG/phiên còn đủ và quyền mới đúng. Đổi role `doctor→monitor`, `patient→wearer`, `relative→viewer`; token cũ của tài khoản đổi role bị vô hiệu, cần đăng nhập lại. Grant `physician→monitor`.

Không có downgrade tái dựng dữ liệu đã xóa: muốn quay lại phải phục hồi backup đồng bộ source/schema/file. Giữ migration0001–0007 là cần thiết, không phải giữ nghiệp vụ phòng khám trong app.

## 7. Backup và chuyển dữ liệu

Đọc [LOCAL_OPERATION.md](LOCAL_OPERATION.md) phần Backup and restore. Công cụ `scripts/backup_restore.py` chỉ nhận nguồn/đích local rõ ràng, đích DB rỗng và root mới trong `/tmp`; không drop/reset DB. Dừng runtime trước khi cần checkpoint các thành phần. Bundle gồm DB và file được tham chiếu, không gồm Redis backlog hoặc credentials; không gọi đây là snapshot phân tán nguyên tử.

Chuyển **source sạch** và chuyển **dữ liệu private** là hai việc riêng. Nếu chỉ cần demo máy mới, seed từ đầu và dùng model INT8 đã xác minh trong `models/`. Với model quản lý qua registry, chuyển artifact đầy đủ cùng manifest/hash theo RESEARCH. Thiếu model phải báo fallback; không tự chọn ONNX không có provenance.

## 8. Docker Compose phụ trợ

`docker-compose.yml` chỉ chạy PostgreSQL/Redis và MQTT tùy chọn; chưa đóng gói API/Edge thành production container. PostgreSQL yêu cầu `POSTGRES_PASSWORD` riêng trong `.env`; ports chỉ bind127.0.0.1. Native local supervisor ở trên là đường cài chính, không cần Compose. Không chạy cả hai rồi giả định chúng dùng cùng DB/Redis.

## 9. Kiểm trước khi đưa Git

Repository: https://github.com/hopmini/ecg-edge. Chỉ đưa source, tài liệu và mẫu synthetic lên Git; dữ liệu runtime không đi kèm clone. `run.sh` tạo môi trường riêng trên máy mới.

`.gitignore` loại `.env`, `env/`, venv, logs, DB/WAL, Redis, data research/raw và runtime. Giữ `static/samples` vì đây là dữ liệu tổng hợp có hash. Không xóa data cũ để làm sạch Git.

```bash
.venv/bin/python scripts/generate_samples.py --check
.venv/bin/python -m compileall -q application jobs scripts
```

Sau khi tự khởi tạo Git, xem `git status --short`, `git diff --cached --stat`, `git ls-files` trước commit. Không dùng `git add -f data` hoặc add credential; `.gitignore` không gỡ secret đã track từ lịch sử. Nếu đã lộ credential, phải rotate và xử lý lịch sử theo quy trình riêng.

## 10. Lỗi thường gặp

| Dấu hiệu | Kiểm / xử lý |
|---|---|
| URI hoặc LOCAL_DATABASE_NAME bị từ chối | DB phải local, tên khớp chính xác, không dùng URI production |
| Role PostgreSQL không tồn tại | Cấp role/quyền cho user qua quản trị DB; không đổi sang DB người khác |
| Runtime mode không hợp lệ | Dùng thư mục mới thuộc user hiện tại, mode0700, không symlink |
| Port đang dùng | Sửa APP_PORT/EDGE_STATUS_PORT; không kill ứng dụng khác |
| Migration đòi remove-clinic-data | Theo mục6; không reset DB |
| Thiếu model / fallback | Chuyển artifact có manifest hợp lệ; không gọi heuristic là CNN |
| Gửi lệnh demo nhưng chưa áp dụng | Kiểm simulator, phiên synthetic, generation và thời hạn lệnh |
| API ready nhưng ECG đứng | Kiểm producer/Edge, tuổi ingest và Redis; ready không đo freshness |
| Máy Windows không có pidfd/fcntl | Chạy Ubuntu trong WSL2 |
