import pytest
from sgb_mcp_core.rate_limiter import TokenBucketLimiter
from sgb_mcp_core.exceptions import RateLimitExceededError


def test_initial_burst_capacity():
    limiter = TokenBucketLimiter(rpm=60, burst=5)
    for _ in range(5):
        assert limiter.acquire() is True
    # 6th request must fail
    assert limiter.acquire() is False


def test_check_raises_rate_limit_exceeded():
    limiter = TokenBucketLimiter(rpm=60, burst=2)
    limiter.check()
    limiter.check()
    with pytest.raises(RateLimitExceededError) as exc_info:
        limiter.check()
    assert "RATE_LIMIT_EXCEEDED" in str(exc_info.value)
    assert exc_info.value.status_code == 429


def test_refill_over_time():
    current_time = 1000.0

    def mock_time():
        return current_time

    # 60 RPM = 1 token per second
    limiter = TokenBucketLimiter(rpm=60, burst=2, time_func=mock_time)
    assert limiter.acquire() is True
    assert limiter.acquire() is True
    assert limiter.acquire() is False

    # Advance 1 second -> 1 token added
    current_time += 1.0
    assert limiter.acquire() is True
    assert limiter.acquire() is False

    # Advance 10 seconds -> refilled up to burst (2)
    current_time += 10.0
    assert limiter.acquire() is True
    assert limiter.acquire() is True
    assert limiter.acquire() is False


def test_per_caller_rate_limiting():
    limiter = TokenBucketLimiter(rpm=60, burst=1)
    # Caller A uses their token
    assert limiter.acquire(key="caller-a") is True
    assert limiter.acquire(key="caller-a") is False

    # Caller B still has their token
    assert limiter.acquire(key="caller-b") is True
    assert limiter.acquire(key="caller-b") is False
