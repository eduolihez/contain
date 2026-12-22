"""Text of the embeds that live in the "Contain | Support" server.

Channels are matched by name. {name} in a text becomes a mention of that channel.
"""

from __future__ import annotations

from dataclasses import dataclass, field

TEAL = 0x2DD4BF
AMBER = 0xFBBF24


@dataclass(frozen=True)
class Post:
    channel: str
    title: str
    banner: str
    color: int
    description: str = ""
    fields: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    footer: str = ""


POSTS: tuple[Post, ...] = (
    Post(
        channel="welcome",
        title="Welcome to Contain | Support",
        banner="welcome",
        color=TEAL,
        description=(
            "Contain is a Discord bot that stops compromised accounts and scam waves, "
            "and gives moderators a timeline of what happened. It is in development."
        ),
        fields=(
            ("News", "Launch news goes in {announcements}. Releases go in {changelog}."),
            ("Need help?", "Open a ticket in {open-a-ticket}."),
            ("Before you post", "Read the {rules} and the {faq}."),
        ),
    ),
    Post(
        channel="rules",
        title="Server rules",
        banner="rules",
        color=TEAL,
        description=(
            "**1.** Be respectful. No harassment, hate speech or personal attacks.\n"
            "**2.** No spam, scams or unsolicited promotion.\n"
            "**3.** Never share tokens, passwords or personal data. "
            "Staff will never ask for them.\n"
            "**4.** Keep conversations in the right channel, in English.\n"
            "**5.** Follow Discord's Terms of Service and Community Guidelines."
        ),
        footer="If you disagree with a staff decision, open a ticket.",
    ),
    Post(
        channel="status",
        title="Status",
        banner="status",
        color=TEAL,
        fields=(
            ("Contain", "In development. Not yet available."),
            ("Contain Support", "Tickets are open in {open-a-ticket}."),
        ),
    ),
    Post(
        channel="faq",
        title="FAQ",
        banner="faq",
        color=AMBER,
        fields=(
            (
                "What is Contain?",
                (
                    "A Discord bot that spots hacked accounts posting scams. It times the "
                    "account out, deletes the messages and alerts your mods."
                ),
            ),
            ("Is it available?", "Not yet. The launch will be posted in {announcements}."),
            (
                "What data does it keep?",
                (
                    "Hashes and metadata such as IDs and timestamps, for 30 days. That includes "
                    "who was kicked and when, if the server bans after repeated kicks, and the "
                    "roles removed from a moderator whose account looked hacked. "
                    "It does not store the text of your messages."
                ),
            ),
            (
                "Does it need Administrator?",
                "No. It only asks for the permissions it uses.",
            ),
            (
                "How do I report a bug or request a feature?",
                (
                    "Open a ticket in {open-a-ticket}, or post in the {bug-reports} and "
                    "{feature-requests} forums."
                ),
            ),
            (
                "What happens to my ticket?",
                (
                    "Tickets are private threads with the support team. When one closes, the "
                    "team keeps a copy of the conversation and its files in a staff-only log, "
                    "and the thread is deleted (or archived if the copy is incomplete). "
                    "The bot keeps only the ticket number and dates, for 30 days."
                ),
            ),
            (
                "What if a moderator's account is hacked?",
                (
                    "The server owner can turn on a lock for moderators. If a moderator's account "
                    "posts spam or a scam link, or makes several bans, kicks or deletions within "
                    "a minute, Contain removes its roles, times it out and tells the owner. "
                    "`/restore` gives the roles back later. It can't act on the server owner."
                ),
            ),
            (
                "What does the honeypot do?",
                (
                    "Contain can create a honeypot channel with a big notice. Anyone who writes "
                    "in it gets a DM explaining why and is kicked. Moderators and bots are exempt."
                ),
            ),
        ),
    ),
    Post(
        channel="announcements",
        title="Announcements",
        banner="announcements",
        color=TEAL,
        description="Launch news and big updates land here. Release notes live in {changelog}.",
    ),
)
