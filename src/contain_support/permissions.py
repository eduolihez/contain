"""The only permissions Contain Support asks for when invited."""

from __future__ import annotations

import discord

_FLAGS = discord.Permissions(
    view_channel=True, send_messages=True, send_messages_in_threads=True,
    create_private_threads=True, manage_threads=True, embed_links=True,
    read_message_history=True,
    attach_files=True,
)
INVITE_PERMISSIONS = _FLAGS.value


def invite_url(client_id: int) -> str:
    return (
        "https://discord.com/oauth2/authorize"
        f"?client_id={client_id}&scope=bot%20applications.commands"
        f"&permissions={INVITE_PERMISSIONS}"
    )
