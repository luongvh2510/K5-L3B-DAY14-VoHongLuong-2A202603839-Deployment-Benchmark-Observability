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

_(Làm ở CP8)_

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

_(Làm ở CP8)_

---

## 6. Kết luận

_(Điền sau khi xong CP8)_

---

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
