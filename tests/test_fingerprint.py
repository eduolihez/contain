import pytest

from contain.fingerprint import extract_domains, fingerprint


def test_same_text_different_case_and_spaces_match():
    assert fingerprint("Free  NITRO here") == fingerprint("free nitro here")


def test_unicode_lookalikes_match():
    assert fingerprint("fr\u0435\u0435 nitro") == fingerprint("free nitro")


def test_short_text_returns_none():
    assert fingerprint("lol") is None
    assert fingerprint("\U0001f44d\U0001f44d\U0001f44d") is None


def test_different_text_differs():
    assert fingerprint("free nitro here") != fingerprint("free robux here")


def test_extract_domains():
    assert extract_domains("go https://WWW.Evil.com/x and http://a.io https://evil.com") == [
        "evil.com",
        "a.io",
    ]


@pytest.mark.parametrize("text", [
    "[free nitro](https://dlscord.gift)", "(https://dlscord.gift), hurry",
    "go to https://dlscord.gift.", "**https://dlscord.gift**", "[https://dlscord.gift](x)",
])
def test_punctuation_around_a_link_is_not_part_of_the_domain(text):
    assert extract_domains(text) == ["dlscord.gift"]
