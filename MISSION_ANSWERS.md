# Day 14 Lab - Mission Answers

Môi trường: Ubuntu 26.04 (WSL2), Python 3.11.18, Docker 29.7.2.

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found

File `01-localhost-vs-production/develop/app.py`:

1. API key hardcode (dòng 17).
2. Database URL kèm mật khẩu hardcode (dòng 18).
3. Config cố định trong code: `DEBUG = True`, `MAX_TOKENS = 500` (dòng 21–22).
4. Dùng `print()` thay vì logging (dòng 33, 38).
5. In API key ra log (dòng 34).
6. Không có health check (dòng 42–43).
7. Port cố định 8000, không đọc env `PORT` (dòng 52).
8. Bind `localhost`, container không nhận được kết nối từ ngoài (dòng 51).
9. `reload=True` (dòng 53).
10. Không xử lý shutdown.

### Exercise 1.2: Chạy bản develop

```text
$ curl -s -i -X POST "http://localhost:8000/ask?question=Hello"
HTTP/1.1 200 OK
{"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

Gửi JSON vào `/ask` trả `422`, gọi `/health` trả `404`. Log của server in ra cả API key:

```text
[DEBUG] Using key: sk-hardcoded-fake-key-never-do-this
```

App chạy được nhưng lộ key trong log và không có health check.

### Exercise 1.3: Comparison table

| Feature | Develop | Production | Why Important? |
|---------|---------|------------|----------------|
| Config | Hardcode trong `app.py` (dòng 17–22) | Đọc env qua `config.py` (dòng 17–35) | Không lộ secret trong git, đổi config giữa các môi trường không cần sửa code |
| Health check | Không có | `/health` (dòng 135) và `/ready` (dòng 152) | Nền tảng biết khi nào restart; load balancer chỉ gửi traffic vào instance đã sẵn sàng |
| Logging | `print()`, in cả secret | `logging` có level, không log secret (dòng 28–30, 111–115) | Log có cấu trúc để tìm kiếm, không rò rỉ secret |
| Shutdown | Đột ngột | `lifespan` và handler SIGTERM (dòng 39–67, 180–189) | Request đang chạy được xử lý xong trước khi tắt |
| Host / Port | `localhost`, `8000` cố định | `0.0.0.0`, `PORT` từ env | Container phải bind `0.0.0.0`; Railway/Render cấp port qua env |

Lưu ý: log do app tự ghi (`logger.info(...)`) không hiện khi chạy `python app.py`. Nguyên nhân: `config.py` gọi `logging.warning(...)` ngay khi import, làm root logger được cấu hình mặc định ở mức WARNING trước khi `logging.basicConfig(level=INFO)` trong `app.py` chạy, nên `basicConfig` không có tác dụng (đã kiểm tra: sau import vẫn là WARNING). Ngoài ra định dạng ở dòng 30 lồng `json.dumps` trong chuỗi `"msg"` nên không phải JSON hợp lệ. Part 6 tự viết `JsonFormatter` và cấu hình logging chủ động.

---

## Part 2: Docker

### Exercise 2.1: Dockerfile questions

1. Base image: `python:3.11`.
2. Working directory: `/app`.
3. `COPY requirements.txt` trước để tận dụng layer cache: nếu chỉ sửa code thì không phải `pip install` lại.
4. `CMD` là lệnh mặc định, có thể bị ghi đè khi `docker run`. `ENTRYPOINT` là lệnh cố định, tham số của `docker run` chỉ được nối thêm vào.

### Exercise 2.2: Build và run (develop)

```text
$ docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
$ docker run -d --name cp2-dev -p 8000:8000 my-agent:develop

$ curl -s -i http://localhost:8000/health
HTTP/1.1 200 OK
{"status":"ok","uptime_seconds":4.1,"container":true}

$ curl -s -i -X POST "http://localhost:8000/ask?question=What%20is%20Docker%3F"
HTTP/1.1 200 OK
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

