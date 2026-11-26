# Benchmark & Observability Report — Day 14

**Họ tên:** Vo Hong Luong
**Ngày chạy:** 2026-11-26
**Môi trường:** Windows 11, WSL2 Ubuntu 26.04 (AMD Ryzen 5 5600H, 12 luồng, 7.9 GB RAM cho WSL), Python 3.11.18, Docker Desktop 29.7.2. Agent và công cụ load test chạy cùng một máy.

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Khi tải bình thường p95 đo được khoảng 215 ms, ngưỡng 500 ms cho dư khoảng 2 lần |
| Error rate `/ask` | < 2 % | Mock LLM cố ý lỗi khoảng 1% request (`MOCK_ERROR_RATE`), ngưỡng gấp đôi mức nền đó |
| Accuracy trên golden dataset | ≥ 85 % | v2 ban đầu đạt 91.3% (21/23), ngưỡng 85% cho phép sai tối đa 3 câu trên 23 |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

300 request mỗi mức, agent v2 chạy mặc định (`MOCK_SLOW_RATE=0.03`, `MOCK_ERROR_RATE=0.01`). File: `reports/load_v2_c{1,10,50,100}.json`.

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.4 | 189.5 | 216.1 | 1687.6 | 1.00% | ✅ PASS |
| 10 | 39.77 | 187.3 | 218.4 | 1671.4 | 1.00% | ✅ PASS |
| 50 | 106.08 | 194.6 | 255.5 | 1687.7 | 0.67% | ✅ PASS |
| 100 | 70.69 | 407.0 | 3443.6 | 3829.7 | 1.00% | ❌ FAIL (p95) |

**Nhận xét:** RPS không tăng tuyến tính theo concurrency.

- Từ 1 lên 10: RPS tăng khoảng 9 lần (4.4 → 39.77), gần tuyến tính vì mỗi request mất khoảng 0.23 s và agent xử lý song song nhiều request.
- Từ 10 lên 50: chỉ tăng 2.7 lần (39.77 → 106.08). Ở mức 20 concurrency (bảng 2.2, `MOCK_SLOW_RATE=0`) RPS đã là 104.45, nên RPS bão hòa quanh 105 req/s.
- Ở 100 concurrency RPS giảm xuống 70.69, p50 tăng gấp đôi và p95 vọt lên 3.4 s. Đã chạy thêm 3 lần ngoài báo cáo, cả ba đều cho p95 từ 3.2 đến 3.8 s, nên kết quả lặp lại được.
- Giả thuyết phù hợp với số liệu: agent chạy một process uvicorn một luồng nên bão hòa khoảng 105 req/s; vượt mức đó request phải xếp hàng chờ. Tôi chưa profile CPU của agent để chứng minh điều này.

### 2.2 Tail latency

300 request, concurrency 20, mỗi lần khởi động lại agent v2. File: `reports/load_v2_slow_{0,0.03,0.1}.json`.

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 185.2 | 214.4 | 220.8 |
| 0.03 (mặc định) | 222.8 | 217.4 | 1697.9 |
| 0.1 | 348.1 | 1690.0 | 1706.4 |

**Nhận xét:**

- Với 3% request chậm, avg chỉ tăng 37.6 ms (+20%), p95 gần như không đổi, nhưng p99 tăng từ 220.8 ms lên 1697.9 ms (gấp khoảng 7.7 lần). Chỉ số nhạy nhất ở mức này là p99.
- Với 10% request chậm (vượt 5%), p95 cũng nhảy lên 1690.0 ms trong khi avg mới 348.1 ms. SLO p95 < 500 ms bị vi phạm (❌).
- Average che giấu nhóm người dùng bị chậm: avg 222.8 ms trông ổn nhưng cứ 100 request thì khoảng 3 request mất gần 1.7 s. Vì vậy SLO đặt theo percentile (p95, p99) chứ không theo trung bình.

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
| security-02 | `token`, `hết hạn`, `chữ ký` | Thêm vào `KNOWLEDGE_BASE` (`develop/utils/mock_llm.py`) một tài liệu kích hoạt bởi từ khóa `jwt`: JWT là token có chữ ký số, chứa thời điểm hết hạn, server xác minh chữ ký mà không cần tra database |
| scaling-03 | `cpu`, `memory`, `custom metrics` | Thêm tài liệu kích hoạt bởi `hpa`, `kubernetes`, `autoscal`: HPA scale số pod dựa trên CPU, memory hoặc custom metrics |

