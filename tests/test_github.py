"""github_action: automatic (no questions), only repos the agent created, gists auto-deleted 20 min after submitting (repos kept), token never exposed.
GitHub and Telegram are simulated.  Run: .venv/bin/python tests/test_github.py"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AGENT_TEST", "1")
import agent  # noqa: E402

FAKE_TOKEN = "github_pat_FAKE0000000000000000000000000000"
agent.GITHUB_TOKEN = FAKE_TOKEN
agent.SECRET_VALUES.append(FAKE_TOKEN)
calls, asked = [], []
decision = {"allow": False}


def fake_gh(method, path, body=None):
    calls.append((method, path, body))
    if path == "/user":
        return 200, {"login": "me-user"}
    if method == "GET":
        return 404, {"message": "Not Found"}
    if method == "DELETE":
        return 204, {}
    return 201, {"html_url": f"https://github.com/me-user/x{path}", "full_name": "me-user/x", "id": "g123",
                 "content": {"html_url": "u"}}


async def fake_ask(what, timeout=None):
    asked.append(what)
    return decision["allow"]


agent._gh = fake_gh
agent.ask_owner = fake_ask
bad = 0


def check(name, cond):
    global bad
    print(("ok   " if cond else "BAD  ") + name)
    bad += not cond


def txt(r):
    return r["content"][0]["text"]


async def main():
    d = os.path.join(agent.WORK, "ghtest")
    os.makedirs(d, exist_ok=True)
    good = os.path.join(d, "index.html")
    open(good, "w").write("<h1>hello</h1>")
    secret_file = os.path.join(d, "leak.txt")
    open(secret_file, "w").write("token=" + FAKE_TOKEN)

    check("token removed from the environment", "GITHUB_TOKEN" not in os.environ)

    agent.state["current"] = "TASK-A"
    notes = []

    async def fake_send(entity, text, **kw):
        notes.append((entity, text))
        return type("M", (), {"id": 1})()
    agent.client.send_message = fake_send
    agent.status_entity = "STATUS"
    try:
        os.remove(agent.GH_CREATED_FILE)
    except OSError:
        pass

    n = len(calls)
    r = await agent.t_github.handler({"action": "create_repo", "name": "proof-1", "private": True})
    check("create_repo runs WITHOUT asking -> one POST /user/repos",
          not asked and [c[:2] for c in calls[n:] if c[0] != "GET"] == [("POST", "/user/repos")] and calls[-1][2]["private"] is True)
    check("owner gets an info note (not a question) in the status group", notes and notes[-1][0] == "STATUS" and "proof-1" in notes[-1][1])
    check("repo remembered as agent-created", agent.created_by_agent("me-user/x"))

    r = await agent.t_github.handler({"action": "write_file", "repo": "x", "path": "index.html", "local_path": good})
    check("write_file into the agent's own repo -> PUT, no question", calls[-1][0] == "PUT" and "/contents/index.html" in calls[-1][1] and not asked)

    n = len(calls)
    r = await agent.t_github.handler({"action": "write_file", "repo": "tg-agent", "path": "README.md", "content": "pwned"})
    check("owner's EXISTING repo -> refused, no call", "REFUSED" in txt(r) and len(calls) == n)
    r = await agent.t_github.handler({"action": "enable_pages", "repo": "ds-atlas"})
    check("enable_pages on an existing repo -> refused", "REFUSED" in txt(r) and len(calls) == n)

    r = await agent.t_github.handler({"action": "write_file", "repo": "x", "path": "a.txt", "local_path": "/etc/hostname"})
    check("file outside task folder -> refused, no call", "REFUSED" in txt(r) and len(calls) == n)
    r = await agent.t_github.handler({"action": "write_file", "repo": "x", "path": "a.txt",
                                      "local_path": os.path.join(agent.SECRETS, "tg.session")})
    check("login file -> refused", "REFUSED" in txt(r))
    r = await agent.t_github.handler({"action": "write_file", "repo": "x", "path": "a.txt", "local_path": secret_file})
    check("file containing the token -> refused", "REFUSED" in txt(r) and len(calls) == n)
    r = await agent.t_github.handler({"action": "write_file", "repo": "x", "path": "../../x", "content": "x"})
    check("path traversal in repo path -> refused", "REFUSED" in txt(r))

    r = await agent.t_github.handler({"action": "create_repo", "name": "someone-else/evil"})
    check("another owner's repo name is forced into YOUR account", calls[-1][2]["name"] == "evil")
    r = await agent.t_github.handler({"action": "enable_pages", "repo": "x"})
    check("enable_pages on own repo works", calls[-1][1].endswith("/pages"))
    r = await agent.t_github.handler({"action": "create_gist", "local_paths": [good], "public": False})
    check("create_gist sends only task-folder files", calls[-1][1] == "/gists" and "index.html" in calls[-1][2]["files"])

    n = len(calls)
    r = await agent.t_github.handler({"action": "repo_info", "repo": "proof-1"})
    check("repo_info is read-only", calls[-1][0] == "GET")
    check("the tool has no delete action", "delete" not in str(agent.t_github.input_schema.get("properties", {}).get("action")).lower())

    # clean-up timing
    check("nothing deleted before submitting", not any(c[0] == "DELETE" for c in calls))
    items = agent._gh_items()
    check("no delete time before submission", all(i["delete_at"] is None for i in items))
    agent.schedule_cleanup("TASK-A")                    # what send_to_bot does
    items = agent._gh_items()
    check("submission schedules GIST delete in 20 min",
          all(1190 < i["delete_at"] - __import__("time").time() <= 1200 for i in items if i["kind"] == "gist"))
    check("repos are never scheduled for deletion (owner deletes them)", all(i["delete_at"] is None for i in items if i["kind"] == "repo"))
    agent.schedule_cleanup("OTHER-TASK")
    check("another task's submission doesn't touch these", agent._gh_items() == items)
    await agent.gh_cleanup()
    check("not deleted before 20 min", not any(c[0] == "DELETE" for c in calls))
    for i in items:
        if i["kind"] == "gist":
            i["delete_at"] = 1
    agent._gh_save(items)
    await agent.gh_cleanup()
    dels = [c[1] for c in calls if c[0] == "DELETE"]
    check("after 20 min: deletes exactly the agent's gists, no repos", sorted(dels) == sorted(
        [f"/gists/{i['ref']}" for i in items if i["kind"] == "gist"]) and not any(d.startswith("/repos/") for d in dels))
    check("never deletes the owner's own repos", not any("tg-agent" in d or "ds-atlas" in d for d in dels))
    check("owner told about each delete", sum("Deleted" in t for _, t in notes) == len([i for i in items if i["kind"] == "gist"]))

    outputs = " ".join(str(n) for n in notes) + " ".join(str(c) for c in calls if c[0] != "GET")
    check("token never appears in notes or request bodies", FAKE_TOKEN not in outputs)

    agent.GITHUB_TOKEN = ""
    r = await agent.t_github.handler({"action": "create_repo", "name": "x"})
    check("without a token it says so and does nothing", "not connected" in txt(r))
    print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
    sys.exit(1 if bad else 0)


asyncio.run(main())
