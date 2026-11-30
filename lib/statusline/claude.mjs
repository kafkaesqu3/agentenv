#!/usr/bin/env node
// Native Claude statusLine protocol: stdin JSON -> text. No network or credentials.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { cleanLabel as clean, contextLabel, costLabel, fitStatusLine, isNumber as number, statusWidth } from './statusline-format.mjs';

const count = value => number(value) ? value.toLocaleString('en-US') : 'n/a';
const pct = value => number(value) ? `${Math.round(value)}%` : 'n/a';
const money = value => number(value) ? `$${value.toFixed(2)}` : 'n/a';
const paint = (text, color) => process.env.NO_COLOR ? text : `\x1b[${color}m${text}\x1b[0m`;
const styled = (text, color) => ({ text, render: value => paint(value, color) });

function seconds(value) {
  const total = Math.max(0, Math.floor(value));
  const minutes = Math.floor(total / 60);
  if (minutes >= 60) return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
  if (minutes) return `${minutes}m${String(total % 60).padStart(2, '0')}s`;
  return `${total}s`;
}

function usedContext(window) {
  if (number(window.remaining_percentage)) return 100 - Math.floor(window.remaining_percentage);
  const usage = window.current_usage;
  const inputs = [usage?.input_tokens, usage?.cache_creation_input_tokens, usage?.cache_read_input_tokens].filter(number);
  if (number(window.context_window_size) && window.context_window_size > 0 && inputs.length) {
    return Math.floor(inputs.reduce((total, value) => total + value, 0) * 100 / window.context_window_size);
  }
  return number(window.used_percentage) ? Math.round(window.used_percentage) : undefined;
}

function contextProgress(window, width) {
  const taken = usedContext(window);
  if (!number(taken)) return 'ctx n/a';
  const used = Math.max(0, Math.min(100, taken));
  const label = contextLabel(used, 100 - used);
  const cells = Math.min(12, Math.floor((width - statusWidth(label) - 1) / 2));
  if (cells < 4) return label;

  const filled = Math.floor(used * cells / 100);
  const color = used < 50 ? 32 : used < 80 ? 33 : 31;
  return {
    text: `${'█'.repeat(filled)}${'░'.repeat(cells - filled)} ${label}`,
    render: text => text.replace(/█+|░+/g, bar => paint(bar, bar.startsWith('█') ? color : `2;${color}`)),
  };
}

function cacheDetails(cache, usage, now) {
  const read = usage?.cache_read_input_tokens;
  const input = usage?.input_tokens;
  const hit = cache?.hit_ratio ?? (number(read) && number(input) && input + read > 0 ? read / (input + read) : undefined);
  const ratio = number(hit) && hit > 0 && hit <= 1 ? styled(`↻${Math.floor(hit * 100)}%`, 2) : undefined;
  let warm;
  if (cache?.warm && number(cache.expires_at) && cache.expires_at > now) {
    const remaining = cache.expires_at - now;
    const ttl = /^(\d+)([mh])$/.exec(cache.ttl);
    const lifetime = ttl ? Number(ttl[1]) * (ttl[2] === 'h' ? 3600 : 60) : 300;
    const fraction = remaining / lifetime;
    warm = styled(`cache ${seconds(remaining)}`, fraction > 0.5 ? 32 : fraction > 0.2 ? 33 : 31);
  } else if (cache?.warm && !number(cache.expires_at)) {
    warm = styled('cache warm', 32);
  } else if (cache?.caching_observed || cache?.warm) {
    warm = styled('cache cold', 2);
  }
  return [ratio, warm];
}

function providerLabel(env) {
  const configured = clean(env.AGENTENV_CLAUDE_PROVIDER);
  if (configured) return configured;

  const enabled = key => /^(1|true|yes|on)$/i.test(env[key] ?? '');
  if (enabled('CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST')) return 'provider n/a';
  const providers = [
    ['CLAUDE_CODE_USE_ANTHROPIC_AWS', 'Claude on AWS'],
    ['CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD', 'Claude on Google Cloud'],
    ['CLAUDE_CODE_USE_BEDROCK', 'Bedrock'],
    ['CLAUDE_CODE_USE_FOUNDRY', 'Foundry'],
    ['CLAUDE_CODE_USE_VERTEX', 'Vertex'],
  ].filter(([flag]) => enabled(flag));
  if (providers.length === 1) return providers[0][1];
  if (providers.length > 1) return 'provider n/a';
  const endpoint = env.ANTHROPIC_BASE_URL?.trim();
  return !endpoint || /^https:\/\/api\.anthropic\.com\/?$/i.test(endpoint) ? 'Anthropic' : 'Gateway';
}

