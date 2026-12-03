# iplayed

Terminal UI for recording game completions, fetching game data from IGDB, and publishing the data through the Zola static site in `iplayed_ssg`.

## Requirements

- Nix with `nix-shell`, or Python 3.14, [uv](https://docs.astral.sh/uv/), Zola 0.20.0, and Git installed manually
- IGDB API credentials from the Twitch Developer Console to use the CLI
- A modern terminal that supports [Textual](https://textual.textualize.io/)

The repository includes `shell.nix` for the required system tools: Python, uv, Zola 0.20.0, and Git. Python dependencies are installed from the committed `uv.lock` file.

## First-time setup

```sh
git clone --recurse-submodules https://github.com/<your-username>/iplayed.git
cd iplayed
```

If you cloned without `--recurse-submodules`, initialize the Zola theme and the other tracked submodules:

```sh
git submodule update --init --recursive
```

Enter the Nix development shell, if using Nix:

```sh
nix-shell
```

Install the locked Python dependencies:

```sh
uv sync
```

Create `.env` in the repository root. It is loaded automatically by `python-dotenv` and must not be committed:

```dotenv
IGDB_CLIENT_ID=
IGDB_CLIENT_SECRET=
SSG_DIRECTORY=./iplayed_ssg
SSG_CONTENT_DIRECTORY=./iplayed_ssg/content/games
```

`SSG_CONTENT_DIRECTORY` already exists in this checkout. Set the variables to absolute paths instead if the site is stored elsewhere.

## Run the CLI

From the repository root:

```sh
uv run python iplayed_cli/app.py
```

The CLI requires all four `.env` variables, even for screens that do not make an IGDB request. IGDB operations require network access and are subject to API rate limits. Its deploy action also requires Git authentication for the `origin` remote and pushes to `main`.

## Build the site

Generate Markdown from the completion data and write the trimmed data the site's dashboard fetches:

```sh
uv run python iplayed_cli/completions_to_markdown.py \
  --completions ./iplayed_cli/data/completions.json \
  --target-dir ./iplayed_ssg/content/games
uv run python iplayed_cli/public_completions.py \
  --completions ./iplayed_cli/data/completions.json \
  --output ./iplayed_ssg/static/completions.json
```

`iplayed_cli/data/completions.json` is the full-fidelity store (complete IGDB records) and stays private to the CLI. `public_completions.py` projects it down to the few fields `templates/index.html` + `static/js/stats-dashboard.js` render per game (slug, name, cover, completion date, hours, rating, played platforms, genres, flags, blurb/author) before anything is copied into `iplayed_ssg/static/`.

Serve the site locally:

```sh
zola --root iplayed_ssg serve
```

Create a production build in `iplayed_ssg/public`:

```sh
zola --root iplayed_ssg build
```

The generated game Markdown, the published completion data, and Zola output are ignored by Git. The GitHub Actions workflow runs the same generation and build steps on pushes to `main`.

## Canonical host

The site has exactly one canonical host: **`https://iplayed.nikolasmoya.com`** — the
subdomain pinned by the `CNAME` file at the repository root and by
`iplayed_ssg/static/CNAME` (which the deploy copies into the `gh-pages` branch, so
GitHub Pages serves the site on that subdomain).

`base_url` in `iplayed_ssg/config.toml` is set to that host, and every absolute URL the
build emits derives from it: the nav menu and game links (`get_url()` / `permalink`),
`<link rel="canonical">`, `og:url`, the `<loc>` values in `sitemap.xml`, the permalinks
in the search index, and the `Sitemap:` line of the generated `robots.txt`. Static
assets and the dashboard's data URLs stay root-relative, so they always load from
whichever origin serves the page. There is therefore no mixed-host output: links,
canonical, `og:url`, sitemap and robots all name the same host.

The apex path `https://nikolasmoya.com/iplayed/` is **non-canonical**. GitHub Pages
cannot issue a redirect for it from this repository (the apex site is served from a
separate repository), so the redirect is configured where that host is served: the apex
site (or the DNS/CDN in front of it) should answer `https://nikolasmoya.com/iplayed/…`
with a permanent `301` redirect to `https://iplayed.nikolasmoya.com/…`. Because
canonical, `og:url`, sitemap and robots point only at the subdomain, search engines
consolidate all indexing and ranking signals on the canonical host.

`tests/test_canonical_host.py` locks this contract: `base_url` must equal the host in
the `CNAME` files, no template or content file may hardcode either host, and (after
`zola build`) the generated `public/` output must contain no URL on any other
`nikolasmoya.com` host.

## Canonical trailing-slash URLs

Every page of the site is emitted as `<path>/index.html`, so the canonical URL of a
page always ends with a trailing slash: `/games/`, `/games/factorio/`, `/platforms/`,
and the bare origin `/` for the home page. The non-slash variants (`/games`,
`/games/factorio`) are duplicates that search engines could index separately, so:

- every internal link the templates generate uses the slash form — `get_url(...)`
  calls for page paths pass `trailing_slash=true` (the nav `main_menu` entries in
  `iplayed_ssg/config.toml` all set it, and `partials/menu.html` defaults to it),
  and `permalink` / `get_taxonomy_url()` values already end with `/`;
- the logo and 404 "home" links use `get_url(path="", trailing_slash=true)` because
  `get_url(path="/")` would emit the bare origin without the slash;
- the dashboard's game links are built in `static/js/stats-dashboard.js` from the
  `data-games-base-url` attribute, which `templates/index.html` renders as
  `get_url(path='games', trailing_slash=true)` → `/games/`.

GitHub Pages cannot be configured from this repository (no `_redirects` / `.htaccess`
support), but it already answers a request for a directory path without the slash —
`/games` for `games/index.html` — with a permanent `301` redirect to the slash form,
so no in-repo redirect file is needed. On any other host, the per-page
`<link rel="canonical">` (rendered from `current_url` in `templates/base.html`) and
`og:url` consolidate the signals on the slash URL; they are emitted on every rendered
page and always end with `/`, as do the `sitemap.xml` `<loc>` values and the search
index permalinks.

`tests/test_trailing_slash.py` locks this contract: no template emits a page link
without `trailing_slash`, and (after `zola build`) no generated `href`, canonical,
`og:url`, sitemap `<loc>`, or search-index permalink points at a non-slash URL.

## Percent-encoded sitemap URLs

`sitemap.xml` is rendered by the custom `iplayed_ssg/templates/sitemap.xml`, which
overrides Zola's built-in sitemap template (that one emits permalinks verbatim).
The custom template splits each entry's permalink into the canonical origin
(`get_url(path="")` → `base_url`) and its path, and percent-encodes the path with
Tera's `urlencode` filter before rendering `<loc>`. This matters because taxonomy
terms keep spaces in their page paths — the `flags` taxonomy uses
`slugify = "safe"`, so the term "all achievements unlocked" is generated at
`/flags/all achievements unlocked/` — and a raw space is not allowed in a sitemap
`<loc>` URL (sitemaps.org protocol / RFC 3986). The sitemap therefore lists it as
`https://iplayed.nikolasmoya.com/flags/all%20achievements%20unlocked/`, and the
encoded URL serves the same generated page
(`public/flags/all achievements unlocked/index.html`).

`tests/test_sitemap_encoding.py` locks this contract: it regenerates the site in a
throwaway copy of `iplayed_ssg` (game markdown generated from a flagged completion
via `completions_to_markdown`, then `zola build`) and asserts that the sitemap
parses as valid XML, that every `<loc>` contains only URL-legal, percent-encoded
characters (no raw spaces), and that every `<loc>` percent-decodes to a page that
was actually generated in `public/`.

