"""Resolve a local recipe, build its artifact, or read a guest's install record."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HARNESSES = ('claude', 'codex', 'opencode')
KINDS = ('software', 'plugins', 'skills', 'mcpGroups', 'commands')
CATALOG = Path(__file__).with_name('catalog.json')


class ResolutionError(ValueError):
    def __init__(self, code, message, sources=()):
        super().__init__(message)
        self.detail = {'code': code, 'message': message, 'sources': sorted(set(sources))}


def obj(value, where, fields=None):
    if not isinstance(value, dict):
        raise ValueError(f'{where} must be an object')
    if fields is not None:
        unknown = sorted(value.keys() - set(fields))
        if unknown:
            raise ValueError(f'{where}: unknown field {unknown[0]!r}')
    return value


def names(value, where):
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ValueError(f'{where} must be a list of nonempty strings')
    return sorted(set(value))


def unique_keys(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f'Duplicate catalog key {key!r}')
        data[key] = value
    return data


def read_catalog(path):
    catalog = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_keys)
    obj(catalog, 'catalog', ('schemaVersion', 'variants', 'layers'))
    if type(catalog.get('schemaVersion')) is not int or catalog['schemaVersion'] != 1:
        raise ValueError('Expected catalog schemaVersion 1')
    for kind in ('variants', 'layers'):
        entries = obj(catalog.get(kind), kind)
        if 'base' not in entries:
            raise ValueError(f'{kind} must declare base')
    return catalog


def lookup(catalog, kind, name, sources):
    entries = catalog[kind + 's']
    if name not in entries:
        owners = ', '.join(sorted(sources))
        raise ResolutionError(f'unknown_{kind}', f'Unknown {kind} {name!r} referenced by {owners}',
                              sources)
    return obj(entries[name], f'{kind} {name}')


def variant_chain(catalog, name):
    chain = []
    source = 'selection'
    while True:
        if name in chain:
            raise ResolutionError('cycle', 'Variant cycle: ' + ' -> '.join(chain + [name]), chain)
        recipe = lookup(catalog, 'variant', name, [source])
        obj(recipe, name, ('extends', 'add', 'configure'))
        chain.append(name)
        if name == 'base':
            if 'extends' in recipe or 'base' not in names(recipe.get('add', []), 'base.add'):
                raise ValueError('Variant base must include layer base and have no parent')
            return chain[::-1]
        source, name = name, recipe.get('extends')
        if not isinstance(name, str) or not name:
            raise ValueError(f'Variant {source!r} needs one parent')


def collect_variants(catalog, variants, origins):
    """Resolve child overrides within a lineage before comparing independent recipes."""
    chains = {name: variant_chain(catalog, name) for name in sorted(set(variants) | {'base'})}
    ancestors = {parent for chain in chains.values() for parent in chain[:-1]}
    overrides = defaultdict(dict)
    for name, chain in chains.items():
        if name in ancestors:
            continue
        inherited = {}
        for owner in chain:
            recipe = catalog['variants'][owner]
            for layer in names(recipe.get('add', []), owner + '.add'):
                origins[layer].add('variant:' + owner)
            for layer, values in obj(recipe.get('configure', {}), owner + '.configure').items():
                for key, value in obj(values, owner + '.configure.' + layer).items():
                    inherited[layer, key] = (owner, value)
        for setting, (owner, value) in inherited.items():
            overrides[setting][owner] = value
    parents = {variant: catalog['variants'][variant].get('extends')
               for chain in chains.values() for variant in chain}
    return overrides, dict(sorted(parents.items()))


def resolve_layers(catalog, origins):
    """Build the complete graph, then choose a canonical dependency-first order."""
    graph = {}
    pending = sorted(origins)
    while pending:
        name = pending.pop()
        if name in graph:
            continue
        layer = lookup(catalog, 'layer', name, origins[name])
        obj(layer, name, ('version', 'requires', 'conflicts', 'settings', 'capabilities'))
        deps = names(layer.get('requires', []), name + '.requires')
        if name == 'base' and deps:
            raise ValueError('Layer base cannot require another layer')
        for dep in deps:
            origins[dep].add('required-by:' + name)
        graph[name] = set(deps)
        if name != 'base':
            graph[name].add('base')
        pending.extend(dep for dep in deps if dep not in graph)

    for name in sorted(graph):
        excluded = names(catalog['layers'][name].get('conflicts', []), name + '.conflicts')
        conflicts = sorted(set(excluded) & graph.keys())
        if conflicts:
            sources = sorted((name, conflicts[0]))
            raise ResolutionError('layer_conflict', 'Incompatible layers: ' + ', '.join(sources),
                                  sources)

    ordered = []
    while graph:
        ready = sorted(name for name, deps in graph.items() if not deps)
        if not ready:
            # Every remaining node has a predecessor. Follow edges until one repeats.
            path = []
            node = min(graph)
            while node not in path:
                path.append(node)
                node = min(graph[node])
            cycle = path[path.index(node):] + [node]
            raise ResolutionError('cycle', 'Layer cycle: ' + ' -> '.join(cycle), cycle)
        ordered.extend(ready)
        for name in ready:
            del graph[name]
        for deps in graph.values():
            deps.difference_update(ready)
    return ordered


def resolve_settings(layers, ordered, overrides):
    settings = {}
    for name in ordered:
        settings[name] = obj(layers[name].get('settings', {}), name + '.settings').copy()
        for key, value in settings[name].items():
            if type(value) not in (str, int, bool):
                raise ValueError(f'{name}.{key}: expected a string, integer or boolean default')
    for (name, key), contributions in sorted(overrides.items()):
        if key not in settings.get(name, {}):
            raise ValueError(f'Unknown setting {name}.{key} from {", ".join(contributions)}')
        for value in contributions.values():
            if type(value) is not type(settings[name][key]):
                raise ValueError(f'Invalid type for setting {name}.{key}')
        if len(set(contributions.values())) > 1:
            details = ', '.join(f'{owner}={json.dumps(value)}'
                                for owner, value in sorted(contributions.items()))
            raise ResolutionError('setting_conflict', f'Conflicting values for {name}.{key}: {details}',
                                  contributions)
        settings[name][key] = next(iter(contributions.values()))
    return settings


def resolve(catalog, variants, extra_layers, harness, target):
    origins = defaultdict(set)
    for name in extra_layers:
        origins[name].add('explicit')
    overrides, parents = collect_variants(catalog, variants, origins)
    ordered = resolve_layers(catalog, origins)
    settings = resolve_settings(catalog['layers'], ordered, overrides)

    caps = {kind: defaultdict(set) for kind in KINDS}
    layers = []
    for name in ordered:
        layer = catalog['layers'][name]
        version = layer.get('version')
        if not isinstance(version, str) or not version:
            raise ValueError(f'Layer {name!r} needs a nonempty version')
        layers.append({'id': name, 'version': version, 'settings': settings[name]})
        by_harness = obj(layer.get('capabilities', {}), name + '.capabilities', ('shared', *HARNESSES))
        for scope in ('shared', harness):
            for kind, values in obj(by_harness.get(scope, {}), name + '.' + scope, KINDS).items():
                for cap in names(values, name + '.' + scope + '.' + kind):
                    caps[kind][cap].add(name)

    capabilities = {kind: [{'id': cap, 'layers': sorted(owners)} for cap, owners in sorted(group.items())]
                    for kind, group in caps.items()}
    plan = {'schemaVersion': 1, 'target': target, 'harness': harness, 'layers': layers,
            'capabilities': capabilities}
    canonical = json.dumps(plan, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    digest = hashlib.sha256(canonical.encode('ascii')).hexdigest()
    plan['environmentId'] = 'sha256:' + digest
    plan['variantParents'] = parents
    for layer in layers:
        layer['origins'] = sorted(origins[layer['id']])
    kinds = {'docker': 'docker-image', 'sbx': 'sandbox-kit', 'host': 'native-install'}
    plan['artifact'] = {'kind': kinds[target], 'availability': 'unchecked',
                        'reference': 'agentenv-variant:' + digest if target == 'docker' else None}
    return plan


def saved_path():
    base = os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config'
    return Path(base) / 'agentenv' / 'variants.json'


def saved_variants():
    path = saved_path()
    if not path.is_file():
        return {}
    return obj(json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_keys), str(path))


def with_saved(catalog):
    """Add the user's saved recipes to a catalog. A saved name never shadows a shipped one."""
    saved = saved_variants()
    clash = sorted(saved.keys() & catalog['variants'].keys())
    if clash:
        raise ValueError(f'{saved_path()}: variant {clash[0]!r} is already in the catalog')
    return {**catalog, 'variants': {**catalog['variants'], **saved}}


