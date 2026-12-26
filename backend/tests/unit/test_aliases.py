from __future__ import annotations

import pytest

from acnet.domain.email import parse_email, target_key
from acnet.domain.errors import RateLimited, ValidationFailed
from acnet.domain.names import local_key, normalize_local_part, validate_hemis_university
from acnet.application.rate_limit import RateLimiter


@pytest.mark.parametrize("variant", ["ali.karimov", "alikarimov", "A.L.I.karimov", "ali.karimov+news", "alikarimov+a+b.c"])
def test_local_key_ignores_dots_tags_and_case(variant):
    assert local_key(variant) == "alikarimov"


def test_plus_cannot_be_requested():
    with pytest.raises(ValidationFailed):
        normalize_local_part("ali+news")


@pytest.mark.parametrize("bad", ["evil.com/", "a@b", "a#", "a.b", "x" * 41, "a\nb", "ы", "127.0.0.1:80"])
def test_hemis_university_accepts_only_a_dns_label(bad):
    with pytest.raises(ValidationFailed):
        validate_hemis_university(bad)


def test_hemis_university_is_normalized():
    assert validate_hemis_university(" TUIT ") == "tuit"


@pytest.mark.parametrize(
    "bad", ["", "a", "a@b", "a@b,c@d.uz", "a b@c.uz", "<a@c.uz>", "a@[127.0.0.1]", "a@c.uz\r\nBcc: x@y.uz", "a..b@c.uz"]
)
def test_parse_email_rejects(bad):
    with pytest.raises(ValidationFailed):
        parse_email(bad)


def test_target_key_groups_variants_of_one_inbox():
    assert target_key("A.li+x@gmail.com") == target_key("ali@googlemail.com")
    assert target_key("a.li@mail.ru") != target_key("ali@mail.ru")


def test_rate_limiter_window_slides_per_key():
    now = [0.0]
    limiter = RateLimiter(2, 10, clock=lambda: now[0])
    limiter.hit("a")
    limiter.hit("a")
    with pytest.raises(RateLimited):
        limiter.hit("a")
    limiter.hit("b")
    now[0] = 10.0
    limiter.hit("a")
