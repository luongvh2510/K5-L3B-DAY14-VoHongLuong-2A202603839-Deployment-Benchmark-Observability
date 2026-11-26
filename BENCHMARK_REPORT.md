# Benchmark & Observability Report — Day 14

**Họ tên:** Võ Hồng Lương
**Ngày chạy:** 2026-11-26
**Môi trường:** Windows 11, WSL2 Ubuntu 26.04 (AMD Ryzen 5 5600H, 12 luồng, 7.9 GB RAM cho WSL), Python 3.11.18, Docker Desktop 29.7.2. Agent và công cụ load test chạy cùng một máy.

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | p95 ở tải bình thường khoảng 215 ms; ngưỡng 500 ms dư khoảng 2 lần |
| Error rate `/ask` | < 2 % | Mock LLM lỗi nền khoảng 1% (`MOCK_ERROR_RATE`); ngưỡng gấp đôi mức nền |
| Accuracy trên golden dataset | ≥ 85 % | v2 ban đầu đạt 91.3% (21/23); 85% cho phép sai tối đa 3/23 câu |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

300 request mỗi mức, agent v2 cấu hình mặc định (`MOCK_SLOW_RATE=0.03`, `MOCK_ERROR_RATE=0.01`). File: `reports/load_v2_c{1,10,50,100}.json`.

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.4 | 189.5 | 216.1 | 1687.6 | 1.00% | ✅ PASS |
| 10 | 39.77 | 187.3 | 218.4 | 1671.4 | 1.00% | ✅ PASS |
| 50 | 106.08 | 194.6 | 255.5 | 1687.7 | 0.67% | ✅ PASS |
| 100 | 70.69 | 407.0 | 3443.6 | 3829.7 | 1.00% | ❌ FAIL (p95) |

**Nhận xét:** RPS không tăng tuyến tính theo concurrency.

- 1 → 10: RPS tăng khoảng 9 lần (4.4 → 39.77), gần tuyến tính vì mỗi request mất khoảng 0.23 s và các request được xử lý song song.
- 10 → 50: RPS chỉ tăng 2.7 lần (39.77 → 106.08). Ở concurrency 20 (mục 2.2, `MOCK_SLOW_RATE=0`) RPS đã đạt 104.45, tức RPS bão hòa quanh 105 req/s.
- 100: RPS giảm còn 70.69, p50 tăng gấp đôi, p95 lên 3.4 s và vi phạm SLO.
- Nguyên nhân có khả năng: agent chạy một process uvicorn nên bão hòa quanh 105 req/s, vượt mức đó request phải xếp hàng. Chưa xác minh bằng profiling CPU.

### 2.2 Tail latency

300 request, concurrency 20, khởi động lại agent v2 cho mỗi mức. File: `reports/load_v2_slow_{0,0.03,0.1}.json`.

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 185.2 | 214.4 | 220.8 |
| 0.03 (mặc định) | 222.8 | 217.4 | 1697.9 |
| 0.1 | 348.1 | 1690.0 | 1706.4 |

**Nhận xét:**

- 3% request chậm: avg tăng 37.6 ms (+20%), p95 gần như không đổi, p99 tăng từ 220.8 lên 1697.9 ms (khoảng 7.7 lần). p99 là chỉ số nhạy nhất.
- 10% request chậm (vượt 5%): p95 lên 1690.0 ms trong khi avg là 348.1 ms, vi phạm SLO p95 < 500 ms.
- Average che giấu nhóm người dùng bị chậm: avg 222.8 ms nhưng khoảng 3/100 request mất gần 1.7 s. Vì vậy SLO đặt theo percentile (p95, p99), không theo trung bình.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

File: `reports/eval_v1.json`, `reports/eval_v2.json`, `reports/eval_v2_fixed.json`.

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 58.4 | 109.1 | 114.5 |
| Tổng cost (USD) | 0.000422 | 0.000762 | 0.000798 |
| Cost / câu đúng (USD) | 0.00042195 | 0.00003627 | 0.00003468 |
| Quality gate | FAIL (gate 80%) | PASS (gate 80%, baseline v1) | PASS (gate 100%, baseline v2) |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| security-02 | `token`, `hết hạn`, `chữ ký` | Thêm vào `KNOWLEDGE_BASE` (`develop/utils/mock_llm.py`) tài liệu kích hoạt bởi từ khóa `jwt`: JWT là token có chữ ký số, chứa thời điểm hết hạn, server xác minh chữ ký mà không cần tra database |
| scaling-03 | `cpu`, `memory`, `custom metrics` | Thêm tài liệu kích hoạt bởi `hpa`, `kubernetes`, `autoscal`: HPA scale số pod dựa trên CPU, memory hoặc custom metrics |

