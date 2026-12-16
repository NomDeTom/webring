#!/usr/bin/env python3
"""Build the static webring site from the member files in _sites/."""

import argparse
import datetime
import html
import json
import os
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SITES_DIR = ROOT / "_sites"
TEMPLATES_DIR = ROOT / "_templates"
DEFAULT_OUTPUT = ROOT / "_site"
DEFAULT_URL = "http://localhost:8000"

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

REQUIRED_FIELDS = ("url", "title", "joined")
OPTIONAL_FIELDS = ("rss", "button", "lang")
ALLOWED_FIELDS = set(REQUIRED_FIELDS) | set(OPTIONAL_FIELDS)
URL_FIELDS = ("url", "rss", "button")

STATIC_FILES = (
    "404.html",
)
STATIC_DIRS = ("links",)


class SiteError(Exception):
    pass


def escape(value):
    return html.escape(str(value), quote=True)


def normalise_joined(value):
    if isinstance(value, datetime.datetime):
        raise SiteError("joined must be a YYYY-MM-DD date, not a timestamp")
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, str) and DATE_RE.fullmatch(value.strip()):
        try:
            return datetime.date.fromisoformat(value.strip()).isoformat()
        except ValueError:
            pass
    raise SiteError("joined must be a valid YYYY-MM-DD date")


def validate_url(field, value):
    if not isinstance(value, str) or not value.strip():
        raise SiteError("%s must be a non-empty http(s) URL" % field)
    value = value.strip()
    if any(character.isspace() for character in value):
        raise SiteError("%s must not contain whitespace" % field)
    parts = urllib.parse.urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise SiteError("%s must be a valid http(s) URL" % field)
    return value


def url_key(value):
    parts = urllib.parse.urlsplit(value)
    return (
        parts.scheme.lower(),
        parts.netloc.lower(),
        parts.path.rstrip("/"),
        parts.query,
        parts.fragment,
    )


def parse_member_file(path):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise SiteError("file must start with a YAML front matter block")
    try:
        closing = next(
            index for index in range(1, len(lines)) if lines[index].strip() == "---"
        )
    except StopIteration:
        raise SiteError("front matter block is missing its closing ---")
    body = "\n".join(lines[closing + 1 :]).strip()
    if body:
        raise SiteError("member files must contain front matter only")

    slug = path.stem
    if not SLUG_RE.fullmatch(slug):
        raise SiteError(
            "filename %s must be a slug matching [a-z0-9][a-z0-9-]*.md" % path.name
        )

    try:
        data = yaml.safe_load("\n".join(lines[1:closing]))
    except (yaml.YAMLError, ValueError) as error:
        raise SiteError("invalid YAML front matter: %s" % error)
    if not isinstance(data, dict):
        raise SiteError("front matter must be a YAML mapping")

    unknown = sorted(str(key) for key in set(data) - ALLOWED_FIELDS)
    if unknown:
        raise SiteError("unknown front matter field(s): %s" % ", ".join(unknown))

    for field in REQUIRED_FIELDS:
        if field not in data or data[field] is None:
            raise SiteError("missing required field: %s" % field)

    site = {"slug": slug}
    for field in URL_FIELDS:
        if field in data:
            site[field] = validate_url(field, data[field])
        elif field != "url":
            continue

    title = data["title"]
    if not isinstance(title, str) or not title.strip():
        raise SiteError("title must be a non-empty string")
    site["title"] = title.strip()

    if "lang" in data:
        lang = data["lang"]
        if not isinstance(lang, str) or not lang.strip():
            raise SiteError("lang must be a non-empty space-separated string")
        site["lang"] = " ".join(lang.split())

    site["joined"] = normalise_joined(data["joined"])
    return site


