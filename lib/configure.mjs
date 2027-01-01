// Cross-platform deployment, using only Node built-ins. No package installation here.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { randomUUID } from 'node:crypto';
import { execFileSync } from 'node:child_process';

const root = fileURLToPath(new URL('../', import.meta.url));
const [agent, ...args] = process.argv.slice(2);
if (!['claude', 'codex', 'opencode'].includes(agent)) throw new Error('Expected agent name');
const options = {};
for (let i = 0; i < args.length; i += 2) {
  if (!['--bin', '--profile'].includes(args[i]) || args[i + 1] === undefined) throw new Error('Invalid configure arguments');
  options[args[i]] = args[i + 1];
}
const home = os.homedir();
const env = process.env;
const destination = path.resolve(agent === 'claude' ? (env.CLAUDE_CONFIG_DIR || path.join(home, '.claude'))
  : agent === 'codex' ? (env.CODEX_HOME || path.join(home, '.codex'))
    : (env.OPENCODE_CONFIG_DIR || path.join(env.XDG_CONFIG_HOME || path.join(home, '.config'), 'opencode')));
const sh = value => `'${value.replaceAll("'", "'\\''")}'`;
const ps = value => `'${value.replaceAll("'", "''")}'`;
function read(file) {
  const bytes = fs.readFileSync(file);
  // Windows PowerShell 5.1 commonly writes profiles as UTF-16LE with a BOM.
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return bytes.subarray(2).toString('utf16le');
  if (bytes[0] === 0xfe && bytes[1] === 0xff) return Buffer.from(bytes.subarray(2)).swap16().toString('utf16le');
  // Fail rather than silently corrupt a profile in an unknown legacy encoding.
  return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
}
const source = file => path.join(root, agent, file);
// Image builds bake one validated recipe beside the installers. Native installs resolve the
// request recorded in the agent's config directory.
const image = Boolean(fs.lstatSync(path.join(root, 'image-selection.json'), { throwIfNoEntry: false }));
const resolver = image ? path.join('docker', 'provision.py') : path.join('lib', 'agentenv', 'native.py');
const selection = JSON.parse(execFileSync(process.platform === 'win32' ? 'python' : 'python3',
  ['-I', path.join(root, resolver), 'config', agent], { encoding: 'utf8' }));

function write(file, content) {
  // PS5 interprets BOM-less scripts as ANSI, so generated Unicode paths need a BOM.
  const bytes = Buffer.from((file.toLowerCase().endsWith('.ps1') ? '\ufeff' : '') + content, 'utf8');
  fs.mkdirSync(path.dirname(file), { recursive: true });
  let existing;
  try { existing = fs.lstatSync(file); } catch (error) { if (error.code !== 'ENOENT') throw error; }
  if (existing) {
    // Never replace a symlinked config/profile: its actual ownership is ambiguous.
    if (existing.isSymbolicLink()) throw new Error(`Refusing to replace symlink: ${file}`);
    if (fs.readFileSync(file).equals(bytes)) return;
    const backup = `${file}.bak.${Date.now()}.${randomUUID()}`;
    fs.copyFileSync(file, backup, fs.constants.COPYFILE_EXCL);
    fs.chmodSync(backup, 0o600);
    console.log(`Backup: ${backup}`);
  }
  const temp = `${file}.tmp.${randomUUID()}`;
  try {
    fs.writeFileSync(temp, bytes, { mode: 0o600, flag: 'wx' });
    fs.renameSync(temp, file);
  } finally {
    if (fs.existsSync(temp)) fs.unlinkSync(temp);
  }
  console.log(`Configured: ${file}`);
}
function json(file, data) { write(file, JSON.stringify(data, null, 2) + '\n'); }
function asset(file) { write(path.join(destination, file), read(source(file))); }
function statusAsset(sourceName, installedName = sourceName) {
  write(path.join(destination, installedName), read(path.join(root, 'lib', 'statusline', sourceName)));
}