Container develop chạy bằng user `root` (`docker exec cp2-dev whoami`).

### Exercise 2.3: Image size comparison

- Stage 1 (`builder`): cài `gcc`, `libpq-dev` và dependencies bằng `pip install --user`.
- Stage 2 (`runtime`): chỉ copy package đã cài và code, chạy bằng user `appuser`, có HEALTHCHECK.
- Nhỏ hơn vì dùng base `-slim` và công cụ build nằm lại ở stage 1, không đi vào image cuối.

```text
$ docker images my-agent
IMAGE               ID             DISK USAGE   CONTENT SIZE
my-agent:advanced   2e4199a16985        240MB         57.4MB
my-agent:develop    b77eee938fd6       1.67GB          426MB
```

- Develop: 1.67 GB (426 MB content size)
- Production: 240 MB (57.4 MB content size)
- Difference: giảm khoảng 85.6% (theo DISK USAGE), 86.5% (theo CONTENT SIZE)

### Exercise 2.4: Docker Compose stack

Stack có 4 service trong mạng nội bộ `internal`: `nginx`, `agent`, `redis`, `qdrant`. Chỉ `nginx` publish cổng ra host (80, 443); `agent` gọi nội bộ qua `agent:8000`.

```text
Client ──▶ nginx :80 ──▶ agent :8000
                           ├── redis  :6379
                           └── qdrant :6333
```