def load_sites(sites_dir=SITES_DIR):
    if not sites_dir.is_dir():
        raise SiteError("missing member directory: %s" % sites_dir)
    errors = []
    sites = []
    for path in sorted(sites_dir.iterdir()):
        if path.name.startswith("."):
            continue
        if not path.is_file() or path.suffix != ".md":
            errors.append("%s: member files must be <slug>.md" % path.name)
            continue
        try:
            sites.append(parse_member_file(path))
        except SiteError as error:
            errors.append("%s: %s" % (path.name, error))

    if not sites and not errors:
        errors.append("%s: no member files found" % sites_dir.name)

    seen_urls = {}
    for site in sites:
        key = url_key(site["url"])
        if key in seen_urls:
            errors.append(
                "%s.md: duplicate url also used by %s.md"
                % (site["slug"], seen_urls[key])
            )
        else:
            seen_urls[key] = site["slug"]

    if errors:
        raise SiteError("\n".join(errors))

    sites.sort(key=lambda site: (site["joined"], site["slug"]))
    count = len(sites)
    for index, site in enumerate(sites):
        site["prev"] = sites[(index - 1) % count]["slug"]
        site["next"] = sites[(index + 1) % count]["slug"]
    return sites


def render_index(sites, template):
    entries = []
    for site in sites:
        attributes = 'id="%s"' % escape(site["slug"])
        if "lang" in site:
            attributes += ' data-lang="%s"' % escape(site["lang"])
        lines = ["\t\t\t<li %s>" % attributes]
        lines.append(
            '\t\t\t\t<a href="%s">%s</a>'
            % (escape(site["url"]), escape(site["title"]))
        )
        if "rss" in site:
            lines.append(
                '\t\t\t\t<a href="%s" class="rss">rss</a>' % escape(site["rss"])
            )
        if "button" in site:
            lines.append(
                '\t\t\t\t<img loading="lazy" src="%s" alt="%s" width="88" height="31">'
                % (escape(site["button"]), escape(site["title"]))
            )
        lines.append("\t\t\t</li>")
        entries.append("\n".join(lines))
    # Never more columns than members, so a short ring stays centred.
    return (
        template.replace("<!-- MEMBERS -->", "\n".join(entries))
        .replace("{{COLUMNS}}", str(max(1, min(4, len(sites)))))
        .replace("{{COLUMNS_NARROW}}", str(max(1, min(2, len(sites)))))
    )


def render_opml(sites):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<opml version="2.0">',
        "  <head>",
        "    <title>webring.opml</title>",
        "  </head>",
        "  <body>",
    ]
    for site in sites:
        if "rss" not in site:
            continue
        lines.append(
            '    <outline type="rss" text="%s" title="%s" description="" '
            'version="RSS" htmlUrl="%s" xmlUrl="%s"/>'
            % (
                escape(site["title"]),
                escape(site["title"]),
                escape(site["url"]),
                escape(site["rss"]),
            )
        )
    lines.extend(["  </body>", "</opml>"])
    return "\n".join(lines) + "\n"


def render_sites_json(sites):
    records = []
    for site in sites:
        record = {
            "slug": site["slug"],
            "title": site["title"],
            "url": site["url"],
            "joined": site["joined"],
            "prev": site["prev"],
            "next": site["next"],
        }
        for field in OPTIONAL_FIELDS:
            if field in site:
                record[field] = site[field]
        records.append(record)
    return json.dumps(records, indent=2, ensure_ascii=False) + "\n"


def render_redirect(target):
    url = escape(target["url"])
    title = escape(target["title"])
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '\t<meta charset="utf-8">\n'
        "\t<title>%s</title>\n"
        '\t<meta http-equiv="refresh" content="0; url=%s">\n'
        "</head>\n"
        "<body>\n"
        '\t<p>Redirecting to <a href="%s">%s</a>…</p>\n'
        "</body>\n"
        "</html>\n"
    ) % (title, url, url, title)


def render_member_list(sites):
    return "\n".join(
        '\t\t\t<li><a href="%s">%s</a></li>'
        % (escape(site["url"]), escape(site["title"]))
        for site in sites
    )


