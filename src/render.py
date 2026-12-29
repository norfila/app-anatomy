"""Draws a view as HTML and as a picture. The look is the same for every app: change it
here and in src/view/, never in a finished file."""
import base64
import datetime
import gzip
import html
import json

from model import HOME, pick

GROUPINGS = ("function", "language", "license")
# what a page can show or leave out; "owner" is the name for the copyright, "grouping" and "theme" are how it starts
SHOW = {"title": True, "summary": True, "version": True, "date": True, "legend": True, "tools": True, "brought": True,
        "copyright": True, "owner": "", "grouping": "function", "theme": "auto"}
PARTS = ("title", "version", "date", "legend", "copyright")  # what a picture can leave out, besides the build tools
# how far a part of a picture is below the one before it; src/view/look.js uses this too
GAPS = {"title": {"": 48}, "about": {"": 40, "title": 24}, "legend": {"": 40, "title": 32, "about": 30}, "rows": {"": 20, "title": 26, "about": 22, "legend": 18}}
# "copyleft": a C turned around in a circle, in a box of 14 by 14
MARK = "M7 .9A6.1 6.1 0 1 1 7 13.1A6.1 6.1 0 1 1 7 .9ZM4.6 5.1A3 3 0 1 1 4.6 8.9"


def wanted(given):
    """SHOW with the choices of a person; what makes no sense is not taken over."""
    show = dict(SHOW)
    for key, value in given.items():
        if key == "owner" and isinstance(value, str):
            show[key] = value.strip()[:80]
        elif key == "grouping" and value in GROUPINGS or key == "theme" and value in ("auto", "light", "dark"):
            show[key] = value
        elif isinstance(SHOW.get(key), bool) and isinstance(value, bool):
            show[key] = value
    return show


def esc(value):
    return html.escape(str(value), quote=True)


def fmt_date(iso, lang):
    d = datetime.date.fromisoformat(iso)
    if lang == "de":
        return f"{d.day}.{d.month}.{d.year}"
    return f"{d.day} {['January','February','March','April','May','June','July','August','September','October','November','December'][d.month - 1]} {d.year}"


def group_of(component, grouping):
    return component["license_group" if grouping == "license" else grouping]


def groups(view, taxonomy, text, grouping, build=True):
    """[(key, label, components)]; "goes online" is always shown, also when it is empty."""
    names = {"function": "functions", "language": "languages", "license": "licenses"}[grouping]
    result = []
    for key in taxonomy[names]:
        found = [c for c in view["components"] if group_of(c, grouping) == key and (build or c["function"] != "build")]
        if found or (grouping == "function" and key == "online" and view["offline"] is not False):
            result.append((key, text[names][key], found))
    return result


# ---------------------------------------------------------------- HTML

def shape(taxonomy, language):
    return (f'<svg class="as-shape as-{esc(language)}" viewBox="-0.5 -0.5 11 11" aria-hidden="true">'
            f'<path fill-rule="evenodd" d="{taxonomy["languages"][language]["shape"]}"/></svg>')


def mark(text):
    return f'<svg class="as-mark" viewBox="0 0 14 14" role="img" aria-label="{esc(text["copyleft_mark"])}"><path d="{MARK}"/></svg>'


def system_text(systems, text):
    return ", ".join(text["system_names"][s] for s in systems) if systems else text["all_systems"]


def version_text(use, text, lang):
    if use["variants"]:
        return "<br>".join(f'{esc(text["system_names"][v["system"]])}: {esc(pick(v["version"], lang))}' for v in use["variants"])
    if len(use["packages"]) > 1:
        return "<br>".join(f'{esc(p["name"])} {esc(p["version"])}' for p in use["packages"])
    return esc(", ".join(pick(v, lang) for v in use["versions"]) or text["no_version"])


def license_html(use, text, lang):
    if use["variants"] and any("license" in v for v in use["variants"]):
        return "<br>".join(f'{esc(text["system_names"][v["system"]])}: {esc(pick(v.get("license", ""), lang))}' for v in use["variants"])
    return esc("; ".join(pick(l, lang) for l in use["license"]) or text["licenses"]["unclear"])


def part_text(part, text):
    return text["main_part"] if part == "." else part


def gap_list(view, text):
    """What the readers did not understand; an incomplete page has to say so."""
    if not view["gaps"]:
        return ""
    lines = "".join(f'<li>{esc(text["gaps"][g["kind"]].format(**g))}</li>' for g in view["gaps"])
    return f'<details class="as-gaps"><summary>{esc(text["gaps_title"].format(count=len(view["gaps"])))}</summary><ul>{lines}</ul></details>'


