#!/usr/bin/env python3
"""Run configured project tests once and gate fresh, source-bound journey evidence.

This portable runner uses only the standard library and its adjacent coverage.py.
Semantic document review belongs to the installation/integration workflow; a
ready stamp with unchanged reviewed sources is required before commands run.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import time
import uuid


DEFAULT_EXCLUDES = {'.git', '.local', 'artifacts', '__pycache__'}
REQUIRED_ROLES = ('prd', 'design', 'development', 'testing')


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def project_path(root, value, *, file=False):
    if not isinstance(value, str) or not value.strip() or Path(value).is_absolute():
        raise ValueError('Project paths must be nonempty relative paths: ' + repr(value))
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Path escapes the target project: ' + value)
    if not path.exists() or (file and not path.is_file()):
        raise ValueError('Required project input is missing: ' + value)
    return path


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_coverage():
    path = Path(__file__).resolve().with_name('coverage.py')
    spec = importlib.util.spec_from_file_location('page_journey_coverage', path)
    if spec is None or spec.loader is None:
        raise ValueError('The adjacent coverage.py runtime is unavailable.')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_readiness(root, stamp):
    """Check a prior semantic review's binding; file checks are not that review."""
    if not isinstance(stamp, dict):
        raise ValueError('Readiness must be a JSON object.')
    if type(stamp.get('schema_version')) is not int or stamp['schema_version'] != 1 or stamp.get('status') != 'ready':
        raise ValueError('Semantic readiness must be explicitly ready with schema_version 1.')
    if stamp.get('project_root') != str(root):
        raise ValueError('Readiness belongs to another project; review the target project first.')
    if not isinstance(stamp.get('reviewed_at'), str) or not stamp['reviewed_at'].strip():
        raise ValueError('Readiness requires the actual semantic review timestamp.')
    if stamp.get('missing') != [] or stamp.get('conflicts') != []:
        raise ValueError('Unresolved missing information or conflicts block verification.')
    roles = stamp.get('roles')
    if not isinstance(roles, dict):
        raise ValueError('Readiness roles must be an object.')
    sources = set()
    for role in REQUIRED_ROLES:
        entry = roles.get(role)
        if not isinstance(entry, dict) or entry.get('status') != 'complete':
            raise ValueError('Semantic readiness is incomplete: ' + role)
        items = entry.get('sources')
        if not isinstance(items, list) or not items:
            raise ValueError('Reviewed sources are missing for role: ' + role)
        for item in items:
            if not isinstance(item, dict):
                raise ValueError('Malformed reviewed source for role: ' + role)
            path = project_path(root, item.get('path'), file=True)
            if item.get('sha256') != sha256(path):
                raise ValueError('Reviewed source changed; repeat semantic review: ' + item['path'])
            sources.add(path)
    return sources


def validate_command(command, label):
    if not isinstance(command, dict):
        raise ValueError(label + ' must be an object.')
    argv = command.get('argv')
    if (not isinstance(argv, list) or not argv
            or not all(isinstance(item, str) and item and '\0' not in item for item in argv)):
        raise ValueError(label + '.argv must be a nonempty array of literal argument strings.')
    timeout = command.get('timeout_seconds')
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError(label + '.timeout_seconds must be a finite positive number.')
    if 'name' in command and (not isinstance(command['name'], str) or not command['name'].strip()):
        raise ValueError(label + '.name must be a nonempty string when provided.')


def snapshot(root, config, mandatory):
    """Hash selected inputs plus gate/runtime files, even if explicitly excluded."""
    includes = config['source']['include']
    excludes = config['source'].get('exclude', [])
    prefixes = []
    for value in excludes:
        if not isinstance(value, str) or not value or Path(value).is_absolute():
            raise ValueError('source.exclude entries must be relative paths.')
        parts = Path(value).parts
        if '..' in parts or value == '.':
            raise ValueError('source.exclude cannot escape or exclude the entire project.')
        prefixes.append(parts)

    def excluded(path):
        parts = path.relative_to(root).parts
        return (any(part in DEFAULT_EXCLUDES for part in parts)
                or any(parts[:len(prefix)] == prefix for prefix in prefixes))

    selected = set(mandatory)
    included = set()
    for value in includes:
        start = project_path(root, value)
        candidates = [start] if start.is_file() else []
        if start.is_dir():
            for directory, dirs, files in os.walk(start, followlinks=False):
                directory = Path(directory)
                retained = []
                for name in dirs:
                    path = directory / name
                    if excluded(path):
                        continue
                    if path.is_symlink():
                        raise ValueError('Selected source has a directory symlink: ' + str(path.relative_to(root)))
                    retained.append(name)
                dirs[:] = retained
                candidates.extend(directory / name for name in files)
        for candidate in candidates:
            if excluded(candidate):
                continue
            if candidate.is_symlink():
                resolved = candidate.resolve()
                if not resolved.is_relative_to(root) or candidate.is_dir():
                    raise ValueError('Selected source has an external or directory symlink: ' + str(candidate.relative_to(root)))
            if candidate.is_file():
                included.add(candidate)
    if not included:
        raise ValueError('source.include selected no project files after exclusions.')
    selected.update(included)
    # Resolve adjacent runtime files each time, so additions/deletions are also
    # observable. Installed copies never import the original skill directory.
    runtime = Path(__file__).resolve().parent
    selected.update(path for path in runtime.rglob('*')
                    if path.is_file() and '__pycache__' not in path.relative_to(runtime).parts)
    entries = []
    for path in sorted(selected, key=str):
        if not path.is_file():
            raise ValueError('Source disappeared during verification: ' + str(path))
        label = path.relative_to(root).as_posix() if path.is_relative_to(root) else '@runtime/' + path.relative_to(runtime).as_posix()
        entries.append({'path': label, 'sha256': sha256(path)})
    entries.sort(key=lambda item: item['path'])
    digest = hashlib.sha256(json.dumps(entries, sort_keys=True).encode('utf-8')).hexdigest()
    return digest, entries


