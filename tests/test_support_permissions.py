import discord

from contain_support.permissions import INVITE_PERMISSIONS, invite_url


def test_invite_has_exactly_the_ticket_permissions():
    perms = discord.Permissions(INVITE_PERMISSIONS)
    granted = {name for name, on in perms if on}
    assert granted == {
        "read_messages", "send_messages", "send_messages_in_threads", "create_private_threads",
        "manage_threads", "embed_links", "read_message_history", "attach_files",
    }


def test_invite_never_asks_for_administrator_or_moderation_powers():
    perms = discord.Permissions(INVITE_PERMISSIONS)
    assert not (perms.administrator or perms.kick_members or perms.ban_members
                or perms.manage_guild or perms.manage_roles or perms.mention_everyone)


def test_invite_url_carries_the_integer_and_client_id():
    url = invite_url(42)
    assert "client_id=42" in url and f"permissions={INVITE_PERMISSIONS}" in url