def detail(component, view, text, lang):
    many = view["app"] is None
    parts = []
    for use in component["uses"]:
        rows = [("version", version_text(use, text, lang)), ("used_for", esc(pick(use["use"], lang) or "–")),
                ("license", f'{license_html(use, text, lang)} <span class="as-soft">({esc(text["licenses"][use["license_group"]])})</span>'),
                ("systems", esc(system_text(use["systems"], text)))]
        if not many:
            rows.append(("written_in", esc(text["languages"][component["language"]])))
            if use["parts"]:
                rows.append(("part", esc(", ".join(part_text(p, text) for p in use["parts"]))))
            rows.append(("known_from", esc(text["by_hand" if use["by_hand"] else "by_rule" if use["by_rule"] else "from_package"])))
        if use["note"]:
            rows.append(("more", esc(pick(use["note"], lang))))
        head = f'<p class="as-use-app">{esc(use["app"])}</p>' if many else ""
        parts.append(f'<div class="as-use">{head}<dl>' + "".join(f"<div><dt>{esc(text[k])}</dt><dd>{v}</dd></div>" for k, v in rows) + "</dl></div>")
    link = f'<a href="{esc(component["url"])}" rel="noopener noreferrer">{esc(text["project_page"])}</a>' if component["url"] else ""
    return f'<div class="as-detail" hidden><p class="as-detail-name">{esc(component["name"])} {link}</p>{"".join(parts)}</div>'


def search_text(component, lang):
    words = [component["name"]]
    for use in component["uses"]:
        words += [pick(v, lang) for v in use["versions"]] + [p["name"] for p in use["packages"]]
    return " ".join(dict.fromkeys(words)).lower()


def item(component, view, taxonomy, text, lang):
    count = len(component["uses"])
    extra = f'<span class="as-count">{esc(text["in_apps"].format(count=count))}</span>' if view["app"] is None and count > 1 else ""
    sign = mark(text) if component["license_group"] == "copyleft" else ""
    return (f'<li class="as-item" data-function="{esc(component["function"])}" data-language="{esc(component["language"])}" '
            f'data-license="{esc(component["license_group"])}" data-parts="{esc("|".join(component["uses"][0]["parts"]) if view["app"] else "")}" data-search="{esc(search_text(component, lang))}">'
            f'<button type="button" class="as-chip" aria-expanded="false">{shape(taxonomy, component["language"])}'
            f'<span>{esc(component["name"])}</span>{sign}{extra}</button>{detail(component, view, text, lang)}</li>')


