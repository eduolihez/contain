"""How messages, invites and command replies leave the bot."""

import asyncio
from types import SimpleNamespace as NS

import discord
import pytest

from contain import bot
from contain.bot import DiscordActions, post
from contain.messages import alert
from contain.store import Store

MESSAGE = alert("Honeypot triggered", 7, "wrote in the trap channel", failed=["kick"])
EVERYONE = "everyone"


def role(*, default=False, **permissions):
    return NS(permissions=discord.Permissions(**permissions), is_default=lambda: default)


ME = NS(roles=[role(default=True), role(create_instant_invite=True)])


def forbidden():
    return discord.Forbidden(NS(status=403, reason="Forbidden"), "no")


class Channel:
    def __init__(self, cid=1, *, embeds=True, refuses=False, visible=True, may_invite=True):
        self.id, self.guild, self.sent, self.made = cid, NS(id=9, me=ME), [], []
        self.refuses, self.visible = refuses, visible
        self.mine = discord.Permissions(embed_links=embeds, create_instant_invite=may_invite)

    def permissions_for(self, who):
        if who == EVERYONE:
            return discord.Permissions(view_channel=self.visible)
        return self.mine

    async def send(self, content, **kw):
        if self.refuses and "embed" in kw:
            raise forbidden()
        self.sent.append((content, kw))

    async def create_invite(self, **kw):
        self.made.append(kw)
        return NS(url=f"https://discord.gg/{self.id}")


def test_a_message_goes_out_as_text_and_embed_without_pings():
    channel = Channel()
    asyncio.run(post(channel, MESSAGE))
    [(content, kw)] = channel.sent
    assert content == MESSAGE.content and kw["embed"] == MESSAGE.embed
    assert kw["allowed_mentions"].to_dict() == discord.AllowedMentions.none().to_dict()


@pytest.mark.parametrize("channel", [Channel(embeds=False), Channel(refuses=True)],
                         ids=["no Embed Links", "refused"])
def test_without_embeds_the_whole_message_goes_as_text(channel):
    asyncio.run(post(channel, MESSAGE))
    [(content, kw)] = channel.sent
    assert content == MESSAGE.plain() and "Kick them" in content and "embed" not in kw
    assert kw["allowed_mentions"].to_dict() == discord.AllowedMentions.none().to_dict()


def test_a_dm_goes_out_as_text_and_embed():
    sent = []

    class User:
        async def send(self, content, *, embed):
            sent.append((content, embed))

    actions = DiscordActions(NS(get_user=lambda uid: User()), None, Store(":memory:"))
    asyncio.run(actions.dm(7, MESSAGE))
    assert sent == [(MESSAGE.content, MESSAGE.embed)]


def invite(*channels, me=ME):
    guild = NS(id=9, me=me, default_role=EVERYONE, text_channels=list(channels))
    actions = DiscordActions(NS(get_guild=lambda gid: guild), None, Store(":memory:"))
    return asyncio.run(actions.invite(9, avoid_channel_id=1))


def test_the_invite_is_for_a_public_channel_that_is_not_the_honeypot():
    trap, staff, blocked, general = (
        Channel(1), Channel(2, visible=False), Channel(3, may_invite=False), Channel(4))
    assert invite(trap, staff, blocked, general) == "https://discord.gg/4"
    assert trap.made == staff.made == blocked.made == []
    [kw] = general.made
    assert kw["max_uses"] == 1 and kw["max_age"] == 7 * 86400 and kw["unique"] is True


def test_without_a_suitable_channel_there_is_no_invite():
    assert invite(Channel(1), Channel(2, may_invite=False)) is None


def test_create_invite_from_everyone_alone_does_not_switch_invites_on():
    general = Channel(4)  # its effective permissions include what @everyone has
    me = NS(roles=[role(default=True, create_instant_invite=True), role()])
    assert invite(general, me=me) is None and general.made == []


def test_an_administrator_role_switches_invites_on():
    me = NS(roles=[role(default=True), role(administrator=True)])
    assert invite(Channel(4), me=me) == "https://discord.gg/4"


def kickable(*, target=1, rank=1, allowed=True, gone=False):
    class NotFound(discord.NotFound):
        def __init__(self):
            super().__init__(NS(status=404, reason="Not Found"), "gone")

    async def fetch_member(user_id):
        if gone:
            raise NotFound()
        return NS(top_role=rank)

    me = NS(top_role=5, guild_permissions=discord.Permissions(kick_members=allowed))
    guild = NS(id=9, owner_id=42, me=me, get_member=lambda uid: None, fetch_member=fetch_member)
    actions = DiscordActions(NS(get_guild=lambda gid: guild), None, Store(":memory:"))
    return asyncio.run(actions.can_kick(9, target))


def test_contain_knows_who_it_can_kick():
    assert kickable()
    assert not kickable(rank=5), "as high as Contain"
    assert not kickable(allowed=False)
    assert not kickable(target=42), "the owner"
    assert not kickable(gone=True), "already out"


@pytest.mark.parametrize(("path", "args"), [
    (("honeypot", "set"), ()), (("honeypot", "off"), ()), (("restore",), (NS(id=7),)),
])
def test_command_replies_are_private_embeds(path, args, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    replies = []

    async def nothing(*_, **__):
        return NS(mention="<#5>")

    async def send(**kw):
        replies.append(kw)

    async def give_back(*_, **__):
        return "Roles are back."

    monkeypatch.setattr(bot, "create_honeypot", nothing)
    monkeypatch.setattr(bot, "remove_honeypot", nothing)
    monkeypatch.setattr(bot, "restore", give_back)
    monkeypatch.setattr(bot, "notify_owner", nothing)
    client = bot.build_client(NS(mod_log_channel_id=None, retention_days=30, panel_url=None))
    command = client._connection._command_tree.get_command(path[0])
    for name in path[1:]:
        command = command.get_command(name)
    asyncio.run(command.callback(
        NS(guild=NS(id=9, owner_id=7), user=NS(id=7), response=NS(defer=nothing), followup=NS(send=send)),
        *args))
    [kw] = replies
    assert kw["ephemeral"] is True and kw["embed"].description
