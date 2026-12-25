"""Build-time payload installation and offline config selection for variant images."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
APT_PACKAGES = {
    'chromium': ['chromium', 'chromium-sandbox'],
    'docker': ['docker-ce', 'docker-ce-cli', 'containerd.io', 'docker-buildx-plugin', 'docker-compose-plugin'],
}
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'lib/agentenv'))
import variants
from artifacts import selection_record


def read_selection():
    plan = json.loads((ROOT / 'image-selection.json').read_text(encoding='utf-8'),
                      object_pairs_hook=variants.unique_keys)
    if plan['target'] not in ('docker', 'sbx') or plan['harness'] not in variants.HARNESSES:
        raise ValueError('Expected an image selection with a supported target and harness')
    catalog = variants.read_catalog(variants.CATALOG)
    # Only payloads shipped with this checkout may reach the privileged installer.
    # Origins, variant names, and artifact references are optional packaging metadata.
    layers = [{key: entry[key] for key in ('id', 'settings', 'version')} for entry in plan['layers']]
    expected = variants.resolve(catalog, [], [entry['id'] for entry in layers],
                                plan['harness'], plan['target'])
    expected_layers = [{key: entry[key] for key in ('id', 'settings', 'version')}
                       for entry in expected['layers']]
    if (type(plan['schemaVersion']) is not int or plan['schemaVersion'] != 1 or layers != expected_layers
            or any(plan[key] != expected[key] for key in ('environmentId', 'capabilities'))):
        raise ValueError('Image selection differs from the shipped catalog resolution')
    return plan, catalog


def ids(plan, kind):
    return [entry['id'] for entry in plan['capabilities'][kind]]


def config(plan, catalog, agent):
    if plan['harness'] != agent:
        plan = variants.resolve(catalog, [], [], agent, plan['target'])
    return {'target': plan['target'], 'developer': any(entry['id'] == 'developer' for entry in plan['layers']),
            'skills': ids(plan, 'skills'), 'plugins': ids(plan, 'plugins')}


def install_system(plan):
    software = ids(plan, 'software')
    if software:
        if not set(software) <= APT_PACKAGES.keys():
            raise ValueError(f'Unsupported image software: {software}')
        subprocess.run(['apt-get', 'update'], check=True)
        packages = [package for name in software for package in APT_PACKAGES[name]]
        subprocess.run(['apt-get', 'install', '-y', '--no-install-recommends', *packages], check=True)
    if 'docker' in software:
        subprocess.run(['usermod', '-aG', 'docker', 'agent'], check=True)


def config_dir(agent):
    home = Path.home()
    if agent == 'codex':
        return Path(os.environ.get('CODEX_HOME') or home / '.codex')
    if agent == 'claude':
        return Path(os.environ.get('CLAUDE_CONFIG_DIR') or home / '.claude')
    return Path(os.environ.get('OPENCODE_CONFIG_DIR') or
                Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config') / 'opencode')


def plugin_present(agent, directory, plugin):
    if plugin == 'statusline-plugin':
        package = directory / plugin
        settings = json.loads((directory / 'cli.json').read_text())
        assets = ('package.json', 'statusline.tsx', 'statusline-format.mjs')
        return package.absolute().as_uri() in settings['plugins'] and all((package / name).is_file() for name in assets)
    name, market = plugin.split('@', 1)
    if agent == 'opencode':
        cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'opencode/npm'
        return any(p.is_file() for p in cache.glob(f'git-{name}-*/*/node_modules/{name}/package.json'))
    metadata = '.claude-plugin' if agent == 'claude' else '.codex-plugin'
    cache = directory / 'plugins/cache' / market / name
    return any(p.is_file() for p in cache.glob(f'*/{metadata}/plugin.json'))


def verify_plugin_settings(plan, catalog):
    for agent in variants.HARNESSES:
        directory = config_dir(agent)
        expected = set(config(plan, catalog, agent)['plugins'])
        managed = {plugin for layer in catalog['layers'].values()
                   for plugin in layer.get('capabilities', {}).get(agent, {}).get('plugins', [])}
        if agent == 'claude':
            settings = json.loads((directory / 'settings.json').read_text())
            enabled = {key for key, value in settings.get('enabledPlugins', {}).items() if value is True}
        elif agent == 'codex':
            with (directory / 'config.toml').open('rb') as stream:
                settings = tomllib.load(stream)
            enabled = {key for key, value in settings.get('plugins', {}).items() if value.get('enabled') is True}
        else:
            file = Path(os.environ.get('OPENCODE_CONFIG') or directory / 'opencode.json')
            settings = json.loads(file.read_text())
            enabled = {name for name in settings.get('plugins', []) if isinstance(name, str)}
            if plugin_present(agent, directory, 'statusline-plugin'):
                enabled.add('statusline-plugin')
        difference = expected ^ (managed & enabled)
        if difference:
            raise ValueError(f'{agent} plugin configuration differs from selection: {", ".join(sorted(difference))}')


def verify(plan, catalog):
    verify_plugin_settings(plan, catalog)
    agent = plan['harness']
    directory = config_dir(agent)
    installed = {kind: ids(plan, kind) for kind in ('software', 'plugins', 'skills', 'commands')}
    for software in installed['software']:
        subprocess.run([software, '--version'], stdout=subprocess.DEVNULL, check=True)
    for command in installed['commands']:
        if command != 'codex review':
            raise ValueError(f'Unsupported image command: {command}')
        subprocess.run(['codex', 'review', '--help'], stdout=subprocess.DEVNULL, check=True)
    for skill in installed['skills']:
        expected = (ROOT / 'skills' / skill / 'SKILL.md').read_bytes()
        if (directory / 'skills' / skill / 'SKILL.md').read_bytes() != expected:
            raise ValueError(f'Installed skill differs from its source: {skill}')
    for plugin in installed['plugins']:
        if not plugin_present(agent, directory, plugin):
            raise ValueError(f'Missing installed plugin payload: {plugin}')
    return installed


def record_path():
    state = Path(os.environ.get('AGENTENV_STATE_DIR') or Path.home() / '.local/state/agentenv')
    return state / 'installed-selection.json'


def install_user(plan, catalog):
    subprocess.run(['bash', ROOT / 'install.sh', '--config-only'], check=True)
    agent = plan['harness']
    subprocess.run(['bash', ROOT / agent / 'install.sh', '--image-plugins-only'], check=True)
    installed = verify(plan, catalog)
    record = record_path()
    record.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(dir=record.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump({**plan, 'installed': installed}, stream, indent=2)
            stream.write('\n')
        temporary.replace(record)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('base').add_argument('target', choices=('docker', 'sbx'))
    actions.add_parser('system')
    actions.add_parser('user')
    actions.add_parser('verify')
    for action in ('config', 'plugins'):
        actions.add_parser(action).add_argument('harness', choices=variants.HARNESSES)
    actions.choices['plugins'].add_argument('--missing', action='store_true')
    args = parser.parse_args()
    if args.action == 'base':
        plan = variants.resolve(variants.read_catalog(variants.CATALOG), [], [], 'codex', args.target)
        print(json.dumps(selection_record(plan), indent=2))
        return
    plan, catalog = read_selection()
    if args.action == 'system':
        install_system(plan)
    elif args.action == 'user':
        install_user(plan, catalog)
    elif args.action == 'verify':
        inventory = {**plan, 'installed': verify(plan, catalog)}
        if json.loads(record_path().read_text()) != inventory:
            raise ValueError('Installed selection record differs from the baked selection or inventory')
        print(json.dumps(inventory, indent=2))
    else:
        selected = config(plan, catalog, args.harness)
        if args.action == 'config':
            print(json.dumps(selected))
        else:
            directory = config_dir(args.harness)
            for plugin in selected['plugins']:
                if plugin == 'statusline-plugin':
                    continue
                if not (args.missing and plugin_present(args.harness, directory, plugin)):
                    print(plugin)


if __name__ == '__main__':
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f'agentenv: {error}')