def recipe_for(catalog, chosen, layers):
    """One parent keeps following it; a blend of several is flattened to its layers."""
    resolved = resolve(catalog, chosen, layers, 'codex', 'host')
    if len(chosen) <= 1:
        return {'extends': (chosen or ['base'])[0], 'add': sorted(set(layers))}
    recipe = {'extends': 'base',
              'add': sorted(layer['id'] for layer in resolved['layers'] if layer['id'] != 'base')}
    configure = {}
    for layer in resolved['layers']:
        defaults = catalog['layers'][layer['id']].get('settings', {})
        changed = {key: value for key, value in layer['settings'].items() if value != defaults[key]}
        if changed:
            configure[layer['id']] = changed
    return {**recipe, 'configure': configure} if configure else recipe


def save_variant(catalog, name, chosen, layers):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', name):
        raise ResolutionError('invalid_name', 'Use lowercase letters, digits and hyphens.')
    if name in catalog['variants']:
        raise ResolutionError('variant_exists',
                              f'Variant {name!r} exists. Saved variants are in {saved_path()}.')
    path = saved_path()
    saved = {**saved_variants(), name: recipe_for(catalog, chosen, layers)}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(saved, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)
    return path


def source_directory(explicit=None):
    if explicit is not None:
        source = explicit
    else:
        locator = CATALOG.with_name('source.json')
        if locator.is_file():
            location = json.loads(locator.read_text(encoding='utf-8'))
            if not isinstance(location, str) or not Path(location).is_absolute():
                raise ValueError(f'Invalid kit source in {locator}')
            source = Path(location)
        else:
            source = Path(__file__).resolve().parents[2]
    return source.resolve()


