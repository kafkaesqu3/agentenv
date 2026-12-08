"""Resolve a local agentenv recipe. No build, installation or runtime inspection."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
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


def main():
    parser = argparse.ArgumentParser(prog='agentenv variant')
    command = parser.add_subparsers(required=True).add_parser('resolve', help='preview a layer selection')
    command.add_argument('--variant', action='append', default=[], metavar='NAME')
    command.add_argument('--layer', action='append', default=[], metavar='ID')
    command.add_argument('--harness', required=True, choices=HARNESSES)
    command.add_argument('--target', required=True, choices=('docker', 'sbx', 'host'))
    command.add_argument('--catalog', type=Path, default=CATALOG, metavar='FILE')
    command.add_argument('--json', action='store_true', help='emit the versioned agentlaunch protocol')
    args = parser.parse_args()
    try:
        plan = resolve(read_catalog(args.catalog), args.variant, args.layer, args.harness, args.target)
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
            print(f"  {layer['id']}  ({', '.join(layer['origins'])})")
    return 0


if __name__ == '__main__':
    sys.exit(main())
