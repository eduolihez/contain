"""Post (or update) the server's embeds as the Contain Support bot.

Run: uv run --env-file .env python scripts/post_server_content.py [guild_id]
Reads SUPPORT_DISCORD_TOKEN from the environment. Never prints it.
Each post is found again by its embed title, so running it twice edits instead of duplicating.
"""

from __future__ import annotations

import asyncio
import os
import re
import sys
from pathlib import Path

import discord

sys.path.insert(0, str(Path(__file__).resolve().parent))
from server_content import POSTS, Post

BANNERS = Path(__file__).resolve().parent.parent / "brand" / "server"


def render(text: str, channels: dict[str, int]) -> str:
    """Replace {channel-name} with a channel mention."""

    def swap(match: re.Match[str]) -> str:
        name = match.group(1)
        return f"<#{channels[name]}>" if name in channels else f"#{name}"

    return re.sub(r"\{([a-z0-9-]+)\}", swap, text)


def build_embed(post: Post, channels: dict[str, int]) -> discord.Embed:
    embed = discord.Embed(
        title=post.title,
        description=render(post.description, channels) or None,
        color=post.color,
    )
    for name, value in post.fields:
        embed.add_field(name=name, value=render(value, channels), inline=False)
    if post.footer:
        embed.set_footer(text=post.footer)
    embed.set_image(url=f"attachment://{post.banner}.png")
    return embed


async def publish(guild: discord.Guild, me: discord.ClientUser) -> int:
    channels: dict[str, int] = {}
    for c in [*guild.text_channels, *guild.forums]:
        channels.setdefault(c.name, c.id)
    failed = 0
    for post in POSTS:
        channel = discord.utils.get(guild.text_channels, name=post.channel)
        if channel is None:
            print(f"skip: no #{post.channel}")
            continue
        try:
            await publish_one(post, channel, me, channels)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAILED #{post.channel}: {type(exc).__name__} {exc}")
    return failed


async def publish_one(
    post: Post, channel: discord.TextChannel, me: discord.ClientUser, channels: dict[str, int]
) -> None:
    embed = build_embed(post, channels)
    file = discord.File(BANNERS / f"{post.banner}.png", filename=f"{post.banner}.png")
    existing = None
    async for message in channel.history(limit=500):
        if message.author.id == me.id and message.embeds and message.embeds[0].title == post.title:
            existing = message
            break
    if existing:
        await existing.edit(embed=embed, attachments=[file])
        print(f"edited #{post.channel}")
    else:
        await channel.send(embed=embed, file=file)
        print(f"posted #{post.channel}")


async def main() -> None:
    token = os.environ.get("SUPPORT_DISCORD_TOKEN", "").strip()
    if not token:
        raise SystemExit("SUPPORT_DISCORD_TOKEN is not set")
    only = int(sys.argv[1]) if len(sys.argv) > 1 else None
    client = discord.Client(intents=discord.Intents.default())
    failures = 0

    @client.event
    async def on_ready() -> None:
        nonlocal failures
        try:
            for guild in client.guilds:
                if only is None or guild.id == only:
                    failures += await publish(guild, client.user)
        finally:
            await client.close()

    await client.start(token)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
