# Color Themes

This directory holds the site's color scheme. The site ships exactly one theme:
the default warm dark palette (`current`), defined in `_palettes.scss` and
emitted on `:root` by `../css/_main.scss` (`_current.scss` documents the same
default palette).

The site is dark-only: `templates/base.html` hardcodes
`<meta name="color-scheme" content="dark">`. There is no runtime theme
switching — the old menu dropdown that switched palettes at runtime was
removed along with its styles and its script.

## Changing the site's colors

Edit the `current` entry in `_palettes.scss` (keep `_current.scss` in sync) and
rebuild the site:

```sh
zola --root iplayed_ssg build
```
