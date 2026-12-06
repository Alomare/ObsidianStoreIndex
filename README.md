# Obsidian Store Index

The list of mods the **STORE** tab of [Obsidian](https://github.com/Alomare/ObsidianLauncher) shows. Obsidian reads `index.json` and the pictures in `img/` from the raw files of this repository, and installs a mod from the newest release of the repository the index names.

## Files

| File | What it holds |
|---|---|
| `mods.json` | `admins`, the GitHub accounts that review submissions, `verified`, the accounts whose mods carry the Obsidian Verified tag, `kit`, the repositories of the Obsidian Kit, and `private`, mods in early access from private repositories. Edited by hand. |
| `approved.json` | The submitted repositories in the Store, by GitHub repository id (`repo` is only a reminder of the name). |
| `blocked.json` | Submitted repositories kept out of the Store and out of the review, the same way. |
| `index.json` | Built from the releases. Do not edit. |
| `pending.json` | Submissions waiting for review, with the problems the checks found. Built with `index.json`. |
| `img/` | The icon and the thumbnail of each mod, built with `index.json`. |
| `tools/build.py` | The build. |
| `tools/validate.py` | The checks on submitted repositories (`tools/test_validate.py` tests the text rules). |
| `tools/notify.py` | Keeps the Pending submissions issue in step with `pending.json`. |

## How the index is built

`tools/build.py` reads each repository at the newest stable release (or the newest release, when none is stable):

- `obsidian.json`: id, name, authors, version, scope, requirements and options.
- From `dev`, else `main`, else the release, so they can change between releases: the description in `obsidian.json`, `README.md` (the text of the mod page, without the sections about installing, building, tests, credits and the license, and without pictures), the icon the manifest names and `thumbnail.jpg`.
- The notes of the last ten releases, with the date and the channel (stable, beta and others, from the tag).

The workflow in `.github/workflows/build.yml` runs the build every hour, on a change to `mods.json`, `approved.json`, `blocked.json` or the build, and when started by hand, and commits only what changed.

To build by hand: `pip install pillow`, then `python tools/build.py`. The build uses `GITHUB_TOKEN` when it is set, else the token of the GitHub CLI.

## Adding a mod

A mod in the Store needs a public GitHub repository, not a fork and not archived, with:

- `obsidian.json` at the root, with `id`, `name`, `version`, a `scope` (`client`, `session`, `library` or `expansion`) and a `description` that serves as the summary.
- A stable release tagged `v<major>.<minor>.<patch>` (no pre-release part) whose version matches `version` in the manifest, with one mod ZIP attached (or one ZIP whose name holds the mod id). The ZIP holds `obsidian.json` at the root or in a single top folder.
- A `README.md` written in words.
- Optional: `thumbnail.jpg` at the root (16:9) and an icon named by `image` in the manifest.

## Submitting a mod

Mods are submitted from Obsidian: **STORE** tab, **Submit a mod**, while signed in to GitHub. Obsidian checks the repository first, then adds the `obsidian-hd1-mod` topic to it. Adding the topic on GitHub by hand submits the repository the same way. Removing the topic withdraws a submission that is still waiting.

Each build searches GitHub for public repositories with the topic, leaves out those in `approved.json`, `blocked.json` and the Kit, and runs `tools/validate.py` on the rest. The result goes to `pending.json` and to the Pending submissions issue, which mentions the admins when a new submission arrives and closes when none is left. The checks find a problem when:

- The repository is private, a fork or archived.
- The newest stable release does not meet the requirements above, or the manifest in the ZIP does not parse or declares no scope.
- The mod id is used by another mod in the Store. Ids starting with `obsidian.` are reserved for the Obsidian Kit.
- A mod in `requires` is not in the Store.
- The name, the summary or the README do not read as text: too short or too long, placeholders, keyboard mashing, long runs of one letter, all capitals. The rules are the same as in Obsidian.

Admins review submissions in Obsidian (**Account**, **Review**), which adds the repository to `approved.json` or `blocked.json`. Editing the two files by hand works the same way. A push to either file starts a build. Approving takes write access to this repository as well as a place in `admins`.

To check repositories by hand: `python tools/validate.py owner/name`.

## Early access

A mod in a private repository can be listed under `private` in `mods.json`. The build cannot read private repositories, so each entry is written by hand:

```json
"private": [
  {"repo": "owner/name", "id": "owner.mod", "name": "Mod name", "summary": "One line about the mod.", "scope": "client"}
]
```

The build checks each entry (`repo` is `owner/name`, `id` follows the id rule of Obsidian and is not used by a public mod, `scope` is one of the four, `name` and `summary` are not empty) and copies it to `private` in `index.json`.

## Format

`index.json` holds `format` (now 1) and `mods`, a list of:

| Field | Meaning |
|---|---|
| `id`, `name`, `summary`, `authors` | From `obsidian.json` (English). |
| `verified` | The owner of the repository is listed in `verified` in `mods.json`. |
| `description` | Markdown from the README. |
| `version`, `released` | The newest stable release and the date. |
| `added` | The date of the first release. |
| `early` | The version starts with `0.` |
| `scope`, `requires`, `options` | From `obsidian.json`; `options` is the count. |
| `repo` | `owner/name` on GitHub. |
| `repo_id` | The id of the repository on GitHub. |
| `stars` | The stars of the repository on GitHub, at the time of the build. |
| `downloads` | Downloads of every asset of every published release, added up at the time of the build. |
| `kit` | In the Obsidian Kit. |
| `icon`, `banner` | Paths in this repository, or null. |
| `versions` | `version`, `date`, `channel`, `notes`, newest first. |

`admins` copies `admins` from `mods.json`, for the Review tab of Obsidian.

`private`, present when `mods.json` lists early access mods, is a list of `repo`, `id`, `name`, `summary`, `scope` (copied from `mods.json`) and `verified`.

A new field can be added without a new `format`. A change that older Obsidian versions would read wrong raises `format`, and those versions then show the Store as unavailable.
