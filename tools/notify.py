# Keeps one issue, "Pending submissions", in step with pending.json: open while submissions wait, its
# text listing them, a comment that mentions the admins when a new one arrives, closed when none is left.
#
#   python tools/notify.py            (GITHUB_TOKEN and GITHUB_REPOSITORY, as in the build workflow)
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TITLE = "Pending submissions"
REPO = os.environ.get("GITHUB_REPOSITORY", "Alomare/ObsidianStoreIndex")
TOKEN = os.environ.get("GITHUB_TOKEN", "")


def call(method, path, body=None):
    req = urllib.request.Request("https://api.github.com" + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"User-Agent": "ObsidianStoreIndex", "Accept": "application/vnd.github+json",
                                          "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read()
    return json.loads(text) if text else None


def body(pending):
    lines = ["Repositories with the `obsidian-hd1-mod` topic, waiting for review. Approve or block them in Obsidian "
             "(Account, Review), or add the id to `approved.json` or `blocked.json`.", ""]
    for p in pending:
        state = "problems: " + "; ".join(p["problems"]) if p["problems"] else "passes the checks"
        lines.append(f"- [{p['repo']}](https://github.com/{p['repo']}) (id {p['id']}): {state}")
    return "\n".join(lines) + "\n"


def listed(text):
    return set(int(n) for n in re.findall(r"\(id (\d+)\)", text or ""))


def main():
    with open(os.path.join(ROOT, "pending.json"), encoding="utf-8") as f:
        pending = json.load(f)
    with open(os.path.join(ROOT, "mods.json"), encoding="utf-8") as f:
        admins = json.load(f).get("admins", [])
    issues = call("GET", f"/repos/{REPO}/issues?state=all&creator=app%2Fgithub-actions&per_page=100") or []
    issue = next((i for i in issues if i["title"] == TITLE and "pull_request" not in i), None)
    if not pending:
        if issue and issue["state"] == "open":
            call("PATCH", f"/repos/{REPO}/issues/{issue['number']}", {"body": body([]), "state": "closed"})
        return 0
    known = listed(issue["body"]) if issue and issue["state"] == "open" else set()
    new = [p for p in pending if p["id"] not in known]
    if not issue:
        issue = call("POST", f"/repos/{REPO}/issues", {"title": TITLE, "body": body(pending)})
    else:
        call("PATCH", f"/repos/{REPO}/issues/{issue['number']}", {"body": body(pending), "state": "open"})
    if new:
        who = " ".join("@" + a for a in admins)
        names = ", ".join(p["repo"] for p in new)
        call("POST", f"/repos/{REPO}/issues/{issue['number']}/comments", {"body": f"{who} New: {names}".strip()})
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except urllib.error.HTTPError as e:
        print(f"notify: GitHub answered {e.code}: {e.read()[:300]!r}", file=sys.stderr)
        sys.exit(1)
