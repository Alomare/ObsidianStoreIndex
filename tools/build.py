# Builds index.json and img/ from the repositories listed in mods.json, as each one is at the newest
# stable release: the obsidian.json at that tag, the notes of the last releases, and the README, the
# description, the icon the manifest names and thumbnail.jpg from dev, else main, else the tag (text and
# pictures can change between releases). Obsidian reads index.json and the pictures from the raw
# files of this repository, so the Store costs no GitHub API call.
#
#   python tools/build.py            (uses GITHUB_TOKEN when set, else `gh auth token`, else no token)
#
# Needs Pillow. Writes only what changed: a picture is named after a hash of the source file, so an
# unchanged picture keeps the same name and Obsidian keeps the copy it has.
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, "img")
FORMAT = 1
TOPIC = "obsidian-hd1-mod"  # the GitHub topic that submits a repository (core/src/submit.rs TOPIC)
VERSIONS = 10  # releases listed for each mod
ICON = (256, 256)
BANNER = (1280, 720)
# README sections a player doesn't need in the Store.
STOP = re.compile(r"^(install|installing|installation|building|build|development|license|credits|tests|testing|for mod authors|release|releasing|contributing|source)", re.I)


def token():
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    try:
        r = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ""
    except OSError:
        return ""


TOKEN = token()


def get(url, api=False):
    req = urllib.request.Request(url, headers={"User-Agent": "ObsidianStoreIndex"})
    if api:
        req.add_header("Accept", "application/vnd.github+json")
        if TOKEN:
            req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def api(path):
    body = get("https://api.github.com" + path, api=True)
    return json.loads(body) if body is not None else None


def raw(repo, tag, path):
    return get(f"https://raw.githubusercontent.com/{repo}/{tag}/{path.lstrip('./')}")


def en(v):
    return (v.get("en") or next(iter(v.values()), "")) if isinstance(v, dict) else (v or "")


def channel(tag):
    v = tag.lstrip("vV")
    if "-" not in v:
        return "stable"
    word = re.match(r"[A-Za-z]*", v.split("-", 1)[1]).group(0).lower()
    return word or "pre"


def readme(text):
    text = re.sub(r"^# .*\n+", "", text.replace("\r\n", "\n"), count=1)
    out, size = [], 0
    for part in re.split(r"(?m)^(?=## )", text):
        head = part[3:].split("\n", 1)[0].strip() if part.startswith("## ") else ""
        if head and STOP.match(head):
            continue
        if size + len(part) > 6000 and out:
            break
        out.append(part.rstrip() + "\n\n")
        size += len(part)
    text = "".join(out).strip()
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)  # pictures in the README stay on GitHub
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def notes(body):
    body = (body or "").replace("\r\n", "\n").strip()
    return re.sub(r"^# .*\n+", "", body, count=1)


def picture(data, slug, kind, size):
    """A JPEG of the picture in img/, named after a hash of the source, and the path for index.json."""
    name = f"{slug}-{kind}-{hashlib.sha256(data).hexdigest()[:10]}.jpg"
    dest = os.path.join(IMG, name)
    if not os.path.exists(dest):
        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.thumbnail(size, Image.LANCZOS)
        im.save(dest, "JPEG", quality=85, optimize=True)
    return "img/" + name


