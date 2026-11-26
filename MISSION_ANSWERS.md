# Day 14 Lab — Mission Answers

## CP0 — Setup

- Repository: `K5-L3B-DAY14-ThieuTheNgoc-2A202603788-Deployment-Benchmark-Observability` (đã clone bản fork, đúng mẫu tên).
- Python: 3.13.13; `python -c "import os; print(os.name)"` → `nt`.
- Docker Compose CLI: v5.1.4.
- Docker: `docker run --rm hello-world` chạy thành công (Docker Desktop Linux engine).
- WSL: `wsl --list --verbose` trả `E_ACCESSDENIED`; để xác minh SIGTERM và chạy full CP5 checker, đã dùng Linux container tạm qua Docker-in-Docker (PASS 12/12).

## Part 1 — Localhost vs Production

### Exercise 1.1: Anti-patterns trong `01-localhost-vs-production/develop/app.py`

1. API key được ghi cứng trong source (`OPENAI_API_KEY`); nếu đẩy lên repo public, key có thể bị lộ.
2. Database URL chứa username/password cũng được ghi cứng.
3. `DEBUG = True` được bật cố định.
4. Cấu hình (`MAX_TOKENS`, key, môi trường) không được quản lý tập trung từ environment variables.
5. Dùng `print()` cho log và in cả API key ra console.
6. Không có `/health` hoặc `/ready` để nền tảng kiểm tra tình trạng service.
7. Port `8000` và host `localhost` được cố định; service không nhận kết nối từ container/load balancer và không dùng `PORT` do cloud cấp.
8. Bật `reload=True` trong lúc chạy server, không phù hợp với production.
9. Không có xử lý graceful shutdown cho SIGTERM.

### Exercise 1.2: Chạy bản develop

- Lệnh: `PYTHONUTF8=1 python app.py` (PowerShell tương đương: `$env:PYTHONUTF8='1'; python app.py`).
- Gọi `POST http://localhost:8000/ask?question=Hello` → HTTP 200.
- Response thực tế: `{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}`.
- Ghi chú môi trường: lần chạy đầu trả HTTP 500 vì console Windows mặc định CP1252 không mã hóa được ký tự tiếng Việt trong `print()`. Sau khi bật UTF-8, request trả 200. `GET /health` của bản develop trả 404 như mong đợi vì không có health endpoint.

### Exercise 1.3: So sánh develop và production

| Feature | Develop | Production | Tại sao quan trọng? |
|---|---|---|---|
| Config | Host, port, debug và token đặt trực tiếp trong code | Tập trung trong `config.py`, đọc từ environment variables | Một artifact có thể chạy ở local/staging/cloud mà không sửa source. |
| Secrets | API key và DB URL ghi cứng | Lấy từ env; không ghi key vào log | Tránh lộ thông tin khi chia sẻ source/log và cho phép xoay key. |
| Network/port | Bind `localhost:8000` | Bind `0.0.0.0` và đọc `PORT` | Container/cloud có thể nhận traffic qua port do nền tảng cấp. |
| Health/readiness | Không có endpoint | `/health` và `/ready` | Orchestrator biết process còn sống và đã sẵn sàng nhận traffic. |
| Logging | `print()`, gồm cả secret | Structured JSON logging, không ghi secret | Log dễ truy vấn/tập hợp và an toàn hơn. |
| Shutdown | Không có lifecycle cleanup; tắt đột ngột | FastAPI lifespan chờ xử lý request hiện tại khi dừng | Giảm request bị cắt ngang và mất dữ liệu khi deploy/restart. |
| Debug reload | `reload=True` cố định | Chỉ bật khi cấu hình debug bật | Tránh reloader và hành vi dev trong production. |

### Câu hỏi thảo luận

1. Nếu push API key thật lên GitHub public, người khác có thể lấy và sử dụng key, gây truy cập trái phép hoặc phát sinh chi phí. Xóa key khỏi file ở commit mới không xóa nó khỏi lịch sử; cần revoke/rotate key.
2. Stateless giúp request bất kỳ instance nào cũng xử lý được. Nếu session/history nằm trong RAM của một instance, load balancer gửi request tiếp theo sang instance khác sẽ không thấy state đó.
3. Dev/prod parity nghĩa là giữ môi trường và cách chạy gần nhau giữa phát triển và production (config qua env, dependencies/container, cách khởi động và health checks), giảm lỗi chỉ xuất hiện sau deploy.

## Part 2 — Docker Containerization

### Exercise 2.1: Dockerfile cơ bản