```text
$ docker compose -p k5-day14-docker ps
agent    Up 8 seconds (healthy)    8000/tcp
nginx    Up 8 seconds              0.0.0.0:80->80/tcp, 0.0.0.0:443->443/tcp
qdrant   Up 19 seconds (healthy)   6333-6334/tcp
redis    Up 19 seconds (healthy)   6379/tcp

$ curl -s -i http://localhost/health
HTTP/1.1 200 OK
Server: nginx
{"status":"ok","uptime_seconds":7.6,"version":"2.0.0","timestamp":"2026-11-26T08:08:34.712102"}

$ curl -s -i -X POST http://localhost/ask -H "Content-Type: application/json" -d '{"question": "Explain microservices"}'
HTTP/1.1 200 OK
Server: nginx
{"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

Gọi thẳng cổng 8000 của agent từ máy host không kết nối được vì agent không publish cổng. Compose ghi "2 replicas" nhưng thực tế chỉ có 1 container agent, và `main.py` chưa dùng Redis hay Qdrant.

---

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment

- URL: https://agent-production-3446d58f.up.railway.app
- Screenshot: [dashboard](screenshots/dashboard.png), [running](screenshots/running.png), [test](screenshots/test.png)
- Deploy agent Part 6 (`06-lab-complete/`), không deploy app mẫu của `03-cloud-deployment/`.

Các bước đã chạy:

```text
railway init --name day14-agent         # tạo project
railway add --database redis            # thêm Redis
railway add --service agent             # tạo service cho agent
railway variable set ...                # AGENT_API_KEY, REDIS_URL, ENVIRONMENT, RATE_LIMIT_PER_MINUTE, DAILY_BUDGET_USD
railway up --service agent              # build từ Dockerfile
railway domain --service agent          # lấy URL public
```

`REDIS_URL` của agent tham chiếu tới service Redis trong project (`${{Redis.REDIS_URL}}`), `AGENT_API_KEY` là chuỗi ngẫu nhiên đặt trên Railway, không có trong code.

Kết quả 4 lệnh tự kiểm:

| Lệnh | Kết quả |
|---|---|
| `GET /health` | 200 |
| `GET /ready` | 200 |
| `POST /ask` không có key | 401 |
| `POST /ask` có key | 200 |

12 request liên tiếp có key: 9 request 200 rồi 429 (giới hạn 10/phút, đếm trong Redis). `python check_production_ready.py --public-url <URL>` vẫn báo PASS 12/12.

Lỗi gặp khi deploy: lần đầu `POST /ask` có key trả 500. Log Railway cho thấy `TypeError: comparing strings with non-ASCII characters is not supported` ở `secrets.compare_digest`, do giá trị `AGENT_API_KEY` đặt trên Railway bị sai mã hóa lúc truyền từ PowerShell. Đã đặt lại biến (kiểm tra: 48 ký tự hex) và sửa `app/auth.py` để so sánh theo bytes, nên header có ký tự không phải ASCII trả 401 thay vì 500.

### Exercise 3.2: So sánh `railway.toml` với `render.yaml`

| | `railway.toml` | `render.yaml` |
|---|---|---|
| Build | `builder = "NIXPACKS"` (hoặc `DOCKERFILE`) | `runtime: python` + `buildCommand` (Render cũng hỗ trợ `docker`) |
| Lệnh chạy | `startCommand` | `startCommand` |
| Health check | `healthcheckPath = "/health"` | `healthCheckPath: /health` |
| Restart | `restartPolicyType`, `restartPolicyMaxRetries` | Render tự quản lý |
| Biến môi trường / secret | Không khai báo giá trị trong file, đặt bằng CLI hoặc dashboard | Khai báo trong file: `value`, `sync: false` (nhập tay), `generateValue: true` (tự sinh) |
| Redis | Thêm riêng bằng `railway add --database redis` | Khai báo ngay trong file bằng `type: redis` |
| Region, gói, auto deploy | Không có trong file | `region`, `plan`, `autoDeploy` |
| Cách deploy | CLI: `railway up` | Push GitHub rồi tạo Blueprint trên dashboard |

Khác biệt chính: `render.yaml` mô tả cả hạ tầng (service, Redis, secret) trong một file (Infrastructure as Code), còn `railway.toml` chỉ cấu hình build và deploy của một service, phần còn lại thiết lập qua CLI hoặc dashboard.

### Exercise 3.3: Cloud Run CI/CD

- `cloudbuild.yaml` có 4 bước chạy tuần tự khi push lên `main`: chạy test (`pytest`), build image Docker gắn tag theo `COMMIT_SHA` và `latest` (có `--cache-from`), push lên Container Registry, rồi `gcloud run deploy`.
- Bước deploy đặt region `asia-southeast1`, 1 đến 10 instance, 512Mi RAM, và lấy `OPENAI_API_KEY` từ Secret Manager.
- `service.yaml` định nghĩa service Cloud Run dưới dạng IaC: scale 1–10 instance, tối đa 80 request đồng thời mỗi instance, giới hạn CPU/RAM, secret qua `secretKeyRef`, `livenessProbe` gọi `/health` và `startupProbe` gọi `/ready`.
- `minScale: 1` giữ một instance luôn chạy để tránh cold start.

## Part 4: API Security

### Exercise 4.1: API key authentication

1. API key được kiểm tra ở `verify_api_key` (`04-api-gateway/develop/app.py` dòng 39–54), gắn vào `/ask` bằng `Depends` (dòng 70).
2. Thiếu key trả 401, sai key trả 403.
3. Rotate key: đổi biến môi trường `AGENT_API_KEY` rồi restart app.

```text
$ curl -s -i -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question":"Hello"}'
HTTP/1.1 401 Unauthorized
{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

$ curl -s -i -X POST http://localhost:8000/ask -H "X-API-Key: wrong-key" ...
HTTP/1.1 403 Forbidden
{"detail":"Invalid API key."}

$ curl -s -i -X POST http://localhost:8000/ask -H "X-API-Key: secret-key-123" ...
HTTP/1.1 200 OK
{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). ..."}
```

### Exercise 4.2: JWT authentication

Luồng: `POST /auth/token` (kiểm tra username/password) → server ký token HS256 chứa `sub`, `role`, `exp` (60 phút) → client gửi `Authorization: Bearer <token>` → `verify_token` kiểm tra chữ ký và hạn dùng (`auth.py`).

| Trường hợp | Kết quả |
|---|---|
| Sai mật khẩu | 401 `Invalid credentials` |
| `/ask` không có token | 401 |
| `/ask` token sai | 403 `Invalid token.` |
| `/ask` token hợp lệ | 200 |

```text
$ curl -s -X POST http://localhost:8000/auth/token -H "Content-Type: application/json" -d '{"username":"student","password":"demo123"}'
{"access_token":"<MASKED>","token_type":"bearer","expires_in_minutes":60,"hint":"..."}

$ curl -s -i -X POST http://localhost:8000/ask -H "Authorization: Bearer <MASKED>" ...
HTTP/1.1 200 OK
{"question":"Explain JWT","answer":"...","usage":{"requests_remaining":9,"budget_remaining_usd":2.1e-05}}
```

### Exercise 4.3: Rate limiting

- Thuật toán: sliding window (mỗi user một `deque` timestamp trong 60 giây, `rate_limiter.py`).
- Giới hạn: user 10 request/phút, admin 100 request/phút (dòng 86–87).
- Admin: không bỏ qua giới hạn, dùng bộ đếm riêng mức cao hơn (`app.py` dòng 141).

Gọi liên tục 20 lần bằng token `student`:

```text
Request 1: HTTP 200
...
Request 9: HTTP 200
Request 10: HTTP 429
...
Request 20: HTTP 429

HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 59
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

Request thứ 10 bị chặn vì trước vòng lặp đã có 1 request hợp lệ trong cùng cửa sổ. Token `teacher` (admin) gọi 15 lần đều trả 200.

### Exercise 4.4: Cost guard

Cách làm trong `cost_guard.py`:

1. Mỗi user có bản ghi usage theo ngày, đếm token vào/ra rồi quy ra USD theo giá mỗi 1K token.
2. Trước khi gọi LLM, `check_budget` trả 402 nếu user dùng từ $1/ngày, trả 503 nếu cả hệ thống dùng từ $10/ngày.
3. Sau khi gọi, `record_usage` cộng chi phí vào.

```text
$ curl -s http://localhost:8000/me/usage -H "Authorization: Bearer <MASKED>"
{"user_id":"student","date":"2026-11-26","requests":10,"input_tokens":40,"output_tokens":292,"cost_usd":0.000181,"budget_usd":1.0,"budget_remaining_usd":0.999819,"budget_used_pct":0.0}
```

Hạn chế: dữ liệu nằm trong RAM nên mất khi restart và mỗi worker đếm riêng. Cách khắc phục: lưu tổng chi phí trong Redis bằng `INCRBYFLOAT` với key theo ngày và `EXPIRE`.

## Part 5: Scaling & Reliability

### Exercise 5.1: Health checks

- `/health` (liveness): trả 200 khi process còn chạy, kèm uptime và trạng thái bộ nhớ. Nền tảng gọi để biết có cần restart container không.
- `/ready` (readiness): trả 503 khi chưa sẵn sàng hoặc đang shutdown (`_is_ready = False`). Load balancer dùng để quyết định có gửi traffic vào instance này không. Bản production (`production/app.py` dòng 208) còn ping Redis, Redis lỗi thì trả 503.

```text
$ curl -s http://localhost:8000/health
{"status":"ok","uptime_seconds":3.2,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T08:28:38.939790+00:00","checks":{"memory":{"status":"ok","used_percent":13.9}}}

$ curl -s http://localhost:8000/ready
{"ready":true,"in_flight_requests":1}
```

### Exercise 5.2: Graceful shutdown

Cách `develop/app.py` làm: khi nhận SIGTERM, uvicorn ngừng nhận kết nối mới và chờ request đang chạy; `lifespan` đặt `_is_ready = False`, chờ `_in_flight_requests` về 0 (tối đa 30 giây) rồi mới thoát (dòng 54–66).

Thử nghiệm: gửi 2 request song song rồi `kill -TERM` sau 0.5 giây.

```text
SIGTERM sent to PID 2036 at +0.5s
request B: HTTP 200 after 6.058592s
request A: HTTP 200 after 6.058914s
process exited

INFO:     Shutting down
INFO:     127.0.0.1:47462 - "POST /ask?question=hello HTTP/1.1" 200 OK
INFO:     127.0.0.1:47472 - "POST /ask?question=hello HTTP/1.1" 200 OK
INFO:     Waiting for application shutdown.
... INFO 🔄 Graceful shutdown initiated...
... INFO ✅ Shutdown complete
INFO:     Finished server process [2036]
```

Cả 2 request đều trả 200, process thoát sau khi chúng xong, và request mới sau đó bị từ chối kết nối. Hai request mất 6 giây thay vì 3 giây vì `ask()` gọi `time.sleep(3)` bên trong `async def`, nên chặn event loop và hai request chạy lần lượt.

### Exercise 5.3: Stateless design

- Bản production không giữ session trong RAM. Hội thoại lưu trong Redis với key `session:{session_id}`, TTL 3600 giây, tối đa 20 message (`save_session`, `load_session`, `append_to_history`, `production/app.py` dòng 59–90).
- Nếu lưu trong biến của process thì khi chạy nhiều instance, request sau tới instance khác sẽ không thấy session. Lưu trong Redis thì instance nào cũng đọc được.
- Khi không kết nối được Redis, code rơi về dict trong RAM (dòng 42–45) và tự cảnh báo "not scalable".

### Exercise 5.4: Load balancing (3 instance)

Chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` (Nginx cổng 8080, endpoint `POST /chat`).

```text
$ docker compose -p k5-day14-scaling ps
k5-day14-scaling-agent-1   agent   Up 19 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-2   agent   Up 18 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-3   agent   Up 19 seconds (healthy)   8000/tcp
k5-day14-scaling-nginx-1   nginx   Up 18 seconds             0.0.0.0:8080->80/tcp
k5-day14-scaling-redis-1   redis   Up 29 seconds (healthy)   6379/tcp
```

Cả 3 instance đều báo `Storage: Redis ✅`. Gửi 9 request song song qua Nginx, mỗi instance nhận 3 request:

```text
      3 instance-1d86ff redis
      3 instance-83ae83 redis
      3 instance-c2d992 redis
```

Dừng thử một instance (`docker stop` container `agent-1`) rồi gửi 6 request: cả 6 đều trả `HTTP 200`. Nginx chuyển sang instance khác nhờ `proxy_next_upstream` (`nginx.conf` dòng 23–24).

### Exercise 5.5: Test stateless

```text
$ python test_stateless.py
Session ID: 9c313b69-86b0-4d72-bdbd-bec736f90440

Request 1: [instance-83ae83]
Request 2: [instance-1d86ff]
Request 3: [instance-c2d992]
Request 4: [instance-83ae83]
Request 5: [instance-1d86ff]

Total requests: 5
Instances used: {'instance-c2d992', 'instance-83ae83', 'instance-1d86ff'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

5 request cùng một session được 3 instance khác nhau xử lý, nhưng history đọc lại đủ 10 message (5 câu hỏi và 5 câu trả lời) vì được lưu trong Redis chứ không nằm trong RAM của từng instance. Đã dọn stack bằng `docker compose -p k5-day14-scaling down`.

---

## Part 6: Output `check_production_ready.py`

Chạy trong Ubuntu (WSL2), Python 3.11.18 (`os.name` = `posix`), Docker 29.7.2, lệnh đầy đủ (không `--skip-docker`):

```text
$ python check_production_ready.py

================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 41/41 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

Một số chi tiết từ output đầy đủ: image 63 MB (build 20s), rate limit trả 429 sau đúng 5 request (`RATE_LIMIT_PER_MINUTE=5`) và vẫn bị 429 sau khi restart agent, `docker stop` thoát với exit code 0 trong 0.8s.

### Kiểm tra thêm bằng `docker compose up`

```text
$ docker compose up -d --build
agent    Up 6 seconds (healthy)    0.0.0.0:8000->8000/tcp
redis    Up 16 seconds (healthy)   6379/tcp

GET  /health                          → 200 {"status":"ok"}
GET  /ready                           → 200 {"status":"ready"}
POST /ask (không có key)              → 401
POST /ask (có key)                    → 200
POST /ask {"invalid":"data"}          → 422 (thiếu trường question)
POST /ask {"question":"   "}          → 422
POST /ask JSON hỏng                   → 422
POST /ask question dài 2001 ký tự     → 422
12 request liên tiếp (limit 10/phút)  → 200 ×9, 429 ×3
```

Lỗi đầu vào trả mã 4xx kèm `detail` rõ ràng, không có stack trace. Lỗi không lường trước trả `500 {"detail":"Internal server error"}` và chi tiết chỉ ghi vào log.

### Ghi chú cài đặt

| File | Cách làm |
|---|---|
| `app/config.py` | Đọc `PORT`, `ENVIRONMENT`, `LOG_LEVEL`, `AGENT_API_KEY`, `REDIS_URL`, `RATE_LIMIT_PER_MINUTE`, `DAILY_BUDGET_USD` bằng `os.getenv` |
| `app/auth.py` | `APIKeyHeader(auto_error=False)`, so khớp bằng `secrets.compare_digest`, thiếu/sai key → 401; chưa đặt `AGENT_API_KEY` thì từ chối mọi request |
| `app/rate_limiter.py` | Sliding window bằng sorted set trong Redis, chạy trong một Lua script để atomic giữa các worker; key Redis dùng hash của API key; vượt giới hạn → 429 kèm `Retry-After` |
| `app/cost_guard.py` | Tổng chi phí theo ngày (UTC) cộng bằng `INCRBYFLOAT`, `check_budget` trả 402 khi tổng ≥ `DAILY_BUDGET_USD` |
| `app/redis_client.py` | Client tạo lười, không ping lúc import; `redis_healthy()` dùng cho `/ready` |
| `app/main.py` | `/health` không đụng Redis, `/ready` trả 503 khi Redis mất; `JsonFormatter` cho log; graceful shutdown dựa vào `lifespan` của uvicorn, không tự đăng ký handler SIGTERM |
| `Dockerfile` | 2 stage (virtualenv ở builder), `python:3.11-slim`, user `appuser`, `HEALTHCHECK`, `exec uvicorn ... --port ${PORT:-8000} --workers 2` |

Khi Redis lỗi, `/ask` trả 503 (từ chối thay vì bỏ qua giới hạn).

---

## AI log

| # | Hỏi gì | Nhận gì | Tự sửa / tự kiểm tra thế nào |
|---|--------|---------|------------------------------|
| 1 | Đọc repo, liệt kê việc cần làm cho lab | Danh sách việc và file `TASKS_DAY14.xlsx` | Đối chiếu với `CHECKPOINTS.md`, `RUBRIC.md` |
| 2 | Cài Ubuntu/WSL2, Python 3.11, tích hợp Docker | Các lệnh cài đặt; AI chạy `wsl --install`, cài `uv` từ PyPI và Python 3.11 | Tự tạo user Ubuntu, bật tích hợp Docker Desktop; kiểm tra `os.name`=`posix`, `docker run hello-world` |
| 3 | Làm CP1 (Part 1) | AI chạy bản develop và production trong Ubuntu, soạn bảng so sánh theo số dòng code | Cần tự đọc lại `develop/app.py` và `production/app.py` để xác nhận số dòng, và có thể giải thích từng mục khi Lab Coach hỏi |
| 4 | Làm CP2 (Part 2): build, chạy, đo image, chạy compose stack | AI chạy `docker build/run/compose` trong Ubuntu, soạn câu trả lời 2.1–2.4 và sơ đồ | Cần tự chạy lại `docker images` để đối chiếu số MB, và tự giải thích được multi-stage cùng sơ đồ khi Lab Coach hỏi |
| 5 | Viết lại Part 1–2 cho ngắn gọn, đúng định dạng đáp án | AI rút gọn, bỏ phần giảng giải | Cần đọc lại và sửa lời theo cách mình nói được |
| 6 | Làm CP3 (Part 4): chạy API key, JWT, rate limit, đọc cost guard | AI chạy các lệnh curl trong Ubuntu, soạn câu trả lời 4.1–4.4 | Cần tự chạy lại vòng lặp curl để thấy 429, và tự giải thích được luồng JWT và vì sao cần Redis khi scale |
| 7 | Làm CP4 (Part 5): chạy health check, graceful shutdown, đọc code stateless | AI chạy develop app và compose stack 3 instance trong Ubuntu, soạn câu trả lời 5.1–5.5 (5.4–5.5 chạy lại sau khi đăng nhập Docker Hub vì bị giới hạn 429) | Cần tự chạy lại thử nghiệm SIGTERM và giải thích được vì sao state phải ở Redis |
| 8 | Làm CP5 (Part 6): viết code `app/`, Dockerfile, compose, `.dockerignore`, `.env.example`, `railway.toml` cho bản khung TODO | AI viết code và chạy `check_production_ready.py` trong Ubuntu đến khi PASS 12/12; AI cũng tìm ra nguyên nhân log không hiện ở Part 1 | Cần tự đọc và giải thích được từng file trong `06-lab-complete/app/` (Lab Coach sẽ hỏi), tự chạy lại checker và `docker compose up` |
| 9 | Làm CP6 (Part 3): deploy agent Part 6 lên Railway | AI chạy `railway init/add/variable set/up/domain`, kiểm tra 4 lệnh trên URL public, sửa lỗi 500 ở `app/auth.py`, soạn Part 3 và `DEPLOYMENT.md` | Tự đăng nhập Railway CLI, tự chụp ảnh vào `screenshots/`, đọc lại cấu hình Railway trên dashboard và giải thích được lỗi 500 đã gặp |
| 10 | Làm CP7 (Part 7 bước 1): chạy v1/v2, load test, eval, sửa KNOWLEDGE_BASE, viết `BENCHMARK_REPORT.md` và job CI | AI chạy các lệnh trong Ubuntu, thêm metric `agent_question_length_chars`, thêm 2 tài liệu vào KB, viết `.github/workflows/eval.yml`; lần chạy load test đầu bị lẫn do tiến trình agent cũ chưa tắt nên đã chạy lại với agent mới mỗi lần | Cần tự chạy lại load test và eval để đối chiếu số trong báo cáo, và giải thích được vì sao p95 và p99 phản ánh tail latency tốt hơn avg |
| 11 | Làm CP8 (Part 7 bước 2): bật stack Docker, chạy thí nghiệm A đến E, benchmark scale, trace, viết `BENCHMARK_REPORT.md` mục 4 đến 6 | AI chạy các lệnh và đo thời gian alert firing bằng API của Prometheus, lấy trace qua API của Jaeger, sửa `production/Dockerfile` (thiếu `PYTHONUSERBASE`) và viết báo cáo; lần chạy benchmark scale đầu bị sai (`docker compose run` đặt lại agent về 2 replica, cần `--no-deps`) nên đã chạy lại | Tự chụp 4 ảnh, tự mở Grafana/Jaeger/Prometheus để đối chiếu số liệu, và giải thích được vì sao scale không làm p95 giảm và vì sao 504 không hiện trên metric của agent |
