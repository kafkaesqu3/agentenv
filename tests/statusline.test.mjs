import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { statusWidth } from '../lib/statusline/statusline-format.mjs';

const script = fileURLToPath(new URL('../lib/statusline/claude.mjs', import.meta.url));

function render(data, env = {}) {
  const result = spawnSync(process.execPath, [script], {
    input: typeof data === 'string' ? data : JSON.stringify(data),
    encoding: 'utf8', env: { ...process.env, COLUMNS: '200', NO_COLOR: '1', ...env },
  });
  assert.equal(result.status, 0, result.stderr);
  return result.stdout;
}

test('native metrics include context cost reasoning quotas tokens and cache', () => {
  const output = render({model:{display_name:'Opus'}, effort:{level:'high'}, thinking:{enabled:true},
    context_window:{used_percentage:25,remaining_percentage:75,context_window_size:200000,total_input_tokens:12000,total_output_tokens:3000},
    cost:{total_cost_usd:1.25,total_duration_ms:60000,total_lines_added:5,total_lines_removed:2},
    rate_limits:{five_hour:{used_percentage:0},seven_day:{used_percentage:50}},
    prompt_cache:{warm:true,ttl:'5m',expires_at:Math.floor(Date.now()/1000)+120},version:'2.2.0'});
  assert.ok(output.startsWith('[Opus] | high'), output);
  for (const part of [os.hostname(), '███░░░░░░░░░', 'ctx 25% used / 75% left', 'est. $1.25',
    '⏱ 1m00s', '12,000', '3,000', '5h 0%', '7d 50%', 'cache', '+5/-2']) assert.ok(output.includes(part), output);
});

test('missing metrics stay unavailable rather than fabricated zero', () => {
  const output = render({});
  assert.match(output, /ctx n\/a/);
  assert.doesNotMatch(output, /est\. \$/);
  assert.match(render({ context_window: { used_percentage: 0, remaining_percentage: 100 }, cost: { total_cost_usd: 0 } }),
    /ctx 0% used \/ 100% left \| est\. \$0\.00/);
});

test('shows the primary checkout name and the active worktree branch from a nested folder', t => {
  const temp = mkdtempSync(path.join(os.tmpdir(), 'agentenv-statusline-'));
  t.after(() => rmSync(temp, { recursive: true, force: true }));
  const main = path.join(temp, 'example-project');
  const linked = path.join(main, 'linked-worktree');
  const docs = path.join(linked, 'docs');
  const git = (...args) => {
    const result = spawnSync('git', ['-C', temp, ...args], { encoding: 'utf8' });
    assert.equal(result.status, 0, result.stderr);
  };
  git('init', '-q', '-b', 'main', main);
  git('-C', main, '-c', 'user.name=Statusline', '-c', 'user.email=statusline@example.invalid', '-c', 'commit.gpgsign=false',
    'commit', '-qm', 'Initial', '--allow-empty');
  git('-C', main, 'worktree', 'add', '-qb', 'acceptance', linked);
  mkdirSync(docs);
  assert.match(render({ workspace: { current_dir: docs } }), /📁 example-project\/docs \| 🌿 acceptance/);

  const scratch = path.join(temp, 'scratch');
  mkdirSync(scratch);
  const output = render({ workspace: { current_dir: scratch } });
  assert.match(output, /\bscratch\b/);
  assert.doesNotMatch(output, /acceptance|scratch\/scratch/);
});

test('labels an explicit gateway and leaves room for context and small cost on narrow terminals', () => {
  const data = { workspace: { project_dir: '/workspace' }, worktree: { branch: 'review' },
    model: { display_name: '大きいモデル' }, effort: { level: 'max' },
    context_window: { used_percentage: 53, remaining_percentage: 47 }, cost: { total_cost_usd: 0.003 } };
  const env = { AGENTENV_CLAUDE_PROVIDER: 'Team gateway' };
  assert.match(render(data, env), /Team gateway/);
  const output = render(data, { ...env, COLUMNS: '60' });
  const lines = output.trimEnd().split('\n');
  assert.equal(lines.length, 2);
  for (const line of lines) assert.ok(statusWidth(line) <= 56, line);
  assert.match(lines[0], /\[大きいモデル\].*📁 workspace.*🌿 review.*max/);
  assert.match(lines[1], /ctx 53% used \/ 47% left \| est\. <\$0\.01/);
});

test('context color follows remaining percentage and falls back to input and cache usage', () => {
  for (const [remaining, used, color] of [[75, 25, 32], [40, 60, 33], [15, 85, 31]]) {
    const output = render({
      workspace: { project_dir: '/workspace' }, worktree: { branch: 'main' },
      context_window: { remaining_percentage: remaining, used_percentage: 1 },
      cost: { total_cost_usd: 1, total_duration_ms: 125000 },
    }, { NO_COLOR: '' });
    assert.ok(output.includes(`\x1b[${color}m█`), output);
    assert.ok(output.includes(`ctx ${used}% used / ${remaining}% left`), output);
    for (const style of ['\x1b[94m📁 workspace', '\x1b[96m🌿 main', '\x1b[33mest. $1.00', '\x1b[36m⏱ 2m05s']) {
      assert.ok(output.includes(style), output);
    }
  }
  const fallback = render({
    context_window: { context_window_size: 10000,
      current_usage: { input_tokens: 500, cache_creation_input_tokens: 500, cache_read_input_tokens: 1000 } },
    prompt_cache: { caching_observed: true, hit_ratio: 0.75 },
  });
  assert.match(fallback, /ctx 20% used \/ 80% left.*↻75%.*cache cold/);
});

test('untrusted labels cannot inject terminal control codes or newlines', () => {
  const output = render({model:{display_name:'bad\u001b[2J\nmodel'},workspace:{current_dir:'/tmp/\u001b]0;evil\u0007'}});
  assert.ok(!output.includes('\u001b'));
  assert.ok(!output.includes('\u0007'));
  assert.ok(output.trimEnd().split('\n').length <= 3);
});
test('malformed JSON does not crash the status command', () => {
  assert.ok(render('{bad').includes('unavailable'));
});
