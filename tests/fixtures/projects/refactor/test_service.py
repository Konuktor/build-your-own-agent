from service import create


def test_create_type():
    assert type(create()).__name__ == "UserAccount"
