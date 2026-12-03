"""Contract tests for ``iplayed_ssg/static/.well-known/security.txt``.

The site serves ``https://iplayed.nikolasmoya.com/.well-known/security.txt``
(RFC 9116) from Zola's ``static/`` directory, which copies dotfiles verbatim
into ``public/`` on ``zola build``.

These tests lock the file's contract in place:

- the file exists at ``iplayed_ssg/static/.well-known/security.txt`` and is not
  gitignored (otherwise it would never reach the deployed site),
- every non-comment line is a ``Field: value`` pair with no duplicate fields,
- the required fields ``Contact``, ``Expires``, ``Preferred-Languages`` and
  ``Canonical`` are present and well-formed (RFC 9116 sections 2.1-2.5),
- ``Canonical`` points at this site's own ``/.well-known/security.txt`` on the
  host declared in the repo-root ``CNAME``,
- ``Expires`` is a future timestamp no more than a year out (RFC 9116
  recommends less than a year),
- when ``iplayed_ssg/public`` exists (after ``zola build``), the built copy is
  byte-identical to the static source.

Pure stdlib (``re``, ``subprocess``, ``pathlib``, ``datetime``, ``urllib``).
Run from the repo root::

    uv run pytest tests/test_security_txt.py
"""

import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SSG_DIR = REPO_ROOT / "iplayed_ssg"
STATIC_DIR = SSG_DIR / "static"
SECURITY_TXT = STATIC_DIR / ".well-known" / "security.txt"
BUILT_SECURITY_TXT = SSG_DIR / "public" / ".well-known" / "security.txt"
CNAME = REPO_ROOT / "CNAME"

# RFC 9116 field names are case-insensitive; canonical spellings per the RFC.
REQUIRED_FIELDS = {"contact", "expires", "preferred-languages", "canonical"}

FIELD_LINE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9-]*):[ \t]*(.*)$")
# RFC 9116 Expires: an RFC 3339 date-time, e.g. 2027-12-03T00:00:00.000Z.
EXPIRES_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$"
)
# BCP 47 language tag (simplified): 2-8 letter/digit primary subtag plus subtags.
LANGUAGE_TAG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*$")


def parse_security_txt(path: Path) -> dict[str, str]:
    """Parse a security.txt into a {lowercased field name: value} mapping.

    Blank lines and lines starting with ``#`` are comments and skipped
    (RFC 9116 section 2.2 / 3). Raises AssertionError on malformed lines or
    duplicate field names.
    """
    fields: dict[str, str] = {}
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = FIELD_LINE_RE.match(line)
        assert match, f"{path.name}:{lineno}: not a 'Field: value' line: {raw!r}"
        name, value = match.group(1).lower(), match.group(2).strip()
        assert value, f"{path.name}:{lineno}: field {name!r} has an empty value"
        assert name not in fields, f"{path.name}:{lineno}: duplicate field {name!r}"
        fields[name] = value
    return fields


class TestSecurityTxtFile:
    """The static source file exists, is tracked, and parses per RFC 9116."""

    def test_file_exists_in_static_well_known(self):
        assert SECURITY_TXT.is_file(), (
            f"missing {SECURITY_TXT.relative_to(REPO_ROOT)}; Zola copies static/ "
            "verbatim into public/, so this is what serves /.well-known/security.txt"
        )

    def test_file_is_not_gitignored(self):
        """The dotfile must be committable, or it never reaches the deploy."""
        if shutil.which("git") is None:
            pytest.skip("git is not available to check ignore rules")
        result = subprocess.run(
            ["git", "check-ignore", "-q", str(SECURITY_TXT)],
            cwd=REPO_ROOT,
            capture_output=True,
        )
        assert result.returncode != 0, (
            f"{SECURITY_TXT.relative_to(REPO_ROOT)} is gitignored "
            "(git check-ignore matched it); it would never be committed or deployed"
        )

    def test_parses_with_required_fields_and_no_duplicates(self):
        fields = parse_security_txt(SECURITY_TXT)
        missing = REQUIRED_FIELDS - set(fields)
        assert not missing, f"security.txt is missing required fields: {sorted(missing)}"


@pytest.fixture(scope="module")
def fields() -> dict[str, str]:
    """The parsed security.txt fields (lowercased names)."""
    return parse_security_txt(SECURITY_TXT)


class TestFieldValues:
    """Each required field must be well-formed per RFC 9116."""

    def test_contact_is_mailto_or_https_uri(self, fields):
        contact = fields["contact"]
        parsed = urlparse(contact)
        assert parsed.scheme in {"mailto", "https"}, (
            f"Contact must be a mailto: or https: URI (RFC 9116 2.1), got {contact!r}"
        )
        assert parsed.path or parsed.netloc, f"Contact URI has no address: {contact!r}"

    def test_expires_is_future_rfc3339_datetime(self, fields):
        expires = fields["expires"]
        assert EXPIRES_RE.match(expires), (
            f"Expires must be an RFC 3339 date-time, got {expires!r}"
        )
        expires_dt = datetime.fromisoformat(expires.replace("Z", "+00:00").replace("z", "+00:00"))
        now = datetime.now(timezone.utc)
        assert expires_dt > now, f"Expires {expires!r} is not in the future (now {now.isoformat()})"
        # RFC 9116 2.2: the value SHOULD be less than a year in the future.
        assert expires_dt <= now + timedelta(days=366), (
            f"Expires {expires!r} is more than a year out; RFC 9116 recommends less than a year"
        )

    def test_preferred_languages_are_language_tags(self, fields):
        languages = [tag.strip() for tag in fields["preferred-languages"].split(",")]
        assert languages, "Preferred-Languages must list at least one language tag"
        for tag in languages:
            assert LANGUAGE_TAG_RE.match(tag), f"invalid language tag {tag!r} in Preferred-Languages"

    def test_canonical_points_at_this_sites_well_known(self, fields):
        canonical = fields["canonical"]
        parsed = urlparse(canonical)
        assert parsed.scheme == "https", f"Canonical must be an https: URL, got {canonical!r}"
        assert parsed.path == "/.well-known/security.txt", (
            f"Canonical path must be /.well-known/security.txt, got {parsed.path!r}"
        )
        cname = CNAME.read_text(encoding="utf-8").strip()
        assert parsed.netloc == cname, (
            f"Canonical host {parsed.netloc!r} must match the site host in CNAME ({cname!r})"
        )


class TestBuiltCopy:
    """After ``zola build`` the dotfile must land in public/ byte-identical."""

    def test_built_copy_matches_static_source(self):
        if BUILT_SECURITY_TXT.exists():
            assert BUILT_SECURITY_TXT.read_bytes() == SECURITY_TXT.read_bytes(), (
                "iplayed_ssg/public/.well-known/security.txt differs from "
                "iplayed_ssg/static/.well-known/security.txt (rebuild with: "
                "nix-shell --run 'cd iplayed_ssg && zola build')"
            )
        else:
            # public/ is gitignored and only exists after a local build; the
            # source file must still exist and parse so the build copies it.
            assert SECURITY_TXT.is_file()
            parse_security_txt(SECURITY_TXT)
