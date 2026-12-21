from contain.detector import SpamDetector


def obs(d, user=1, ch=1, msg=1, t=0.0, fp="f"):
    return d.observe(guild_id=9, user_id=user, channel_id=ch, message_id=msg, fingerprint=fp, now=t)


def test_three_channels_within_window_hits():
    d = SpamDetector()
    assert obs(d, ch=1, msg=11, t=0) is None
    assert obs(d, ch=2, msg=12, t=10) is None
    hit = obs(d, ch=3, msg=13, t=20)
    assert hit is not None
    assert hit.channel_ids == (1, 2, 3)
    assert hit.message_ids == ((1, 11), (2, 12), (3, 13))


def test_two_channels_no_hit():
    d = SpamDetector()
    assert obs(d, ch=1, t=0) is None
    assert obs(d, ch=2, t=5) is None


def test_same_channel_three_times_no_hit():
    d = SpamDetector()
    assert all(obs(d, ch=1, msg=i, t=i) is None for i in range(3))


def test_outside_window_no_hit():
    d = SpamDetector()
    assert obs(d, ch=1, t=0) is None
    assert obs(d, ch=2, t=30) is None
    assert obs(d, ch=3, t=61) is None


def test_different_users_do_not_combine():
    d = SpamDetector()
    assert obs(d, user=1, ch=1, t=0) is None
    assert obs(d, user=2, ch=2, t=1) is None
    assert obs(d, user=3, ch=3, t=2) is None


def test_fourth_message_in_burst_does_not_hit_again():
    d = SpamDetector()
    for i, ch in enumerate((1, 2, 3)):
        hit = obs(d, ch=ch, msg=i, t=i)
    assert hit is not None
    assert obs(d, ch=4, msg=4, t=4) is None


def test_old_entries_are_pruned():
    d = SpamDetector()
    obs(d, ch=1, t=0)
    obs(d, user=2, ch=1, t=500)
    assert len(d) == 1