1. Base image: `python:3.11` (bản đầy đủ, single-stage).
2. Working directory: `/app`.
3. Copy `requirements.txt` và cài dependencies trước khi copy source để thay đổi source không làm mất cache của layer cài package.
4. `CMD` là lệnh mặc định có thể thay khi chạy container; `ENTRYPOINT` xác định executable chính, còn `CMD` thường cung cấp tham số mặc định cho executable đó.

### Exercise 2.2–2.3: Build, chạy và so sánh

- Build develop: `docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .` → thành công.
- Build advanced: `docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .` → thành công.
- Kích thước đo từ Docker image list: develop **426 MB content size** (Docker disk usage hiển thị `1.67GB`); advanced **57.4 MB content size** (disk usage `240MB`). Content size giảm khoảng **86.5%** (`(426 - 57.4) / 426`).
- Container develop: `POST /ask?question=Hello` trả câu trả lời mock.
- Container advanced: `/health` trả HTTP 200; `POST /ask` với JSON trả câu trả lời mock.
- Multi-stage: builder cài compiler/system build dependencies và Python packages; runtime dùng `python:3.11-slim`, chỉ copy package và source cần chạy. Image nhỏ hơn do không mang compiler, headers và công cụ build sang runtime.

### Exercise 2.4: Compose stack và kiểm tra qua Nginx

Các service chạy: **agent**, **Redis**, **Qdrant** và **Nginx**. Nginx nhận HTTP trên cổng 80 và proxy request đến agent trong mạng nội bộ; agent kết nối Redis/Qdrant trong cùng network Compose. Compose đã được chạy bằng project riêng `k5-day14-docker`, kiểm tra xong đã `down`.

- `GET http://localhost/health` qua Nginx → **200**.
- `POST http://localhost/ask` qua Nginx với body `{"question":"Explain microservices"}` → **200**.
- `docker compose ps`: agent healthy; Redis và Qdrant healthy; Nginx running.
- Sơ đồ: `Client → Nginx:80 → Agent:8000 → Redis:6379` và `Agent → Qdrant:6333`.

### Câu hỏi thảo luận

1. Copy `requirements.txt` trước source giúp Docker tái sử dụng layer cài dependencies nếu chỉ source code đổi.
2. `.dockerignore` nên loại trừ `.env`, secrets, `.git`, virtualenv, `__pycache__`, cache/build artifacts để giảm context và tránh đưa dữ liệu không cần thiết vào image. `.env` có thể chứa credentials; `venv/` làm image/context lớn và phụ thuộc vào hệ điều hành máy host.
3. Dùng bind mount hoặc named volume, ví dụ `-v ./data:/app/data`, để container đọc/ghi dữ liệu ngoài image; dùng read-only nếu ứng dụng chỉ cần đọc.

## Part 3 — Cloud Deployment (CP6)

### Exercise 3.1: Railway deployment

- **Status:** Agent Part 6 đã deploy thành công trên Railway; service `k5-day14-agent` và Redis cùng project, deployment status `SUCCESS`.
- **URL:** https://k5-day14-agent-production-b71bbd83.up.railway.app
- **Biến môi trường:** `ENVIRONMENT=production`; `REDIS_URL` tham chiếu `${{Redis.REDIS_URL}}`; `AGENT_API_KEY` là key ngẫu nhiên 256-bit, đặt trong Railway Variables. Giá trị chỉ nằm trong ignored `06-lab-complete/.env.local` để chạy xác minh.
- **Tự kiểm tra URL public:** `/health` → **200**; `/ready` → **200**; `POST /ask` thiếu key → **401**; có key → **200**.
- **Screenshot:** [screenshots/railway-deployment.png](screenshots/railway-deployment.png) shows the service and Redis online, with an active successful deployment.

### Railway so với Render

| | Railway (`06-lab-complete/railway.toml`) | Render (`render.yaml`) |
|---|---|---|
| Khai báo build | `06-lab-complete/railway.toml` dùng Dockerfile `06-lab-complete/Dockerfile` | `03-cloud-deployment/render/render.yaml` là Blueprint mẫu: Python runtime, `pip install`, `uvicorn app:app` |
| Health check | `/health`, timeout 300 giây | `/health` |
| Cách quản lý | TOML gắn với service Railway | YAML Blueprint mô tả web service và Redis; mẫu đặt Singapore, gói free, auto deploy |
| Bí mật | Đặt `AGENT_API_KEY` và `REDIS_URL` bằng dashboard/CLI variables | Mẫu sinh `AGENT_API_KEY`; Render Redis connection cần được nối vào `REDIS_URL` |

