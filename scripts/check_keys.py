"""Report whether required API keys are configured without exposing them."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


KEY_NAMES = (
    "FIREWORKS_API_KEY",
    "NEBIUS_API_KEY",
    "GROQ_API_KEY",
    "PINECONE_API_KEY",
)


def main() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(dotenv_path=env_path)

    for key_name in KEY_NAMES:
        key_value = os.getenv(key_name)
        print(
            f"{key_name}: found={key_value is not None}, "
            f"length={len(key_value) if key_value is not None else 0}"
        )


if __name__ == "__main__":
    main()
