---
name: app-anatomy
description: Shows what the user's apps are made of (libraries, native parts, fonts, services, versions, licenses) as a page, picture or website part that looks the same for every app. Use when the user wants to add an app to the overview, update it after dependencies changed, make or embed the page or picture, make an anonymous version, or asks which apps use a library or are affected by a security hole. Do not use for adding or upgrading dependencies themselves.
---

# App Anatomy

The tool is this project; `README.md` in the project root lists the commands. Run them from the project root. On Windows use `py` instead of `python3`.

The user can also add, update, name and save apps by clicking (`src/ui.py`, started with a double click). Use the commands yourself, not that page. It makes its pages again by itself after you changed something.

## Add or update an app

The scripts do the reading, sorting and drawing. Spend your own effort only on what they list as left. Do not read package files or go through the app's code yourself first.

1. New: `python3 app-anatomy.py add <path>`. Known: `python3 app-anatomy.py scan <app>`, then `build`. The page is usable after this step; the rest makes it better. If `scan` says there is no such folder, the app was moved: ask the user where it is now and write that into `repo` in `data/apps/<app>.json`, as seen from the project root. Do not add it again.
2. Licenses missing? Look at `python3 app-anatomy.py lookup <app> --dry-run`, tell the user what would be sent, and start `python3 app-anatomy.py lookup <app>` only after their yes. It is the only part that goes online.
3. `python3 app-anatomy.py todo <app>`. For each library it lists, add one line to `data/catalog.txt`:
   `git2 | git2 | data | cargo:git2 | Reads Git repositories | Liest Git-Repositories`
   - The columns are in the first line of the file, one text per language of `settings.json`. After them `key=value` for `language`, `url`, `license` or `license_group`.
   - The line is used for all apps, so describe the library in general, in one short phrase that a user of the app understands.
   - First look for a line it fits into. `*` covers a family, such as `gradle:androidx.media3*`. For many entries, write a small script outside the app's folder.
   - Libraries sorted by a rule need no line. Add one only if the user finds the group wrong.
   - "Not understood" is about parts no reader knows. Tell the user, or see "A package file it cannot read".
4. `python3 app-anatomy.py hints <app>` shows addresses in the code, permissions and notices. Look only at the places it names, then fill in `data/apps/<app>.json`:
   - `name` and `summary`, and `version_from` if the version was not found.
   - `extras`: what no package file names, such as online services, map data, programs and build tools. Fields: `id`, `name`, `function`, `use`, `version`, `license`, `systems`, `url`, `note`, `language` (what it is written in) and `license_group`, both with a key from `data/taxonomy.json`. Set `license_group` only if the group read from `license` is wrong. If version or license differ by system, use `variants` (see libmpv in `data/apps/song-player.json`). If the scan found the same part, name it in `packages`, so it does not appear twice.
   - `overrides`: what this app uses a library for, if the general text says too little.
   - `leave_out` for what is not part of the app, `only_build` for what only helps to build it (lists of package names, `*` allowed).
   - `offline`: `true` or `false` only if you have checked it. Until then it is `null`, and the page says "Not checked".
5. `check` until there are no problems, then `build`. Open the page and look at it.

## Save a page or picture for the user

`python3 app-anatomy.py save <app> --as html` or `--as png` puts a file into `out/saved/`. Without an app it takes all apps together. Read `save --help` first: it lists the fields and says what each one is for. Decide from where the file goes, and ask only if that is unclear and matters:

- **HTML or PNG?** HTML for someone who wants to look things up: it can be searched, holds all languages and opens in any browser. PNG where only a picture fits, such as a README, a chat or slides. `svg` if the user asks for it.
- **`--group`**: `function` for most readers, `license` if it is about what is allowed, `language` for developers.
- **`--theme`**: for a picture the color of the place it goes to. Leave a page as it is; it follows the reader's system.
- **`--lang`**: a picture has one language. Take that of its readers, not that of the chat.
- **`--without version date`** for a place where the file stays for long, such as a website or a README. Keep both for a record.
- **`--without title`** if the text around it already has a heading. Keep `legend`, since the marks mean nothing without it.
- **`--with tools`** in a picture for developers; `--without tools brought` in a page for people who only use the app.
- **`copyright`** is on and takes the name from `settings.json`. With `--anonymous` leave it off, since it tells whose app it is.

Look at a PNG yourself before you hand it over. Tell the user in one line what you left out and why, with the path of the file. Copy it elsewhere only if the user asks, and never into an app's folder, also not for its README: give the user the path instead.

## Rules

- Never guess a version or license. Leave out what you could not find; the page then says "not stated" or "Not checked". Tell the user which.
- Keep groups, order and look the same for all apps. If something does not fit, use the nearest group and tell the user. Change `data/taxonomy.json`, `src/render.py` or `src/view/` only when the user asks, since that changes every app.
- The apps are only read. Never create, change, move or delete anything in an app's folder, not even to fix something you notice there: tell the user instead. Do not run its build, tests, scripts, formatter or package manager, and no git command that changes anything.
- `src/guard.py` refuses writing outside `data/apps/`, `data/scans/` and `out/`, starting programs and going online, except for `lookup`, which may reach the listed public package lists and write `data/known.json`. Never weaken or go around it. If it refuses something, stop and tell the user.
- Never edit `data/scans/` or `out/` by hand.
- If the user does not want you to see the app itself, work only from the output of `todo` and what they tell you. Set `"private": true` on extras that must not appear in an anonymous version.
- Publish or embed a page only when the user asks.

## A package file it cannot read

Add one module to `src/readers/`; `src/readers/__init__.py` says what it needs, and `src/readers/go.py` is the shortest example. Add its ecosystem to `data/taxonomy.json` (and a new language there and in `src/locales/`), and a test with a small made-up project. Return what it cannot understand as `gaps`, never leave it out silently. A reader only reads files: it never runs a build or package manager and never goes online.

## Which apps are affected?

`python3 app-anatomy.py find <name> [version]`. It knows the last `scan`, so scan first. For a library brought along it names the direct one to update.