if (agent === 'claude') {
  const config = JSON.parse(read(source('settings.json')));
  const file = path.join(destination, 'settings.json');
  if (selection.target === 'sbx' && fs.existsSync(file)) {
    const helper = JSON.parse(read(file)).apiKeyHelper;
    if (helper === 'echo proxy-managed') config.apiKeyHelper = helper;
  }
  config.enabledPlugins = Object.fromEntries(selection.plugins.map(name => [name, true]));
  const markets = new Set(selection.plugins.map(name => name.split('@')[1]));
  config.extraKnownMarketplaces = Object.fromEntries(Object.entries(config.extraKnownMarketplaces)
    .filter(([name]) => markets.has(name)));
  // No baseline tier mapping: settings env overrides the launcher's per-profile mapping
  // (agentlaunch), so entries are written only when AGENTENV_CLAUDE_<TIER>_MODEL is set
  // here or chosen later with cc-switch.
  for (const tier of ['HAIKU', 'SONNET', 'OPUS']) {
    const model = env[`AGENTENV_CLAUDE_${tier}_MODEL`];
    if (model) config.env[`ANTHROPIC_DEFAULT_${tier}_MODEL`] = model;
  }
  const status = path.join(destination, 'statusline.mjs');
  // Windows Claude invokes command strings through a shell; forward slashes work in Git Bash too.
  const quote = process.platform === 'win32' ? value => `"${value.replaceAll('\\', '/')}"` : sh;
  config.statusLine = { type: 'command', command: `${quote(process.execPath)} ${quote(status)}` };
  statusAsset('statusline-format.mjs');
  statusAsset('claude.mjs', 'statusline.mjs');
  json(file, config);
  // Pre-seed first-run onboarding as done. Claude keeps this global state in ~/.claude.json,
  // or inside CLAUDE_CONFIG_DIR when that is set. Merge so existing state is preserved.
  const state = path.join(env.CLAUDE_CONFIG_DIR ? destination : home, '.claude.json');
  let current = {};
  if (fs.existsSync(state)) {
    try { current = JSON.parse(read(state)); } catch { current = null; }
  }
  if (current && typeof current === 'object' && !Array.isArray(current)) {
    if (current.hasCompletedOnboarding !== true) json(state, { ...current, hasCompletedOnboarding: true });
  } else {
    console.warn(`agentenv: leaving unparseable ${state} untouched`);
  }
} else if (agent === 'codex') {
  // TOML basic strings and JSON strings share escaping for ordinary filesystem paths.
  const logPath = path.join(destination, 'log');
  const file = path.join(destination, 'config.toml');
  let config = `log_dir = ${JSON.stringify(logPath)}\n\n${read(source('config.toml'))}`;
  if (selection.plugins.includes('superpowers@superpowers-dev')) config += '\n' + read(source('superpowers.toml'));
  if (selection.target === 'sbx' && fs.existsSync(file)) {
    // The kit binds credentials after image provisioning using docker/sbx-auth.py.
    const existing = read(file);
    if (existing.startsWith('# >>> agentenv sbx auth >>>\n')) {
      const end = '# <<< agentenv sbx auth <<<\n';
      const position = existing.indexOf(end);
      if (position === -1) throw new Error(`Incomplete sbx auth block in ${file}`);
      config = existing.slice(0, position + end.length) + config;
    }
  }
  write(file, config);
} else {
  const config = JSON.parse(read(source('opencode.json')));
  config.plugins = selection.plugins.filter(name => name !== 'statusline-plugin');
  config.instructions = ['attribution.md', 'AGENTS.md'].map(file =>
    path.join(destination, file).replaceAll('\\', '/'));
  asset('attribution.md');
  json(path.resolve(env.OPENCODE_CONFIG || path.join(destination, 'opencode.json')), config);
  const ui = JSON.parse(read(source('cli.json')));
  const plugin = 'statusline-plugin';
  statusAsset('package.json', path.join(plugin, 'package.json'));
  statusAsset('statusline-format.mjs', path.join(plugin, 'statusline-format.mjs'));
  statusAsset('opencode.tsx', path.join(plugin, 'statusline.tsx'));
  ui.plugins = [pathToFileURL(path.join(destination, plugin)).href];
  json(path.join(destination, 'cli.json'), ui);
}

