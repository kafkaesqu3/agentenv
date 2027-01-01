"""Record and resolve the layer selection of a native (host) install."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import variants

RECORD = 'agentenv-selection.json'
# Installs that predate selections carried the developer features, and fresh ones still do.
DEFAULT = {'variants': ['development'], 'layers': []}


def config_dir(agent):
    home = Path.home()
    if agent == 'codex':
        return Path(os.environ.get('CODEX_HOME') or home / '.codex')
    if agent == 'claude':
        return Path(os.environ.get('CLAUDE_CONFIG_DIR') or home / '.claude')
    return Path(os.environ.get('OPENCODE_CONFIG_DIR') or
                Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config') / 'opencode')


def request(agent):
    record = config_dir(agent) / RECORD
    if not record.is_file():
        return DEFAULT
    data = variants.obj(json.loads(record.read_text(encoding='utf-8')), str(record), DEFAULT)
    return {key: variants.names(data.get(key), f'{record}: {key}') for key in DEFAULT}


def plan(agent, chosen):
    catalog = variants.with_saved(variants.read_catalog(variants.CATALOG))
    return variants.resolve(catalog, chosen['variants'], chosen['layers'], agent, 'host')


def ids(resolved, kind):
    return [entry['id'] for entry in resolved['capabilities'][kind]]


def select(agent, chosen):
    """Remember a validated request. No flags means keep what is already recorded."""
    if not chosen['variants'] and not chosen['layers']:
        return
    plan(agent, chosen)
    record = config_dir(agent) / RECORD
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(chosen, indent=2) + '\n', encoding='utf-8')


def debian():
    release = Path('/etc/os-release')
    return release.is_file() and 'ID=debian' in release.read_text(encoding='utf-8').splitlines()


def install_software(names):
    for name in names:
        if shutil.which(name):
            continue
        if name != 'chromium' or not debian():
            raise ValueError(f'This selection needs {name}. Install it first, then rerun. '
                             'agentenv installs only chromium, and only on Debian.')
        elevate = [] if os.geteuid() == 0 else ['sudo']
        subprocess.run([*elevate, 'apt-get', 'update'], check=True)
        subprocess.run([*elevate, 'apt-get', 'install', '-y', '--no-install-recommends',
                        'chromium', 'chromium-sandbox'], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('select', 'config', 'plugins', 'software'))
    parser.add_argument('harness', choices=variants.HARNESSES)
    parser.add_argument('--variant', action='append', default=[])
    parser.add_argument('--layer', action='append', default=[])
    args = parser.parse_args()
    if args.action == 'select':
        select(args.harness, {'variants': args.variant, 'layers': args.layer})
        return
    resolved = plan(args.harness, request(args.harness))
    if args.action == 'config':
        print(json.dumps({'developer': any(layer['id'] == 'developer' for layer in resolved['layers']),
                          'skills': ids(resolved, 'skills'), 'plugins': ids(resolved, 'plugins')}))
    elif args.action == 'plugins':
        print('\n'.join(name for name in ids(resolved, 'plugins') if name != 'statusline-plugin'))
    else:
        install_software(ids(resolved, 'software'))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f'agentenv: {error}')
