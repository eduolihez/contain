from pathlib import Path

from contain_support.bot import build_client
from contain_support.config import load_config


def main() -> None:
    config = load_config()
    Path("data").mkdir(exist_ok=True)
    build_client(config).run(config.token)


if __name__ == "__main__":
    main()