let instructions = read(path.join(root, 'instructions', 'AGENTS.md'));
if (selection.developer) instructions += '\n' + read(path.join(root, 'instructions', 'developer.md'));
write(path.join(destination, 'AGENTS.md'), instructions);
if (agent === 'claude') write(path.join(destination, 'CLAUDE.md'), '@AGENTS.md\n');

const localBin = path.join(home, '.local', 'bin');
const launcher = path.join(localBin, 'agentenv');
for (const name of ['variants.py', 'artifacts.py', 'native.py', 'catalog.json']) {
  const file = path.join('lib', 'agentenv', name);
  write(path.join(home, '.local', file), read(path.join(root, file)));
}
json(path.join(home, '.local', 'lib', 'agentenv', 'source.json'), path.resolve(root));
write(launcher, read(path.join(root, 'tools', 'agentenv')));
if (process.platform === 'win32') {
  write(launcher + '.cmd', '@echo off\r\npython "%~dp0agentenv" %*\r\n');
  write(launcher + '.ps1', "& python (Join-Path $PSScriptRoot 'agentenv') @args\nexit $LASTEXITCODE\n");
} else {
  fs.chmodSync(launcher, 0o755);
}
// Native installs always get MCP discovery. Images get it only from a layer that selects it.
const sharedSkill = path.join(home, '.agents', 'skills', 'mcpjungle');
const sharedFile = path.join(sharedSkill, 'SKILL.md');
const discovery = read(path.join(root, 'skills', 'mcpjungle', 'SKILL.md'));
const claudeLink = path.join(destination, 'skills', 'mcpjungle');
if (!image) {
  write(sharedFile, discovery);
} else if (fs.existsSync(sharedFile) && read(sharedFile) === discovery) {
  // A persisted home may hold the copy an earlier image installed for every selection.
  const link = fs.lstatSync(claudeLink, { throwIfNoEntry: false });
  if (link?.isSymbolicLink() && fs.readlinkSync(claudeLink) === sharedSkill) fs.unlinkSync(claudeLink);
  fs.rmSync(sharedSkill, { recursive: true });
}
// A persisted harness directory may have links from an earlier selection. A link
// back to this installer's source identifies a managed skill.
for (const name of fs.readdirSync(path.join(root, 'skills'))) {
  // Native installs link discovery to the shared copy below, whatever the selection.
  if (!image && name === 'mcpjungle') continue;
  const folder = path.join(root, 'skills', name);
  const link = path.join(destination, 'skills', name);
  const existing = fs.lstatSync(link, { throwIfNoEntry: false });
  const owned = existing?.isSymbolicLink() && path.resolve(fs.readlinkSync(link)) === path.resolve(folder);
  if (!selection.skills.includes(name)) {
    if (owned) fs.unlinkSync(link);
  } else if (!owned) {
    if (existing) throw new Error(`Cannot install selected skill over existing ${link}`);
    fs.accessSync(path.join(folder, 'SKILL.md'), fs.constants.R_OK);
    fs.mkdirSync(path.dirname(link), { recursive: true });
    fs.symlinkSync(folder, link, process.platform === 'win32' ? 'junction' : 'dir');
  }
}
if (agent === 'claude' && !image) {
  const link = claudeLink;
  fs.mkdirSync(path.dirname(link), { recursive: true });
  if (!fs.lstatSync(link, { throwIfNoEntry: false })) {
    fs.symlinkSync(sharedSkill, link, process.platform === 'win32' ? 'junction' : 'dir');
  } else if (!fs.existsSync(link) || fs.realpathSync(link) !== fs.realpathSync(sharedSkill)) {
    console.warn(`agentenv: existing Claude skill takes precedence at ${link}`);
  }
}

