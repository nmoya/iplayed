"""Unit tests for the pure helpers in iplayed_cli/utils.py."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import BaseModel, ValidationError

import utils
from data_schema import BaseIGDBReference


class TestHumanizeHours:
    def test_none_is_na(self):
        assert utils.humanize_hours(None) == "N/A"

    def test_zero_is_na(self):
        assert utils.humanize_hours(0) == "N/A"
        assert utils.humanize_hours(0.0) == "N/A"

    def test_whole_hour_singular(self):
        assert utils.humanize_hours(1) == "1 hour"
        assert utils.humanize_hours(1.0) == "1 hour"

    def test_whole_hours_plural(self):
        assert utils.humanize_hours(2) == "2 hours"
        assert utils.humanize_hours(10) == "10 hours"
        assert utils.humanize_hours(25.0) == "25 hours"

    def test_fractional_hours_are_truncated(self):
        # The implementation builds the timedelta from int(hours), so the
        # fractional part is truncated toward zero before any formatting.
        assert utils.humanize_hours(1.9) == "1 hour"
        assert utils.humanize_hours(2.5) == "2 hours"
        assert utils.humanize_hours(0.999) == "N/A"
        assert utils.humanize_hours(0.5) == "N/A"


class TestToNaiveDatetime:
    def test_none_returns_naive_datetime_min_by_default(self):
        result = utils.to_naive_datetime(None)
        assert result == datetime.min.replace(tzinfo=None)
        assert result.tzinfo is None

    def test_none_returns_custom_default(self):
        default = datetime(2000, 1, 1, 8, 30, 0)
        assert utils.to_naive_datetime(None, default=default) is default

    def test_tz_aware_utc_datetime_is_stripped_to_naive(self):
        aware = datetime(2024, 5, 6, 7, 8, 9, tzinfo=timezone.utc)
        result = utils.to_naive_datetime(aware)
        assert result == datetime(2024, 5, 6, 7, 8, 9)
        assert result.tzinfo is None

    def test_tz_aware_offset_datetime_is_stripped_to_naive(self):
        tz = timezone(timedelta(hours=5, minutes=30))
        aware = datetime(2024, 5, 6, 7, 8, 9, tzinfo=tz)
        result = utils.to_naive_datetime(aware)
        assert result == datetime(2024, 5, 6, 7, 8, 9)
        assert result.tzinfo is None

    def test_naive_datetime_passes_through(self):
        naive = datetime(2024, 5, 6, 7, 8, 9)
        assert utils.to_naive_datetime(naive) is naive


class TestJsonHelpers:
    def test_write_then_read_round_trip(self, tmp_path):
        path = tmp_path / "data.json"
        payload = {"a": [1, 2, 3], "b": "héllo", "c": {"d": None}, "e": True}
        utils.write_json(str(path), payload)
        assert utils.read_json(str(path)) == payload

    def test_write_json_uses_indent_and_raw_unicode(self, tmp_path):
        path = tmp_path / "data.json"
        utils.write_json(str(path), {"name": "héllo"})
        raw = path.read_text(encoding="utf-8")
        assert "héllo" in raw  # ensure_ascii=False keeps the raw character
        assert "\n  " in raw  # indent=2

    def test_read_json_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            utils.read_json(str(tmp_path / "missing.json"))

    def test_read_and_validate_json_validates_list_of_dicts(self, tmp_path):
        path = tmp_path / "refs.json"
        utils.write_json(str(path), [{"_id": 1, "name": "A"}, {"_id": 2, "name": "B"}])
        result = utils.read_and_validate_json(str(path), BaseIGDBReference)
        assert isinstance(result, list)
        assert all(isinstance(item, BaseIGDBReference) for item in result)
        assert [item.id for item in result] == [1, 2]
        assert [item.name for item in result] == ["A", "B"]

    def test_read_and_validate_json_rejects_invalid_items(self, tmp_path):
        class Model(BaseModel):
            x: int

        path = tmp_path / "bad.json"
        path.write_text(json.dumps([{"x": 1}, {"x": "not-an-int"}]), encoding="utf-8")
        with pytest.raises(ValidationError):
            utils.read_and_validate_json(str(path), Model)


class TestMarkdownAndDirectoryHelpers:
    def test_write_markdown_then_delete_markdown(self, tmp_path):
        path = tmp_path / "game.md"
        content = '+++\ntitle = "X"\n+++\n'
        utils.write_markdown(str(path), content)
        assert path.read_text(encoding="utf-8") == content
        utils.delete_markdown(str(path))
        assert not path.exists()

    def test_delete_markdown_missing_file_is_noop(self, tmp_path):
        missing = tmp_path / "missing.md"
        utils.delete_markdown(str(missing))  # must not raise
        assert not missing.exists()

    def test_clear_directory_removes_everything_except_exceptions(self, tmp_path):
        for name in ["a.md", "b.md", "c.json"]:
            (tmp_path / name).write_text("x", encoding="utf-8")
        (tmp_path / "keep.md").write_text("keep", encoding="utf-8")
        (tmp_path / "also-keep.json").write_text("keep", encoding="utf-8")

        utils.clear_directory(str(tmp_path), ["keep.md", "also-keep.json"])

        assert sorted(p.name for p in tmp_path.iterdir()) == ["also-keep.json", "keep.md"]

    def test_clear_directory_with_no_exceptions_removes_all_files(self, tmp_path):
        (tmp_path / "a.md").write_text("x", encoding="utf-8")
        (tmp_path / "b.md").write_text("y", encoding="utf-8")

        utils.clear_directory(str(tmp_path), [])

        assert list(tmp_path.iterdir()) == []