`golden_dataset.jsonl` giữ nguyên. Eval lại với `--baseline reports/eval_v2.json`: 23/23, 0 regression, 2 câu được cải thiện.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

- Chất lượng: retrieval tăng accuracy từ 4.3% (v1) lên 91.3% (v2).
- Chi phí: v2 dùng nhiều token hơn khoảng 1.87 lần mỗi câu (109.1 so với 58.4) do prompt có thêm tài liệu, tổng cost cao hơn khoảng 1.8 lần. Cost trên mỗi câu đúng của v2 thấp hơn khoảng 11.6 lần (0.00003627 so với 0.00042195 USD) vì v1 hầu như không trả lời đúng.
- Latency: p50 eval 163.0 ms (v1) và 186.0 ms (v2), v2 chậm hơn khoảng 23 ms do bước retrieval. p95 của v1 trong eval (1522.4 ms) bị kéo bởi 2 request chậm trên 23 mẫu; 23 câu không đủ để kết luận về latency.

**Quality gate trong CI:** `run_eval.py` trả exit code 1 khi accuracy dưới `--min-accuracy` hoặc có regression so với baseline. Eval v1 với `--baseline reports/eval_v2_fixed.json`: 22 câu regression, exit code 1. Job `.github/workflows/eval.yml` chạy agent v2 (`MOCK_ERROR_RATE=0`) và `run_eval.py --min-accuracy 0.85` trên mỗi pull request, nên PR làm giảm accuracy sẽ fail. Chạy các lệnh của job ở local: 100.0% (23/23), exit code 0.

---

## 4. Observability stack (production)

Stack: `docker compose -p k5-day14-observability up -d --build` (2 agent, Nginx, Prometheus, Grafana, Jaeger, Locust). Tải nền: Locust headless 30 user, ramp 5. `promtool test rules` trên `alert_rules_test.yml`: SUCCESS.

Thay đổi so với mã gốc: thêm `ENV PYTHONUSERBASE=/home/agent/.local` vào `production/Dockerfile`. Thiếu biến này agent crash với `ModuleNotFoundError: No module named 'uvicorn'` vì user `agent` có home là `/app`, khác nơi `pip --user` cài package.

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải: `screenshots/grafana-dashboard.png`
- [x] Panel "Requests/s theo instance" và các panel LLM: `screenshots/grafana-instances.png`
- [x] Một trace chậm trong Jaeger: `screenshots/jaeger-slow-trace.png`
- [x] Một trace lỗi trong Jaeger (có event `exception`): `screenshots/jaeger-error-trace.png`
- [x] Trang Alerts của Prometheus với ít nhất 2 alert đang **firing**: `screenshots/prometheus-alert-firing.png`

### 4.2 Thí nghiệm "phá hệ thống"

