"""Read the jobs of a ``lefthook.yml`` document, at every group depth.

``test_validator_count_cap.py`` counts the jobs with these helpers. The jobs
tests for the pre-PR flag and the lost-worker case walk the same tree.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

YamlValue = str | int | float | bool | list["YamlValue"] | dict[str, "YamlValue"] | None


def each_job(jobs: YamlValue) -> Iterator[dict[str, YamlValue]]:
    """Yield every job of a lefthook ``jobs`` list, at every group depth.

    Yields:
        Jobs in traversal order, including nested group entries.
    """
    if not isinstance(jobs, list):
        return
    for job in jobs:
        if not isinstance(job, dict):
            continue
        yield job
        group = job.get("group")
        if isinstance(group, dict):
            yield from each_job(group.get("jobs"))


def named_jobs(document: Mapping[str, YamlValue]) -> list[str]:
    """Return the name of every job in a lefthook config, at every group depth.

    Returns:
        All names, including duplicate occurrences.
    """
    return [
        str(job["name"])
        for hook in document.values()
        if isinstance(hook, dict)
        for job in each_job(hook.get("jobs"))
        if "name" in job
    ]


def uncounted_jobs(document: Mapping[str, YamlValue]) -> list[str]:
    """Return each job that ``named_jobs`` does not count, with its hook.

    Two shapes run a command and have no ``name`` key: a job in a ``jobs`` list
    with ``run`` or ``script`` and no name, and an entry of a ``commands`` or
    ``scripts`` map, which lefthook also reads.

    Returns:
        Uncounted commands and scripts with their hook names.
    """
    found: list[str] = []
    for hook, body in document.items():
        if not isinstance(body, dict):
            continue
        for job in each_job(body.get("jobs")):
            command = job.get("run") or job.get("script")
            if command and "name" not in job:
                found.append(f"{hook}: a job with no name ({command})")
        for legacy in ("commands", "scripts"):
            entries = body.get(legacy)
            if isinstance(entries, dict):
                found.extend(f"{hook}: {legacy} entry {name}" for name in entries)
    return found
