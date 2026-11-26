# Deployment Information

## Public URL

https://agent-production-3446d58f.up.railway.app

## Platform

Railway (service `agent` + Redis trong cùng project `day14-agent`, build từ `06-lab-complete/Dockerfile`).

## Test Commands

### Health Check

```bash
curl https://agent-production-3446d58f.up.railway.app/health
# {"status":"ok"}

curl https://agent-production-3446d58f.up.railway.app/ready
# {"status":"ready"}
```

### API Test (with authentication)

```bash
# Không có key -> 401
curl -X POST https://agent-production-3446d58f.up.railway.app/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'

# Có key -> 200
curl -X POST https://agent-production-3446d58f.up.railway.app/ask \
  -H "X-API-Key: YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'
```

Kết quả mã HTTP đã chạy (4 lệnh ở CP6):

| Lệnh | Kết quả |
|---|---|
| `GET /health` | 200 |
| `GET /ready` | 200 |
| `POST /ask` không có key | 401 |
| `POST /ask` có key | 200 |

Gọi liên tiếp quá `RATE_LIMIT_PER_MINUTE=10` request trong 1 phút thì trả 429.

## Environment Variables Set

Đặt trên Railway (service `agent`), không ghi trong code:

- `AGENT_API_KEY` (secret)
- `REDIS_URL` (tham chiếu tới service Redis của project)
- `ENVIRONMENT=production`
- `RATE_LIMIT_PER_MINUTE=10`
- `DAILY_BUDGET_USD=1.0`
- `PORT` do Railway tự cấp

## Screenshots

- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
