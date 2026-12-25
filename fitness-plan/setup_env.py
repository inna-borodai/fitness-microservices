"""Create local credentials for the first run, keeping any existing .env intact."""
from pathlib import Path
import secrets


def main():
    folder = Path(__file__).resolve().parent
    target = folder / ".env"
    keys = [line.split("=", 1)[0] for line in (folder / ".env.example").read_text().splitlines()
            if "=" in line and not line.startswith("#")]
    try:
        with target.open("x", encoding="utf-8") as f:
            target.chmod(0o600)
            for key in keys:
                value = "fitness" if key == "RABBITMQ_USER" else secrets.token_hex(32)
                print(key, value, sep="=", file=f)
    except FileExistsError:
        print("Existing .env left unchanged.")
    else:
        print("Created local .env. Keep it private.")


if __name__ == "__main__":
    main()
