from twiggy_common.ratelimit import allow


def test_limit_is_per_key_and_resets_each_minute():
    assert [allow("a", 2, now=60) for _ in range(3)] == [True, True, False]
    assert allow("b", 2, now=61)
    assert allow("a", 2, now=120)
