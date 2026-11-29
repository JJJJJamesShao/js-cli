#!/usr/bin/env python3
"""Install a portable page-journey harness only after a source-bound semantic audit."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

SKILL = Path(__file__).resolve().parents[1]
VERSION = '1.0.0'
REQUIRED = {
    'prd': ('scope', 'flows', 'acceptance'),
    'design': ('layout', 'interactions', 'states'),
    'development': ('stack', 'commands', 'conventions'),
    'testing': ('environment', 'fixtures', 'verification'),
}
EXCLUDED = {'.git', 'node_modules', '.build', 'artifacts', '.local', 'DerivedData', 'vendor', '.harness'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def project_file(root, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError('Source paths must be relative to the target project.')
    path = (root / value).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f'Source is missing or outside target project: {value}')
    return path


def inspect_project(root):
    candidates, frameworks = [], set()
    for directory, dirs, files in os.walk(root):
        relative = Path(directory).relative_to(root)
        if len(relative.parts) > 4:
            dirs[:] = []
            continue
        if any(name.endswith('.xcodeproj') for name in dirs):
            frameworks.add('xctest')
        dirs[:] = [name for name in dirs if name not in EXCLUDED and not name.endswith('.xcodeproj')]
        for name in sorted(files):
            path = Path(directory) / name
            if path.suffix.lower() in {'.md', '.yaml', '.yml'} and len(candidates) < 150:
                candidates.append(path.relative_to(root).as_posix())
            if name == 'package.json':
                try:
                    package = json.loads(path.read_text())
                    deps = dict(package.get('dependencies', {}), **package.get('devDependencies', {}))
                    if '@playwright/test' in deps:
                        frameworks.add('playwright')
                except (OSError, ValueError, TypeError):
                    pass
    return {'schema_version': 1, 'project': str(root), 'status': 'semantic_review_required',
            'frameworks': sorted(frameworks), 'document_candidates': sorted(candidates),
            'required_topics': REQUIRED,
            'note': 'Discovery does not assert document completeness. Read the documents and record evidence for each topic.'}


def validate_readiness(root, readiness):
    errors = []
    if type(readiness.get('schema_version')) is not int or readiness['schema_version'] != 1 or readiness.get('status') != 'ready':
        errors.append('Readiness must be schema_version 1 and explicitly ready after semantic review.')
    if readiness.get('project_root') != str(root):
        errors.append('Readiness belongs to another target project.')
    if not isinstance(readiness.get('reviewed_at'), str) or not readiness['reviewed_at'].strip():
        errors.append('Readiness requires the actual review timestamp.')
    else:
        try:
            reviewed_at = datetime.fromisoformat(readiness['reviewed_at'].replace('Z', '+00:00'))
            if reviewed_at.tzinfo is None:
                raise ValueError('missing timezone')
        except ValueError:
            errors.append('Readiness reviewed_at must be an ISO-8601 timestamp with timezone.')
    if readiness.get('missing') != [] or readiness.get('conflicts') != []:
        errors.append('Unresolved missing information or conflicts block installation.')
    roles = readiness.get('roles', {})
    if not isinstance(roles, dict):
        return errors + ['Readiness roles must be an object.']
    for role, topics in REQUIRED.items():
        item = roles.get(role, {})
        if not isinstance(item, dict) or item.get('status') != 'complete':
            errors.append(f'{role}: semantic review is incomplete.')
            continue
        sources = item.get('sources', [])
        if not isinstance(sources, list) or not sources:
            errors.append(f'{role}: no source evidence.')
            continue
        valid_sources = set()
        for source in sources:
            try:
                path = project_file(root, source['path'])
                if source.get('sha256') != digest(path):
                    raise ValueError('Source digest changed since review: ' + source['path'])
                valid_sources.add(source['path'])
            except (ValueError, OSError, KeyError, TypeError) as error:
                errors.append(f'{role}: {error}')
        evidence = item.get('evidence', [])
        if not isinstance(evidence, list):
            errors.append(f'{role}: evidence must be an array.')
            continue
        for topic in topics:
            matched = [entry for entry in evidence if isinstance(entry, dict) and entry.get('topic') == topic
                       and isinstance(entry.get('summary'), str) and len(entry['summary'].strip()) >= 12
                       and entry.get('source') in valid_sources
                       and isinstance(entry.get('locator'), str) and entry['locator'].strip()]
            if not matched:
                errors.append(f'{role}/{topic}: requires a concrete semantic finding, source and section/line locator.')
    return errors


def select_framework(requested, discovered):
    if requested != 'auto':
        return requested
    if len(discovered) == 1:
        return discovered[0] if discovered[0] == 'xctest' else 'generic'
    if len(discovered) > 1:
        raise ValueError('Multiple UI stacks found; select --framework xctest or generic after identifying the target suite.')
    return 'generic'


def payload(framework, readiness):
    runtime = SKILL / 'assets/runtime'
    files = {path.name: path.read_bytes() for path in runtime.glob('*.py') if not path.name.startswith('test_')}
    for required in ('coverage.py', 'verify.py', 'xcresult_evidence.py'):
        if required not in files:
            raise ValueError('Skill runtime is incomplete: ' + required)
    if framework == 'xctest':
        files['adapters/PageJourneyHarness.swift'] = (SKILL / 'assets/adapters/PageJourneyHarness.swift').read_bytes()
    files['INTEGRATION.md'] = (SKILL / 'references/integration.md').read_bytes()
    plan = {'schema_version': 1, 'readiness_status': 'integration_required', 'journeys': []}
    config = {'schema_version': 1, 'readiness_status': 'integration_required',
              'plan': '.harness/page-journeys/plan.json', 'readiness': '.harness/page-journeys/readiness.json', 'commands': [],
              'source': {'include': [], 'exclude': ['artifacts', '.local', '.git', 'node_modules', '.build', 'DerivedData']},
              'evidence_command': {'argv': [], 'timeout_seconds': 120}}
    for name, value in [('plan.json', plan), ('config.json', config), ('readiness.json', readiness)]:
        files[name] = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()
    return files


def install(root, readiness, framework, dry_run=False):
    errors = validate_readiness(root, readiness)
    if errors:
        raise ValueError('\n'.join(errors))
    destination = root / '.harness/page-journeys'
    for path in (root / '.harness', destination):
        if path.is_symlink():
            raise ValueError('Harness destination must not be a symlink: ' + str(path))
    files = payload(framework, readiness)
    marker = destination / 'installation.json'
    if destination.exists():
        if not marker.is_file():
            raise ValueError('Destination already exists without an installation receipt; nothing was overwritten.')
        old = json.loads(marker.read_text())
        if not isinstance(old, dict) or not isinstance(old.get('managed_files'), dict) or not old['managed_files']:
            raise ValueError('Invalid installation receipt; nothing was overwritten.')
        if old.get('version') != VERSION or old.get('framework') != framework:
            raise ValueError('Existing installation differs; review migration rather than overwriting it.')
        for name, expected in old.get('managed_files', {}).items():
            path = project_file(root, '.harness/page-journeys/' + name)
            if digest(path) != expected:
                raise ValueError('Managed runtime has local changes; nothing was overwritten: ' + name)
        # Plans, config, and reviewed sources belong to the project after install.
        # Never reset integrated project work on repeated invocation.
        return {'status': 'already_installed', 'directory': str(destination), 'framework': framework,
                'note': 'Project plan/config/readiness preserved. Review and refresh them explicitly if sources changed.'}
    if dry_run:
        return {'status': 'ready_to_install', 'directory': str(destination), 'framework': framework,
                'files': sorted(files), 'integration_status': 'required'}
    destination.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.page-journeys-', dir=destination.parent) as temporary:
        stage = Path(temporary) / 'payload'
        stage.mkdir()
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        managed = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()
                   if name not in {'plan.json', 'config.json', 'readiness.json'}}
        (stage / 'installation.json').write_text(json.dumps({'schema_version': 1, 'skill': 'page-journey-harness',
            'version': VERSION, 'framework': framework, 'managed_files': managed}, indent=2) + '\n')
        stage.rename(destination)
    return {'status': 'installed', 'directory': str(destination), 'framework': framework,
            'integration_status': 'required', 'note': 'Installation is not test integration or acceptance. Empty plans cannot pass.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    inspect = sub.add_parser('inspect', help='Discover candidate documents and UI stacks without writing files.')
    inspect.add_argument('--project', required=True)
    apply = sub.add_parser('install', help='Install only after a complete, current semantic readiness review.')
    apply.add_argument('--project', required=True)
    apply.add_argument('--readiness', required=True)
    apply.add_argument('--framework', choices=['auto', 'xctest', 'generic'], default='auto')
    apply.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    try:
        root = Path(args.project).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError('Target project must be a directory.')
        discovered = inspect_project(root)
        if args.action == 'inspect':
            result = discovered
        else:
            readiness = json.loads(Path(args.readiness).expanduser().read_text())
            if not isinstance(readiness, dict):
                raise ValueError('Readiness must be a JSON object.')
            framework = select_framework(args.framework, discovered['frameworks'])
            result = install(root, readiness, framework, args.dry_run)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, TypeError) as error:
        print(json.dumps({'status': 'blocked', 'reason': str(error)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
