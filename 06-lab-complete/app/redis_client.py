"""
Kết nối Redis dùng chung cho rate limiter và cost guard.

Client được tạo lười (lazy): from_url không mở kết nối, nên app vẫn khởi động
được khi Redis chưa sẵn sàng. redis_healthy() dùng cho GET /ready.
"""
import redis

from app.config import settings

# Timeout ngắn để /ready không bị treo khi Redis không phản hồi
r = redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=2,
)


def redis_healthy() -> bool:
    """True nếu ping Redis thành công, mọi lỗi kết nối đều trả False."""
    try:
        return bool(r.ping())
    except (redis.RedisError, OSError):
        return False
