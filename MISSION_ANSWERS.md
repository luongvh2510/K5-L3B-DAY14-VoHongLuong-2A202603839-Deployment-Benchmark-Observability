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

_(Làm ở CP6)_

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

_(Làm ở CP4)_

## Part 6: Output `check_production_ready.py`

_(Làm ở CP5, dán phần "Checklist Deliverable")_

## AI log

| # | Hỏi gì | Nhận gì | Tự sửa / tự kiểm tra thế nào |
|---|--------|---------|------------------------------|
| 1 | Đọc repo, liệt kê việc cần làm cho lab | Danh sách việc và file `TASKS_DAY14.xlsx` | Đối chiếu với `CHECKPOINTS.md`, `RUBRIC.md` |
| 2 | Cài Ubuntu/WSL2, Python 3.11, tích hợp Docker | Các lệnh cài đặt; AI chạy `wsl --install`, cài `uv` từ PyPI và Python 3.11 | Tự tạo user Ubuntu, bật tích hợp Docker Desktop; kiểm tra `os.name`=`posix`, `docker run hello-world` |
| 3 | Làm CP1 (Part 1) | AI chạy bản develop và production trong Ubuntu, soạn bảng so sánh theo số dòng code | Cần tự đọc lại `develop/app.py` và `production/app.py` để xác nhận số dòng, và có thể giải thích từng mục khi Lab Coach hỏi |
| 4 | Làm CP2 (Part 2): build, chạy, đo image, chạy compose stack | AI chạy `docker build/run/compose` trong Ubuntu, soạn câu trả lời 2.1–2.4 và sơ đồ | Cần tự chạy lại `docker images` để đối chiếu số MB, và tự giải thích được multi-stage cùng sơ đồ khi Lab Coach hỏi |
| 5 | Viết lại Part 1–2 cho ngắn gọn, đúng định dạng đáp án | AI rút gọn, bỏ phần giảng giải | Cần đọc lại và sửa lời theo cách mình nói được |
| 6 | Làm CP3 (Part 4): chạy API key, JWT, rate limit, đọc cost guard | AI chạy các lệnh curl trong Ubuntu, soạn câu trả lời 4.1–4.4 | Cần tự chạy lại vòng lặp curl để thấy 429, và tự giải thích được luồng JWT và vì sao cần Redis khi scale |
