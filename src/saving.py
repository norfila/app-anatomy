"""Saves an app's page or picture as a file, with the same choices as the page to click on:

    python3 app-anatomy.py save my-app --as html
    python3 app-anatomy.py save my-app --as png --group license --theme dark --lang de
    python3 app-anatomy.py save my-app --as png --without version date --with tools
    python3 app-anatomy.py save --as html          all apps together, as a zip file

The file goes to out/saved/ and replaces one of the same name."""
import argparse
import io
import sys
import zipfile

import commands  # first, since it calls guard.install()
import drawing
import guard
import render
from model import HOME, DataError, load

SAVED = HOME / "out/saved"
# field: (is it in a picture too?, what it does)
FIELDS = {
    "title": (True, 'the heading, "What My App is made of". Leave it out where the text around it says so already'),
    "summary": (False, "the app's short description under the heading"),
    "version": (True, "the app's version. Leave it out if the file should not look old after the next release"),
    "date": (True, "the day the libraries were read. Keep it where people need to know how current it is"),
    "legend": (True, "what the colored marks mean. Without it they cannot be understood"),
    "tools": (True, "what only builds and tests the app and is not in it. Interesting for developers, rarely for users"),
    "brought": (False, "the long list of libraries that others bring along. For a complete record, such as for licenses"),
    "copyright": (True, 'a line such as "© 2026 Name" at the end, with the name from settings.json or --owner'),
}


def save(args):
    is_page, settings = args.kind == "html", load("settings.json")
    app_id = commands.chosen([args.app])[0] if args.app else ""
    usable = [f for f, (in_picture, _) in FIELDS.items() if is_page or in_picture]
    odd = [f for f in args.with_ + args.without if f not in usable]
    if odd:
        raise DataError(f'A picture has no "{odd[0]}". It can have: {", ".join(usable)}')
    both = set(args.with_) & set(args.without)
    if both:
        raise DataError(f'"{min(both)}" is in --with and in --without.')
    if is_page and args.lang:
        raise DataError("--lang is only for a picture. A page holds all languages and starts with the reader's.")
    if not is_page and args.theme == "auto":
        raise DataError("A picture is either light or dark, it cannot follow the system.")
    show = {f: f in usable for f in FIELDS} | {"tools": is_page, "copyright": not args.anonymous}
    show |= {f: True for f in args.with_} | {f: False for f in args.without}
    owner = args.owner if args.owner is not None else settings.get("copyright", "")
    theme, lang = args.theme or ("auto" if is_page else "light"), args.lang or settings["languages"][0]
    show = render.wanted({**show, "owner": owner, "grouping": args.group, "theme": theme})
    show["copyright"] = show["copyright"] and bool(show["owner"])

    made = commands.prepare(args.anonymous, show)
    # the person names the app as they know it, also when its name is to be hidden
    name = next(a["id"] for a, real in zip(made.apps, made.real) if real["id"] == app_id) if app_id else ""
    view = next(v for folder, _, v in made.views if folder == (name and name + "/"))
    SAVED.mkdir(parents=True, exist_ok=True)
    size = ""
    if is_page:
        pages = {p: t for p, t in commands.content(args.anonymous, show, name if name else None)[2].items() if p.endswith("index.html")}
        target = SAVED / (f"{name}.html" if name else "app-anatomy.zip")
        if name:
            target.write_text(pages[f"{name}/index.html"], encoding="utf-8", newline="\n")
        else:
            target.write_bytes(packed(pages))
    else:
        parts = {p: show[p] for p in render.PARTS}
        svg = render.picture(view, made.taxonomy, made.texts[lang], lang, args.group, theme, show["tools"], parts, show["owner"])
        if args.anonymous:
            commands.refuse_names({"the picture": svg}, made.real)
        target = SAVED / f'{name or "overview"}-{lang}-{args.group}-{theme}.{args.kind}'
        if args.kind == "png":
            data, wide, high = drawing.png(svg)
            target.write_bytes(data)
            size = f" ({wide} x {high} pixels)"
        else:
            target.write_text(svg, encoding="utf-8", newline="\n")
    # what this app does not have is not there either, whatever was chosen
    has = {"summary": view["app"] and any(view["app"]["summary"].values()), "version": view["app"] and view["app"]["version"], "brought": view["indirect"],
           "tools": any(c["function"] == "build" for c in view["components"])}
    print(f"Saved {target}{size}")
    print("It shows: " + ", ".join(f for f in usable if show[f] and has.get(f, True)))
    for words, names in (("Left out", [f for f in usable if not show[f]]), ("Not there to show", [f for f in usable if show[f] and not has.get(f, True)])):
        if names:
            print(f"{words}: {', '.join(names)}")
    if args.anonymous and show["copyright"]:
        print("Careful: the name in the copyright tells whose app this is.")
    return 0


def packed(pages):
    """All pages with the overview as a zip file."""
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, page in sorted(pages.items(), key=lambda p: ("/" in p[0], p[0])):
            archive.writestr("app-anatomy/" + path, page)
    return file.getvalue()


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    fields = "\n".join(f"  {f:<10} {about}{'' if in_picture else ' (HTML only)'}" for f, (in_picture, about) in FIELDS.items())
    parser = argparse.ArgumentParser(prog="app-anatomy.py save", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, epilog=(
        f"fields for --with and --without:\n{fields}\n\nWithout a choice, a page shows all of them and a picture all but the build tools.\n"
        "With --anonymous the copyright is off too, since it tells whose app it is."))
    parser.add_argument("app", nargs="?", help="the app's short name; without it, all apps together")
    parser.add_argument("--as", dest="kind", choices=("html", "png", "svg"), required=True,
                        help="html: a page to click through and search, one file. png: a picture for a README, chat or slides. svg: the same, sharp at any size, not accepted everywhere")
    parser.add_argument("--group", choices=render.GROUPINGS, default="function", help="function: what each library is for (best for most readers). language: what the app is written in. license: what it is allowed to do")
    parser.add_argument("--theme", choices=("auto", "light", "dark"), help="a page is auto unless chosen and follows the reader's system. A picture is light; take the color of the place it goes to")
    parser.add_argument("--lang", choices=load("settings.json")["languages"], help="language of a picture. A page holds all of them")
    parser.add_argument("--with", dest="with_", nargs="+", choices=FIELDS, default=[], metavar="FIELD", help="show these fields as well")
    parser.add_argument("--without", nargs="+", choices=FIELDS, default=[], metavar="FIELD", help="leave these fields out; they are not in the file at all (only the browser's tab still names the app)")
    parser.add_argument("--owner", metavar="NAME", help="another name for the copyright")
    parser.add_argument("--anonymous", action="store_true", help='"App A" instead of the app\'s name')
    try:
        return save(parser.parse_args())
    except (DataError, guard.Refused) as error:
        print(error, file=sys.stderr)
        return 2