Render YAML hiện có thuộc app mẫu ở `03-cloud-deployment/render/`, không thể deploy nguyên trạng app Part 6; cần đổi runtime/build/start command hoặc cấu hình Dockerfile và nối `REDIS_URL`. Phần trên là so sánh cấu hình trong repo, không phải kết quả deploy Render. Railway CLI cũng cảnh báo `railway.toml` sẽ hết hỗ trợ sau **2026-12-01**; cấu hình được giữ cho bài lab này theo yêu cầu checkpoint.

### Exercise 3.3: Cloud Run pipeline

1. Cloud Build lấy source và chạy test trước khi build.
2. Pipeline build Docker image, gắn tag theo commit SHA, rồi push image vào Container Registry.
3. Bước deploy dùng image đó để cập nhật Cloud Run ở `asia-southeast1`.
4. `service.yaml` khai báo ingress, autoscaling, CPU/memory, timeout, biến môi trường và health probes; secrets được lấy từ Secret Manager.

## Part 4 — API Security

### Exercise 4.1: API key

- Bản develop kiểm tra key trong dependency `verify_api_key()` ở `04-api-gateway/develop/app.py`; `/ask` phụ thuộc vào hàm này.
- Kết quả gọi thực tế: thiếu key → **401**; key sai → **403**; `X-API-Key: secret-key-123` → **200**.
- Rotate key bằng cách thay giá trị `AGENT_API_KEY` ở secret/environment config, khởi động lại service và cập nhật client; không ghi key vào source/log.

### Exercise 4.2: JWT

- Đăng nhập `student` / `demo123` qua `POST /auth/token`; token được ký HS256 và hết hạn sau 60 phút.
- `POST /ask` không có Bearer token → **401**; token hợp lệ → **200**. Token không được lưu vào bài nộp.

### Exercise 4.3: Rate limiting

- Thuật toán: sliding window, lưu timestamp trong deque theo username (bản demo in-memory).
- Student/user: **10 request/60 giây**; teacher/admin: **100 request/60 giây**. Admin có quota cao hơn, không tắt hẳn giới hạn.
- Với student: request đầu có token trả **200**; vòng tiếp theo ghi nhận **9 HTTP 200** và **6 HTTP 429**. Bản demo có `Retry-After`.
- Đây là limiter in-memory của ví dụ Part 4; limiter ở Part 6 cần state trong Redis để dùng chung giữa worker/instance và tồn tại qua restart.

### Exercise 4.4: Cost guard

- Demo tính chi phí input/output token theo giá mỗi 1K token, kiểm tra budget trước khi gọi mock LLM, sau đó cộng usage theo user và global.
- Bản demo giữ record trong RAM, ngân sách mỗi user **$1/ngày**, tổng **$10/ngày**; global budget trả 503, budget user trả 402. Điều này khác bài tập mô phỏng Redis `$10/tháng`: khi triển khai production, dùng Redis key theo user và kỳ (ngày/tháng), kiểm tra `current + estimated_cost` trước khi ghi, đặt TTL qua kỳ reset và cập nhật nguyên tử để request đồng thời không vượt hạn mức.

### Câu hỏi thảo luận

1. API key hợp với service-to-service đơn giản; JWT hợp khi cần identity/role và token có thời hạn; OAuth2 phù hợp khi cần delegated access và tích hợp đăng nhập/ủy quyền chuẩn.
2. Ngưỡng cần dựa trên latency, chi phí, năng lực backend và nhu cầu người dùng; bắt đầu bằng quota theo user/API key rồi theo dõi 429, p95 và cost để điều chỉnh.
3. Khi nghi key bị lộ: revoke/rotate ngay, cập nhật secret và client, kiểm tra logs/usage để tìm request lạ, đồng thời loại key khỏi lịch sử Git nếu đã commit (xóa file đơn thuần không đủ).

## Part 5 — Scaling & Reliability

### Exercise 5.1: Health và readiness

- Bản develop chạy trên port 8000: `GET /health` → **200**; `GET /ready` → **200** khi startup hoàn tất.
- Liveness cho biết process còn sống để platform cân nhắc restart; readiness cho biết instance có nhận traffic mới được không (ví dụ đang khởi động/shutdown hoặc Redis chưa sẵn sàng thì trả 503).

### Exercise 5.2: Graceful shutdown

- The FastAPI lifespan marks the app not-ready and waits for active requests to finish (up to 30 seconds); Uvicorn handles SIGTERM/SIGINT and graceful shutdown.
- Verified by the full Linux checker: a request in flight returned HTTP 200 after SIGTERM, and the process exited with code 0. Docker `stop` also exited with code 0 in 0.7 seconds.

