# Listing research: OpenAlex Author Profile Monitor with n8n, Slack and Google Sheets (github)

Date: 2026-12-17
Store: github

## Search terms

- `openalex n8n`: rank before: not found of 9 (GitHub repository search 2026-12-17; n8n template search `openalex` returned `totalWorkflows: 1`)
- `openalex author scraper`: rank before: not found of 1 (GitHub repository search 2026-12-17)
- `openalex authors scraper`: rank before: not found of 1 (GitHub repository search 2026-12-17)
- `openalex researcher scraper`: rank before: not found of 4 (GitHub repository search 2026-12-17)
- `openalex workflow`: rank before: not found of 56 (GitHub repository search 2026-12-17)
- `openalex authors` in Apify Store: our Actor `benthepythondev/openalex-authors-scraper` rank before: not found of 100 (Apify Store API search 2026-12-17; `total` capped at 100); `researcher profile` in Apify Store: rank before: #12 of 100

## Rivals

- [OpenAlex Scraper | 20 Fields, Citations & OA, No API Key](https://apify.com/themineworks/openalex-scholarly-works): "Scrape 250M+ scholarly papers from OpenAlex as clean JSON"; from $0.60 per 1,000 work scraped; 42 total users and 10 monthly users on 17 December 2026; leads with works search, year and citation filters, open access links and MCP use, not author profile monitoring.
- [Academic Research MCP | 6 Tools: OpenAlex, PubMed, arXiv](https://apify.com/themineworks/academic-research-mcp): "Scholarly search for AI agents: OpenAlex works, Crossref metadata, arXiv preprints, OpenCitations graphs and PubMed, behind one MCP endpoint"; from $43.75 per 1,000 search_papers; 40 total users and 29 monthly users; leads with an MCP server and multi-database search.
- [OpenAlex Scraper](https://apify.com/shahidirfan/openalex-scraper): "Extract scholarly data from OpenAlex, titles, authors, institutions, venues, concepts"; pay per usage (free Actor, platform usage billed); 5.00 stars from 1 rating; 38 total users and 5 monthly users; leads with works, authors, institutions and sources in one entity picker and says of authors `Use an author's name; this is not a subject-expertise filter`.
- [Academic Research & Papers Scraper (OpenAlex)](https://apify.com/rupom888/academic-research-scraper): "Search 200M+ academic papers, researchers, and institutions via OpenAlex API"; from $1.00 per 1,000 results; 26 total users and 2 monthly users; leads with a scrapeType picker for works, authors, institutions or DOI lookup.
- [OpenAlex Scholarly Works Scraper](https://apify.com/parseforge/openalex-scraper): "Scrapes OpenAlex scholarly works, authors, institutions, sources, concepts, publishers, and funders"; from $8.00 per 1,000 results; 5.00 stars from 2 ratings; 20 total users and 0 monthly users; leads with all entity types and OpenAlex filter syntax.
- [OpenAlex Research Radar](https://apify.com/ryanclinton/openalex-research-search): "Understand a research field in one run: landmark and rising papers by field-normalized impact (FWCI)"; from $2.00 per 1,000 papers fetched; 10 total users and 0 monthly users; leads with paper intelligence and author, institution and funder graphs.
- [Monitor autism and urban mobility literature with OpenAlex and Data Tables](https://n8n.io/workflows/22148-monitor-autism-and-urban-mobility-literature-with-openalex-and-data-tables/): free n8n template, schedule and manual triggers, OpenAlex HTTP Request node, Data Tables; 0 views on 17 December 2026; leads with literature monitoring from the public OpenAlex API, not author profiles.
- [Ernakh/radar-academico-n8n-OpenAlex](https://github.com/Ernakh/radar-academico-n8n-OpenAlex): n8n OpenAlex radar repository, MIT, 1 star, no description on 17 December 2026; the GitHub search for `openalex n8n` returns 9 repositories and none ships a packaged workflow plus GitHub Action with tests.

## Applied

- Title: `OpenAlex Author Profile Monitor with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/openalex-authors-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/openalex-authors-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the OpenAlex Authors Scraper Apify Actor for one or more search queries, compare each researcher profile with the previous run, and send new profiles plus works count, citation count and concept changes to Slack with optional Google Sheets rows.
- Description: Leads with the concrete output (openalex_id, display_name, display_name_alternatives, works_count, cited_by_count, country_code, ror, homepage_url, concepts, search, change_type, changed_fields, previous, works_delta, cited_by_delta, first_seen, last_seen), both delivery paths (n8n and GitHub Action), per-query snapshot diffing and dated Apify cost facts. The FAQ answers cost, credentials, multiple queries, change rules, removed authors, empty runs and GitHub Actions.
- Why: none of the six Apify OpenAlex rivals ships an importable n8n workflow or GitHub Action with cross-run author profile diffs, and the only n8n OpenAlex template monitors literature through Data Tables rather than author metrics. This package combines the `benthepythondev` Actor's author search with deterministic new, works and citation change detection and Slack plus Sheets delivery in one MIT repository.

## Feature baseline

- Apify Actor run over HTTP with one Apify token: baseline (6 of 8 rivals; the six Apify actors; n8n template 22148 calls the public OpenAlex API directly); ours: yes, tested by `test_http_node_maps_inputs_to_actor` and `test_cli_against_mock_apify_endpoint`
- OpenAlex data returned without an OpenAlex API key or login: baseline (8 of 8 rivals; every rival page states no OpenAlex user key is needed); ours: yes, tested by `test_committed_real_run_and_snapshot` and the README terms section
- Structured author search inputs and rows: baseline (3 of 8 rivals: shahidirfan, rupom888, parseforge expose an authors entity; the others focus on works or MCP search); ours: yes, tested by `test_runner_build_and_parse` and `test_committed_real_run_and_snapshot`
- No LLM provider key required: baseline (8 of 8 rivals); ours: yes, no LLM key or provider appears in the bundle, checked by `test_docs_and_metadata`
- Scheduled trigger in the workflow: present in 1 of 8 rivals (n8n template 22148 has scheduleTrigger and manualTrigger); ours: yes, tested by `test_workflow_shape`
- Multi-query monitoring in one run: differentiator (0 of 8 rivals); ours: yes, tested by `test_split_node_reads_settings`, `test_code_node_harness` and `test_cli_dry_run`
- New author detection keyed by query and OpenAlex ID: differentiator (0 of 8 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_detect_changes_and_digest`
- Works count and citation count deltas with previous values: differentiator (0 of 8 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_detect_changes_and_digest`
- Concept and metadata change tracking: differentiator (0 of 8 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_detect_changes_and_digest`
- Slack digest plus Google Sheets rows: differentiator (0 of 8 rivals); ours: yes, configured in the workflow JSON and digest format tested by `test_code_node_harness` and `test_runner_detect_changes_and_digest`
- GitHub Action with persisted JSON state file and v1.0.0 release: differentiator (0 of 8 rivals); ours: yes, tested by `test_docs_and_metadata` and `test_cli_against_mock_apify_endpoint`
- 90-day state pruning: differentiator (0 of 8 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_detect_changes_and_digest`

## AI search (GEO/AEO)

- "How do I monitor an OpenAlex researcher's citations and works in n8n?": answered by the README intro, the "Quick start in n8n" steps and the workflow sticky note.
- "Is there an n8n workflow for OpenAlex author profiles?": answered by the README title, intro and `workflows/openalex-author-profile-monitor.json`.
- "How much does the OpenAlex Authors Scraper cost per run?": answered by the README "Cost" section with dated Free plan event prices and the Actor page link.
- "Does the OpenAlex Authors Scraper need an OpenAlex API key or login?": answered by the README "Data source and terms" section and FAQ "Does it need an OpenAlex API key, login or cookie?".
- "Can I run OpenAlex author monitoring from GitHub Actions?": answered by the README "GitHub Action" section and `action.yml`.
- "Why does the OpenAlex author monitor not report removed authors?": answered by the README "How change detection works" section and FAQ "Why does it not report removed authors?".

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
