"""Known scam domains. A seed list; servers can extend it later."""

from __future__ import annotations

from contain.fingerprint import extract_domains

SEED_DOMAINS: frozenset[str] = frozenset(
    {"discord-nitro.gift", "discordgift.site", "steamcommunnity.com", "dlscord.gift"}
)


def is_scam_domain(domain: str, extra: frozenset[str] = frozenset()) -> bool:
    known = SEED_DOMAINS | extra
    parts = domain.lower().strip(".").split(".")
    return any(".".join(parts[i:]) in known for i in range(len(parts)))


def scam_domains_in(text: str, extra: frozenset[str] = frozenset()) -> list[str]:
    return [d for d in extract_domains(text) if is_scam_domain(d, extra)]