function workspace(d) {
  const cwd = d.workspace?.current_dir ?? d.cwd;
  const launch = d.workspace?.project_dir;
  const fallback = {
    project: typeof launch === 'string' ? path.basename(launch) : undefined,
    branch: d.worktree?.branch,
  };
  if (typeof cwd !== 'string' || !cwd) return fallback;

  try {
    const actual = fs.realpathSync(cwd);
    const result = execFileSync('git', ['-C', actual, 'worktree', 'list', '--porcelain', '-z'], {
      encoding: 'utf8', timeout: 250, maxBuffer: 262144, stdio: ['ignore', 'pipe', 'ignore'],
      env: { ...process.env, GIT_OPTIONAL_LOCKS: '0' },
    });
    const worktrees = result.split('\0\0').filter(Boolean).map(record => {
      const [location, ...fields] = record.split('\0');
      return { root: location.slice('worktree '.length), fields };
    });
    const active = worktrees.filter(({ root, fields }) => {
      if (fields.includes('bare') || fields.some(field => field.startsWith('prunable'))) return false;
      const relative = path.relative(root, actual);
      return relative !== '..' && !relative.startsWith(`..${path.sep}`) && !path.isAbsolute(relative);
    }).sort((a, b) => b.root.length - a.root.length)[0];
    if (active) {
      const main = worktrees[0];
      const mainIsCheckout = !main.fields.includes('bare') && !main.fields.some(field => field.startsWith('prunable'));
      const ref = active.fields.find(field => field.startsWith('branch refs/heads/'));
      const head = active.fields.find(field => field.startsWith('HEAD '));
      const branch = ref?.slice('branch refs/heads/'.length)
        ?? (head && active.fields.includes('detached') ? `detached ${head.slice(5, 12)}` : fallback.branch);
      return {
        project: path.basename(mainIsCheckout ? main.root : active.root),
        branch,
        folder: path.relative(active.root, actual),
      };
    }
  } catch { /* Git or its workspace metadata may be unavailable. */ }
  const folder = path.basename(cwd);
  const project = fallback.project || folder;
  return { ...fallback, project, folder: folder !== project ? folder : undefined };
}

try {
  const d = JSON.parse(fs.readFileSync(0, 'utf8'));
  if (!d || typeof d !== 'object' || Array.isArray(d)) throw new Error('Invalid status');
  const c = d.context_window ?? {}, cost = d.cost ?? {}, rate = d.rate_limits ?? {};
  const location = workspace(d);
  const model = clean(d.model?.display_name ?? d.model?.id ?? 'model n/a').replace(/^Claude (?:[\d.]+ )?/i, '');
  const folder = [location.project, location.folder?.split(path.sep).join('/')].map(clean).filter(Boolean).join('/');
  const branch = clean(location.branch);
  const first = [styled(`[${model}]`, '1;97'), folder && styled(`📁 ${folder}`, 94), branch && styled(`🌿 ${branch}`, 96)];
  const details = [
    clean(d.effort?.level),
    providerLabel(process.env),
    clean(os.hostname()),
    typeof d.thinking?.enabled === 'boolean' ? `thinking ${d.thinking.enabled ? 'on' : 'off'}` : '',
    d.version && `v${clean(d.version)}`,
  ];
  const now = Date.now() / 1000;
  const metrics = cacheDetails(d.prompt_cache, c.current_usage, now);
  for (const [key, label] of [['five_hour','5h'], ['seven_day','7d']]) {
    const limit = rate[key];
    if (number(limit?.used_percentage)) {
      let text = `${label} ${pct(limit.used_percentage)} used`;
      if (number(limit.resets_at)) text += ` reset ${seconds(limit.resets_at - now)}`;
      metrics.push(text);
    }
  }
  const spend = rate.spend_limit;
  if (spend) metrics.push(number(spend.used_usd) && number(spend.limit_usd)
    ? `spend ${money(spend.used_usd)}/${money(spend.limit_usd)}` : `spend ${pct(spend.used_percentage)}`);
  if (number(cost.total_lines_added) && number(cost.total_lines_removed)) metrics.push(`+${cost.total_lines_added}/-${cost.total_lines_removed}`);
  if (number(c.context_window_size)) metrics.push(`${count(c.context_window_size)} window`);
  if (number(c.total_input_tokens)) metrics.push(`${count(c.total_input_tokens)} in`);
  if (number(c.total_output_tokens)) metrics.push(`${count(c.total_output_tokens)} out`);

  const columns = Number.parseInt(process.env.COLUMNS, 10);
  const width = Number.isFinite(columns) ? Math.max(1, columns - 4) : 116;
  const price = costLabel(cost.total_cost_usd);
  const duration = number(cost.total_duration_ms) ? `⏱ ${seconds(cost.total_duration_ms / 1000)}` : '';
  const contextWidth = width - [price, duration].filter(Boolean).reduce((sum, value) => sum + statusWidth(value) + 3, 0);
  console.log(fitStatusLine(first, details, width));
  console.log(fitStatusLine([contextProgress(c, contextWidth), styled(price, 33), styled(duration, 36)], metrics, width));
} catch {
  console.log('status unavailable');
}