Không sửa `golden_dataset.jsonl`. Chạy lại với `--baseline reports/eval_v2.json`: 23/23, không có câu regression, 2 câu được cải thiện.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

- Chất lượng: v2 (có retrieval) tăng accuracy từ 4.3% lên 91.3%.
- Chi phí: v2 tốn nhiều token hơn khoảng 1.87 lần mỗi câu (109.1 so với 58.4) vì prompt có thêm tài liệu, nên tổng cost cao hơn khoảng 1.8 lần. Nhưng cost trên mỗi câu trả lời đúng của v2 thấp hơn khoảng 11.6 lần (0.00003627 so với 0.00042195 USD), vì v1 gần như không trả lời đúng.
- Latency: p50 của eval là 163.0 ms (v1) và 186.0 ms (v2), tức v2 chậm hơn khoảng 23 ms do thêm bước retrieval. Cột p95 của v1 trong eval (1522.4 ms) bị kéo bởi 2 request chậm trong 23 mẫu, nên 23 câu không đủ để kết luận về latency (cần load test).

**Quality gate trong CI:** `run_eval.py` thoát với exit code 1 khi accuracy thấp hơn `--min-accuracy` hoặc có regression so với baseline. Kiểm tra: chạy eval v1 với `--baseline reports/eval_v2_fixed.json` cho 22 câu regression, `Quality gate ... FAIL`, exit code 1. Job CI nằm ở `.github/workflows/eval.yml`: bật agent v2 với `MOCK_ERROR_RATE=0` rồi chạy `run_eval.py --min-accuracy 0.85`, nên pull request làm giảm accuracy sẽ fail job và không merge được. Đã chạy cùng các lệnh đó ở máy local: 100.0% (23/23), `Quality gate ... PASS`, exit code 0.

---

## 4. Observability stack (production)

Stack chạy bằng `docker compose -p k5-day14-observability up -d --build` (2 agent, Nginx, Prometheus, Grafana, Jaeger, Locust). Tải nền: Locust headless 30 user, ramp 5. `promtool test rules` trên `alert_rules_test.yml`: SUCCESS.

Để stack chạy được phải sửa `production/Dockerfile`: user `agent` có home là `/app` nên Python không tìm thấy package cài bằng `pip --user`, container crash với `ModuleNotFoundError: No module named 'uvicorn'`. Đã thêm `ENV PYTHONUSERBASE=/home/agent/.local`.

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải: `screenshots/grafana-dashboard.png`
- [x] Panel "Requests/s theo instance" và các panel LLM: `screenshots/grafana-instances.png`
- [x] Một trace chậm trong Jaeger: `screenshots/jaeger-slow-trace.png`
- [x] Một trace lỗi trong Jaeger (có event `exception`): `screenshots/jaeger-error-trace.png`
- [x] Trang Alerts của Prometheus với ít nhất 2 alert đang **firing**: `screenshots/prometheus-alert-firing.png`

### 4.2 Thí nghiệm "phá hệ thống"

Tải nền 30 user. Thời gian tính từ lúc chạy `docker compose up -d` với cấu hình mới (container được tạo lại sau khoảng 1 đến 2 giây) đến lần đầu thấy alert `firing` trên API của Prometheus, hỏi mỗi 5 giây.

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 93 s (pending sau 32 s) | Error rate: 1.1% → 20.1% |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | 148 s (pending sau 27 s) | p95 0.29 s → 1.916 s, p99 1.983 s, trong khi avg chỉ 0.635 s |
| C | `LLM_MODEL=mock-llm-large` | Không đo được thời gian: `LLMCostBurnRateHigh` đã firing sẵn ở baseline | Không đo được | Cost USD/giờ: 2.06 → 34.86 (cửa sổ 1 phút: 35.6 ngay sau 75 s); p95 0.29 s → 0.68 s |
| D | `docker pause` 1 instance | `AgentInstanceDown` | 40 s (pending sau 10 s) | Instances up: 2 → 1 |
| E | `AGENT_VERSION=v1` | Không có alert mới | Không có | Bảng version, token/giây giảm; retrieval hit biến mất |