def kit_source(explicit):
    source = source_directory(explicit)
    if not all((source / name).is_file() for name in ('Dockerfile', 'spec.yaml', '.dockerignore')):
        raise ResolutionError('source_unavailable',
                              f'Kit sources unavailable in {source}. Supply --source /path/to/agentenv.')
    return source


def selected_plan(args):
    catalog = read_catalog(args.catalog)
    # Saved recipes only name layers, so kit sources still match on the shipped catalog.
    selectable = with_saved(catalog) if args.catalog == CATALOG else catalog
    plan = resolve(selectable, args.variant, args.layer, args.harness, args.target)
    building = args.action == 'build'
    if building and args.target == 'host':
        raise ResolutionError('unsupported_target', 'Build supports docker and sbx.')
    if not building and args.target != 'sbx':
        return plan
    # Custom catalogs remain usable for offline previews. Provisioning requires
    # matching payloads from the kit source tree.
    try:
        source = kit_source(args.source)
        if catalog != read_catalog(source / 'lib/agentenv/catalog.json'):
            raise ResolutionError('unsupported_catalog',
                                  'The selected catalog differs from the build source catalog.')
    except ResolutionError as error:
        if building or args.source is not None:
            raise
        plan['artifact'].update(reference=None, availability=error.detail['code'])
        return plan
    # The launcher uses isolated Python (-I); import only from its own lib directory.
    sys.path.insert(0, str(CATALOG.parent))
    import artifacts
    try:
        plan['artifact'] = artifacts.build(plan, source) if building else artifacts.artifact_for(plan, source)
    except (OSError, ValueError) as error:
        raise ResolutionError('artifact_error', str(error)) from error
    return plan


