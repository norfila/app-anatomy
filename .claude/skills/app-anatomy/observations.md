# Observations: app-anatomy

Notes on what happened, not instructions. The rule "Improving rules and skills" says how this file works.

## Open

## Worked in

- 2026-12-28: The guide had the AI sort every library by hand and named `catalog.json`. Now the scripts sort first, the AI only does the rest, and the file is `catalog.txt`.
- 2026-12-28: The files were moved into `data/` and `src/`, and the guide still named the old places and `lookup.py`. Paths and the lookup command corrected.
- 2026-12-28: The guide did not say how an agent saves a page or picture, or what the fields are for. Added the section "Save a page or picture for the user" and the command `save`.
- 2026-12-29: The section on saving allowed a file in an app's folder if the user names it, against "the apps are only read". Now never. Also added: the fields `language` and `license_group`, and what to do when an app was moved.
