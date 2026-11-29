import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / 'install_harness.py'
spec = importlib.util.spec_from_file_location('installer', MODULE)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.readiness = {'schema_version': 1, 'status': 'ready', 'project_root': str(self.root),
                          'reviewed_at': '2026-11-02T11:30:00+08:00', 'missing': [], 'conflicts': [], 'roles': {}}
        for role, topics in installer.REQUIRED.items():
            name = role + '.md'
            path = self.root / name
            path.write_text('Scope: local fixture UI flow.\n' + '\n'.join(topics))
            self.readiness['roles'][role] = {'status': 'complete', 'sources': [{'path': name, 'sha256': installer.digest(path)}],
                'evidence': [{'topic': topic, 'summary': 'Isolated test review evidence for this concrete topic.',
                              'source': name, 'locator': '# ' + topic} for topic in topics]}

    def target(self):
        return self.root / '.harness/page-journeys'

    def test_missing_prd_design_or_development_blocks_without_creating_harness(self):
        for role in installer.REQUIRED:
            with self.subTest(role=role):
                record = copy.deepcopy(self.readiness)
                del record['roles'][role]
                with self.assertRaisesRegex(ValueError, role):
                    installer.install(self.root, record, 'generic')
                self.assertFalse((self.root / '.harness').exists())

    def test_file_presence_cannot_replace_semantic_review(self):
        for role in installer.REQUIRED:
            self.readiness['roles'][role]['evidence'] = []
        with self.assertRaisesRegex(ValueError, 'semantic finding'):
            installer.install(self.root, self.readiness, 'generic')
        self.assertFalse(self.target().exists())

    def test_changed_sources_or_conflicts_cannot_install(self):
        (self.root / 'design.md').write_text('Unreviewed change to interactions.')
        self.assertTrue(any('digest changed' in error for error in installer.validate_readiness(self.root, self.readiness)))
        self.readiness['conflicts'].append('PRD sends automatically while design requires explicit confirm.')
        with self.assertRaisesRegex(ValueError, 'conflicts'):
            installer.install(self.root, self.readiness, 'generic')
        self.assertFalse(self.target().exists())

    def test_other_project_or_source_outside_project_is_rejected(self):
        self.readiness['project_root'] = '/another/project'
        self.readiness['roles']['prd']['sources'][0]['path'] = '../elsewhere.md'
        errors = installer.validate_readiness(self.root, self.readiness)
        self.assertTrue(any('another target' in error for error in errors))
        self.assertTrue(any('outside target' in error or 'missing' in error for error in errors))

    def test_dry_run_is_read_only_and_actual_install_has_unconfigured_plan(self):
        result = installer.install(self.root, self.readiness, 'xctest', dry_run=True)
        self.assertEqual(result['status'], 'ready_to_install')
        self.assertFalse((self.root / '.harness').exists())
        result = installer.install(self.root, self.readiness, 'xctest')
        self.assertEqual(result['status'], 'installed')
        self.assertTrue((self.target() / 'adapters/PageJourneyHarness.swift').is_file())
        self.assertEqual(json.loads((self.target() / 'plan.json').read_text())['readiness_status'], 'integration_required')

    def test_reinstallation_preserves_integrated_project_owned_files(self):
        installer.install(self.root, self.readiness, 'generic')
        plan = self.target() / 'plan.json'
        plan.write_text('{"project": "real integrated plan must survive"}')
        config = self.target() / 'config.json'
        config.write_text('{"project": "real commands must survive"}')
        result = installer.install(self.root, self.readiness, 'generic')
        self.assertEqual(result['status'], 'already_installed')
        self.assertIn('survive', plan.read_text())
        self.assertIn('survive', config.read_text())

    def test_locally_modified_runtime_is_never_overwritten(self):
        installer.install(self.root, self.readiness, 'generic')
        runtime = self.target() / 'coverage.py'
        runtime.write_text('# local fix\n')
        with self.assertRaisesRegex(ValueError, 'local changes'):
            installer.install(self.root, self.readiness, 'generic')
        self.assertEqual(runtime.read_text(), '# local fix\n')

    def test_existing_unmanaged_destination_is_preserved(self):
        self.target().mkdir(parents=True)
        sentinel = self.target() / 'sentinel'
        sentinel.write_text('existing project data')
        with self.assertRaisesRegex(ValueError, 'without an installation receipt'):
            installer.install(self.root, self.readiness, 'generic')
        self.assertEqual(sentinel.read_text(), 'existing project data')

    def test_symlink_destination_is_rejected_without_touching_referent(self):
        referent = self.root / 'existing'
        referent.mkdir()
        (self.root / '.harness').symlink_to(referent, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            installer.install(self.root, self.readiness, 'generic')
        self.assertEqual(list(referent.iterdir()), [])

    def test_invalid_review_record_cannot_be_used_as_ready(self):
        self.readiness['schema_version'] = True
        self.readiness['reviewed_at'] = 'reviewed'
        errors = installer.validate_readiness(self.root, self.readiness)
        self.assertTrue(any('schema_version' in error for error in errors))
        self.assertTrue(any('timestamp' in error for error in errors))

    def test_framework_discovery_does_not_assert_readiness(self):
        (self.root / 'Demo.xcodeproj').mkdir()
        result = installer.inspect_project(self.root)
        self.assertEqual(result['frameworks'], ['xctest'])
        self.assertEqual(result['status'], 'semantic_review_required')
        self.assertFalse(self.target().exists())


if __name__ == '__main__':
    unittest.main()