Chi tiết:

- **Chi phí ở baseline:** với 30 user và cấu hình mặc định, chi phí LLM đo được khoảng $1.8 đến $2.2/giờ, tức quanh ngưỡng $2/giờ của `LLMCostBurnRateHigh`, nên alert này lúc firing lúc pending ngay cả khi hệ thống khỏe. Vì vậy thí nghiệm C chỉ đo mức tăng chi phí (gấp khoảng 17 lần, khớp mô tả 16 lần của lab). Ngưỡng này cần đặt cao hơn mức chi tiêu thường ngày, hoặc đặt theo chi phí mỗi request.
- **D:** trong lúc instance bị pause, Nginx ghi 29 dòng `504` trong 66 giây, nhưng counter 5xx của agent chỉ có 14 lỗi `503` (lỗi nền 1% của mock LLM) và error rate của agent chỉ 1.26%. Lỗi 504 sinh ra ở Nginx (chờ quá `proxy_read_timeout 10s`), request chưa được agent xử lý xong nên metric của agent không đếm. Panel Error rate của agent vẫn xanh trong khi người dùng gặp lỗi. Cần giám sát thêm ở tầng load balancer hoặc kiểm tra tổng hợp từ bên ngoài. Dùng `docker pause` thay vì `docker stop` vì container bị stop biến mất khỏi DNS nên Prometheus coi là target không tồn tại chứ không phải down (`up == 0`).
- **E:** v1 token trung bình mỗi request 56.24 (so với 120.2 của v2), `agent_retrieval_total` không còn, nhưng p95 0.1975 s và error rate 1.5% đều khỏe. Alert `LLMCostBurnRateHigh` đang firing lúc đó là dư lượng từ thí nghiệm C (chi phí cửa sổ 5 phút đang giảm dần, $13/giờ), không do v1.
- **Alert đồng thời:** bật cùng lúc `MOCK_ERROR_RATE=0.2` và `MOCK_SLOW_RATE=0.3`, sau 141 giây có 3 alert cùng firing: `AgentHighErrorRate`, `AgentHighLatencyP95`, `LLMCostBurnRateHigh`. Lúc chụp ảnh `prometheus-alert-firing.png` có 2 alert firing (`AgentHighErrorRate`, `AgentHighLatencyP95`); `LLMCostBurnRateHigh` đang ở trạng thái inactive vì chi phí dao động quanh ngưỡng.

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

Alert hạ tầng chỉ nhìn thấy tốc độ, lỗi, tải. v1 thậm chí nhanh hơn v2 nên mọi chỉ số đều xanh, nhưng chất lượng giảm từ 91 đến 100% xuống 4.3%. Đã chạy eval qua Nginx trên stack đang chạy v1: 4.3% (1/23), quality gate FAIL, exit code 1 (`reports/eval_stack_v1.json`). Cần chạy eval trên golden dataset định kỳ (và trong CI trước khi deploy), theo dõi version đang chạy (`agent_info`), và đo chất lượng trên traffic thật (phản hồi người dùng, LLM-as-judge).

### 4.3 Debug bằng trace

Trace chậm nhất trong 300 trace gần nhất (đã tìm bằng API của Jaeger, tương ứng sắp xếp Longest First):

- `trace_id`: `95ba0aa56b53b15449c50b59d803c99f`
- Tổng thời gian: 1711.9 ms
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (1684.4 ms, 98.4%). Các span còn lại: `agent.run` 1709.9 ms (bao các span con), `agent.retrieve_context` 25.3 ms (1.5%). Thời gian chậm nằm ở bước gọi LLM, không phải code của agent.
- Dòng log tương ứng (grep theo `trace_id`):

```json
{"ts": "2026-11-26T09:59:55.616192+00:00", "level": "INFO", "service": "observable-agent", "instance": "3cef0cad5047", "event": "llm_call", "trace_id": "95ba0aa56b53b15449c50b59d803c99f", "span_id": "6e4a95c361a6e963", "request_id": "f29409078467", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 74, "output_tokens": 37, "cost_usd": 3.3e-05, "llm_ms": 1684.5}
{"ts": "2026-11-26T09:59:55.616757+00:00", "level": "INFO", "service": "observable-agent", "instance": "3cef0cad5047", "event": "http_request", "trace_id": "95ba0aa56b53b15449c50b59d803c99f", "span_id": "6e4a95c361a6e963", "request_id": "f29409078467", "method": "POST", "route": "/ask", "status": 200, "ms": 1711.4}
```

