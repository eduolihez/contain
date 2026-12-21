import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import post_server_content as poster
from server_content import POSTS

CHANNELS = {
    "welcome": 1, "rules": 2, "status": 3, "faq": 4, "announcements": 5, "changelog": 6,
    "open-a-ticket": 7, "bug-reports": 8, "feature-requests": 9,
}


def test_every_post_has_a_banner_file():
    for post in POSTS:
        assert (ROOT / "brand" / "server" / f"{post.banner}.png").is_file(), post.banner


def test_embeds_fit_discord_limits():
    for post in POSTS:
        embed = poster.build_embed(post, CHANNELS)
        assert len(embed) <= 6000
        assert len(embed.fields) <= 25
        assert all(len(f.value) <= 1024 and len(f.name) <= 256 for f in embed.fields)
        assert len(embed.title) <= 256
        assert len(embed.description or "") <= 4096


def test_channel_placeholders_become_mentions():
    assert poster.render("Go to {faq}.", CHANNELS) == "Go to <#4>."


def test_unknown_placeholder_falls_back_to_plain_name():
    assert poster.render("See {nowhere}.", CHANNELS) == "See #nowhere."


def test_no_placeholder_is_left_unresolved():
    for post in POSTS:
        embed = poster.build_embed(post, CHANNELS)
        text = (embed.description or "") + "".join(f.value for f in embed.fields)
        assert "{" not in text and "#" not in text.replace("<#", ""), post.channel


def test_banner_is_attached_by_name():
    for post in POSTS:
        assert poster.build_embed(post, CHANNELS).image.url == f"attachment://{post.banner}.png"
