# App Anatomy

Shows what an app is made of: every library, native part, font and online service, with version, license and purpose. Each app gets the same page, grouped by function, language or license.

![Example: the libraries in Song Player, grouped by what they are for, with versions and marks for language and license](docs/example.png)

Runs on macOS, Windows and Linux with Python 3.11 or newer. There is nothing to install, and the apps' folders are only read: `src/guard.py` refuses any writing outside this tool's own `data/apps/`, `data/scans/` and `out/`, and any connection to the internet. Only `lookup` goes online, and only when you start it; it may write only its own list of answers, `data/known.json`. On Windows write `py` instead of `python3`.

## Two ways to use it

| | Yourself | With an AI agent |
|---|---|---|
| How | Click in the browser page | Say what you want; the agent runs the commands |
| Start | Double click "App Anatomy" | Open this folder in the agent |
| Good for | Adding and updating apps, looking at pages, saving pictures and HTML | The same, and what needs judgment: sorting unknown libraries, finding online services and other parts no package file names |

Both use the same program and the same data, so you can switch at any time. After an agent has changed something, reload the browser page. No AI is needed: the scripts read, sort and draw by themselves.

What happens each time:

1. **Read.** The app's package files are read, never changed. The result goes to `data/scans/`.
2. **Sort.** Each library gets its group from the catalog, or else by a rule.
3. **Draw.** The page, the pictures and the part for a website are made in `out/`. The app is usable from here on.
4. **Complete, if something is left.** Look up missing licenses online, sort what no rule fits, add services. This is where an AI helps.
5. **Later,** when the app's libraries have changed: update it, and steps 1 to 3 run again. What was added by hand stays.

## Use it yourself, by clicking

| System | Start |
|---|---|
| macOS | Double click `App Anatomy` in the folder `Start` |
| Windows | Double click `App Anatomy.pyw` in the folder `Start` |
| Linux | Right click `App Anatomy.sh` in the folder `Start`, "Run as a program" |
| Any | `python3 app-anatomy.py ui` |

A page opens in the browser: add an app by choosing its folder, open its page, save it as an HTML file or a picture, update it, or hide the app names. "Quit" ends it; without an open page it ends by itself after an hour. The starters have to stay where they are.

"Image" shows the picture before it is saved. There you choose the grouping, light or dark, and what it says: heading, the app's version, date, legend, build tools, and a line such as "© 2026 Norfila". The choices are kept for the next picture. The name comes from `copyright` in `settings.json`; it is on until you untick "Copyright". With hidden app names it is off at first, since it tells whose app it is. The SVG files in `images/` and the part for a website do not have it.

"Save HTML" and "Save as ZIP" work the same way, with a preview of the page. You choose the grouping and light or dark it starts with, and also whether it has the description and the list of libraries brought along. What you untick is not in the file at all, not even in its source; only the title in the browser's tab stays. `out/` and "Open" keep the full pages.

The sun and the moon switch between light and dark, here and on every made page. Until one is chosen, the system decides.

The page runs only on this computer (address 127.0.0.1) and answers only to an address with a secret part that is new each time. It goes online only for "Look up online", after showing what would be sent. Removing an app takes away only its entry; your own details are kept in `data/apps/removed/`.

If macOS refuses to open a copy that was downloaded, use `python3 app-anatomy.py ui`.

## Use it with an AI agent

Open this folder in the agent and say what you want in your own words, for example:

- "Add the app in ../my-app"
- "Update all apps and tell me what changed"
- "Which of my apps use serde?"
- "Make a dark picture of my-app for its README, without the date"
- "Give me my-app as an HTML file for a customer"
- "Make an anonymous version of all apps"

Claude Code finds the guide `.claude/skills/app-anatomy/SKILL.md` by itself. Tell any other agent: "Read `.claude/skills/app-anatomy/SKILL.md` and follow it."

The agent uses the commands below, not the browser page: they answer in plain text and list exactly what is left to do. It leaves the reading and sorting to the scripts, asks you before anything is looked up online, and may not change anything in your apps' folders. `src/guard.py` holds back the commands; for everything else the agent does, the guide forbids it.

If the browser page shows "Not sorted into a group yet", its button "Copy a request for the AI" gives you the text to paste into the agent.

## Commands

For an agent, a script, or yourself:

