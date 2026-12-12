"""One-time setup. YOU run it in a terminal and type the codes yourself.

  1. Gets your Telegram api_id / api_hash from my.telegram.org (creates the app if needed)
  2. Logs this agent into your Telegram account (creates secrets/tg.session)
  3. Lets you pick your P2 group
Everything is written to .env and secrets/. Nothing is printed or sent anywhere else.
"""
import asyncio
import getpass
import os
import re

import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.join(ROOT, ".env")
SECRETS = os.path.join(ROOT, "secrets")


def set_env(key, value):
    lines = open(ENV).read().splitlines() if os.path.exists(ENV) else []
    lines = [l for l in lines if not l.startswith(key + "=")] + [f"{key}={value}"]
    open(ENV, "w").write("\n".join(lines) + "\n")
    os.chmod(ENV, 0o600)


def get_env(key):
    if not os.path.exists(ENV):
        return ""
    for l in open(ENV).read().splitlines():
        if l.startswith(key + "="):
            return l.split("=", 1)[1]
    return ""


def api_creds_from_web(phone):
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0"
    r = s.post("https://my.telegram.org/auth/send_password", data={"phone": phone}, timeout=30)
    if "random_hash" not in r.text:
        raise RuntimeError(f"my.telegram.org refused: {r.text[:200]}")
    random_hash = r.json()["random_hash"]
    code = getpass.getpass("Code from my.telegram.org (sent to your Telegram app, hidden while typing): ").strip()
    r = s.post("https://my.telegram.org/auth/login",
               data={"phone": phone, "random_hash": random_hash, "password": code}, timeout=30)
    if r.text.strip() != "true":
        raise RuntimeError(f"login failed: {r.text[:200]}")
    page = s.get("https://my.telegram.org/apps", timeout=30).text
    if 'name="hash"' in page and "app_title" in page:
        form_hash = re.search(r'name="hash" value="([^"]+)"', page).group(1)
        r = s.post("https://my.telegram.org/apps/create", data={
            "hash": form_hash, "app_title": "tds p2 agent", "app_shortname": "tdsp2agent" + phone[-4:],
            "app_url": "", "app_platform": "desktop", "app_desc": "personal automation"}, timeout=30)
        if "ERROR" in r.text:
            raise RuntimeError("app creation refused (try again in a few minutes, or create it on the website)")
        page = s.get("https://my.telegram.org/apps", timeout=30).text
    api_id = re.search(r'for="app_id".*?<strong>(\d+)</strong>', page, re.S)
    api_hash = re.search(r'for="app_hash".*?>\s*([0-9a-f]{32})\s*<', page, re.S)
    if not (api_id and api_hash):
        raise RuntimeError("could not read api_id/api_hash from the page")
    return api_id.group(1), api_hash.group(1)


async def telegram_login(phone):
    from telethon import TelegramClient
    os.makedirs(SECRETS, mode=0o700, exist_ok=True)
    client = TelegramClient(os.path.join(SECRETS, "tg"), int(get_env("TG_API_ID")), get_env("TG_API_HASH"))
    await client.start(phone=phone,
                       code_callback=lambda: getpass.getpass("Login code Telegram just sent you (hidden): ").strip(),
                       password=lambda: getpass.getpass("Your Telegram 2-step password, if you have one (hidden): "))
    me = await client.get_me()
    print(f"\n✅ Logged in as {me.first_name} (@{me.username})")

    groups = [d async for d in client.iter_dialogs(limit=100) if d.is_group]
    print("\nYour groups:")
    for i, d in enumerate(groups, 1):
        print(f"  {i:>2}. {d.name}")
    pick = input("\nNumber of your P2 group (Enter to skip for now): ").strip()
    if pick.isdigit() and 1 <= int(pick) <= len(groups):
        g = groups[int(pick) - 1]
        set_env("P2_GROUP", str(g.id))
        print(f"✅ P2 group set: {g.name}")

    try:
        await client.get_entity(get_env("BOT_USERNAME") or "tdsiitmbot")
        print("✅ Found @tdsiitmbot")
    except Exception:
        print("⚠ Could not find @tdsiitmbot. Open it in Telegram and press Start once.")
    await client.disconnect()
    os.chmod(os.path.join(SECRETS, "tg.session"), 0o600)


def main():
    print(__doc__)
    phone = get_env("TG_PHONE")
    if phone:
        print(f"Using phone number from .env: {phone}")
    else:
        phone = input("Your Telegram phone number with country code (e.g. +9198...): ").strip().replace(" ", "")
    have = get_env("TG_API_ID") not in ("", "12345")
    if not have:
        try:
            api_id, api_hash = api_creds_from_web(phone)
            print("✅ Got your API credentials from my.telegram.org")
        except Exception as e:
            print(f"\n⚠ Automatic fetch failed ({e}).")
            print("Open https://my.telegram.org → API development tools, then copy the values here.")
            api_id = input("api_id: ").strip()
            api_hash = getpass.getpass("api_hash (hidden): ").strip()
        set_env("TG_API_ID", api_id)
        set_env("TG_API_HASH", api_hash)
    asyncio.run(telegram_login(phone))
    print("\nAll done. Tell Claude: setup finished.")


if __name__ == "__main__":
    main()
