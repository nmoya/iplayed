import json
import os
from typing import Callable

import config
import utils
from completions_to_markdown import completion_to_markdown, markdown_filename
from data_schema import DataEntry
from igdb import get_igdb_game_by_id
from public_completions import dump_public_completions
from utils import read_and_validate_json, to_naive_datetime


PENDING_DEPLOY_FILE = "./iplayed_cli/data/.pending_deploy"


def mark_pending_deploy() -> None:
    with open(PENDING_DEPLOY_FILE, "w", encoding="utf-8") as f:
        f.write("completions.json has local changes pending deploy\n")


def has_pending_deploy() -> bool:
    return os.path.exists(PENDING_DEPLOY_FILE)


def clear_pending_deploy() -> None:
    if has_pending_deploy():
        os.remove(PENDING_DEPLOY_FILE)


class CompletionsDatabase:
    def __init__(self):
        self.completions_filepath = "./iplayed_cli/data/completions.json"
        self.completions = self.read_completions_file()

    def read_completions_file(self) -> list[DataEntry]:
        return read_and_validate_json(self.completions_filepath, DataEntry)

    def search(self, query: str) -> list[DataEntry]:
        query = query.strip().lower()
        if query:
            return [c for c in self.completions if query in c.game.name.lower()]
        return self.completions

    def add_or_update_completion(self, data: DataEntry) -> DataEntry:
        for i, entry in enumerate(self.completions):
            if entry.game.id == data.game.id:
                self.completions[i] = data
                break
        else:
            self.completions.append(data)
        self.commit()
        utils.write_markdown(
            markdown_filename(config.SSG_CONTENT_DIRECTORY, data.game.slug), completion_to_markdown(data)
        )
        return data

    def get_game_by_id(self, game_id: int) -> DataEntry | None:
        for entry in self.completions:
            if entry.game.id == game_id:
                return entry
        return None

    def delete_completion(self, game_id: int) -> list[DataEntry]:
        data = self.get_game_by_id(game_id)
        if data is None:
            return self.completions
        self.completions = [entry for entry in self.completions if entry.game.id != game_id]
        self.commit()
        utils.delete_markdown(markdown_filename(config.SSG_CONTENT_DIRECTORY, data.game.slug))
        return self.completions

    def sync_ssg_completions_file(self) -> None:
        """Write the trimmed public projection to the site's static dir.

        The full-fidelity completions.json stays at
        ``iplayed_cli/data/completions.json``; only the fields the dashboard
        renders are published (see public_completions.py).
        """
        static_directory = os.path.join(config.SSG_DIRECTORY, "static")
        os.makedirs(static_directory, exist_ok=True)
        with open(os.path.join(static_directory, "completions.json"), "w", encoding="utf-8") as f:
            f.write(dump_public_completions(self.completions))
            f.write("\n")

    def commit(self) -> None:
        by_completion_date = sorted(
            self.completions, key=lambda c: to_naive_datetime(c.completion.completed_at), reverse=True
        )
        completions_json = [entry.model_dump(mode="json") for entry in by_completion_date]
        with open(self.completions_filepath, "w") as f:
            json.dump(completions_json, f, indent=4, ensure_ascii=True)
        mark_pending_deploy()
        self.sync_ssg_completions_file()

    def generate_markdown_files(self, progress_fn: Callable[[int, int, str], None] | None = None) -> None:
        utils.clear_directory(config.SSG_CONTENT_DIRECTORY, exceptions=["_index.md"])
        for i, data in enumerate(self.completions):
            if progress_fn:
                progress_fn(i, len(self.completions), data.game.name)
            markdown = completion_to_markdown(data)
            filename = markdown_filename(config.SSG_CONTENT_DIRECTORY, data.game.slug)
            utils.write_markdown(filename, markdown)

        self.sync_ssg_completions_file()
        if progress_fn:
            progress_fn(len(self.completions), len(self.completions), "")

    def refresh_all_igdb_games(self, progress_fn: Callable[[int, int, str], None] | None = None) -> None:
        total = len(self.completions)

        for i, data in enumerate(self.completions):
            # Emit a quick pre-update so the UI shows activity immediately
            if progress_fn:
                progress_fn(i, total, f"Refreshing {data.game.name}...")

            message = ""
            try:
                refreshed = get_igdb_game_by_id(data.game.id)
                if refreshed:
                    data.game = refreshed
                    self.add_or_update_completion(data)
                    message = data.game.name
                else:
                    message = f"{data.game.name} ({data.game.id}) not found in IGDB."
            except Exception as e:
                message = f"Error refreshing {data.game.name}: {e}"
            finally:
                # Always advance the progress to i+1 so the bar moves forward
                if progress_fn:
                    progress_fn(i + 1, total, message)


completions_db = CompletionsDatabase()


if __name__ == "__main__":
    for completion in completions_db.completions:
        pass

    completions_db.commit()