def indirect(view, text):
    if not view["indirect"]:
        return "" if view["complete"] else f'<p class="as-note">{esc(text["indirect_unknown"])}</p>'
    many = view["app"] is None
    heads = [text["name"], text["version"], text["license"]] + ([text["app"]] if many else []) + [text["via"]]
    rows = []
    for p in sorted(view["indirect"], key=lambda p: (p["name"].lower(), p["version"], p["app"] or "")):
        via = ", ".join(p["via"][:3]) + (" " + text["and_more"].format(count=len(p["via"]) - 3) if len(p["via"]) > 3 else "")
        cells = [p["name"], p["version"], p["license"] or text["licenses"]["unclear"]] + ([p["app"]] if many else []) + [via]
        rows.append(f'<tr data-search="{esc((p["name"] + " " + p["version"]).lower())}">' + "".join(f"<td>{esc(c)}</td>" for c in cells) + "</tr>")
    unknown = "" if view["complete"] else " " + text["indirect_unknown"]
    return (f'<details class="as-indirect"><summary>{esc(text["indirect"].format(count=len(rows)))}</summary>'
            f'<p class="as-note">{esc(text["indirect_note"] + unknown)}</p><div class="as-table"><table><thead><tr>'
            + "".join(f'<th scope="col">{esc(h)}</th>' for h in heads) + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>')


def app_table(view, text):
    show = view.get("show", SHOW)
    heads = [text["app"], text["version"], text["components"], text["brought_along"], text["copyleft_count"], text["unclear_count"], text["goes_online"], text["as_of"].format(date="").strip()]
    chosen = [True, show["version"], True, show["brought"], True, True, True, show["date"]]
    only = lambda cells: [c for c, on in zip(cells, chosen) if on]
    rows = []
    for a in view["apps"]:
        parts = [c for c in a["components"] if c["function"] != "build"]
        count = lambda group: sum(c["license_group"] == group for c in parts)
        cells = [f'<a href="{esc(a["id"])}/index.html">{esc(a["name"])}</a>', esc(a["version"] or "–"), len(parts),
                 len(a["indirect"]) if a["complete"] or a["indirect"] else "–", count("copyleft"), count("unclear"),
                 esc(text["no" if a["offline"] else "yes" if a["offline"] is False else "not_checked"]), esc(a["as_of"])]
        rows.append("<tr>" + "".join(f"<td>{c}</td>" for c in only(cells)) + "</tr>")
    return (f'<div class="as-table as-apps"><table><thead><tr>' + "".join(f'<th scope="col">{esc(h)}</th>' for h in only(heads))
            + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def block(view, taxonomy, text, lang, theme, level=2):
    """The part that is the same on a page of its own and inside a website."""
    show = view.get("show", SHOW)
    config = {"level": level, "start": show["grouping"], "more": text["show_all"], "offline": text["offline"] if view["offline"] else text["not_checked"],
              "groups": {g: [[k, label] for k, label, _ in groups(view, taxonomy, text, g)] for g in GROUPINGS}}
    buttons = "".join(f'<button type="button" data-group="{g}" aria-pressed="{"true" if g == "function" else "false"}">{esc(text["by_" + g])}</button>'
                      for g in GROUPINGS)
    used = [l for l in taxonomy["languages"] if any(c["language"] == l for c in view["components"])]
    legend = "".join(f'<li data-language="{esc(l)}">{shape(taxonomy, l)}{esc(text["languages"][l])}</li>' for l in used)
    if any(c["license_group"] == "copyleft" for c in view["components"]):
        legend += f'<li>{mark(text)}{esc(text["copyleft_mark"])}</li>'
    legend = f'<ul class="as-legend">{legend}</ul>' if show["legend"] else '<div class="as-gap"></div>'
    rows = []
    for key, label, found in groups(view, taxonomy, text, "function"):
        inner = "".join(item(c, view, taxonomy, text, lang) for c in found)
        empty = "" if found else f'<p class="as-none">{esc(text["offline" if view["offline"] else "not_checked"])}</p>'
        rows.append(f'<section class="as-row" data-key="{key}"><h{level} class="as-label">{esc(label)}</h{level}><div><ul class="as-items">{inner}</ul>{empty}</div></section>')
    has_build = any(c["function"] == "build" for c in view["components"])
    build = f'<label class="as-check"><input type="checkbox" class="as-build"><span>{esc(text["show_build"])}</span></label>' if has_build else ""
    part = ""
    if view["parts"]:
        options = "".join(f'<option value="{esc(p)}">{esc(part_text(p, text))}</option>' for p in view["parts"])
        part = f'<label class="as-part"><span>{esc(text["part"])}</span><select><option value="">{esc(text["all_parts"])}</option>{options}</select></label>'
    return (f'<div class="as" lang="{lang}" data-theme="{esc(theme)}" data-config="{esc(json.dumps(config, ensure_ascii=False))}">'
            f'<div class="as-bar"><div class="as-switch" role="group" aria-label="{esc(text["group_by"])}">{buttons}</div>{part}{build}'
            f'<input type="search" class="as-search" placeholder="{esc(text["search"])}" aria-label="{esc(text["search"])}"></div>'
            f'{legend}<div class="as-rows">{"".join(rows)}</div>'
            f'<p class="as-empty" aria-live="polite" data-text="{esc(text["no_match"])}"></p>{indirect(view, text)}{gap_list(view, text)}</div>')


def title(view, text):
    return text["title"].format(app=view["title_app"]) if view["title_app"] else text["overview_title"]


def look_texts(text):
    """What src/view/look.js says when it shows a picture before it is saved."""
    return {**text["look"], "gaps": GAPS, **{k: text[k] for k in ("group_by", "show_build", "save_image", *("by_" + g for g in GROUPINGS))}}


def page(view, taxonomy, texts, images):
    css = (HOME / "src/view/app-anatomy.css").read_text(encoding="utf-8") + colors(taxonomy) + (HOME / "src/view/page.css").read_text(encoding="utf-8")
    script = (HOME / "src/view/app-anatomy.js").read_text(encoding="utf-8") + (HOME / "src/view/look.js").read_text(encoding="utf-8") + (HOME / "src/view/page.js").read_text(encoding="utf-8")
    show, mains = view.get("show", SHOW), []
    owner = f'<footer data-owner="{esc(show["owner"])}">© {datetime.date.today().year} {esc(show["owner"])}</footer>' if show["copyright"] and show["owner"] else ""
    for i, (lang, text) in enumerate(texts.items()):
        options = "".join(f'<option value="{l}"{" selected" if l == lang else ""}>{esc(t["language_name"])}</option>' for l, t in texts.items())
        chooser = f'<label class="as-language"><span class="as-hidden">{esc(text["display_language"])}</span><select>{options}</select></label>' if len(texts) > 1 else ""
        look = f'<div class="as-theme" role="group" aria-label="{esc(text["look"]["theme"])}">' + "".join(
            f'<button type="button" data-theme-choice="{t}" aria-label="{esc(text["look"][t])}" title="{esc(text["look"][t])}"></button>' for t in ("light", "dark")) + "</div>"
        app = view["app"]
        about = "".join(f"<span>{esc(fact)}</span>" for fact in filter(None, [app and pick(app["summary"], lang), app and app["version"] and f'{text["version"]} {app["version"]}',
                                         show["date"] and text["as_of"].format(date=fmt_date(view["as_of"], lang))]))
        heading = f'<h1{"" if show["title"] else """ class="as-hidden" """.rstrip()}>{esc(title(view, text))}</h1>' + (f'<p class="as-facts"><span>{about}</span></p>' if about else "")
        mains.append(f'<main lang="{lang}"{" hidden" if i else ""} data-title="{esc(title(view, text))}" data-look="{esc(json.dumps(look_texts(text), ensure_ascii=False))}"><header><div>{heading}</div>'
                     f'<div class="as-tools">{look}{chooser}<button type="button" class="as-save">{esc(text["save_image"])}</button></div></header>'
                     f'{"" if app else app_table(view, text)}{block(view, taxonomy, text, lang, show["theme"])}{owner}</main>')
    first = next(iter(texts.values()))
    # packed, since the pictures of a large app would otherwise be most of the page
    pictures = base64.b64encode(gzip.compress(json.dumps(images, ensure_ascii=False).encode("utf-8"), mtime=0)).decode()
    return ('<!doctype html>\n<html lang="' + next(iter(texts)) + f'" data-theme="{show["theme"]}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; img-src data: blob:">'
            f'<meta name="color-scheme" content="light dark"><title>{esc(title(view, first))}</title><style>{css}</style></head><body>{"".join(mains)}'
            f'<script type="application/gzip" id="as-images" data-name="{esc(images.get("name", ""))}">{pictures}</script><script>{script}</script></body></html>\n')


def colors(taxonomy):
    """The marks' colors, from data/taxonomy.json, in both looks."""
    def rules(mode, scope):
        return "".join(f'{scope} .as-{l} path{{fill:{v[mode]}}}' for l, v in taxonomy["languages"].items())
    return ("\n" + rules("light", ".as") + "\n@media (prefers-color-scheme:dark){" + rules("dark", '.as[data-theme="auto"]') + "}\n"
            + rules("dark", '.as[data-theme="dark"]') + "\n")


# ---------------------------------------------------------------- picture (SVG)

NARROW, WIDE = set("iljI.,:;'|!()[]/ tfr-"), set("mwMW@%—")


def width(text, size):
    """Close enough for Helvetica and Arial, slightly generous."""
    return sum(.31 if c in NARROW else .9 if c in WIDE else .7 if c.isupper() else .565 for c in text) * size


INK = {"light": {"bg": "#ffffff", "text": "#191919", "soft": "#666666", "line": "#e4e4e4", "edge": "#c9c9c9"},
       "dark": {"bg": "#0a0a0a", "text": "#ededed", "soft": "#a0a0a0", "line": "#262626", "edge": "#3f3f3f"}}


def short_version(component, view, lang):
    if view["app"] is None:
        return f"×{len(component['uses'])}" if len(component["uses"]) > 1 else ""
    values = list(dict.fromkeys(pick(v, lang) for v in component["versions"]))
    text = " / ".join(values[:2]) + (" …" if len(values) > 2 else "")
    return text if len(text) < 34 else text[:32] + "…"


def picture(view, taxonomy, text, lang, grouping, theme, build=False, parts=None, owner=""):
    """parts: {part: bool} for a finished picture. Without it all are there and marked, so that look.js can leave some out."""
    ink, out, wide, left, label_width = INK[theme], [], 1000, 32, 190
    y, before, chosen = 0, "", parts or dict.fromkeys(PARTS, True) | {"copyright": False}

    def write(x, y, words, size=14, color="text", weight=400):
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{ink[color]}">{esc(words)}</text>')

    def draw_shape(x, y, language, size=10):
        s = taxonomy["languages"][language]
        out.append(f'<path transform="translate({x:.1f} {y:.1f}) scale({size / 10})" fill="{s[theme]}" fill-rule="evenodd" d="{s["shape"]}"/>')

    def draw_mark(x, y):
        out.append(f'<path transform="translate({x:.1f} {y:.1f})" fill="none" stroke="{ink["text"]}" stroke-width="1.3" d="{MARK}"/>')

    def begin(name, **more):
        """src/view/look.js can leave this part out and move up what follows; "at" is where it stands."""
        nonlocal y, before
        y += GAPS[name][before]
        before = name
        out.append(f'</g><g data-part="{name}" data-at="{y}"' + "".join(f' data-{k}="{esc(v)}"' for k, v in more.items()) + ">")

    if chosen["title"]:
        begin("title")
        write(left, y, title(view, text), 24, weight=600)
    app = view["app"]
    version = f'{text["version"]} {app["version"]}' if chosen["version"] and app and app["version"] else ""
    date = text["as_of"].format(date=fmt_date(view["as_of"], lang)) if chosen["date"] and view.get("show", SHOW)["date"] else ""
    if version or date or not parts:
        begin("about", version=version, date=date)
        write(left, y, " · ".join(filter(None, [version, date])), 13, "soft")
    shown = [c for c in view["components"] if build or c["function"] != "build"]
    if chosen["legend"]:
        begin("legend")
        x = left
        for language in taxonomy["languages"]:
            if any(c["language"] == language for c in shown):
                name = text["languages"][language]
                draw_shape(x, y - 9, language)
                write(x + 16, y, name, 13, "soft")
                x += 40 + width(name, 13)
        if any(c["license_group"] == "copyleft" for c in shown):
            draw_mark(x, y - 11)
            write(x + 20, y, text["copyleft_mark"], 13, "soft")
    line_above = bool(before)
    begin("rows")
    for key, label, found in groups(view, taxonomy, text, grouping, build):
        if line_above:
            out.append(f'<path d="M{left} {y}H{wide - left}" stroke="{ink["line"]}"/>')
        line_above = True
        y += 12
        words, line, lines = label.split(), "", []
        for word in words:
            if line and width(line + " " + word, 14) > label_width - 20:
                lines.append(line)
                line = word
            else:
                line = (line + " " + word).strip()
        for n, part in enumerate(lines + [line]):
            write(left, y + 20 + n * 18, part, 14, weight=600)
        x, start = left + label_width, y
        if not found:
            write(x, y + 20, text["offline" if view["offline"] else "not_checked"], 14, "soft")
        for c in found:
            version = short_version(c, view, lang)
            mark_width = 20 if c["license_group"] == "copyleft" else 0
            name_width = width(c["name"], 14)
            w = 28 + name_width + (8 + width(version, 12) if version else 0) + mark_width + 10
            if x + w > wide - left and x > left + label_width:
                x, y = left + label_width, y + 38
            out.append(f'<rect x="{x + .5:.1f}" y="{y + .5:.1f}" width="{w:.1f}" height="29" rx="4" fill="none" stroke="{ink["edge"]}"/>')
            draw_shape(x + 10, y + 10, c["language"])
            write(x + 27, y + 20, c["name"])
            at = x + 27 + name_width + 7
            if version:
                write(at, y + 20, version, 12, "soft")
                at += width(version, 12) + 7
            if mark_width:
                draw_mark(at, y + 8)
            x += w + 8
        y = max(y + 42, start + 42 + len(lines) * 18)
    if chosen["copyright"] and owner:
        write(left, y + 18, f"© {datetime.date.today().year} {owner}", 12, "soft")
        y += 28
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{wide}" height="{y + 12:.0f}" viewBox="0 0 {wide} {y + 12:.0f}" '
            f'font-family="Helvetica, Arial, sans-serif" role="img" aria-label="{esc(title(view, text))}" data-soft="{ink["soft"]}"><rect width="{wide}" height="{y + 12:.0f}" fill="{ink["bg"]}"/><g>'
            + "".join(out) + "</g></svg>")