Tải nền 30 user. Thời gian đo từ lúc chạy `docker compose up -d` với cấu hình mới đến lần đầu alert ở trạng thái `firing` (API Prometheus, độ phân giải 5 s).

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 93 s (pending sau 32 s) | Error rate: 1.1% → 20.1% |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | 148 s (pending sau 27 s) | p95 0.29 s → 1.916 s, p99 1.983 s; avg 0.635 s |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` (đã firing sẵn ở baseline) | Không đo được | Cost USD/giờ: 2.06 → 34.86; p95 0.29 s → 0.68 s |
| D | `docker pause` 1 instance | `AgentInstanceDown` | 40 s (pending sau 10 s) | Instances up: 2 → 1 |
| E | `AGENT_VERSION=v1` | Không có alert mới | Không có | Bảng version, token/s giảm, retrieval hit ratio mất |

Chi tiết:

- **Chi phí ở baseline:** 30 user với cấu hình mặc định tốn khoảng $1.8–2.2/giờ, quanh ngưỡng $2/giờ của `LLMCostBurnRateHigh`, nên alert này dao động giữa pending và firing ngay khi hệ thống bình thường. Vì vậy thí nghiệm C chỉ đo mức tăng chi phí: khoảng 17 lần (cửa sổ 1 phút đạt $35.6/giờ sau 75 s; cửa sổ 5 phút của alert đạt $34.86/giờ sau khoảng 5 phút).
- **D:** trong 66 s instance bị pause, Nginx trả 29 response `504` (hết `proxy_read_timeout 10s`), trong khi counter 5xx của agent chỉ có 14 lỗi `503` (lỗi nền của mock LLM) và error rate của agent là 1.26%. Request bị 504 không được agent xử lý xong nên không xuất hiện trong metric của agent. Dùng `docker pause` vì container bị pause vẫn còn trong DNS nên Prometheus ghi nhận `up == 0`; container bị stop sẽ biến mất khỏi danh sách target.
- **E:** v1 dùng trung bình 56.24 token/request (v2: 120.2), không còn `agent_retrieval_total`, p95 0.1975 s, error rate 1.5%. `LLMCostBurnRateHigh` firing lúc đó là dư lượng của thí nghiệm C (cửa sổ 5 phút, còn $13/giờ).
- **Alert đồng thời:** bật cùng lúc `MOCK_ERROR_RATE=0.2` và `MOCK_SLOW_RATE=0.3`: sau 141 s có 3 alert firing (`AgentHighErrorRate`, `AgentHighLatencyP95`, `LLMCostBurnRateHigh`). Ảnh `prometheus-alert-firing.png` chụp lúc 2 alert đầu đang firing.

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

Alert hạ tầng chỉ đo tốc độ, lỗi và tải; v1 nhanh hơn v2 nên mọi chỉ số đều bình thường dù accuracy giảm xuống 4.3%. Eval qua Nginx trên stack đang chạy v1: 4.3% (1/23), quality gate FAIL, exit code 1 (`reports/eval_stack_v1.json`). Cách phát hiện: chạy eval trên golden dataset trong CI và định kỳ trên môi trường đang chạy, theo dõi version qua `agent_info`, đo chất lượng trên traffic thật (phản hồi người dùng, LLM-as-judge).

### 4.3 Debug bằng trace

Trace chậm nhất trong 300 trace gần nhất (Longest First):

- `trace_id`: `95ba0aa56b53b15449c50b59d803c99f`
- Tổng thời gian: 1711.9 ms
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (1684.4 ms, 98.4%). `agent.retrieve_context` chỉ 25.3 ms (1.5%). Độ trễ nằm ở bước gọi LLM.
- Dòng log tương ứng (grep theo `trace_id`):

```json
{"ts": "2026-11-26T09:59:55.616192+00:00", "level": "INFO", "service": "observable-agent", "instance": "3cef0cad5047", "event": "llm_call", "trace_id": "95ba0aa56b53b15449c50b59d803c99f", "span_id": "6e4a95c361a6e963", "request_id": "f29409078467", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 74, "output_tokens": 37, "cost_usd": 3.3e-05, "llm_ms": 1684.5}
{"ts": "2026-11-26T09:59:55.616757+00:00", "level": "INFO", "service": "observable-agent", "instance": "3cef0cad5047", "event": "http_request", "trace_id": "95ba0aa56b53b15449c50b59d803c99f", "span_id": "6e4a95c361a6e963", "request_id": "f29409078467", "method": "POST", "route": "/ask", "status": 200, "ms": 1711.4}
```

Trace lỗi: `trace_id` `a2b60fc5278eb8c25710ec4293f7f187`, `POST /ask` trả 503 sau 147.6 ms. Span `chat mock-llm-small` có trạng thái ERROR, `error.type=upstream_unavailable` và event `exception` (`LLMError: Upstream LLM error: 503 Service Unavailable (mock)`). Log tương ứng:

```json
{"ts": "2026-11-26T09:59:49.556942+00:00", "level": "INFO", "service": "observable-agent", "instance": "3b6f9a524314", "event": "llm_error", "trace_id": "a2b60fc5278eb8c25710ec4293f7f187", "span_id": "468c5fc7b0b534d0", "request_id": "82f87f832e21", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

### 4.4 Trả lời Exercise 7.4

Số liệu từ Prometheus (truy vấn giống dashboard), 30 user, cấu hình mặc định.

1. **p95 và avg:** p95 0.292 s, avg 0.228 s (p50 0.172 s, p99 1.788 s). Khoảng cách p95–avg nhỏ vì chỉ 3% request chậm, dưới 5% nên p95 chưa phản ánh; p99 gấp khoảng 8 lần avg, cho thấy tail latency mà trung bình che giấu.
2. **Nginx chia đều 2 instance:** có, 9.22 và 9.35 req/s (tổng 18.6 req/s), chênh khoảng 1%. Header `X-Served-By` luân phiên giữa 2 instance.
3. **Input tokens/s lớn hơn output:** input 1441 token/s, output 764 token/s. Prompt của v2 gồm system prompt, tài liệu retrieval và câu hỏi (ví dụ 91 token), dài hơn câu trả lời (55 token).
4. **`curl http://localhost:8080/metrics`:** `404 Not Found` do `nginx.conf` chặn (`location = /metrics { return 404; }`). Metric chứa thông tin nội bộ (route, lưu lượng, model, chi phí); Prometheus scrape trực tiếp `agent:8000/metrics` trong mạng Docker.

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Lệnh: `up -d --scale agent=N`, chờ 60 s, rồi `docker compose -p k5-day14-observability run --no-deps --rm locust ... --headless -u 100 -r 10 -t 2m --csv /mnt/results/scale_N`. `--no-deps` để lệnh `run` không đặt lại số replica agent; số container kiểm tra giữa lượt chạy là 1 và 3 (khớp số target trên Prometheus). File: `benchmark-results/scale_1_stats.csv`, `scale_3_stats.csv`; số liệu dòng Aggregated, dòng `/ask` trong ngoặc.

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 66.39 (`/ask`: 60.13) | 190 | 230 | 1700 | 72 / 7931 (0.91%) |
| 3 | 66.00 (`/ask`: 60.26) | 190 | 220 | 1700 | 69 / 7885 (0.88%) |

**Giải thích kết quả:** scale từ 1 lên 3 instance không cải thiện RPS, p95 hay p99.

- RPS gần như bằng nhau (66.39 và 66.00): 100 user Locust có thời gian chờ 0.5–2 s giữa các request chỉ tạo tối đa khoảng 100 / (1.25 + 0.2) ≈ 69 req/s. Một instance đã xử lý 61.5 req/s `/ask` với p95 230 ms, chưa quá tải.
- Với 3 instance, Nginx chia đều: 20.44, 20.28 và 20.56 req/s mỗi instance.
- p95 gần như không đổi (230 và 220 ms) vì độ trễ chủ yếu đến từ LLM (trung bình 0.21 s ở cả hai lượt); thêm instance không làm LLM nhanh hơn.
- Failures khoảng 0.9% khớp `MOCK_ERROR_RATE=0.01`.
- Nút thắt: độ trễ LLM và lượng tải Locust tạo ra, không phải số instance. Cần tăng số user hoặc giảm thời gian chờ để thấy hiệu quả của scale.

---

## 6. Kết luận

- 3 điều học được về benchmark & observability:
  1. Trung bình che giấu tail latency (avg 0.23 s, p99 1.79 s), nên SLO đặt theo p95/p99; p95 chỉ phản ánh nhóm chậm khi nhóm này vượt 5% (thí nghiệm B).
  2. Metric của một service chỉ phản ánh những gì service đó thấy: 504 ở Nginx không có trong metric của agent, và lỗi chất lượng (v1) không làm alert hạ tầng nào firing.
  3. Ngưỡng alert phải hiệu chỉnh theo tải thật: `LLMCostBurnRateHigh` ($2/giờ) firing ngay ở baseline 30 user. Scale ngang không giảm p95 khi nút thắt là độ trễ LLM.
- Nếu đưa agent này lên production thật, sẽ thêm:
  - Alert ở tầng Nginx (tỉ lệ 504) và kiểm tra tổng hợp từ bên ngoài.
  - Eval chất lượng định kỳ trên traffic thật, alert khi accuracy giảm hoặc version thay đổi ngoài kế hoạch.
  - Alert chi phí theo chi phí mỗi request hoặc theo mức baseline thay vì ngưỡng tuyệt đối.
  - Alert saturation (`agent_in_flight_requests`) và tỉ lệ retrieval miss.

---

## Phụ lục A: Exercise 7.1 (metrics của agent develop)

Agent v1 (cổng 8001) và v2 (cổng 8002), gọi `/ask` rồi đọc `/metrics` của v2.

**1. Ví dụ từng loại metric:**

| Loại | Ví dụ trong output |
|---|---|
| Counter | `http_requests_total{method="POST",route="/ask",status="200"} 1.0` |
| Gauge | `agent_in_flight_requests 0.0` |
| Histogram | `http_request_duration_seconds_bucket{le="0.2",method="POST",route="/ask"} 1.0` (kèm `_count`, `_sum`) |

**2. Label `route` dùng `route.path` thay vì URL thật:** mỗi URL khác nhau tạo một giá trị label, tức một time series mới (nhân với method, status và số bucket của histogram). Bot quét hàng nghìn URL lạ (`/wp-admin`, `/.env`, `/a1b2c3`...) sẽ làm số series tăng không giới hạn, Prometheus tốn RAM và chậm. Với `route.path`, URL không khớp route được gom vào `unmatched`. Gọi 5 URL lạ: chỉ có một series `http_requests_total{method="GET",route="unmatched",status="404"} 5.0`.

**3. Metric `agent_question_length_chars`:** `Histogram` với `buckets=(20, 50, 100, 200, 500, 1000, 2000)` trong `develop/app.py`, gọi `QUESTION_LENGTH.observe(len(body.question))` đầu hàm `ask()`. Sau 1 request có câu hỏi 40 ký tự: `agent_question_length_chars_count 1.0`, `agent_question_length_chars_sum 40.0`. Dùng Histogram vì độ dài có vô số giá trị; dùng làm label sẽ bùng nổ cardinality.
