"""Read and compare aggregate local footprint reports."""

import json
from pathlib import Path


MAX_BASELINE_BYTES = 64 * 1024
INVALID_REPORT = "The baseline must be a valid Sade audit JSON report."
INCOMPLETE_REPORT = "The baseline contains inaccessible locations. Use a complete audit report."
FILTER_MISMATCH = "The baseline uses different audit filters. Run with the same filters."
READ_ERROR = "The baseline file could not be read."


def nonnegative_integer(value) -> bool:
    return type(value) is int and value >= 0


def read_baseline(path: Path, expected_filters: dict) -> dict:
    try:
        if not path.is_file():
            raise ValueError(READ_ERROR)
        with path.open("rb") as stream:
            payload = stream.read(MAX_BASELINE_BYTES + 1)
    except OSError as exc:
        raise ValueError(READ_ERROR) from exc

    if len(payload) > MAX_BASELINE_BYTES:
        raise ValueError(INVALID_REPORT)
    try:
        report = json.loads(payload)
    except (ValueError, RecursionError) as exc:
        raise ValueError(INVALID_REPORT) from exc

    if not isinstance(report, dict) or report.get("target") != "audit" or (
        type(report.get("schema_version")) is not int or report["schema_version"] != 1
    ):
        raise ValueError(INVALID_REPORT)

    keys = ("eligible_count", "eligible_bytes", "inaccessible_count")
    if any(not nonnegative_integer(report.get(key)) for key in keys):
        raise ValueError(INVALID_REPORT)
    if report["inaccessible_count"]:
        raise ValueError(INCOMPLETE_REPORT)

    filters = report.get("filters")
    if not isinstance(filters, dict) or filters.keys() != expected_filters.keys():
        raise ValueError(FILTER_MISMATCH)
    browsers = filters["browsers"]
    if not isinstance(browsers, list) or not all(isinstance(browser, str) for browser in browsers):
        raise ValueError(INVALID_REPORT)
    if set(browsers) != set(expected_filters["browsers"]) or any(
        not nonnegative_integer(filters[key]) or filters[key] != expected_filters[key]
        for key in expected_filters if key != "browsers"
    ):
        raise ValueError(FILTER_MISMATCH)

    groups = report.get("groups")
    if not isinstance(groups, dict) or not groups.keys() <= {"temp", *browsers}:
        raise ValueError(INVALID_REPORT)
    for values in groups.values():
        if not isinstance(values, dict) or not all(
            nonnegative_integer(values.get(key)) for key in ("count", "bytes")
        ):
            raise ValueError(INVALID_REPORT)
        if not values["count"] and values["bytes"]:
            raise ValueError(INVALID_REPORT)
    if (
        sum(group["count"] for group in groups.values()) != report["eligible_count"]
        or sum(group["bytes"] for group in groups.values()) != report["eligible_bytes"]
    ):
        raise ValueError(INVALID_REPORT)
    return report


def compare_baseline(baseline: dict, groups: dict[str, dict[str, int]], *, incomplete: bool) -> dict:
    if incomplete:
        return {"status": "incomplete"}
    previous = baseline["groups"]
    changes = {}
    for group in sorted(previous.keys() | groups.keys()):
        before, after = previous.get(group, {}), groups.get(group, {})
        changes[group] = {
            "count_delta": after.get("count", 0) - before.get("count", 0),
            "bytes_delta": after.get("bytes", 0) - before.get("bytes", 0),
        }
    return {
        "status": "ok",
        "count_delta": sum(group["count_delta"] for group in changes.values()),
        "bytes_delta": sum(group["bytes_delta"] for group in changes.values()),
        "groups": changes,
    }
