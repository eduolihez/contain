import discord

from contain.permissions import INVITE_PERMISSIONS, invite_url


def test_permissions_integer_is_exact():
    assert INVITE_PERMISSIONS == 1099780156567


def test_permissions_are_the_documented_flags():
    expected = discord.Permissions(
        view_audit_log=True, kick_members=True, ban_members=True, manage_channels=True,
        manage_roles=True, create_instant_invite=True,
        view_channel=True, moderate_members=True, send_messages=True, manage_messages=True,
        embed_links=True, read_message_history=True,
    ).value
    assert INVITE_PERMISSIONS == expected


def test_invite_url_contains_the_integer():
    url = invite_url(123)
    assert "client_id=123" in url and "permissions=1099780156567" in url
