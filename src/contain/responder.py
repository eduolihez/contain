"""What Contain does once a compromised account is spotted."""

from __future__ import annotations

import logging
from typing import Protocol

from contain.detector import Hit
from contain.store import Store

log = logging.getLogger(__name__)

TIMEOUT_MINUTES = 60

RECOVERY_DM = (
    "Hi, this is Contain, the security bot of a server you are in. Your account just posted "
    "the same message in several channels, which usually means it was compromised. We put you "
    "on a short timeout and removed those messages. You have not been banned.\n\n"
    "To secure your account:\n"
    "1. Change your password now.\n"
    "2. Log out of all devices (User Settings > Devices).\n"
    "3. Turn on 2FA with an authenticator app.\n"
    "4. Do not click the link you may have opened.\n\n"
    "Once you are safe, tell the server team and they will lift the timeout."
)


SCAM_DM = (
    "Hi, this is Contain, the security bot of a server you are in. You posted a link to a known "
    "scam site, so we removed the message and put you on a short timeout. You have not been "
    "banned.\n\n"
    "If you clicked that link yourself, your account may be compromised. Change your password "
    "now, log out of all devices and turn on 2FA with an authenticator app. Then tell the "
    "server team and they will lift the timeout."
)

HONEYPOT_DM = (
    "Hi, this is Contain, the security bot of a server you were in. You wrote in the honeypot "
    "channel, a trap channel that real members are told never to use. Accounts that post "
    "there are almost always hacked or automated, so you were removed from the server.\n\n"
    "If this was you by mistake, you can rejoin with a new invite. If you did not write "
    "anything, your account is probably compromised: change your password, log out of all "
    "devices and turn on 2FA with an authenticator app."
)


class Actions(Protocol):
    async def timeout(self, guild_id: int, user_id: int, minutes: int) -> None: ...
    async def delete_message(self, channel_id: int, message_id: int) -> None: ...
    async def dm(self, user_id: int, text: str) -> None: ...
    async def alert(self, guild_id: int, text: str) -> None: ...
    async def kick(self, guild_id: int, user_id: int) -> None: ...


def is_exempt(*, is_bot: bool, is_webhook: bool, can_moderate: bool) -> bool:
    return is_bot or is_webhook or can_moderate


async def respond(hit: Hit, *, actions: Actions, store: Store, now: float) -> str:
    failed: list[str] = []

    async def step(name: str, coro) -> None:
        try:
            await coro
        except Exception:  # noqa: BLE001 - one failed step must not skip the rest
            log.warning("step %s failed", name)
            failed.append(name)

    await step("timeout", actions.timeout(hit.guild_id, hit.user_id, TIMEOUT_MINUTES))
    for channel_id, message_id in hit.message_ids:
        await step("delete", actions.delete_message(channel_id, message_id))
    dm_text = SCAM_DM if hit.reason == "scam-link" else RECOVERY_DM
    await step("dm", actions.dm(hit.user_id, dm_text))

    label = "partial" if failed else "timeout+delete"
    store.record_incident(hit, action=label, created_at=now)

    if hit.reason == "scam-link":
        text = f"Scam link removed: <@{hit.user_id}> posted a known scam link. Action: {label}."
    else:
        text = (
            f"Compromised account suspected: <@{hit.user_id}> posted the same message in "
            f"{len(hit.channel_ids)} channels within a minute. Action: {label}."
        )
    if failed:
        text += " Failed steps: " + ", ".join(dict.fromkeys(failed)) + "."
    try:
        await actions.alert(hit.guild_id, text)
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    return label


async def respond_honeypot(
    guild_id: int, user_id: int, channel_id: int, message_id: int,
    *, actions: Actions, store: Store, now: float,
) -> str:
    """Someone wrote in the trap channel: delete, explain by DM, then kick."""
    failed: list[str] = []

    async def step(name: str, coro) -> None:
        try:
            await coro
        except Exception:  # noqa: BLE001 - one failed step must not skip the rest
            log.warning("step %s failed", name)
            failed.append(name)

    await step("delete", actions.delete_message(channel_id, message_id))
    await step("dm", actions.dm(user_id, HONEYPOT_DM))  # before the kick: no shared server after
    await step("kick", actions.kick(guild_id, user_id))
    label = "partial" if failed else "honeypot-kick"
    hit = Hit(guild_id, user_id, "honeypot", (channel_id,), ((channel_id, message_id),),
              reason="honeypot")
    store.record_incident(hit, action=label, created_at=now)
    text = f"Honeypot triggered: <@{user_id}> wrote in the trap channel. Action: {label}."
    if failed:
        text += " Failed steps: " + ", ".join(dict.fromkeys(failed)) + "."
    try:
        await actions.alert(guild_id, text)
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    return label
