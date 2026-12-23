import asyncio
from types import SimpleNamespace

import discord
import pytest

from contain_support.bot import (
    NOT_A_TICKET,
    STAFF_ONLY,
    build_client,
    build_intents,
    build_presence,
    can_close,
    is_staff,
)
from contain_support.config import SupportConfig


def member(id=1, roles=(), manage_threads=False, manage_guild=False):
    return SimpleNamespace(
        id=id,
        roles=[SimpleNamespace(id=r) for r in roles],
        guild_permissions=SimpleNamespace(manage_threads=manage_threads, administrator=False,
                                          manage_guild=manage_guild),
    )


def test_staff_by_role_or_by_manage_threads():
    assert is_staff(member(roles=(5,)), (5, 6))
    assert is_staff(member(manage_threads=True), ())
    assert not is_staff(member(roles=(7,)), (5, 6))


def test_user_without_guild_permissions_is_not_staff():
    assert not is_staff(SimpleNamespace(id=1, roles=[]), (5,))


def test_opener_and_staff_can_close_others_cannot():
    row = {"user_id": 10}
    assert can_close(member(id=10), row, (5,))
    assert can_close(member(id=99, roles=(5,)), row, (5,))
    assert not can_close(member(id=99), row, (5,))


def test_support_bot_asks_only_for_message_content():
    intents = build_intents()
    assert intents.message_content
    assert not (intents.members or intents.presences)


def test_support_bot_shows_a_watching_status():
    activity = build_presence()
    assert activity.type == discord.ActivityType.watching and activity.name == "for new tickets"


def test_client_registers_the_ticket_commands():
    config = SupportConfig(token="t", staff_role_ids=(5,), log_channel_id=None, retention_days=30)
    client = build_client(config, db_path=":memory:")
    names = {c.name for c in client.tree.get_commands()}
    assert names == {"ticket"}
    group = client.tree.get_command("ticket")
    assert {c.name for c in group.commands} == {"panel", "close", "claim", "add", "remove"}


@pytest.mark.parametrize(("command", "args", "staff", "answer"), [
    ("claim", (), False, STAFF_ONLY),
    ("claim", (), True, NOT_A_TICKET),
    ("add", (member(id=9),), False, STAFF_ONLY),
    ("add", (member(id=9),), True, NOT_A_TICKET),
    ("remove", (member(id=9),), False, STAFF_ONLY),
    ("remove", (member(id=9),), True, NOT_A_TICKET),
    ("close", (), True, NOT_A_TICKET),
    ("panel", (), True, "Post the panel in a normal text channel."),
])
def test_command_answers_are_private_embeds(command, args, staff, answer):
    sent = []

    async def send_message(**kw):
        sent.append(kw)

    config = SupportConfig(token="t", staff_role_ids=(5,), log_channel_id=None, retention_days=30)
    group = build_client(config, db_path=":memory:").tree.get_command("ticket")
    interaction = SimpleNamespace(
        user=member(roles=(5,) if staff else (), manage_guild=command == "panel"), channel=SimpleNamespace(id=77),
        response=SimpleNamespace(send_message=send_message))
    asyncio.run(group.get_command(command).callback(interaction, *args))
    [kw] = sent
    assert kw["ephemeral"] is True and kw["embed"].description == answer


def test_posting_the_ticket_panel_needs_manage_server():
    sent = []

    async def send_message(**kw):
        sent.append(kw)

    config = SupportConfig(token="t", staff_role_ids=(5,), log_channel_id=None, retention_days=30)
    group = build_client(config, db_path=":memory:").tree.get_command("ticket")
    interaction = SimpleNamespace(
        user=member(roles=(5,)), channel=SimpleNamespace(id=77),
        response=SimpleNamespace(send_message=send_message))
    asyncio.run(group.get_command("panel").callback(interaction))
    [kw] = sent
    assert kw["ephemeral"] is True and "Manage Server" in kw["embed"].description
