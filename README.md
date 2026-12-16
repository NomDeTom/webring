# Webring

A webring for microsites and small tool pages, based on [XXIIVV/webring](https://github.com/XXIIVV/webring) (MIT). It is a throwback to the webrings of the past, because today's search engines will probably not find these pages. The ring will welcome 256 pages for small or single-page tools; they need not be hand-made, but the tools must be things you made intentionally.

<!-- join:start -->
## Join the webring

Members join by pull request. Add one file `_sites/<slug>.md` containing only front matter — no other file needs to change, so pull requests adding different sites do not conflict:

```yaml
---
url: https://example.com/
title: Example
lang: en
joined: 2026-12-16
---
```

- **`slug`** is the filename without `.md`; use lowercase letters, digits and hyphens.
- **`url`**, **`title`** and **`joined`** are required. `joined` is the date in `YYYY-MM-DD` form.
- **`rss`**, **`button`** (an 88x31 image URL) and **`lang`** (space-separated language codes) are optional.
- Ring order is by `joined`; members who join on the same day go alphabetically by slug.
- Submitting a pull request means adding a file; CI validates the front matter and rejects duplicate URLs.

## Link back to the ring

Nothing a member or visitor needs requires JavaScript. The default is a plain text link. Replace `your-slug` with your filename slug.

<!-- source:start -->
`<RING_URL>` stands for the ring's published address; the ring's own `/join/` page shows these snippets with it filled in.
<!-- source:end -->

```html
<a href="<RING_URL>/#your-slug">webring</a>:
<a href="<RING_URL>/your-slug/prev/">&larr; previous</a> &middot;
<a href="<RING_URL>/random/">random</a> &middot;
<a href="<RING_URL>/your-slug/next/">next &rarr;</a>
```

### Optional embed

Members who want a ring widget can use their pre-built embed page in an `<iframe>`. It shows the ring name with prev, random and next links, needs no script of the member's own, and is sized with plain CSS so it needs no resizing:

```html
<iframe src="<RING_URL>/your-slug/embed/" title="Webring" width="260" height="24" style="border: 0"></iframe>
```

It works with JavaScript off: prev and next are plain links to the redirect pages, and random links to `/random/`, which falls back to the full member list without JavaScript.

## Report a problem

Open an issue on the ring's repository if a member site is broken or its content is inappropriate, or if your own site has moved or closed.
<!-- join:end -->

## How it is built

The built site shows each member in the same `index.html` list as XXIIVV's ring, with CSS-only icons/RSS toggles and dark mode, plus `webring.opml` for members with an RSS feed, `sites.json`, `/<slug>/prev/` and `/<slug>/next/` redirects, `/<slug>/embed/` widget pages, `/random/`, and `/join/`.

The ring URL is never hard-coded: the build script accepts `--url` or `RING_URL` (defaulting to `http://localhost:8000`), and the Pages workflow injects the published URL (or a repository `RING_URL` variable when set).

## Local build

Requires Python 3 and PyYAML:

```sh
python3 -m pip install pyyaml
python3 scripts/build.py
python3 -m http.server -d _site 8000
```

Then open <http://localhost:8000>. `python3 scripts/build.py --check` validates `_sites/*.md` without writing `_site/`. `python3 scripts/link_check.py` checks member URLs.

## Layout

- `_sites/<slug>.md` — one front-matter-only file per member.
- `_templates/` — HTML templates used by the build script.
- `scripts/build.py` — validates members and generates the static site into `_site/` (not committed).
- `scripts/link_check.py` — scheduled check that opens or updates one issue for dead sites.
- `.github/workflows/` — PR validation, Pages deployment, and the weekly link check.
- `_site/` — generated output (`index.html`, `webring.opml`, `sites.json`, redirects, embed pages, `/random/`, `/join/`, and static assets).

## Credits

Based on [XXIIVV/webring](https://github.com/XXIIVV/webring) by Devine Lu Linvega, used under the MIT license; see `LICENSE`. The per-site file layout was inspired by the idea of a collection of member files feeding the build, with all code and templates written from scratch.