JOIN_START = "<!-- join:start -->"
JOIN_END = "<!-- join:end -->"
SOURCE_ONLY_RE = re.compile(r"<!-- source:start -->.*?<!-- source:end -->\n?", re.S)
INLINE_RE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|<(https?://[^>\s]+)>")


def readme_for_output(readme, ring_url):
    """The README as published: placeholders filled, source-only notes removed."""
    return SOURCE_ONLY_RE.sub("", readme).replace("<RING_URL>", ring_url)


def render_inline(text):
    parts = []
    pos = 0
    for match in INLINE_RE.finditer(text):
        parts.append(escape(text[pos : match.start()]))
        code, bold, label, href, auto = match.groups()
        if code is not None:
            parts.append("<code>%s</code>" % escape(code))
        elif bold is not None:
            parts.append("<strong>%s</strong>" % render_inline(bold))
        elif label is not None:
            parts.append('<a href="%s">%s</a>' % (escape(href), render_inline(label)))
        else:
            parts.append('<a href="%s">%s</a>' % (escape(auto), escape(auto)))
        pos = match.end()
    parts.append(escape(text[pos:]))
    return "".join(parts)


def render_markdown(text):
    """Render the small Markdown subset the README's join sections use."""
    out = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("<!--"):
            i += 1
        elif line.startswith("```"):
            code = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>%s</code></pre>" % escape("\n".join(code)))
        elif line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            title = line[level:].strip()
            anchor = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            out.append('<h%d id="%s">%s</h%d>' % (level, anchor, render_inline(title), level))
            i += 1
        elif line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append("<li>%s</li>" % render_inline(lines[i][2:].strip()))
                i += 1
            out.append("<ul>\n%s\n</ul>" % "\n".join(items))
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "```", "- ", "<!--")):
                para.append(lines[i].strip())
                i += 1
            out.append("<p>%s</p>" % render_inline(" ".join(para)))
    return "\n".join(out)


def render_join(readme, template):
    start = readme.index(JOIN_START) + len(JOIN_START)
    end = readme.index(JOIN_END)
    return template.replace("<!-- README -->", render_markdown(readme[start:end]))


def build(output, ring_url):
    sites = load_sites()
    if output.resolve() == ROOT or output.resolve() in ROOT.parents:
        raise SiteError("refusing to use %s as the output directory" % output)
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    templates = {
        name: (TEMPLATES_DIR / name).read_text(encoding="utf-8")
        for name in ("index.html", "random.html", "join.html", "embed.html")
    }

    (output / "index.html").write_text(
        render_index(sites, templates["index.html"]), encoding="utf-8"
    )
    (output / "webring.opml").write_text(render_opml(sites), encoding="utf-8")
    (output / "sites.json").write_text(render_sites_json(sites), encoding="utf-8")
    (output / "404.html").write_text(
        (ROOT / "404.html").read_text(encoding="utf-8"), encoding="utf-8"
    )

    by_slug = {site["slug"]: site for site in sites}
    for site in sites:
        for direction in ("prev", "next"):
            target = by_slug[site[direction]]
            page_dir = output / site["slug"] / direction
            page_dir.mkdir(parents=True, exist_ok=True)
            (page_dir / "index.html").write_text(
                render_redirect(target), encoding="utf-8"
            )
        embed_dir = output / site["slug"] / "embed"
        embed_dir.mkdir(parents=True, exist_ok=True)
        (embed_dir / "index.html").write_text(
            templates["embed.html"], encoding="utf-8"
        )

    random_dir = output / "random"
    random_dir.mkdir()
    (random_dir / "index.html").write_text(
        templates["random.html"].replace("<!-- MEMBERS -->", render_member_list(sites)),
        encoding="utf-8",
    )

    readme = readme_for_output(
        (ROOT / "README.md").read_text(encoding="utf-8"), ring_url
    )
    join_dir = output / "join"
    join_dir.mkdir()
    (join_dir / "index.html").write_text(
        render_join(readme, templates["join.html"]), encoding="utf-8"
    )
    (output / "README.md").write_text(readme, encoding="utf-8")

    for name in STATIC_FILES:
        if name == "404.html":
            continue
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, output / name)
    for name in STATIC_DIRS:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, output / name)

    return sites


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="output directory (default: %(default)s)",
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("RING_URL") or DEFAULT_URL,
        help="published webring URL used in join/badge instructions "
        "(default: $RING_URL or %s)" % DEFAULT_URL,
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate _sites/*.md and exit without building",
    )
    args = parser.parse_args(argv)
    ring_url = args.url.strip().rstrip("/")
    if not ring_url:
        ring_url = DEFAULT_URL
    try:
        if args.check:
            sites = load_sites()
            print("%d member(s) valid" % len(sites))
            return 0
        sites = build(args.output, ring_url)
    except SiteError as error:
        for line in str(error).splitlines():
            print("error: %s" % line, file=sys.stderr)
        return 1
    print(
        "Built %d member(s) into %s (ring URL: %s)"
        % (len(sites), args.output, ring_url)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
