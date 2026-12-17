# OpenAlex Author Profile Monitor with n8n, Slack and Google Sheets

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [OpenAlex Authors Scraper](https://apify.com/benthepythondev/openalex-authors-scraper) Apify Actor for one or more search queries, compare each researcher profile with the previous run, and send new profiles plus works count, citation count and concept changes to Slack with optional Google Sheets rows. It is built for research offices, grant and partnership teams, recruiters, scientometrics analysts and developers who track researchers and citations over time.

The workflow needs one Apify API token and n8n workflow static data. It needs no OpenAlex API key, database, LLM key or separate scraping code. OpenAlex data is CC0 and the Actor reads the public OpenAlex API without a login or cookie.

## What is in this repository

- `workflows/openalex-author-profile-monitor.json`: importable n8n workflow with sticky notes, a Set node for every search setting, one Actor request per query, snapshot diffing, a Slack digest and Google Sheets append.
- `action.yml` and `scripts/run_openalex_authors.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, keep changes in a JSON state file, and write a JSON array of changed profiles plus a plain-text digest.
- `examples/real-run.json`: five real author rows returned by the live Actor run on 17 December 2026 (run `LCEZETceLatQFnxsC`, dataset `nKmFyW4GoVTaRCFSz`) for the input `{"query": "smith", "maxResults": 5}`.
- `examples/input-real-run.json`: the input used for that live run.
- `data/actor.json`: snapshot of the public Apify Store metadata and current pricing events.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the committed real run and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never put a token in the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/openalex-author-profile-monitor.json`.
3. Open **Set monitoring settings** and edit `queries`, `maxResults` and `slackWebhookUrl`. The defaults search `Jennifer Doudna` and `George Davey Smith`, request up to 10 authors per query and leave a placeholder Slack webhook.
4. Select your Header Auth credential on **Run OpenAlex Authors Scraper**.
5. Replace the Google Sheet ID on **Append to Google Sheets** or disable that node if you only need the Slack digest.
6. Click **Execute workflow** once to seed the snapshot, then activate **Weekly schedule**.

If no authors are returned, or every returned profile matches the snapshot, the Code node returns no items and the Slack and Google Sheets nodes are skipped.

## Monitoring settings

| Setting | Default | What it does |
|---|---|---|
| `queries` | `Jennifer Doudna, George Davey Smith` | Comma or newline separated researcher names or OpenAlex search terms. Duplicates are removed; at most 20 queries per run. Each query is sent as its own Actor input. |
| `maxResults` | `10` | Maximum OpenAlex author profiles requested per query, from 1 to 1000. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The workflow passes each query to the Actor as `{"query": "<term>", "maxResults": <number>}`.

## Output fields

Each new or changed author becomes one row. The Slack digest shows the subject, works and citation counts, concepts and the OpenAlex URL.

| Field | Example |
|---|---|
| `change_type` | `new` or `updated` |
| `changed_fields` | `["works_count", "cited_by_count"]` for an updated profile, `[]` for a new profile |
| `previous` | Previous values for the changed fields, for example `{"works_count": 3260, "cited_by_count": 437126}` |
| `works_delta` | `2` when works count grew by two |
| `cited_by_delta` | `74` when citation count grew by 74 |
| `openalex_id` | `https://openalex.org/A5013184354` |
| `display_name` | `George Davey Smith` |
| `display_name_alternatives` | List of name variants returned by OpenAlex |
| `works_count` | `3260` |
| `cited_by_count` | `437126` |
| `country_code` | Two-letter country code when OpenAlex returns one |
| `ror` | Institution ROR URL when OpenAlex returns one |
| `homepage_url` | Profile homepage when OpenAlex returns one |
| `concepts` | Up to eight field names, for example `["Medicine", "Biology", "Internal medicine", "Genetics", "Gene"]` |
| `search` | The query that returned the author, for example `smith` |
| `source` | `OpenAlex Authors` |
| `first_seen` | Timestamp when the snapshot first saw this author for the query |
| `last_seen` | Timestamp of the latest run that returned this author |

## How change detection works

The snapshot is keyed by search query and OpenAlex ID. The first run marks every returned profile as `new`. Later runs mark a profile `updated` when its `works_count`, `cited_by_count`, `display_name`, `country_code`, `ror`, `homepage_url` or `concepts` differ from the stored values, and record the previous values plus `works_delta` and `cited_by_delta`. The digest lists new profiles before updated profiles, sorted by citation count.

Removed authors are not reported, because result caps and OpenAlex ranking changes can move a profile in and out of the returned rows without the researcher changing. In n8n the snapshot lives in workflow static data. In the GitHub Action it lives in a JSON state file. State entries not seen for 90 days are pruned. Deduplication and comparison run after the Actor returns rows, so a scheduled run still pays Actor per-result charges for every row the Actor saves, including rows the workflow already saw.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: OpenAlex author monitor

on:
  schedule:
    - cron: "0 8 * * 1"
  workflow_dispatch:

jobs:
  openalex:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: benthepythondev00/openalex-authors-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          queries: "Jennifer Doudna, George Davey Smith"
          max_results: "10"
          state_file: openalex-authors-state.json
          output_path: openalex-authors.json
```

The Action writes the JSON array to `output_path` and exposes five outputs: `count`, `new_count`, `updated_count`, `digest` and `output_path`. Commit the state file or cache it between workflow runs so later runs compare against the previous snapshot.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_openalex_authors.py \
  --queries "Jennifer Doudna, George Davey Smith" \
  --max-results 10 \
  --state-file openalex-authors-state.json \
  --output openalex-authors.json
```

Add `--dry-run` to print the Actor inputs without making a request.

## Cost

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing. On 17 December 2026 the Apify Store page listed the Actor from $2.00 per 1,000 results. The active pricing events on that date were $0.00005 per run start and $0.0025 per saved author on the Free plan, with lower per-result tiers on Bronze ($0.00225), Silver ($0.002125) and Gold ($0.002). Each query in `queries` is a separate Actor run, so two queries with `maxResults` set to 10 cost up to 20 result events plus two start events, about $0.0501 on the Free plan. Check the [Actor page](https://apify.com/benthepythondev/openalex-authors-scraper) for current rates before your first paid run.

## Data source and terms

OpenAlex records are released under the [CC0 public-domain dedication](https://creativecommons.org/publicdomain/cc0/), including commercial reuse and redistribution. Recommended attribution is `Data from OpenAlex (openalex.org), CC0`. The OpenAlex API is free to start without a key; a free OpenAlex account key raises the daily API budget to $1 of usage per day ([OpenAlex API reference](https://help.openalex.org/api/), [OpenAlex access pricing](https://help.openalex.org/access/pricing/)). This bundle does not call OpenAlex directly. The Actor calls the public OpenAlex API, so the workflow needs only an Apify token and no OpenAlex key, login or cookie.

## Compared with other n8n and GitHub options

| Option | What it offers | How this repository differs |
|---|---|---|
| [OpenAlex literature monitor n8n template 22148](https://n8n.io/workflows/22148-monitor-autism-and-urban-mobility-literature-with-openalex-and-data-tables/) | Free n8n template that monitors autism and urban mobility literature with OpenAlex and Data Tables; 0 views on 17 December 2026. | Monitors researcher profiles and citation counts rather than paper lists, runs the maintained Apify Actor through one synchronous HTTP node, and ships a Slack digest plus Google Sheets append. |
| [themineworks/openalex-scholarly-works](https://apify.com/themineworks/openalex-scholarly-works) | Apify Actor for OpenAlex works with 20 fields, filters and open access links; from $0.60 per 1,000 works; 42 total users and 10 monthly users on 17 December 2026. | Focuses on author profile monitoring with cross-run diffs and workflow delivery. It does not ship an n8n workflow or GitHub Action. |
| [shahidirfan/OpenAlex-Scraper](https://apify.com/shahidirfan/openalex-scraper) | Apify Actor for works, authors, institutions, venues, concepts and publishers; pay-per-usage, 5.00 stars from 1 rating, 38 total users on 17 December 2026. Its page says `Use an author's name; this is not a subject-expertise filter`. | Wraps the `benthepythondev` author search in an importable workflow and Action with snapshot diffing, deltas and delivery. |
| [ryanclinton/openalex-research-search](https://apify.com/ryanclinton/openalex-research-search) | Apify Actor for field-normalized paper intelligence with FWCI; from $2.00 per 1,000 papers; 10 total users on 17 December 2026. Its README mentions a downstream Dify, n8n or agent node but ships no importable n8n workflow. | Ships the ready n8n workflow and GitHub Action with a state file, Slack digest and Google Sheets rows. |
| [Ernakh/radar-academico-n8n-OpenAlex](https://github.com/Ernakh/radar-academico-n8n-OpenAlex) | Small GitHub repository with an n8n OpenAlex radar flow; 1 star, MIT, no description on 17 December 2026. | Packages an MIT workflow, composite Action, CLI runner, snapshot check and offline tests in one release. |
| [n8n template 8012](https://n8n.io/workflows/8012-automate-linkedin-profile-research-and-email-outreach-with-apify-gemini-and-sheets/) | LinkedIn profile research and outreach with Apify, Gemini and Sheets. | No LLM key, no outreach, and the focus is OpenAlex author metrics rather than profile research. |

## FAQ

### What does the workflow return?

One row per new or changed OpenAlex author profile with the OpenAlex ID, display name, name variants, works count, citation count, country code, ROR, homepage, concepts, search query, first seen timestamp, last seen timestamp, change type, changed fields, previous values, works delta and citation delta.

### Does it send only new or changed profiles?

Yes. The Code node stores seen profiles in n8n workflow static data, or the GitHub Action stores them in a JSON state file. Repeated runs skip unchanged profiles and send nothing when no profile changed.

### Does it need an OpenAlex API key, login or cookie?

No. The Actor reads the public OpenAlex API. The only external credential is an Apify API token. Slack and Google Sheets are optional destinations. There is no database or AI provider key.

### How much does a run cost?

Apify pay-per-event pricing applies: a start event plus one per-result event for every author saved to the dataset. On 17 December 2026 the Free plan rate was $0.00005 per run start and $0.0025 per saved author. Each query in `queries` starts its own run. See the [OpenAlex Authors Scraper Actor page](https://apify.com/benthepythondev/openalex-authors-scraper) for current prices and plan discounts.

### Can I monitor several researcher names at once?

Yes. Put up to 20 queries in `queries`, separated by commas or newlines. Each query becomes a separate Actor input and the snapshot keeps results per query and OpenAlex ID.

### What counts as a change?

A profile is `updated` when `works_count`, `cited_by_count`, `display_name`, `country_code`, `ror`, `homepage_url` or `concepts` differs from the stored snapshot. Works and citation changes include `works_delta` and `cited_by_delta`.

### Why does it not report removed authors?

Result caps and ranking shifts can move a profile out of a query's results without any change to the researcher. Reporting removals would create false alerts, so the workflow reports new and changed profiles only.

### What happens when OpenAlex returns no authors?

The Actor returns an empty dataset or a `{"status": "no_results"}` marker. The Code node ignores the marker and returns no items, so no Slack message or Sheets row is sent.

### Can I run it from GitHub Actions?

Yes. Use `benthepythondev00/openalex-authors-scraper-n8n-workflow@v1.0.0` with an Apify token, queries, a state file and an output path. The Action writes a JSON array and a plain-text digest and exposes counts as step outputs.

## Development

```bash
python3 -m unittest discover -s tests -v
node tests/workflow_code_harness.mjs
python3 scripts/generate_snapshot.py --check
```

The test suite validates the workflow structure, query splitting, input mapping, empty-result handling, snapshot diffing, works and citation deltas, concept changes, state pruning, digest format, mock HTTP requests, the committed real run and the live Actor snapshot.

## Attribution

Built on the **OpenAlex Authors Scraper** Actor by benthepythondev on Apify: [https://apify.com/benthepythondev/openalex-authors-scraper](https://apify.com/benthepythondev/openalex-authors-scraper). Use the Actor page for the live input schema, output schema and pricing. Data from OpenAlex (openalex.org), CC0.
