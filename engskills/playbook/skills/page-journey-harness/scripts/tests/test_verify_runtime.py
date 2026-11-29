"""Exercise installed copies and real subprocess outcomes in isolated projects."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('install_cases', HERE / 'test_install_harness.py')
cases = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cases)


class VerifyRuntimeTests(unittest.TestCase):
    setUp = cases.InstallTests.setUp
    target = cases.InstallTests.target
    def configure(self):
        cases.installer.install(self.root, self.readiness, 'generic')
        (self.root / 'subject.txt').write_text('source to freeze\n')
        (self.root / 'producer.py').write_text('''import json, pathlib, sys, unittest
class Arithmetic(unittest.TestCase):
    def test_invariant(self): self.assertEqual(2 + 2, 4)
result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Arithmetic))
pathlib.Path(sys.argv[1], 'raw.json').write_text(json.dumps({'passed': result.wasSuccessful(), 'executed': result.testsRun}))
sys.exit(0 if result.wasSuccessful() else 1)
''')
        (self.root / 'normalize.py').write_text('''import json, pathlib, sys
run, before, after, code = sys.argv[1:]
raw = json.loads(pathlib.Path(run, 'raw.json').read_text())
evidence = {'schema_version':1, 'source_digest':before, 'source_digest_after':after,
'runner':{'exit_code':int(code), 'total':raw['executed'], 'passed':int(raw['passed']), 'failed':int(not raw['passed']), 'skipped':0},
'journeys':[{'id':'Unit/testInvariant','status':'passed' if raw['passed'] else 'failed','launch_count':1,
'checkpoints':[{'id':'ARITHMETIC','status':'passed' if raw['passed'] else 'failed'}]}]}
pathlib.Path(run, 'evidence.json').write_text(json.dumps(evidence))
''')
        plan = {'schema_version': 1, 'readiness_status': 'ready', 'journeys': [
            {'id': 'Unit/testInvariant', 'launch_budget': 1, 'checkpoints': [
                {'id': 'ARITHMETIC', 'page': 'runtime-test', 'requirement_refs': ['INFRA-EXECUTION'],
                 'checks': ['real unittest result reaches installed coverage gate']}]}]}
        config = json.loads((self.target() / 'config.json').read_text())
        config.update(readiness_status='ready', commands=[{'name': 'actual-unittest',
            'argv': [sys.executable, '-B', 'producer.py', '{run_dir}'], 'timeout_seconds': 10}],
            source={'include': ['subject.txt', 'producer.py', 'normalize.py'], 'exclude': ['artifacts']},
            evidence_command={'argv': [sys.executable, '-B', 'normalize.py', '{run_dir}',
                '{source_digest}', '{source_digest_after}', '{runner_exit_code}'], 'timeout_seconds': 10})
        (self.target() / 'plan.json').write_text(json.dumps(plan))
        self.save_config(config)
        return config

    def save_config(self, config):
        (self.target() / 'config.json').write_text(json.dumps(config))

    def run_installed(self):
        process = subprocess.run([sys.executable, '-B', str(self.target() / 'verify.py'), '--project',
            str(self.root), '--config', '.harness/page-journeys/config.json'], text=True, capture_output=True, timeout=15)
        report = json.loads(process.stdout)
        directory = Path(report['run_directory'])
        return process, json.loads((directory / 'run-report.json').read_text()), directory

    def test_installed_runtime_is_self_contained_and_runs_real_commands(self):
        self.configure()
        process, report, directory = self.run_installed()
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(report['source_digest'], report['source_digest_after'])
        self.assertEqual(json.loads((directory / 'coverage.json').read_text())['passed_checkpoints'], ['ARITHMETIC'])
        self.assertIn('Ran 1 test', (directory / '01-actual-unittest.log').read_text())
        second, _, new_directory = self.run_installed()
        self.assertEqual(second.returncode, 0, second.stdout)
        self.assertNotEqual(directory, new_directory)

    def test_stale_review_blocks_commands_before_any_test_runs(self):
        self.configure()
        (self.root / 'design.md').write_text('Changed interaction spec requires semantic re-review.')
        process, report, directory = self.run_installed()
        self.assertEqual(process.returncode, 2)
        self.assertEqual(report['status'], 'NOT_CONFIGURED')
        self.assertFalse((directory / 'raw.json').exists())

    def test_source_mutation_cannot_pass(self):
        self.configure()
        path = self.root / 'producer.py'
        path.write_text(path.read_text().replace("sys.exit(0 if result.wasSuccessful() else 1)",
            "pathlib.Path('subject.txt').write_text('changed during test')\nsys.exit(0 if result.wasSuccessful() else 1)"))
        process, report, directory = self.run_installed()
        self.assertEqual(process.returncode, 1)
        self.assertNotEqual(report['source_digest'], report['source_digest_after'])
        self.assertEqual(json.loads((directory / 'coverage.json').read_text())['counts']['passed_checkpoints'], 0)

    def test_normalizer_cannot_invent_a_matching_source_identity(self):
        self.configure()
        path = self.root / 'normalize.py'
        path.write_text(path.read_text() + "\nevidence['source_digest'] = evidence['source_digest_after'] = 'invented'\npathlib.Path(run, 'evidence.json').write_text(json.dumps(evidence))\n")
        process, report, directory = self.run_installed()
        self.assertEqual(process.returncode, 1)
        self.assertTrue(any('actual source snapshots' in error for error in report['errors']))
        self.assertEqual(json.loads((directory / 'coverage.json').read_text())['counts']['passed_checkpoints'], 0)

    def test_timeout_preserves_partial_output_and_does_not_retry(self):
        config = self.configure()
        (self.root / 'slow.py').write_text("import time\nprint('before timeout', flush=True)\ntime.sleep(10)\n")
        config['commands'] = [{'name': 'slow-test', 'argv': [sys.executable, '-B', 'slow.py'], 'timeout_seconds': 0.1}]
        config['source']['include'].append('slow.py')
        self.save_config(config)
        process, report, directory = self.run_installed()
        self.assertEqual(process.returncode, 1)
        self.assertTrue(report['stages'][0]['timed_out'])
        self.assertIn('before timeout', (directory / '01-slow-test.log').read_text())
        self.assertEqual(len([stage for stage in report['stages'] if stage['name'] == 'slow-test']), 1)

    def test_empty_install_cannot_report_green(self):
        cases.installer.install(self.root, self.readiness, 'generic')
        process, report, _ = self.run_installed()
        self.assertEqual(process.returncode, 2)
        self.assertEqual(report['status'], 'NOT_CONFIGURED')


if __name__ == '__main__':
    unittest.main()