| Command | What it does |
|---|---|
| `python3 app-anatomy.py add ../my-app` | Takes in a new app, sorts its libraries and makes its page. `--name` and `--id` set its name and short name |
| `python3 app-anatomy.py scan` | Reads the package files again and lists what changed. Then run `build` |
| `python3 app-anatomy.py todo [APP]` | What is left for a person or an AI. `--all` also shows what a rule sorted |
| `python3 app-anatomy.py hints APP` | Addresses in the code, permissions and notices, for what no package file names |
| `python3 app-anatomy.py lookup [APP]` | Looks up missing licenses online. `--dry-run` only shows what would be sent, `--all` includes build tools and what is brought along, `--again` repeats where no license was found |
| `python3 app-anatomy.py check` | Tells what is missing or out of date |
| `python3 app-anatomy.py build` | Makes everything in `out/apps/` |
| `python3 app-anatomy.py build --anonymous` | The same in `out/anonymous/`, with "App A" instead of names |
| `python3 app-anatomy.py save [APP] --as png` | Saves a page (`html`) or picture (`png`, `svg`) in `out/saved/`, with a choice of what it shows |
| `python3 app-anatomy.py find NAME [VERSION]` | Which apps use a library, directly or brought along |

### Save a page or picture

`save` has the same choices as "Image" and "Save HTML" on the page to click on, so an agent can decide what fits the place the file goes to:

```
python3 app-anatomy.py save my-app --as png --lang de --theme dark --without version date
python3 app-anatomy.py save my-app --as html --group license
python3 app-anatomy.py save --as html
```

| Field for `--with` and `--without` | What it is | HTML | Picture |
|---|---|---|---|
| `title` | Heading | on | on |
| `summary` | Short description | on | |
| `version` | The app's version | on | on |
| `date` | Day the libraries were read | on | on |
| `legend` | What the colored marks mean | on | on |
| `tools` | What only builds and tests the app | on | off |
| `brought` | List of libraries brought along by others | on | |
| `copyright` | "© 2026 Name", the name from `settings.json` or `--owner` | on | on |

`--group` is `function`, `language` or `license`, `--theme` is `light`, `dark` or, for a page, `auto`. `--anonymous` hides the app's name and turns the copyright off. Without an app, `save` takes all of them together, as HTML in a zip file. `save --help` says when to use what. Afterwards it lists what the file shows and what was left out.

A PNG is drawn by the program itself with a font of this computer, such as Arial, Liberation Sans or DejaVu Sans. Letters can look slightly different from a picture saved in the browser.

## How a library gets its place

1. `data/catalog.txt` knows it, by name or by a pattern such as `gradle:androidx.media3*`.
2. If not, a rule in `src/sorting.py` looks at its name and description. The page says "sorted automatically".
3. If no rule fits either, `todo` lists it. One line in `data/catalog.txt` settles it for all apps.

What the tool cannot understand, such as code in a language without a package file it knows, is listed on the page and by `todo`, so a page never looks complete when it is not.

## What `lookup` sends

Names and versions of libraries to the public lists of npm, PyPI, crates.io, Maven Central, Google, pub.dev, RubyGems, NuGet, deps.dev, CocoaPods (through jsDelivr), vcpkg and GitHub. Nothing about the app: no name, path or code. The answers are kept in `data/known.json`, so each library is asked for once. An app with private packages needs a look at `--dry-run` first, since their names would be sent too.

## What comes out

- `out/apps/index.html`: all apps together, with a search over everything
- `out/apps/<app>/index.html`: one app, a single file that works on its own
- `out/apps/<app>/images/`: pictures (SVG) for each grouping, language, light and dark. With `-build` they include the build tools. The page's "Save image" button shows a preview, where parts can be left out, and makes a PNG.
- `out/apps/<app>/embed.<language>.html`: the part for a website
- `out/saved/`: what `save` made. It stays until `save` makes a file of the same name

The rest of `out/` is made new each time. Never edit it.

## On a website

Copy `out/apps/embed/app-anatomy.css` and `app-anatomy.js` to the site and load them once. Then put the content of `embed.<language>.html` where the view should be. It works on sites that forbid inline scripts and styles.

`embed_theme` in `settings.json` is `auto`, `light` or `dark`. To match a site's look, set values such as `--as-accent` or `--as-radius` on `.as`.

## Where things are