def entry(repo, kit, verified):
    info = api(f"/repos/{repo}") or {}
    latest = api(f"/repos/{repo}/releases/latest")
    releases = [r for r in (api(f"/repos/{repo}/releases?per_page=100") or []) if not r.get("draft")]
    if not latest and releases:
        latest = releases[0]
    if not latest:
        raise SystemExit(f"{repo}: no release")
    tag = latest["tag_name"]
    m = json.loads(raw(repo, tag, "obsidian.json"))
    slug = re.sub(r"[^a-z0-9]+", "-", m["id"].lower()).strip("-")
    # Text and pictures come from dev, else main, else the release: they can change before the next release.
    def pic(path):
        for ref in ("dev", "main", tag):
            data = raw(repo, ref, path)
            if data:
                return data
        return None
    icon = banner = None
    if m.get("image"):
        data = pic(m["image"])
        icon = picture(data, slug, "icon", ICON) if data else None
    data = pic("thumbnail.jpg")
    banner = picture(data, slug, "banner", BANNER) if data else None
    text = pic("README.md")
    head = pic("obsidian.json")
    try:
        summary = en(json.loads(head).get("description")) if head else ""
    except ValueError:
        summary = ""
    summary = summary or en(m.get("description"))
    version = m["version"]
    vers = [{"version": r["tag_name"].lstrip("vV"), "date": (r.get("published_at") or "")[:10] or None,
             "channel": channel(r["tag_name"]), "notes": notes(r.get("body"))} for r in releases[:VERSIONS]]
    dates = [r.get("published_at") for r in releases if r.get("published_at")]
    return {
        "id": m["id"],
        "name": en(m["name"]),
        "summary": summary,
        "authors": [a for a in m.get("authors") or [] if isinstance(a, str)],
        "verified": repo.split("/")[0].lower() in verified,
        "description": readme(text.decode("utf-8")) if text else "",
        "version": version,
        "early": version.split(".")[0] == "0",
        "scope": m.get("scope", "unspecified"),
        "secondary_scopes": [p.get("scope") for p in m.get("secondary_scopes") or m.get("parts") or [] if isinstance(p, dict) and p.get("scope") in ("client", "session")],
        "requires": m.get("requires", []),
        "options": len(m.get("options") or []),
        "option_list": [{"label": en(o.get("label")) or o.get("id", ""), "description": en(o.get("description")), "group": o.get("group")}
                        for o in m.get("options") or []],
        "option_groups": [{"id": g.get("id", ""), "label": en(g.get("label")) or g.get("id", "")} for g in m.get("option_groups") or []],
        "repo": repo,
        "stars": int(info.get("stargazers_count") or 0),
        "downloads": sum(int(a.get("download_count") or 0) for r in releases for a in r.get("assets") or []),
        "kit": kit,
        "icon": icon,
        "banner": banner,
        "released": (latest.get("published_at") or "")[:10] or None,
        "added": min(dates)[:10] if dates else None,
        "versions": vers,
    }


REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")  # the mod id rule of Obsidian
SCOPES = ("client", "session", "library", "expansion")


def early_access(items, public_ids, verified):
    """The private repositories of mods.json (early access), checked; the build cannot read them, so
    every field is written by hand."""
    out, seen = [], set()
    for i, p in enumerate(items):
        where = f"private[{i}]"
        if not isinstance(p, dict):
            raise SystemExit(f"{where}: not an object")
        repo, mid, scope = p.get("repo"), p.get("id"), p.get("scope")
        name, summary = p.get("name"), p.get("summary")
        if not isinstance(repo, str) or not REPO.match(repo):
            raise SystemExit(f"{where}: repo must be owner/name")
        if not isinstance(mid, str) or not ID.match(mid):
            raise SystemExit(f"{where}: id must be 1 to 64 lowercase letters, digits, '.', '_' or '-', starting with a letter or digit")
        if scope not in SCOPES:
            raise SystemExit(f"{where}: scope must be one of {', '.join(SCOPES)}")
        for key, v in (("name", name), ("summary", summary)):
            if not isinstance(v, str) or not v.strip():
                raise SystemExit(f"{where}: {key} is empty")
        if mid in public_ids or mid in seen:
            raise SystemExit(f"{where}: the id {mid} is already used")
        seen.add(mid)
        out.append({"repo": repo, "id": mid, "name": name.strip(), "summary": summary.strip(), "scope": scope,
                    "verified": repo.split("/")[0].lower() in verified})
    return out


def load(name, default):
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write(name, value):
    with open(os.path.join(ROOT, name), "w", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)
        f.write("\n")


