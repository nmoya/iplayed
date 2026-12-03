"""Trimmed public projection of the completions data.

``iplayed_cli/data/completions.json`` is the full-fidelity store: it embeds
complete IGDB records (keywords, artworks, every platform, summaries, ratings)
for each game. That file stays private to the CLI. The site only ever needs
the handful of fields ``iplayed_ssg/templates/index.html`` +
``iplayed_ssg/static/js/stats-dashboard.js`` read per game, so the file copied
to ``iplayed_ssg/static/completions.json`` is this trimmed projection.

Emitted shape per entry (the dashboard consumes exactly these fields)::

    {
      "game": {
        "slug": ...,
        "name": ...,
        "cover": {"image_id": ..., "url": ...} | null,
        "genres": [{"name": ...}, ...],
      },
      "completion": {
        "completed_at": ...,
        "hours_played": ...,
        "rating": ...,
        "played_platforms": [{"name": ...}, ...],
        "all_achievements_unlocked": ...,
        "backseat_gaming": ...,
        "blurb": ...,
        "blurb_author": ...,
      },
    }
"""

import argparse
import json
import os

from data_schema import DataEntry
from utils import read_and_validate_json


DEFAULT_COMPLETIONS_PATH = "./iplayed_cli/data/completions.json"
DEFAULT_OUTPUT_PATH = "./iplayed_ssg/static/completions.json"


def project_entry(entry: DataEntry) -> dict:
    """Trim one full DataEntry down to the fields the site renders."""
    raw = entry.model_dump(mode="json")
    game = raw["game"]
    completion = raw["completion"]
    cover = game.get("cover")
    return {
        "game": {
            "slug": game["slug"],
            "name": game["name"],
            "cover": {"image_id": cover["image_id"], "url": cover["url"]} if cover else None,
            "genres": [{"name": genre["name"]} for genre in game.get("genres") or []],
        },
        "completion": {
            "completed_at": completion.get("completed_at"),
            "hours_played": completion.get("hours_played"),
            "rating": completion.get("rating"),
            "played_platforms": [{"name": platform["name"]} for platform in completion.get("played_platforms") or []],
            "all_achievements_unlocked": completion.get("all_achievements_unlocked", False),
            "backseat_gaming": completion.get("backseat_gaming", False),
            "blurb": completion.get("blurb", ""),
            "blurb_author": completion.get("blurb_author", ""),
        },
    }


def project_completions(entries: list[DataEntry]) -> list[dict]:
    """Project a list of full DataEntry objects into public dashboard records."""
    return [project_entry(entry) for entry in entries]


def dump_public_completions(entries: list[DataEntry]) -> str:
    """Serialize the trimmed projection exactly as it is written to disk."""
    return json.dumps(project_completions(entries), indent=2, ensure_ascii=False)


def write_public_completions(completions_path: str, output_path: str) -> list[dict]:
    """Read the full completions store and write the trimmed public copy.

    Returns the projected records so callers (e.g. the CLI's SSG sync) can
    reuse them without re-reading the source file.
    """
    entries = read_and_validate_json(completions_path, DataEntry)
    projected = project_completions(entries)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(projected, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return projected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Write the trimmed public completions.json consumed by the site dashboard."
    )
    parser.add_argument(
        "--completions",
        type=str,
        default=DEFAULT_COMPLETIONS_PATH,
        help="Path to the full-fidelity completions JSON file (kept private)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=DEFAULT_OUTPUT_PATH,
        help="Path of the trimmed completions.json to write into the site's static dir",
    )
    args = parser.parse_args()

    write_public_completions(args.completions, args.output)
