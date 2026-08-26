from app import retry_limit


def test_retry_limit_positive():
    assert retry_limit() >= 3