// Keep PATH separately so --config-only does not erase a previously installed npm prefix.
const usePowerShell = Boolean(options["--profile"]);
const bin = options['--bin'];
if (bin) {
  if (!usePowerShell) write(path.join(destination, 'path.sh'), `export PATH=${sh(bin)}:"$PATH"\n`);
  if (usePowerShell) write(path.join(destination, 'path.ps1'), `$env:PATH = ${ps(bin)} + [IO.Path]::PathSeparator + $env:PATH\n`);
}
const nodeBin = path.dirname(process.execPath);
let shell = `# Generated by agentenv; source in shells and container entrypoints.\nexport PATH=${sh(nodeBin)}:"$PATH"\n`;
let powershell = `# Generated by agentenv; dot-source before starting agents.\n$env:PATH = ${ps(nodeBin)} + [IO.Path]::PathSeparator + $env:PATH\n`;
if (env.AGENTENV_TOOL_PATH) {
  if (!usePowerShell) write(path.join(destination, 'tools-path.sh'), `export PATH=${sh(env.AGENTENV_TOOL_PATH)}:"$PATH"\n`);
  if (usePowerShell) write(path.join(destination, 'tools-path.ps1'), `$env:PATH = ${ps(env.AGENTENV_TOOL_PATH)} + [IO.Path]::PathSeparator + $env:PATH\n`);
}
shell += `[ ! -f ${sh(path.join(destination,'tools-path.sh'))} ] || . ${sh(path.join(destination,'tools-path.sh'))}\n`;
powershell += `if (Test-Path -LiteralPath ${ps(path.join(destination,'tools-path.ps1'))}) { . ${ps(path.join(destination,'tools-path.ps1'))} }\n`;
const pathSh = sh(path.join(destination, 'path.sh'));
const pathPs = ps(path.join(destination, 'path.ps1'));
shell += `[ ! -f ${pathSh} ] || . ${pathSh}\n`;
powershell += `if (Test-Path -LiteralPath ${pathPs}) { . ${pathPs} }\n`;
// Config-only and Windows npm installations can use a different agent bin directory.
shell += `case ":$PATH:" in *:${sh(localBin)}:*) ;; *) export PATH="$PATH":${sh(localBin)} ;; esac\n`;
powershell += `if (($env:PATH -split [IO.Path]::PathSeparator) -notcontains ${ps(localBin)}) { $env:PATH += [IO.Path]::PathSeparator + ${ps(localBin)} }\n`;
if (agent === 'opencode') {
  shell += read(source('env.sh'));
  powershell += read(source('env.ps1'));
}
if (!usePowerShell) write(path.join(destination, 'env.sh'), shell);
if (usePowerShell) write(path.join(destination, 'env.ps1'), powershell);

function profile(file, body) {
  const begin = `# >>> agentenv ${agent} >>>`;
  const end = `# <<< agentenv ${agent} <<<`;
  const old = fs.existsSync(file) ? read(file) : '';
  const start = old.indexOf(begin);
  let next;
  if (start === -1) next = old + (old && !old.endsWith('\n') ? '\n' : '') + `${begin}\n${body}\n${end}\n`;
  else {
    const finish = old.indexOf(end, start);
    if (finish === -1) throw new Error(`Incomplete agentenv block in ${file}`);
    next = old.slice(0, start) + `${begin}\n${body}\n${end}` + old.slice(finish + end.length);
  }
  write(file, next);
}
if (options['--profile']) {
  profile(options['--profile'], `. ${ps(path.join(destination, 'env.ps1'))}`);
} else {
  const body = `. ${sh(path.join(destination, 'env.sh'))}`;
  // bash interactive/non-login, zsh interactive, and POSIX login shells.
  for (const name of ['.bashrc', '.zshrc', '.profile']) profile(path.join(home, name), body);
  // Bash skips .profile if either of these already exists.
  for (const name of ['.bash_profile', '.bash_login']) {
    if (fs.existsSync(path.join(home, name))) { profile(path.join(home, name), body); break; }
  }
}
