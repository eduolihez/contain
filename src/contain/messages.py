"""Everything Contain writes. Each message is a line of text plus an embed: notifications only
show the text, and some servers and members hide embeds."""

from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass

import discord
from discord.utils import escape_markdown, escape_mentions

from contain.settings import DEFAULTS, GuildSettings

TIMEOUT_MINUTES = DEFAULTS.timeout_minutes
MESSAGE_LIMIT = 2000
INVITE_DAYS = 7

# Discord loads the images from the public repository, so they must be on its main branch.
IMAGES = "https://raw.githubusercontent.com/eduolihez/contain/main/brand/"
TEAL, AMBER, RED = 0x2DD4BF, 0xFBBF24, 0xF87171

RECOVERY_STEPS = (
    "1. Change your Discord password.\n"
    "2. Log out of all devices (User Settings > Devices).\n"
    "3. Turn on 2FA with an authenticator app."
)
# Names of the steps in responder.py, as a moderator would read them.
STEPS = {
    "timeout": "time them out", "delete": "delete every message", "dm": "send them a DM",
    "kick": "kick them", "ban": "ban them", "roles": "remove their roles",
}
# A step in this list leaves the account able to do harm until someone does it.
URGENT = ("roles", "timeout", "kick", "ban")


@dataclass(frozen=True)
class Message:
    content: str
    embed: discord.Embed

    def plain(self) -> str:
        """All of it as text, for channels where Contain cannot post embeds."""
        parts = [self.content, f"**{self.embed.title}**\n{self.embed.description or ''}".strip()]
        parts += [f"**{field.name}**\n{field.value}" for field in self.embed.fields]
        return _cut("\n\n".join(parts), MESSAGE_LIMIT)


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _embed(
    title: str, description: str = "", *, color: int, fields: Iterable[tuple[str, str]] = (),
    server: str | None = None, banner: str | None = None, logo: bool = False,
) -> discord.Embed:
    """`server` goes in raw: Discord shows the author line without formatting or links."""
    embed = discord.Embed(
        title=_cut(title, 256), description=_cut(description, 4096) or None, color=color)
    for name, value in fields:
        if value:
            embed.add_field(name=name, value=_cut(value, 1024), inline=False)
    if server:
        embed.set_author(name=_cut(server, 256))
    if banner:
        embed.set_image(url=f"{IMAGES}dm/{banner}.png")
    if logo:
        embed.set_thumbnail(url=f"{IMAGES}contain-logo.png")
    return embed


def span(seconds: int) -> str:
    """A length of time as people say it: "60 minutes", "2 hours 30 minutes", "28 days"."""
    units = [("day", 86400), ("hour", 3600), ("minute", 60), ("second", 1)]
    while len(units) > 1 and seconds < 2 * units[0][1]:
        units.pop(0)  # "60 minutes" rather than "1 hour"
    parts = []
    for name, size in units:
        count, seconds = divmod(seconds, size)
        if count:
            parts.append(f"{count} {name}{'' if count == 1 else 's'}")
    return " ".join(parts)


def join(parts: list[str]) -> str:
    return " and ".join(filter(None, (", ".join(parts[:-1]), parts[-1])))


def _sentence(parts: Iterable[str]) -> str:
    text = join(list(parts))
    return f"{text[0].upper()}{text[1:]}."


def kick_limit(settings: GuildSettings) -> str:
    return f"{settings.kick_limit} kicks within {span(settings.kick_window_minutes * 60)}"


def clean(name: str) -> str:
    """Servers and roles are named by other people: no formatting, links or pings."""
    plain = name.replace("://", ":\u200b//")  # a zero-width space stops auto-linking
    return escape_mentions(escape_markdown(plain))


def _intro(server: str | None) -> str:
    where = f"in **{clean(server)}**" if server else "in a server you are in"
    return f"Hi, this is Contain, the security bot {where}."


# --- direct messages ---

def _timeout_dm(
    server: str | None, minutes: int, did: str, description: str, if_not_you: str,
) -> Message:
    who = f"**{clean(server)}**" if server else "that server"
    return Message(
        f"{_intro(server)} I timed you out for {span(minutes * 60)} because your account {did}.",
        _embed(
            "Someone else may be using your account",
            f"{description} You have not been banned.",
            color=AMBER, server=server, banner="timeout",
            fields=[
                (if_not_you, RECOVERY_STEPS),
                ("The timeout", (
                    "It ends on its own. If you need it lifted sooner, send a direct message to "
                    f"a moderator of {who}.")),
            ]))


def recovery_dm(server: str | None, minutes: int = TIMEOUT_MINUTES) -> Message:
    return _timeout_dm(
        server, minutes, "just posted the same message in several channels",
        "Hacked accounts usually do this to spread spam, so I removed the messages.",
        "If you didn't post them")