def installed_plan(verify):
    state = os.environ.get('AGENTENV_STATE_DIR') or Path.home() / '.local/state/agentenv'
    record = Path(state) / 'installed-selection.json'
    if not record.is_file():
        raise ResolutionError('not_installed', f'No installed selection record at {record}')
    try:
        result = obj(json.loads(record.read_text(encoding='utf-8')), 'installed selection')
        if (result.get('schemaVersion') != 1 or result.get('target') not in ('docker', 'sbx')
                or result.get('harness') not in HARNESSES or not isinstance(result.get('layers'), list)
                or not isinstance(result.get('environmentId'), str) or not isinstance(result.get('installed'), dict)):
            raise ValueError('Missing or invalid selection fields')
        for layer in result['layers']:
            if not isinstance(layer, dict) or not isinstance(layer.get('id'), str):
                raise ValueError('Invalid installed layer')
    except (ValueError, OSError) as error:
        raise ResolutionError('invalid_record', f'Invalid installed selection at {record}: {error}') from error
    if verify:
        verifier = source_directory() / 'docker/provision.py'
        check = subprocess.run([sys.executable, '-I', str(verifier), 'verify'], capture_output=True, text=True)
        if check.returncode:
            raise ResolutionError('verification_failed', check.stderr.strip() or 'Guest verification failed')
        return json.loads(check.stdout)
    return result


def main():
    parser = argparse.ArgumentParser(prog='agentenv variant')
    commands = parser.add_subparsers(dest='action', required=True)
    for action, help_text in [('resolve', 'preview a layer selection'),
                              ('build', 'build a Docker image or prepare a local sbx workload kit')]:
        command = commands.add_parser(action, help=help_text)
        selectors = ('--variant', '--from') if action == 'build' else ('--variant',)
        command.add_argument(*selectors, action='append', default=[], metavar='NAME')
        command.add_argument('--layer', action='append', default=[], metavar='ID')
        command.add_argument('--harness', required=True, choices=HARNESSES)
        command.add_argument('--target', required=True, choices=('docker', 'sbx', 'host'))
        command.add_argument('--catalog', type=Path, default=CATALOG, metavar='FILE')
        command.add_argument('--source', type=Path, metavar='DIR', help='agentenv kit source checkout')
        command.add_argument('--json', action='store_true', help='emit the versioned agentlaunch protocol')
    installed = commands.add_parser('installed', help='read the baked selection and inventory')
    installed.add_argument('--json', action='store_true')
    installed.add_argument('--verify', action='store_true', help='check the installed payloads and active config')
    save = commands.add_parser('save', help='save a selection as a named variant')
    save.add_argument('name')
    save.add_argument('--variant', action='append', default=[], metavar='NAME')
    save.add_argument('--layer', action='append', default=[], metavar='ID')
    save.set_defaults(json=False)
    args = parser.parse_args()
    try:
        if args.action == 'save':
            catalog = with_saved(read_catalog(CATALOG))
            print(save_variant(catalog, args.name, args.variant, args.layer))
            return 0
        plan = installed_plan(args.verify) if args.action == 'installed' else selected_plan(args)
    except (ValueError, OSError) as error:
        detail = (error.detail if isinstance(error, ResolutionError) else
                  {'code': 'invalid_catalog', 'message': str(error), 'sources': []})
        if args.json:
            print(json.dumps({'schemaVersion': 1, 'error': detail}, indent=2))
        else:
            print(detail['message'], file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(plan, indent=2))
    else:
        print(f"{plan['target']} / {plan['harness']}  {plan['environmentId']}")
        for layer in plan['layers']:
            print(' ', layer['id'], ', '.join(layer.get('origins', [])))
        if args.action == 'build':
            print(plan['artifact']['reference'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
