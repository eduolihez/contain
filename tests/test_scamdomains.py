from contain.scamdomains import is_scam_domain, scam_domains_in


def test_exact_match():
    assert is_scam_domain("dlscord.gift")


def test_subdomain_match():
    assert is_scam_domain("x.discordgift.site")


def test_legit_domains_not_matched():
    assert not is_scam_domain("discord.com")
    assert not is_scam_domain("steamcommunity.com")


def test_suffix_must_align_on_dot():
    assert not is_scam_domain("notdiscordgift.site")


def test_scam_domains_in_text():
    assert scam_domains_in("hey https://dlscord.gift/a") == ["dlscord.gift"]