def scam_dm(server: str | None, minutes: int = TIMEOUT_MINUTES) -> Message:
    return _timeout_dm(
        server, minutes, "posted a link to a known scam site",
        "I removed the message.",
        "If you opened that link or didn't post it yourself")


def honeypot_dm(server: str | None, invite: str | None = None) -> Message:
    content = (f"{_intro(server)} I'm removing you from the server because your account wrote in "
               "the honeypot channel.")
    if invite:
        content += f"\nIf it was a mistake, you can rejoin here: {invite}"
        rejoin = f"You can rejoin with the invite above. It works once, for {INVITE_DAYS} days."
    else:
        rejoin = "You can rejoin with a new invite."
    return Message(content, _embed(
        "You wrote in the honeypot channel",
        "It's a trap that members are told not to use. Most accounts that post there are hacked "
        "or automated. This is not a ban.",
        color=AMBER, server=server, banner="kick",
        fields=[("If it was a mistake", rejoin),
                ("If you didn't write anything", RECOVERY_STEPS)]))


def ban_dm(server: str | None, settings: GuildSettings) -> Message:
    return Message(
        f"{_intro(server)} Your account is now banned from the server.",
        _embed(
            "Your account was kicked too many times",
            f"It reached the limit of {kick_limit(settings)}. Only the server's moderators can "
            "lift the ban.",
            color=RED, server=server, banner="ban",
            fields=[("If someone else was using it", RECOVERY_STEPS)]))


def moderator_dm(server: str | None, what: str, done: list[str], *, roles_removed: bool) -> Message:
    """`done` holds only the steps that worked."""
    roles = ("Once the account is yours again, ask the server owner or an administrator to give "
             "your roles back." if roles_removed else "")
    return Message(
        f"{_intro(server)} Your account just {what}.",
        _embed(
            "Someone else may be using your account",
            f"To be safe, I {join(done or ['told the server owner'])}. You have not been banned.",
            color=RED, server=server, banner="moderator",
            fields=[("If it wasn't you", RECOVERY_STEPS), ("Your roles", roles)]))


def owner_notice_dm(server: str | None, actor_id: int, what: str) -> Message:
    return Message(
        f"{_intro(server)} <@{actor_id}> {what}.",
        _embed(
            "Someone changed how I work",
            "If you didn't expect that, check their account.",
            color=AMBER, server=server, logo=True))


def owner_alert_dm(server: str | None, sent: Message, *, is_owner: bool) -> Message:
    """The moderators' alert, for the server owner. `is_owner`: it is about the owner's account."""
    embed = deepcopy(sent.embed)  # Embed.copy() would share the fields with the alert
    if server:
        embed.set_author(name=_cut(server, 256))
    if is_owner:
        embed.add_field(name="If it wasn't you", value=RECOVERY_STEPS, inline=False)
    return Message(f"{_intro(server)} {sent.content}", embed)


# --- in the server ---

def alert(
    title: str, user_id: int, what: str, *, done: Iterable[str] = (),
    failed: Iterable[str] = (), notes: Iterable[str] = (), color: int = RED, left: str = "",
) -> Message:
    """For the moderators. `done` reads as "I ..."; `failed` holds step names.

    `left` is what still needs a person. It goes outside the embed, as the urgent failed
    steps do, so that hiding embeds doesn't hide it.
    """
    done, failed = list(done), list(dict.fromkeys(failed))
    urgent = [STEPS[step] for step in failed if step in URGENT]
    if urgent:
        left = f"{left} I couldn't {join(urgent)}. Do it by hand now.".strip()
    failed = [STEPS[step] for step in failed]
    content = f"<@{user_id}> (`{user_id}`) {what}."
    return Message(
        f"{content}\n⚠️ {left}" if left else content,
        _embed(title, "\n".join(notes), color=color, logo=True, fields=[
            ("What I did", _sentence(done) if done else ""),
            ("What I couldn't do", _sentence(failed) if failed else ""),
        ]))


def reply(text: str, *, title: str | None = None) -> discord.Embed:
    """The answer to a command, which only the person who used it sees."""
    return discord.Embed(title=title, description=_cut(text, 4096), color=TEAL)


HONEYPOT_NOTICE = Message(
    "# DO NOT WRITE IN THIS CHANNEL\n"
    "Anyone who sends a message here is **kicked from the server automatically**.",
    _embed(
        "This is a honeypot",
        "It's a trap for hacked accounts and spam bots. You never need to write here, so mute "
        "the channel and move on.\n\n"
        "If you are kicked by mistake, you can rejoin with a new invite.",
        color=RED, banner="honeypot"))
