#!/usr/bin/env python3
"""Run the OpenAlex Authors Scraper Apify Actor and save new or changed researcher profiles.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~openalex-authors-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/openalex-authors-scraper"
DEFAULT_QUERIES = "Jennifer Doudna, George Davey Smith"
MAX_QUERIES = 20
STATE_MAX_AGE_DAYS = 90


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def to_int_or_none(value: object) -> int | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not number == number or number in (float("inf"), float("-inf")):
        return None
    return int(number)


def as_list(value: object) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in (clean(entry) for entry in value) if item]


def parse_queries(value: object) -> list[str]:
    if isinstance(value, str):
        parts = value.replace("\n", ",").split(",")
    elif isinstance(value, (list, tuple)):
        parts = list(value)
    else:
        raise ValueError("queries must be a comma-separated string or a list")
    queries: list[str] = []
    seen: set[str] = set()
    for part in parts:
        query = clean(part)
        if not query or query in seen:
            continue
        if len(query) > 120:
            raise ValueError("each query must be 120 characters or fewer")
        seen.add(query)
        queries.append(query)
    if not queries:
        raise ValueError("at least one search query is required")
    if len(queries) > MAX_QUERIES:
        raise ValueError(f"at most {MAX_QUERIES} search queries per run")
    return queries


def build_input(
    *,
    queries: object = DEFAULT_QUERIES,
    max_results: object = 10,
) -> dict:
    query_list = parse_queries(queries)
    if isinstance(max_results, bool):
        raise ValueError("max_results must be an integer between 1 and 1000")
    try:
        limit = int(max_results)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 1000") from exc
    if not 1 <= limit <= 1000:
        raise ValueError("max_results must be between 1 and 1000")
    return {
        "queries": query_list,
        "maxResults": limit,
        "requests": [{"query": query, "maxResults": limit} for query in query_list],
    }


def author_key(row: dict) -> str:
    return f"{clean(row.get('search'))}||{clean(row.get('openalex_id'))}"


def normalize_author(row: dict, query: str = "") -> dict:
    return {
        "openalex_id": clean(row.get("openalex_id") or row.get("id")),
        "display_name": clean(row.get("display_name")),
        "display_name_alternatives": as_list(
            row.get("display_name_alternatives")
        ),
        "works_count": to_int_or_none(row.get("works_count")),
        "cited_by_count": to_int_or_none(row.get("cited_by_count")),
        "country_code": clean(row.get("country_code")),
        "ror": clean(row.get("ror")),
        "homepage_url": clean(row.get("homepage_url")),
        "concepts": as_list(row.get("concepts"))[:8],
        "source": clean(row.get("source")) or "OpenAlex Authors",
        "search": clean(row.get("search")) or clean(query),
    }


def parse_authors(response: object, query: str = "") -> list[dict]:
    """Accept the dataset JSON array, a single item, or a wrapped data object."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("status") == "no_results":
            continue
        author = normalize_author(row, query)
        if not author["openalex_id"]:
            continue
        key = author_key(author)
        if key in seen:
            continue
        seen.add(key)
        out.append(author)
    out.sort(key=lambda row: (
        -(row["cited_by_count"] if row["cited_by_count"] is not None else -1),
        -(row["works_count"] if row["works_count"] is not None else -1),
        row["display_name"].lower(),
        row["search"].lower(),
    ))
    return out


def _snapshot_of(entry: dict) -> dict:
    return {
        "openalex_id": clean(entry.get("openalex_id")),
        "display_name": clean(entry.get("display_name")),
        "display_name_alternatives": as_list(entry.get("display_name_alternatives")),
        "works_count": to_int_or_none(entry.get("works_count")),
        "cited_by_count": to_int_or_none(entry.get("cited_by_count")),
        "country_code": clean(entry.get("country_code")),
        "ror": clean(entry.get("ror")),
        "homepage_url": clean(entry.get("homepage_url")),
        "concepts": as_list(entry.get("concepts"))[:8],
        "source": clean(entry.get("source")) or "OpenAlex Authors",
        "search": clean(entry.get("search")),
    }


