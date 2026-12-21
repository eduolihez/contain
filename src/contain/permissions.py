"""The only permissions Contain asks for when invited."""

from __future__ import annotations

INVITE_PERMISSIONS = 1099511721088


def invite_url(client_id: int) -> str:
    return (
        "https://discord.com/oauth2/authorize"
        f"?client_id={client_id}&scope=bot%20applications.commands"
        f"&permissions={INVITE_PERMISSIONS}"
    )