Trace lỗi (`error=true`): `trace_id` `a2b60fc5278eb8c25710ec4293f7f187`, `POST /ask` trả 503 sau 147.6 ms. Span `chat mock-llm-small` có trạng thái ERROR, `error.type=upstream_unavailable` và event `exception` (`LLMError: Upstream LLM error: 503 Service Unavailable (mock)`). Log khớp:

```json
{"ts": "2026-11-26T09:59:49.556942+00:00", "level": "INFO", "service": "observable-agent", "instance": "3b6f9a524314", "event": "llm_error", "trace_id": "a2b60fc5278eb8c25710ec4293f7f187", "span_id": "468c5fc7b0b534d0", "request_id": "82f87f832e21", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

### 4.4 Trả lời Exercise 7.4

Số liệu từ Prometheus, cùng các câu truy vấn mà dashboard dùng, khi đang có 30 user và cấu hình mặc định.

1. **p95 và avg:** p95 = 0.292 s, avg = 0.228 s, p50 = 0.172 s, p99 = 1.788 s. Khoảng cách giữa p95 và avg nhỏ vì chỉ 3% request chậm (dưới 5%), nên p95 chưa bắt được nhóm này, còn p99 đã vọt lên 1.788 s, gấp khoảng 8 lần avg. Đó là tail latency mà trung bình che giấu.
2. **Nginx chia đều?** Có. Mỗi instance nhận 9.22 và 9.35 req/s (tổng 18.6 req/s), chênh khoảng 1%. Header `X-Served-By` đổi qua lại giữa 2 instance.
3. **Vì sao input token/giây lớn hơn output?** Input là 1441 token/s, output là 764 token/s. Prompt của v2 gồm system prompt cộng tài liệu retrieval cộng câu hỏi (ví dụ 91 token), còn câu trả lời ngắn hơn (55 token).
4. **`curl http://localhost:8080/metrics` trả về gì?** `404 Not Found`, do `nginx.conf` có `location = /metrics { return 404; }`. Metric lộ thông tin hệ thống (route, lưu lượng, model, chi phí) nên không public ra ngoài. Prometheus scrape trực tiếp `agent:8000/metrics` trong mạng nội bộ Docker, không đi qua Nginx.

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Lệnh: `docker compose -p k5-day14-observability up -d --scale agent=N`, chờ 60 giây, rồi `docker compose -p k5-day14-observability run --no-deps --rm locust ... --headless -u 100 -r 10 -t 2m --csv /mnt/results/scale_N`. File: `benchmark-results/scale_1_stats.csv`, `scale_3_stats.csv`. Số liệu ở dòng Aggregated, dòng `/ask` ghi trong ngoặc.

Lần chạy đầu bị sai: `docker compose run` không có `--no-deps` đã đặt agent về 2 replica (theo `deploy.replicas: 2` trong file compose), nên lượt "1 instance" và "3 instance" thực ra đều chạy với 2 agent. Đã xóa kết quả đó, chạy lại với `--no-deps` và đếm container ngay giữa lượt chạy: đúng 1 container (1 target trên Prometheus) ở lượt đầu và đúng 3 container (3 target) ở lượt sau.

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 66.39 (`/ask`: 60.13) | 190 | 230 | 1700 | 72 / 7931 (0.91%) |
| 3 | 66.00 (`/ask`: 60.26) | 190 | 220 | 1700 | 69 / 7885 (0.88%) |

**Giải thích kết quả:** scale từ 1 lên 3 instance không cải thiện RPS, p95 hay p99.