def listed_ids(items, name):
    """The repository ids of approved.json or blocked.json, checked."""
    if not isinstance(items, list):
        raise SystemExit(f"{name}: not a list")
    out = []
    for i, p in enumerate(items):
        if not isinstance(p, dict) or not isinstance(p.get("id"), int):
            raise SystemExit(f"{name}[{i}]: needs a numeric id")
        out.append(p["id"])
    return out


def submissions(skip):
    """The public repositories carrying the Store topic, minus the repository ids in `skip`. Search
    leaves out forks; archived repositories are left out here."""
    out, page = [], 1
    while True:
        found = api(f"/search/repositories?q=topic:{TOPIC}+archived:false&sort=updated&per_page=100&page={page}") or {}
        items = found.get("items") or []
        out += [r for r in items if r["id"] not in skip and not r.get("private")]
        if len(items) < 100 or page >= 10:
            return out
        page += 1


def main():
    src = load("mods.json", {})
    approved = listed_ids(load("approved.json", []), "approved.json")
    blocked = listed_ids(load("blocked.json", []), "blocked.json")
    old = {m.get("repo_id") or m["repo"].lower(): m for m in load("index.json", {}).get("mods", [])}
    os.makedirs(IMG, exist_ok=True)
    # Obsidian Verified goes by the GitHub account that owns the repository, which only that account can
    # publish from; the authors in obsidian.json are written by the mod and prove nothing.
    verified = {o.lower() for o in src.get("verified", [])}
    mods, ids, seen = [], set(), set()

    def add(info, kit):
        repo = info["full_name"]
        try:
            m = entry(repo, kit, verified)
        except (Exception, SystemExit) as e:  # noqa: BLE001 - one broken mod must not empty the Store
            m = old.get(info["id"]) or old.get(repo.lower())
            print(f"warning: {repo}: {e}; {'kept the last build' if m else 'left out'}", file=sys.stderr)
            if not m:
                return
        if m["id"] in ids:
            print(f"warning: {repo}: the id {m['id']} is already used; left out", file=sys.stderr)
            return
        m["repo_id"] = info["id"]
        ids.add(m["id"])
        seen.add(info["id"])
        mods.append(m)

    for r in src.get("kit", []):
        info = api(f"/repos/{r}")
        if not info:
            raise SystemExit(f"{r}: the Kit repository is missing")
        add(info, True)
    # Approved repositories go by id, so a renamed or moved repository stays listed and a new repository
    # under an old name gains nothing.
    for rid in approved:
        info = api(f"/repositories/{rid}")
        if not info or info.get("private") or info["id"] in seen or rid in blocked:
            print(f"warning: approved repository {rid} is missing, private, blocked or listed twice; left out", file=sys.stderr)
            continue
        add(info, False)
    private = early_access(src.get("private") or [], ids, verified)
    index = {"format": FORMAT, "admins": src.get("admins", []), "mods": mods}
    if private:
        index["private"] = private
    write("index.json", index)
    # Submissions waiting for review, each checked as validate.py does, for the review panel of Obsidian
    # and the pending issue (tools/notify.py).
    import validate
    validate.TOKEN = TOKEN
    listed = {m["repo"].lower() for m in mods}
    pending = []
    for r in submissions(seen | set(blocked)):
        problems, warnings = validate.check_repo(r["full_name"], listed, ids)
        pending.append({"id": r["id"], "repo": r["full_name"], "owner": r["owner"]["login"],
                        "updated": (r.get("pushed_at") or "")[:10] or None, "problems": problems, "warnings": warnings})
    write("pending.json", pending)
    used = {os.path.basename(p) for m in mods for p in (m["icon"], m["banner"]) if p}
    for f in os.listdir(IMG):
        if f not in used:
            os.remove(os.path.join(IMG, f))
    for m in mods:
        print(f"{m['name']:<28} {m['version']:<16} {m['scope']:<10} icon={'y' if m['icon'] else '-'} banner={'y' if m['banner'] else '-'} versions={len(m['versions'])}")


if __name__ == "__main__":
    sys.exit(main())
