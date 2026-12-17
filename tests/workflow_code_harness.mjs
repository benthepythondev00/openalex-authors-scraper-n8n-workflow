import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'openalex-author-profile-monitor.json'), 'utf8')
);
const detectNode = workflow.nodes.find((item) => item.name === 'Detect author changes');
const splitNode = workflow.nodes.find((item) => item.name === 'Split search queries');
assert.ok(detectNode, 'workflow must contain the Detect author changes Code node');
assert.ok(splitNode, 'workflow must contain the Split search queries Code node');
const detectCode = detectNode.parameters.jsCode;
const splitCode = splitNode.parameters.jsCode;
const sampleRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'real-run.json'), 'utf8')
);

const settings = {
  queries: 'smith',
  maxResults: 5,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runSplit(config) {
  const $ = (name) => {
    assert.equal(name, 'Set monitoring settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$', splitCode);
  return fn($);
}

function runDetect(input, staticData, config = settings, requests = [{ json: { query: 'smith' } }]) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    if (name === 'Set monitoring settings') return { first: () => ({ json: config }) };
    if (name === 'Split search queries') return { all: () => requests };
    throw new Error(`unexpected node lookup: ${name}`);
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', detectCode);
  return fn($input, $getWorkflowStaticData, $);
}

// Split node turns comma and newline separated queries into one Actor request per query.
const split = runSplit({
  queries: 'Doudna, George Davey Smith\nDoudna',
  maxResults: 7,
  slackWebhookUrl: settings.slackWebhookUrl,
});
assert.equal(split.length, 2);
assert.equal(split[0].json.query, 'Doudna');
assert.equal(split[1].json.query, 'George Davey Smith');
assert.equal(split[0].json.maxResults, 7);
assert.equal(split[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.throws(() => runSplit({ queries: ' , ', maxResults: 5 }), /at least one search query/i);

// First run: every returned author is new, ranked by citation count, with real facts.
const state = {};
let out = runDetect([sampleRows], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.new_count, 5);
assert.equal(out[0].json.updated_count, 0);
assert.equal(out[0].json.subject, 'OpenAlex author monitor: 5 new');
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.equal(out[0].json.authors[0].display_name, 'George Davey Smith');
assert.equal(out[0].json.authors[0].openalex_id, 'https://openalex.org/A5013184354');
assert.equal(out[0].json.authors[0].works_count, 3260);
assert.equal(out[0].json.authors[0].cited_by_count, 437126);
assert.equal(out[0].json.authors[0].change_type, 'new');
assert.ok(out[0].json.digest.includes('1. George Davey Smith (new)'));
assert.ok(out[0].json.digest.includes('query smith | 3260 works | 437126 citations'));
assert.ok(out[0].json.digest.includes('concepts: Medicine, Biology'));
assert.ok(out[0].json.digest.includes('https://openalex.org/A5013184354'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/openalex-authors-scraper'));
assert.equal(Object.keys(state.openAlexAuthorsSeen).length, 5);
const firstKey = 'smith||https://openalex.org/A5013184354';
assert.ok(state.openAlexAuthorsSeen[firstKey].first_seen);
assert.ok(state.openAlexAuthorsSeen[firstKey].last_seen);

// Second run with the same rows returns no items, so Slack and Sheets are skipped.
assert.deepEqual(runDetect([sampleRows], state), []);

// Works and citation count changes are reported with deltas and previous values.
const grown = sampleRows.map((row, index) => (
  index === 0 ? { ...row, works_count: 3262, cited_by_count: 437200 } : row
));
out = runDetect([grown], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.updated_count, 1);
assert.equal(out[0].json.subject, 'OpenAlex author monitor: 1 updated');
assert.equal(out[0].json.authors[0].change_type, 'updated');
assert.deepEqual(out[0].json.authors[0].changed_fields, ['works_count', 'cited_by_count']);
assert.equal(out[0].json.authors[0].works_delta, 2);
assert.equal(out[0].json.authors[0].cited_by_delta, 74);
assert.equal(out[0].json.authors[0].previous.works_count, 3260);
assert.equal(out[0].json.authors[0].previous.cited_by_count, 437126);
assert.ok(out[0].json.digest.includes('George Davey Smith (updated: works_count 3260 -> 3262; cited_by_count 437126 -> 437200)'));
assert.deepEqual(runDetect([grown], state), []);

// A concepts change is reported as updated without a numeric delta.
const retagged = grown.map((row, index) => (
  index === 0 ? { ...row, concepts: ['Medicine', 'Biology', 'Genomics'] } : row
));
out = runDetect([retagged], state);
assert.equal(out.length, 1);
assert.deepEqual(out[0].json.authors[0].changed_fields, ['concepts']);
assert.equal(out[0].json.authors[0].works_delta, 0);
assert.ok(out[0].json.digest.includes('updated: concepts'));
assert.deepEqual(runDetect([retagged], state), []);

// A metadata change on display name is reported as updated.
const renamed = retagged.map((row, index) => (
  index === 0 ? { ...row, display_name: 'George Davey Smith (updated)' } : row
));
out = runDetect([renamed], state);
assert.equal(out[0].json.authors[0].change_type, 'updated');
assert.deepEqual(out[0].json.authors[0].changed_fields, ['display_name']);
assert.ok(out[0].json.digest.includes('George Davey Smith (updated) (updated: display_name)'));

// The Actor's empty-result marker, empty arrays and malformed rows are ignored.
assert.deepEqual(runDetect([{ status: 'no_results' }], {}), []);
assert.deepEqual(runDetect([], {}), []);
assert.deepEqual(runDetect([[{ display_name: 'No identifier' }]], {}), []);

// A single object response from the HTTP Request node is accepted.
out = runDetect([sampleRows[0]], {});
assert.equal(out.length, 1);
assert.equal(out[0].json.new_count, 1);

// Two queries return separate author entries and fall back to the request query.
const multiState = {};
const multi = runDetect(
  [
    [{ ...sampleRows[0], search: 'smith' }],
    [{ ...sampleRows[1], search: '' }],
  ],
  multiState,
  { ...settings, queries: 'smith, Doudna' },
  [{ json: { query: 'smith' } }, { json: { query: 'Doudna' } }]
);
assert.equal(multi.length, 1);
assert.equal(multi[0].json.count, 2);
const multiAuthors = multi[0].json.authors;
assert.equal(multiAuthors[0].search, 'smith');
assert.equal(multiAuthors[1].search, 'Doudna');
assert.notEqual(
  'smith||' + multiAuthors[0].openalex_id,
  'Doudna||' + multiAuthors[1].openalex_id
);

// State entries older than 90 days are pruned.
const stale = Date.now() - 100 * 24 * 60 * 60 * 1000;
const staleState = {
  openAlexAuthorsSeen: {
    'old||https://openalex.org/A1': { openalex_id: 'https://openalex.org/A1', search: 'old', last_seen: new Date(stale).toISOString() },
  },
};
out = runDetect([sampleRows[0]], staleState);
assert.equal(out.length, 1);
assert.ok(!('old||https://openalex.org/A1' in staleState.openAlexAuthorsSeen));
assert.ok('smith||https://openalex.org/A5013184354' in staleState.openAlexAuthorsSeen);

console.log('workflow code harness: all checks passed');
