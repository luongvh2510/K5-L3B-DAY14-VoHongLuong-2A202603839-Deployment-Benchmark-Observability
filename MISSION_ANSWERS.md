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

_(Làm ở CP2)_

## Part 3: Cloud Deployment

_(Làm ở CP6)_

## Part 4: API Security

_(Làm ở CP3)_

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
