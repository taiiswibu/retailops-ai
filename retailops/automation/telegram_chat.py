"""List private chat IDs with a recent /start. Does not send messages."""

import os

import httpx


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in this local shell.")
    try:
        with httpx.Client(timeout=8, trust_env=False) as client:
            response = client.post(f"https://api.telegram.org/bot{token}/getUpdates",
                                   json={"allowed_updates": ["message"], "limit": 100})
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise ValueError("Telegram declined getUpdates")
        ids = {
            str(chat["id"])
            for update in result["result"]
            if (message := update.get("message"))
            and message.get("text", "").split(" ", 1)[0] == "/start"
            and (chat := message.get("chat")) and chat.get("type") == "private"
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise SystemExit("getUpdates failed. Check bot access and whether a webhook is already active.") from None
    if not ids:
        print("No /start found in a private chat. Open the test bot and press Start.")
    for chat_id in sorted(ids):
        print(chat_id)


if __name__ == "__main__":
    main()