### Exercise 5.3–5.5: Stateless, load balancing và kiểm tra Redis

- Khởi động bằng `docker compose -p k5-day14-scaling up -d --build --scale agent=3` trong `05-scaling-reliability/production/`; kiểm tra thấy **3 agent healthy**, Redis healthy và Nginx chạy ở port **8080**.
- Chạy `python test_stateless.py`: 5 request trong cùng session được phục vụ lần lượt bởi cả **3 instance**; history truy vấn lại có **10 messages** (5 câu hỏi + 5 câu trả lời) và vẫn đầy đủ qua Redis.
- State trong RAM chỉ có trên instance đã nhận request; request kế tiếp qua load balancer có thể tới instance khác và mất history. Lưu state vào Redis giúp các instance dùng chung session.
- Stack đã được dừng bằng `docker compose -p k5-day14-scaling down` sau khi lấy kết quả.

## Part 6 ? Final Project (CP5)

- The agent in `06-lab-complete/` implements environment configuration, API key authentication (401), Redis sliding-window rate limiting (429), Redis daily cost guard (402), `/health`, `/ready`, JSON logs, graceful lifespan, multi-stage Docker, Compose with Redis, `.dockerignore`, `.env.example`, and Railway configuration.
- Ran the full checker in a Linux container with Python 3.12 and Docker 29.10.1, using temporary Redis. `check_production_ready.py` was not modified. Result: **PASS 12/12 criteria, 41/41 checks passed**.
- SIGTERM was confirmed during an active request: the request returned HTTP 200 and the process exited with code 0. Docker `stop` exited with code 0 in 0.7 seconds.
- The checker built the Docker image successfully (248 MB), verified the container `/health` endpoint returns 200, and validated Compose services `agent` and `redis`, including `REDIS_URL` and `depends_on`.
- The earlier native Windows run remains 11/12 because Windows does not deliver SIGTERM the way this checker requires. The complete CP5 result is the Linux run above. WSL returned `E_ACCESSDENIED`, so the Linux run used a temporary Docker-in-Docker environment.

```text
[x] Dockerfile (multi-stage, < 500 MB)
[x] docker-compose.yml (agent + redis)
[x] .dockerignore
[x] Health check endpoint (GET /health)
[x] Readiness endpoint (GET /ready)
[x] API Key authentication
[x] Rate limiting
[x] Cost guard
[x] Config from environment variables
[x] Structured logging
[x] Graceful shutdown (SIGTERM verified on Linux)
[x] Public URL ready
Result: PASS 12/12 criteria - 41/41 checks passed
```


## Part 7 - Benchmark and Observability (CP7-CP8)

- Completed report: [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md), including load/eval, scale 1 vs 3, fault injection A-E, alert timing, and trace/log correlation.
- CP8 screenshots: `screenshots/grafana-dashboard.png`, `screenshots/jaeger-slow-trace.png`, `screenshots/jaeger-error-trace.png`, and `screenshots/prometheus-alert-firing.png`. CP6 screenshots: `screenshots/dashboard.png`, `screenshots/running.png`, and `screenshots/test.png`.
- Required submission copies are in root `reports/` and `benchmark-results/`; raw outputs remain in `06-lab-complete/benchmark-observability/develop/reports/` and `06-lab-complete/benchmark-observability/production/benchmark-results/`.
- v1 quality gate: 1/23 correct (4.3%), FAIL. Error-rate, p95-latency, cost-burn-rate, and instance-down alerts were observed firing.

## AI log

- **Yêu cầu đã đưa cho AI:** đọc source và làm lần lượt theo checkpoints; triển khai CP5, deploy CP6, chạy benchmark/eval CP7, dựng observability và kiểm tra rubric CP8.
- **AI hỗ trợ:** cập nhật API key, Redis rate limit/cost guard, health/readiness, logging/shutdown, Docker/Compose/Railway; bổ sung knowledge-base entries dựa trên hai câu eval sai; chạy checker, eval, Locust và alert/trace checks; chuẩn bị báo cáo và bằng chứng.
- **Tự sửa/đối chiếu:** các thay đổi code được thực hiện với Codex theo yêu cầu; knowledge base được điều chỉnh theo hai câu eval sai, còn báo cáo được điền từ JSON/CSV và alert/trace thật. Các lệnh kiểm tra đã chạy gồm checker, eval 23 câu, Locust và alert/trace checks; output được lưu trong repo. Trước khi nộp, người nộp cần tự đọc diff và các phần code liên quan để giải thích được. Không thay đổi `check_production_ready.py` hoặc golden dataset.
