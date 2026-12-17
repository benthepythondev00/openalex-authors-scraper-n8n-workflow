#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "openalex-author-profile-monitor.json"
ACTOR_URL = "https://apify.com/benthepythondev/openalex-authors-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_openalex_authors.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_openalex_authors", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Monitor OpenAlex author profiles with Slack and Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        expected = {
            "Weekly schedule",
            "Set monitoring settings",
            "Split search queries",
            "Run OpenAlex Authors Scraper",
            "Detect author changes",
            "Send Slack digest",
            "Split author rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Weekly schedule"]["main"][0][0]["node"],
            "Set monitoring settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set monitoring settings"]["main"][0][0]["node"],
            "Split search queries",
        )
        self.assertEqual(
            self.workflow["connections"]["Split search queries"]["main"][0][0]["node"],
            "Run OpenAlex Authors Scraper",
        )
        self.assertEqual(
            self.workflow["connections"]["Run OpenAlex Authors Scraper"]["main"][0][0]["node"],
            "Detect author changes",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Detect author changes"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split author rows"])
        self.assertEqual(
            self.workflow["connections"]["Split author rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 5)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set monitoring settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "queries": "string",
            "maxResults": "number",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)

    def test_split_node_reads_settings(self):
        code = self.nodes["Split search queries"]["parameters"]["jsCode"]
        for needle in ("Set monitoring settings", "queries", "maxResults", "slackWebhookUrl", "At most 20"):
            self.assertIn(needle, code)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run OpenAlex Authors Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/actors/benthepythondev~openalex-authors-scraper/run-sync-get-dataset-items?timeout=300&format=json&clean=true",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        for field in ("query", "maxResults"):
            self.assertIn(field, body)

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_and_parse(self):
        payload = self.runner.build_input(
            queries="Jennifer Doudna, George Davey Smith\nJennifer Doudna",
            max_results=25,
        )
        self.assertEqual(
            payload["queries"],
            ["Jennifer Doudna", "George Davey Smith"],
        )
        self.assertEqual(
            payload["requests"],
            [
                {"query": "Jennifer Doudna", "maxResults": 25},
                {"query": "George Davey Smith", "maxResults": 25},
            ],
        )
        for bad in (
            {"queries": "", "max_results": 10},
            {"queries": " , \n ", "max_results": 10},
            {"queries": "a" * 121, "max_results": 10},
            {"queries": ", ".join(f"q{i}" for i in range(21)), "max_results": 10},
            {"queries": "smith", "max_results": 0},
            {"queries": "smith", "max_results": 1001},
            {"queries": "smith", "max_results": "many"},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_input(**bad)
        rows = self.runner.parse_authors(
            [
                {"openalex_id": "https://openalex.org/A1", "display_name": "Low", "works_count": 1, "cited_by_count": 5, "search": "smith", "concepts": ["Medicine"]},
                {"status": "no_results"},
                {"openalex_id": "https://openalex.org/A2", "display_name": "High", "works_count": 10, "cited_by_count": 500, "search": "smith"},
                {"openalex_id": "https://openalex.org/A2", "display_name": "Duplicate", "works_count": 1, "cited_by_count": 1, "search": "smith"},
                {"display_name": "Missing id"},
            ]
        )
        self.assertEqual([row["display_name"] for row in rows], ["High", "Low"])
        wrapped = self.runner.parse_authors({"data": rows})
        self.assertEqual(len(wrapped), 2)
        single = self.runner.parse_authors(rows[0])
        self.assertEqual(len(single), 1)
        fallback = self.runner.parse_authors(
            [{"openalex_id": "https://openalex.org/A3", "display_name": "Fallback"}],
            query="Doudna",
        )
        self.assertEqual(fallback[0]["search"], "Doudna")
        self.assertEqual(fallback[0]["source"], "OpenAlex Authors")

    def test_runner_detect_changes_and_digest(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        at = "2026-12-17T10:00:00+00:00"
        changes, state = self.runner.detect_changes(rows, {}, observed_at=at)
        self.assertEqual(len(changes), 5)
        self.assertEqual(changes[0]["display_name"], "George Davey Smith")
        self.assertEqual(changes[0]["change_type"], "new")
        self.assertEqual(changes[0]["first_seen"], at)
        self.assertEqual(state["smith||https://openalex.org/A5013184354"]["first_seen"], at)
        digest = self.runner.format_digest(changes)
        self.assertIn("OpenAlex author monitor: 5 new", digest)
        self.assertIn("1. George Davey Smith (new)", digest)
        self.assertIn("query smith | 3260 works | 437126 citations", digest)
        self.assertIn(ACTOR_URL, digest)
        self.assertEqual(self.runner.format_digest([]), "OpenAlex author monitor: no changes")

        later = "2026-12-18T10:00:00+00:00"
        no_changes, state = self.runner.detect_changes(rows, state, observed_at=later)
        self.assertEqual(no_changes, [])
        self.assertEqual(state["smith||https://openalex.org/A5013184354"]["last_seen"], later)
        self.assertEqual(state["smith||https://openalex.org/A5013184354"]["first_seen"], at)

        grown = [dict(rows[0], works_count=3262, cited_by_count=437200)] + rows[1:]
        changes, state = self.runner.detect_changes(grown, state, observed_at="2026-12-19T10:00:00+00:00")
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["change_type"], "updated")
        self.assertEqual(changes[0]["changed_fields"], ["works_count", "cited_by_count"])
        self.assertEqual(changes[0]["works_delta"], 2)
        self.assertEqual(changes[0]["cited_by_delta"], 74)
        self.assertEqual(changes[0]["previous"]["cited_by_count"], 437126)
        digest = self.runner.format_digest(changes)
        self.assertIn("OpenAlex author monitor: 1 updated", digest)
        self.assertIn("George Davey Smith (updated: works_count 3260 -> 3262; cited_by_count 437126 -> 437200)", digest)

        retagged = [dict(grown[0], concepts=["Medicine", "Biology", "Genomics"])] + grown[1:]
        changes, state = self.runner.detect_changes(retagged, state, observed_at="2026-12-20T10:00:00+00:00")
        self.assertEqual(changes[0]["changed_fields"], ["concepts"])
        self.assertIn("updated: concepts", self.runner.format_digest(changes))

        duplicate_changes, _ = self.runner.detect_changes([rows[0], rows[0]], {}, observed_at=at)
        self.assertEqual(len(duplicate_changes), 1)
        self.assertEqual(self.runner.detect_changes([{"status": "no_results"}], {})[0], [])
        self.assertEqual(self.runner.detect_changes([{"display_name": "No id"}], {})[0], [])

        stale_state = {
            **state,
            "old||https://openalex.org/A1": {
                "openalex_id": "https://openalex.org/A1",
                "display_name": "Old",
                "search": "old",
                "last_seen": "2026-01-01T00:00:00+00:00",
            },
        }
        _, pruned = self.runner.detect_changes(rows, stale_state, observed_at="2026-06-01T10:00:00+00:00")
        self.assertNotIn("old||https://openalex.org/A1", pruned)

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--queries", "Doudna, George Davey Smith",
                "--max-results", "15",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(
            data["requests"],
            [
                {"query": "Doudna", "maxResults": 15},
                {"query": "George Davey Smith", "maxResults": 15},
            ],
        )

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint(self):
        captured = []
        source_rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                captured.append({
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "probe": self.headers.get("X-IE-Probe"),
                    "body": body,
                })
                rows = [
                    {**row, "search": body.get("query", row.get("search"))}
                    for row in source_rows[: body.get("maxResults", 2)]
                ]
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "authors.json"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                state_path = pathlib.Path(tmp) / "state.json"
                env = {k: v for k, v in os.environ.items() if k != "APIFY_TOKEN"}
                args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--queries", "smith, Doudna",
                    "--max-results", "2",
                    "--state-file", str(state_path),
                    "--output", str(out_path),
                    "--github-output", str(gh_path),
                    "--probe",
                ]
                proc = subprocess.run(
                    args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(len(captured), 2)
                self.assertEqual(captured[0]["auth"], "Bearer test-token")
                self.assertEqual(captured[0]["probe"], "1")
                self.assertIn("timeout=300", captured[0]["path"])
                self.assertEqual(captured[0]["body"], {"query": "smith", "maxResults": 2})
                self.assertEqual(captured[1]["body"], {"query": "Doudna", "maxResults": 2})
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 4)
                self.assertEqual({row["search"] for row in written}, {"smith", "Doudna"})
                self.assertEqual(written[0]["display_name"], "George Davey Smith")
                self.assertEqual(written[0]["openalex_id"], "https://openalex.org/A5013184354")
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=4", gh_text)
                self.assertIn("new_count=4", gh_text)
                self.assertIn("updated_count=0", gh_text)
                self.assertIn("OPENALEX_EOF", gh_text)
                state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(len(state), 4)

                gh_path2 = pathlib.Path(tmp) / "github-output-2.txt"
                out_path2 = pathlib.Path(tmp) / "authors-2.json"
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--token", "test-token",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--queries", "smith, Doudna",
                        "--max-results", "2",
                        "--state-file", str(state_path),
                        "--output", str(out_path2),
                        "--github-output", str(gh_path2),
                        "--probe",
                    ],
                    cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("OpenAlex author monitor: no changes", proc.stdout)
                gh_text2 = gh_path2.read_text(encoding="utf-8")
                self.assertIn("count=0", gh_text2)
                self.assertEqual(len(json.loads(state_path.read_text(encoding="utf-8"))), 4)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            proc = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 5)
        required = {"openalex_id", "display_name", "works_count", "cited_by_count", "source", "search"}
        for row in rows:
            self.assertTrue(required.issubset(row), required - set(row))
            self.assertNotEqual(row.get("status"), "no_results")
        self.assertEqual(rows[0]["openalex_id"], "https://openalex.org/A5013184354")
        self.assertEqual(rows[0]["display_name"], "George Davey Smith")
        self.assertGreater(rows[0]["cited_by_count"], 0)
        input_example = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(input_example, {"query": "smith", "maxResults": 5})
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/openalex-authors-scraper")
        self.assertEqual(snapshot["actor_id"], "n8qYZiYUZBbvlNEjm")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        prices = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertIn("apify-default-dataset-item", prices)
        self.assertGreater(prices["apify-default-dataset-item"], 0)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("n8n", readme)
        self.assertIn(ACTOR_URL, readme)
        self.assertIn("Import from File", readme)
        self.assertIn("Authorization: Bearer", readme)
        self.assertIn("GitHub Action", readme)
        self.assertIn("FAQ", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("n8n", llms)
        self.assertIn(ACTOR_URL, llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("using: composite", action)
        self.assertIn("apify_token", action)
        self.assertIn("github.action_path", action)
        self.assertIn("state_file", action)
        self.assertIn("output_path", action)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in ("# Listing research:", "## Search terms", "## Rivals", "## Applied", "## Feature baseline", "## AI search"):
            self.assertIn(heading, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in ("github.io", "stripe.com", "gumroad.com", "rapidapi.com", "paypal.com", "lemonsqueezy", "apify_api_"):
                self.assertNotIn(bad, text.lower(), f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