def detect_changes(
    rows: list[dict],
    state: object,
    *,
    observed_at: str = "",
) -> tuple[list[dict], dict]:
    """Compare normalized authors with the previous snapshot keyed by search and OpenAlex ID."""
    previous_state = state if isinstance(state, dict) else {}
    next_state = {
        key: dict(value) if isinstance(value, dict) else value
        for key, value in previous_state.items()
    }
    now = observed_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    changes: list[dict] = []
    seen_keys: set[str] = set()
    for raw in rows:
        if not isinstance(raw, dict) or raw.get("status") == "no_results":
            continue
        author = normalize_author(raw)
        if not author["openalex_id"]:
            continue
        key = author_key(author)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        prev = previous_state.get(key)
        if not isinstance(prev, dict):
            next_state[key] = {**author, "first_seen": now, "last_seen": now}
            changes.append({
                **author,
                "change_type": "new",
                "changed_fields": [],
                "previous": {},
                "works_delta": 0,
                "cited_by_delta": 0,
                "first_seen": now,
                "last_seen": now,
            })
            continue
        before = _snapshot_of(prev)
        changed_fields: list[str] = []
        for field in (
            "display_name",
            "works_count",
            "cited_by_count",
            "country_code",
            "ror",
            "homepage_url",
            "concepts",
        ):
            if before[field] != author[field]:
                changed_fields.append(field)
        first_seen = clean(prev.get("first_seen")) or now
        if not changed_fields:
            next_state[key] = {
                **author,
                "first_seen": first_seen,
                "last_seen": now,
            }
            continue
        previous = {field: before[field] for field in changed_fields}
        works_delta = (author["works_count"] or 0) - (before["works_count"] or 0)
        cited_by_delta = (author["cited_by_count"] or 0) - (before["cited_by_count"] or 0)
        next_state[key] = {**author, "first_seen": first_seen, "last_seen": now}
        changes.append({
            **author,
            "change_type": "updated",
            "changed_fields": changed_fields,
            "previous": previous,
            "works_delta": works_delta,
            "cited_by_delta": cited_by_delta,
            "first_seen": first_seen,
            "last_seen": now,
        })

    try:
        now_stamp = datetime.fromisoformat(now.replace("Z", "+00:00")).timestamp()
    except ValueError:
        now_stamp = datetime.now(timezone.utc).timestamp()
    cutoff = now_stamp - STATE_MAX_AGE_DAYS * 24 * 60 * 60
    for key in list(next_state):
        entry = next_state[key]
        if not isinstance(entry, dict):
            continue
        seen = clean(entry.get("last_seen"))
        if not seen:
            continue
        try:
            stamp = datetime.fromisoformat(seen.replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        if stamp < cutoff:
            next_state.pop(key, None)

    changes.sort(key=lambda row: (
        0 if row["change_type"] == "new" else 1,
        -(row["cited_by_count"] if row["cited_by_count"] is not None else -1),
        row["display_name"].lower(),
        row["search"].lower(),
    ))
    return changes, next_state


def format_digest(changes: list[dict]) -> str:
    if not changes:
        return "OpenAlex author monitor: no changes"
    counts = {"new": 0, "updated": 0}
    for change in changes:
        counts[change.get("change_type")] = counts.get(change.get("change_type"), 0) + 1
    parts = []
    if counts["new"]:
        parts.append(f"{counts['new']} new")
    if counts["updated"]:
        parts.append(f"{counts['updated']} updated")
    subject = "OpenAlex author monitor: " + ", ".join(parts)
    lines = []
    for index, change in enumerate(changes, start=1):
        status = change.get("change_type") or "changed"
        if status == "updated":
            bits = []
            previous = change.get("previous") or {}
            changed_fields = change.get("changed_fields") or []
            if "works_count" in changed_fields:
                bits.append(
                    f"works_count {previous.get('works_count') if previous.get('works_count') is not None else '?'}"
                    f" -> {change.get('works_count') if change.get('works_count') is not None else '?'}"
                )
            if "cited_by_count" in changed_fields:
                bits.append(
                    f"cited_by_count {previous.get('cited_by_count') if previous.get('cited_by_count') is not None else '?'}"
                    f" -> {change.get('cited_by_count') if change.get('cited_by_count') is not None else '?'}"
                )
            others = [field for field in changed_fields if field not in ("works_count", "cited_by_count")]
            if others:
                bits.append(", ".join(others))
            status = "updated: " + "; ".join(bits)
        meta = []
        if change.get("search"):
            meta.append(f"query {change['search']}")
        meta.append(f"{change.get('works_count') or 0} works")
        meta.append(f"{change.get('cited_by_count') or 0} citations")
        if change.get("country_code"):
            meta.append(str(change["country_code"]))
        block = [
            f"{index}. {change.get('display_name') or '?'} ({status})",
            " | ".join(meta),
        ]
        if change.get("concepts"):
            block.append("concepts: " + ", ".join(change["concepts"]))
        if change.get("homepage_url"):
            block.append(str(change["homepage_url"]))
        block.append(str(change.get("openalex_id") or ""))
        lines.append("\n".join(block))
    return subject + "\n\n" + "\n\n".join(lines) + f"\n\nPowered by {ACTOR_URL}"


def request_authors(endpoint: str, payload: dict, token: str, *, probe: bool = False, timeout: int = 300) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "openalex-authors-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<OPENALEX_EOF\n{value}\nOPENALEX_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def load_state(path: str) -> dict:
    if not path:
        return {}
    state_path = pathlib.Path(path)
    if not state_path.is_file():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"state file {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"state file {path} must contain a JSON object keyed by author")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the OpenAlex Authors Scraper Actor and save new or changed researcher profiles.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("OPENALEX_APIFY_TOKEN"))
    parser.add_argument("--queries", default=os.environ.get("OPENALEX_QUERIES", DEFAULT_QUERIES))
    parser.add_argument("--max-results", type=int, default=env_int("OPENALEX_MAX_RESULTS", 10))
    parser.add_argument("--state-file", default=os.environ.get("OPENALEX_STATE_FILE", ""))
    parser.add_argument("--output", default=os.environ.get("OPENALEX_OUTPUT_PATH", "openalex-authors.json"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("OPENALEX_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor inputs and exit without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(queries=args.queries, max_results=args.max_results)
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(json.dumps({"endpoint": args.endpoint, "requests": payload["requests"]}, indent=2))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    rows: list[dict] = []
    try:
        for request_input in payload["requests"]:
            response = request_authors(args.endpoint, request_input, args.token, probe=args.probe)
            rows.extend(parse_authors(response, query=request_input["query"]))
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    state = load_state(args.state_file)
    changes, next_state = detect_changes(rows, state)
    digest = format_digest(changes)
    new_count = sum(1 for change in changes if change.get("change_type") == "new")
    updated_count = sum(1 for change in changes if change.get("change_type") == "updated")

    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(changes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.state_file:
        state_path = pathlib.Path(args.state_file)
        if state_path.parent and not state_path.parent.exists():
            state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(next_state, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

    print(digest)
    print(f"\nSaved {len(changes)} new or changed researcher profiles to {output_path}")
    if args.github_output:
        write_github_output(
            args.github_output,
            {
                "count": str(len(changes)),
                "new_count": str(new_count),
                "updated_count": str(updated_count),
                "digest": digest,
                "output_path": str(output_path),
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