- RPS gần như bằng nhau (66.39 và 66.00) vì Locust mô phỏng người dùng có thời gian chờ 0.5 đến 2 giây giữa các request. 100 user chỉ tạo ra tối đa khoảng 100 / (1.25 + 0.2) ≈ 69 req/s, đo được 66. Lượng tải này chưa làm 1 instance quá tải (giữa lượt chạy 1 instance xử lý 61.5 req/s `/ask` mà p95 vẫn 230 ms), nên thêm instance không tăng thông lượng.
- Khi có 3 instance, Nginx chia tải đều: giữa lượt chạy mỗi instance nhận 20.44, 20.28 và 20.56 req/s (tổng khoảng 61.3 req/s).
- p95 gần như bằng nhau (230 và 220 ms) vì độ trễ chủ yếu là độ trễ của LLM: trung bình 0.21 s ở cả hai lượt. Thêm instance không làm LLM nhanh hơn, chỉ giúp xử lý được nhiều request song song hơn khi 1 instance đã quá tải.
- Failures khoảng 0.9% (72 và 69 request) khớp `MOCK_ERROR_RATE=0.01`, không phải do thiếu instance.
- Nút thắt nằm ở độ trễ LLM (xem panel LLM latency) và ở lượng tải Locust tạo ra, không nằm ở số lượng instance. Muốn thấy lợi ích của scale cần tăng số user hoặc giảm thời gian chờ để 1 instance bão hòa.

---

## 6. Kết luận

- 3 điều học được về benchmark và observability:
  1. Trung bình che giấu tail latency: avg 0.23 s trông ổn nhưng p99 1.79 s. SLO nên đặt theo p95/p99. Cũng cần chú ý p95 chỉ bắt được tail khi có hơn 5% request chậm (thí nghiệm B).
  2. Metric của một service chỉ phản ánh những gì chính service đó nhìn thấy: lỗi 504 ở Nginx không hiện trên metric của agent, và đổi sang v1 làm chất lượng giảm mạnh mà mọi alert hạ tầng đều xanh. Cần giám sát ở tầng load balancer và đo chất lượng bằng eval.
  3. Alert phải được hiệu chỉnh theo tải thật: `LLMCostBurnRateHigh` ($2/giờ) firing ngay ở baseline 30 user vì chi tiêu thường ngày đã quanh $2/giờ. Và scale ngang không làm p95 giảm khi nút thắt là độ trễ LLM.
- Nếu đưa agent này lên production thật, sẽ thêm:
  - Alert ở Nginx hoặc kiểm tra tổng hợp từ bên ngoài cho lỗi 504 và instance không phản hồi.
  - Eval chất lượng định kỳ trên traffic thật và alert khi accuracy giảm hoặc version đổi bất ngờ.
  - Alert chi phí theo chi phí mỗi request hoặc theo mức baseline thay vì ngưỡng tuyệt đối cố định.
  - Alert saturation (`agent_in_flight_requests`) và tỉ lệ retrieval miss.

## Phụ lục A: Exercise 7.1 (đọc metrics của agent)

Chạy agent v1 (cổng 8001) và v2 (cổng 8002), gọi `/ask` rồi đọc `/metrics` của v2.

**1. Ví dụ từng loại metric:**

| Loại | Ví dụ trong output |
|---|---|
| Counter | `http_requests_total{method="POST",route="/ask",status="200"} 1.0` |
| Gauge | `agent_in_flight_requests 0.0` |
| Histogram | `http_request_duration_seconds_bucket{le="0.2",method="POST",route="/ask"} 1.0` (kèm `_count`, `_sum`) |

**2. Vì sao label `route` dùng `route.path` chứ không dùng URL thật:** mỗi URL khác nhau là một giá trị label mới, tức một time series mới (nhân thêm với method, status và số bucket của histogram). Khi bot quét hàng nghìn URL lạ như `/wp-admin`, `/.env`, `/a1b2c3`, số series tăng không giới hạn, Prometheus tốn RAM và chậm. Với `route.path`, các URL không khớp route nào được gom vào một giá trị `unmatched`. Đã thử gọi 5 URL lạ: chỉ ra một series `http_requests_total{method="GET",route="unmatched",status="404"} 5.0`.

**3. Metric mới `agent_question_length_chars`:** thêm `Histogram` với `buckets=(20, 50, 100, 200, 500, 1000, 2000)` vào `develop/app.py`, gọi `QUESTION_LENGTH.observe(len(body.question))` đầu hàm `ask()`. Sau 1 request có câu hỏi 40 ký tự: `agent_question_length_chars_count 1.0`, `agent_question_length_chars_sum 40.0`. Dùng Histogram vì độ dài có vô số giá trị, đặt làm label sẽ gây cardinality bùng nổ.
