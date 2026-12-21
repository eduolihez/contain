import discord

from contain.config import load_config


def main() -> None:
    config = load_config()
    # Default intents only: Contain does not read message content.
    intents = discord.Intents.default()
    intents.members = True  # needed to see joins and role changes
    client = discord.Client(intents=intents)

    @client.event
    async def on_ready() -> None:
        print(f"Contain is online as {client.user}")

    client.run(config.token)


if __name__ == "__main__":
    main()