```
Start/               start with a double click, on macOS, Windows and Linux
app-anatomy.py       start with commands, the one way into the program
settings.json        languages, copyright name, look of the website part
data/                what it knows
src/                 the program
tests/
docs/                the picture in this file
out/                 what it makes
```

| In `data/` | Holds |
|---|---|
| `apps/<app>.json` | What only this app has: native parts, services, own descriptions |
| `scans/<app>.json` | What was read from the package files. Written by `scan` |
| `catalog.txt` | Libraries and families of libraries, one line each, sorted once for all apps |
| `known.json` | Licenses and descriptions found by `lookup` |
| `taxonomy.json` | The fixed groups, colors and marks, and known licenses |

| In `src/` | Does |
|---|---|
| `commands.py`, `ui.py`, `lookup.py`, `saving.py` | The ways to use it: commands, the page to click on, looking up online, saving a page or picture |
| `guard.py` | Refuses to change anything outside `data/apps/`, `data/scans/` and `out/` |
| `readers/` | One small file per kind of package file |
| `shipped.py`, `versions.py`, `coverage.py` | Find shipped fonts, native files and AI models, the app's version, and what was not understood |
| `formats.py` | Reads YAML and similar formats, and recognizes licenses |
| `sorting.py`, `model.py` | Give each library its group and put together what is known about an app |
| `drawing.py` | Turns a picture into a PNG |
| `render.py`, `view/` | The look, the same for every app. `view/look.js` holds light and dark and the previews, `view/ui/` the page to click on |
| `locales/` | All texts, one file per language; `locales/ui/` those of the page to click on |

`.claude/skills/app-anatomy/SKILL.md` is the guide for an AI agent that adds or updates an app.

## Keeping it going

- **An app's folder was moved or renamed:** write the new place into `repo` in `data/apps/<app>.json`, as seen from this folder, then `scan` and `build`. Do not add the app again, or your own details stay with the old entry.
- **Take an app out:** "Edit", then "Remove from list" on the page to click on.
- **Back up:** `data/` and `settings.json` hold everything that was entered or found. `out/` can be made again, except for `out/saved/`.
- **Another language**, such as French: copy `src/locales/en.json` and `src/locales/ui/en.json` to `fr.json` and translate them, add a column `fr` after `de` in every line of `data/catalog.txt`, and add `"fr"` to `languages` in `settings.json`. How a date is written is in `fmt_date` in `src/render.py`. `check` tells what is missing.

## What it can read

| Language | Files | Brought along |
|---|---|---|
| Rust | Cargo.lock | yes |
| JavaScript, TypeScript | npm, pnpm, Yarn, Bun, with all workspaces | yes |
| Android, Kotlin, Java | Gradle with version catalogs, Maven with parents and modules | no |
| Python | pyproject.toml, requirements.txt, setup.cfg, setup.py, Pipfile, uv, Poetry | with a lock file |
| .NET | project files, packages.lock.json | with a lock file |
| Go, Dart/Flutter, Swift | go.mod, pubspec.lock, Package.resolved, Xcode projects | yes, without what needs them |
| PHP, Ruby | composer.lock, Gemfile.lock | yes |
| C, C++ | vcpkg, Conan, CMake, Meson, qmake | no |
| iOS | CocoaPods | yes |
| Servers | Dockerfile, compose files, with their Debian packages | no |
| Any | fonts, DLLs, dylibs, jars and AI models that lie in the project | |

Licenses come from the package files, or from copies on this computer, or from `lookup`. Checked with twelve large public projects (NewPipe, IINA, RustDesk, Paperless-ngx, Joplin, KeePassXC, Immich, Gitea, Jellyfin, Firefly III, Keycloak, Mastodon) on macOS. Conan, Bun and Poetry were not among them.

## Limits

- Parts that nothing in the project names, such as a map service, have to be entered in `data/apps/<app>.json`. Their versions do not update by themselves. If the tool finds a part you already entered, name it there in `packages`, so it does not appear twice.
- Sorting by rule can be wrong. `todo --all` shows those.
- License groups are a help for reading, not legal advice.
- An anonymous page leaves out libraries whose names could give the app away: shipped files, copies from Git addresses, own images, and names with the app's name in them. It can still give an app away if its mix of libraries is unusual.
- It does not look up security holes. `find` answers which apps are affected once you know the library.

Tests: `python3 -m unittest discover tests`

## License

[MIT](LICENSE)
