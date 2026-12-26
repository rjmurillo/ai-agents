"""Write and read immutable profile versions."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import cast

from scripts.forge.measure import require_gradeable as check_gradeable
from scripts.forge.schema import (
    SCHEMA_VERSION,
    ForgeError,
    Profile,
    Subject,
    check_date,
)

DEFAULT_STORE = Path(__file__).resolve().parents[2] / ".project-toolkit/factory/forge"
_STRING_LIST_RE = re.compile(r'\[\s+"[^"]*"(?:,\s+"[^"]*")*\s+\]')


def digest_of(profile: Profile) -> str:
    """Hash every field except the digest itself.

    Returns:
        A SHA-256 over the canonical JSON.
    """
    body = {key: value for key, value in profile.items() if key != "digest"}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()


def _render(profile: Profile) -> str:
    """Indented JSON with each list of plain strings on one line.

    A profile holds one ref per session, so one line per ref would grow the file
    with traffic.

    Returns:
        The file content.
    """
    text = json.dumps(profile, indent=2, sort_keys=True)
    return _STRING_LIST_RE.sub(lambda match: " ".join(match.group().split()), text) + "\n"


def _publish(path: Path, text: str) -> None:
    # The final name appears only when the content is complete, and a link never
    # replaces a file. A killed build can leave a ``.part`` file that no reader sees.
    # The process id keeps a second build off the file that this one links.
    part = path.with_suffix(f".{os.getpid()}.part")
    try:
        part.write_text(text, encoding="utf-8", newline="\n")
        os.link(part, path)
    finally:
        part.unlink(missing_ok=True)


class Forge:
    """The profile store under one directory.

    A version is named by its window and is never rewritten. A new version must
    end later than every stored version of the same subject, so no build changes
    the answer for a date up to the newest stored end. A merge of two branches that
    each add a version can, so a consumer pins the digest. For a later date a new
    version can still end on or before it, and :meth:`is_settled` is false.
    """

    def __init__(self, root: Path) -> None:
        self.root = root

    def _dir(self, subject: Subject) -> Path:
        return self.root / subject.kind / subject.slug

    def subjects(self) -> list[Subject]:
        """Every subject with at least one version.

        Returns:
            The subjects, sorted by kind and name.

        Raises:
            ForgeError: The store directory does not exist.
        """
        if not self.root.is_dir():
            message = f"no profile store at {self.root}"
            raise ForgeError(message)
        found = {path.parent for path in self.root.glob("*/*/*.json")}
        subjects = []
        for directory in found:
            name, _, effort = directory.name.partition("@")
            subjects.append(Subject.parse(directory.parent.name, name, effort))
        return sorted(subjects)

    def versions(self, subject: Subject) -> list[str]:
        """The stored versions of a subject.

        Returns:
            Version ids, oldest window end first.
        """
        ids = [path.stem for path in self._dir(subject).glob("*.json")]
        return sorted(ids, key=lambda version: version.partition("_")[::-1])

    def load(self, subject: Subject, version: str) -> Profile:
        """Read one version and check that nobody changed it.

        Returns:
            The profile.

        Raises:
            ForgeError: The version is absent, unreadable, or does not match its
                name or its digest.
        """
        if version not in self.versions(subject):
            message = f"no version {version!r} of {subject.kind} {subject.slug}"
            raise ForgeError(message)
        path = self._dir(subject) / f"{version}.json"
        try:
            profile = cast("Profile", json.loads(path.read_text(encoding="utf-8")))
            actual = digest_of(profile)
            identity = (profile["kind"], profile["name"], profile["effort"], profile["version"])
            intact = profile["digest"] == actual and Profile.__required_keys__ == profile.keys()
            schema = profile["schema_version"]
        except (OSError, ValueError, KeyError, AttributeError) as exc:
            message = f"unreadable profile {path.name} of {subject.slug}: {exc}"
            raise ForgeError(message) from exc
        if schema != SCHEMA_VERSION:
            message = f"{path.name} of {subject.slug} has schema {schema}, not {SCHEMA_VERSION}"
            raise ForgeError(message)
        if not intact or identity != (*subject, version):
            message = f"profile {version} of {subject.slug} was changed after it was written"
            raise ForgeError(message)
        return profile

    def refusal(self, profile: Profile) -> str | None:
        """Why this profile cannot be stored now.

        Returns:
            The reason, or None when it can be stored or is already stored.
        """
        subject = Subject.parse(profile["kind"], profile["name"], profile["effort"])
        versions = self.versions(subject)
        version = profile["version"]
        if version in versions:
            same = self.load(subject, version)["digest"] == profile["digest"]
            return None if same else f"{subject.slug} {version} exists with other content"
        end = profile["window"]["end"]
        latest = versions[-1].partition("_")[2] if versions else ""
        return f"{subject.slug} already has a version that ends {latest}" if end <= latest else None

    def add(self, profiles: list[Profile]) -> list[Path]:
        """Store new versions. The first check refuses the whole batch or none of it.

        A write can still fail after that check, with an OSError when the disk is
        full or another build wrote the file first. The batch stops there, and the files
        written before it stay. A second run of the same build skips them.

        Returns:
            The files written. A version that is already stored is not in the list.

        Raises:
            ForgeError: A version would rewrite or predate a stored one.
        """
        refusals = [reason for profile in profiles if (reason := self.refusal(profile))]
        if refusals:
            raise ForgeError("; ".join(refusals))
        written = []
        for profile in profiles:
            subject = Subject.parse(profile["kind"], profile["name"], profile["effort"])
            stored = profile["version"] in self.versions(subject)
            # A build that ran at the same time can store a version after the first check.
            if reason := self.refusal(profile):
                raise ForgeError(reason)
            if stored:
                continue
            path = self._dir(subject) / f"{profile['version']}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            _publish(path, _render(profile))
            written.append(path)
        return written

    def latest(self, subject: Subject, at: str) -> str | None:
        """The version with the latest window that ended on or before ``at``.

        Returns:
            The version id, or None when no window ended by then.
        """
        check_date(at)
        ended = [v for v in self.versions(subject) if v.partition("_")[2] <= at]
        return ended[-1] if ended else None

    def is_settled(self, subject: Subject, at: str) -> bool:
        """Whether no later build can change the baseline at ``at``.

        Returns:
            True when a stored window ends on or after the date.
        """
        return any(check_date(at) <= v.partition("_")[2] for v in self.versions(subject))

    def baseline(self, subject: Subject, at: str, *, require_gradeable: bool = True) -> Profile:
        """The baseline of a subject at a date.

        This is the version with the latest window that ended on or before
        ``at``. Behavior recorded after the date never leaks into it.

        Returns:
            The profile.

        Raises:
            ForgeError: No version ended by that date, or it is not gradeable.
        """
        version = self.latest(subject, at)
        if version is None:
            message = f"no baseline for {subject.kind} {subject.slug} at {at}"
            raise ForgeError(message)
        profile = self.load(subject, version)
        if require_gradeable:
            check_gradeable(profile)
        return profile
