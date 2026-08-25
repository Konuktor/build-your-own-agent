from app import retry_count


def test_retries_positive():
    assert retry_count() > 0