def run_command(root, run_dir, index, command, replacements):
    argv = []
    for argument in command['argv']:
        for key, value in replacements.items():
            argument = argument.replace('{' + key + '}', value)
        argv.append(argument)
    name = command.get('name', 'normalize')
    safe_name = re.sub(r'[^A-Za-z0-9_.-]+', '-', name).strip('-') or 'command'
    logfile = run_dir / f'{index:02d}-{safe_name}.log'
    started = time.monotonic()
    result = {'name': name, 'argv': argv, 'log': logfile.name,
              'timeout_seconds': command['timeout_seconds'], 'timed_out': False, 'interrupted': False}
    process = None
    with logfile.open('wb') as output:
        try:
            process = subprocess.Popen(argv, cwd=root, stdout=output, stderr=subprocess.STDOUT,
                                       start_new_session=(os.name == 'posix'))
            result['exit_code'] = process.wait(timeout=command['timeout_seconds'])
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
            result['timed_out'] = isinstance(error, subprocess.TimeoutExpired)
            result['interrupted'] = isinstance(error, KeyboardInterrupt)
            result['exit_code'] = 124 if result['timed_out'] else 130
            if process is not None:
                try:
                    if os.name == 'posix':
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                except ProcessLookupError:
                    pass
                process.wait()
            output.write(('\nHarness: command timed out; partial output preserved.\n' if result['timed_out']
                          else '\nHarness: command interrupted; partial output preserved.\n').encode())
        except OSError as error:
            result['exit_code'] = 127
            result['error'] = str(error)
            output.write(('Harness: ' + str(error) + '\n').encode('utf-8', errors='replace'))
    result['duration_seconds'] = round(time.monotonic() - started, 3)
    return result


