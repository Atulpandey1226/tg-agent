"""One-time Telegram login. Run it yourself in a terminal: it asks for your
phone number and the code Telegram sends you. Never share that code.

    python login.py          # log in, creates secrets/tg.session
    python login.py --list   # show your chats and their ids (to find P2_GROUP)
"""
import asyncio
import os
import sys

from dotenv import load_dotenv
from telethon import TelegramClient

ROOT = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(ROOT, ".env"))
SECRETS = os.path.join(ROOT, "secrets")


async def main():
    os.makedirs(SECRETS, mode=0o700, exist_ok=True)
    os.chmod(SECRETS, 0o700)
    client = TelegramClient(os.path.join(SECRETS, "tg"), int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"])
    await client.start()  # interactive: phone, code, 2FA password if set
    me = await client.get_me()
    print(f"Logged in as {me.first_name} (@{me.username}), id {me.id}")
    if "--list" in sys.argv:
        async for d in client.iter_dialogs(limit=60):
            kind = "group" if d.is_group else "channel" if d.is_channel else "user"
            print(f"{d.id:>16}  {kind:7}  {d.name}")
    await client.disconnect()
    os.chmod(os.path.join(SECRETS, "tg.session"), 0o600)


asyncio.run(main())