def verify_project(project, config_file):
    root = Path(project).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError('The target project must be a directory.')
    config_path = Path(config_file).expanduser()
    config_path = (root / config_path).resolve() if not config_path.is_absolute() else config_path.resolve()
    if not config_path.is_relative_to(root):
        raise ValueError('Config must be inside the target project.')
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '-' + uuid.uuid4().hex[:8]
    run_dir = root / 'artifacts/page-journeys' / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    report = {'schema_version': 1, 'run_id': run_id, 'run_directory': str(run_dir),
              'project_root': str(root), 'config': str(config_path.relative_to(root)),
              'started_at_utc': datetime.now(timezone.utc).isoformat(), 'stages': [], 'errors': []}
    coverage, plan = None, None

    def finish(status, coverage_report):
        report['status'] = status
        report['result'] = {'PASS': 'passed', 'FAIL': 'failed', 'NOT_CONFIGURED': 'not_configured'}[status]
        report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        report['coverage'] = 'coverage.json'
        write_json(run_dir / 'coverage.json', coverage_report)
        write_json(run_dir / 'run-report.json', report)
        return report

    try:
        config = read_json(config_path)
        if not isinstance(config, dict) or type(config.get('schema_version')) is not int or config['schema_version'] != 1:
            raise ValueError('Config must be schema_version 1.')
        if config.get('readiness_status') != 'ready':
            raise ValueError('Config is not ready; complete semantic review and test integration first.')
        commands = config.get('commands')
        if not isinstance(commands, list) or not commands:
            raise ValueError('Config commands cannot be empty; a real test command is required.')
        names = []
        for index, command in enumerate(commands):
            validate_command(command, f'commands[{index}]')
            if not isinstance(command.get('name'), str) or not command['name'].strip():
                raise ValueError('Every test command requires a nonempty name.')
            names.append(command['name'])
        if len(names) != len(set(names)):
            raise ValueError('Test command names must be unique.')
        validate_command(config.get('evidence_command'), 'evidence_command')
        source = config.get('source')
        if (not isinstance(source, dict) or not isinstance(source.get('include'), list) or not source['include']
                or not isinstance(source.get('exclude', []), list)):
            raise ValueError('source requires nonempty include paths and an exclude array.')
        plan_path = project_path(root, config.get('plan'), file=True)
        default_stamp = (config_path.parent / 'readiness.json').relative_to(root).as_posix()
        readiness_path = project_path(root, config.get('readiness', default_stamp), file=True)
        mandatory = {config_path, plan_path, readiness_path}
        mandatory.update(validate_readiness(root, read_json(readiness_path)))
        coverage = load_coverage()
        plan = read_json(plan_path)
        plan_errors = coverage.validate_plan(plan)
        if plan_errors:
            raise ValueError('Plan is not integrated: ' + '; '.join(plan_errors))
        before, entries = snapshot(root, config, mandatory)
        report['source_digest'] = before
        write_json(run_dir / 'source-manifest-before.json', entries)
    except (OSError, ValueError, TypeError, KeyError, ImportError, RecursionError) as error:
        report['errors'].append(str(error))
        blocked = coverage.verify(plan, {}) if coverage is not None and plan is not None else {
            'schema_version': 1, 'result': 'failed', 'unverified_checkpoints': [], 'errors': []}
        blocked['errors'] = report['errors'] + blocked.get('errors', [])
        return finish('NOT_CONFIGURED', blocked)

    replacements = {'run_dir': str(run_dir), 'source_digest': before, 'source_digest_after': before}
    pipeline_exit = 0
    interrupted = False
    for index, command in enumerate(commands, 1):
        stage = run_command(root, run_dir, index, command, replacements)
        report['stages'].append(stage)
        if stage['exit_code']:
            pipeline_exit = stage['exit_code']
            interrupted = stage['interrupted']
            report['errors'].append(f"Test command {stage['name']} failed with exit code {pipeline_exit}; downstream commands were not run.")
            break
    replacements['runner_exit_code'] = str(pipeline_exit)

    integrity_errors = []
    evidence = {}
    try:
        after_tests, _ = snapshot(root, config, mandatory)
        replacements['source_digest_after'] = after_tests
        evidence_path = run_dir / 'evidence.json'
        if evidence_path.exists() or evidence_path.is_symlink():
            raise ValueError('evidence.json already exists before normalization; old or test-supplied evidence is not accepted.')
        if interrupted:
            raise ValueError('Verification was interrupted; normalization was not started.')
        normalize = run_command(root, run_dir, len(report['stages']) + 1, config['evidence_command'], replacements)
        report['stages'].append(normalize)
        if normalize['exit_code']:
            raise ValueError(f"Evidence normalization failed with exit code {normalize['exit_code']}.")
        if evidence_path.is_symlink() or not evidence_path.is_file():
            raise ValueError('Normalizer must write a fresh regular evidence.json inside this run directory.')
        evidence = read_json(evidence_path)
        if not isinstance(evidence, dict):
            raise ValueError('Normalized evidence must be a JSON object.')
        if evidence.get('source_digest') != before or evidence.get('source_digest_after') != after_tests:
            integrity_errors.append('Normalized evidence digests do not match this runner\'s actual source snapshots.')
        if not isinstance(evidence.get('runner'), dict) or evidence['runner'].get('exit_code') != pipeline_exit:
            integrity_errors.append('Normalized runner.exit_code does not match the actual test command outcome.')
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        integrity_errors.append(str(error))

    try:
        validate_readiness(root, read_json(readiness_path))
        after, entries = snapshot(root, config, mandatory)
        write_json(run_dir / 'source-manifest-after.json', entries)
        report['source_digest_after'] = after
        if before != after:
            integrity_errors.append('Source changed during verification; freeze inputs and run again.')
        if evidence and evidence.get('source_digest_after') != after:
            integrity_errors.append('Evidence does not bind the final source snapshot.')
    except (OSError, ValueError, TypeError) as error:
        report['source_digest_after'] = None
        integrity_errors.append('Cannot snapshot final source: ' + str(error))
    if integrity_errors:
        prior = evidence.get('adapter_errors', [])
        evidence['adapter_errors'] = (prior if isinstance(prior, list) else ['Malformed adapter_errors.']) + integrity_errors
    coverage_report = coverage.verify(plan, evidence)
    report['errors'].extend(integrity_errors)
    report['errors'].extend(coverage_report.get('errors', []))
    status = 'PASS' if not report['errors'] and coverage_report['result'] == 'passed' else 'FAIL'
    return finish(status, coverage_report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True)
    parser.add_argument('--config', required=True)
    args = parser.parse_args(argv)
    try:
        report = verify_project(args.project, args.config)
    except (OSError, ValueError, TypeError) as error:
        print(json.dumps({'status': 'NOT_CONFIGURED', 'result': 'not_configured', 'errors': [str(error)]}))
        return 2
    print(json.dumps({'status': report['status'], 'result': report['result'],
                      'run_directory': report['run_directory'], 'errors': report['errors']}, ensure_ascii=False))
    return {'PASS': 0, 'FAIL': 1, 'NOT_CONFIGURED': 2}[report['status']]


if __name__ == '__main__':
    raise SystemExit(main())
