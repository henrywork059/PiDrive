"""Real disposable Git updates; fake runtime/process probes, never hardware."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'run-pisd.sh'
if not SCRIPT.is_file():
    SCRIPT = Path(__file__).with_name('run-pisd.sh')

class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / 'repo'
        self.upstream = self.root / 'upstream'
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.env = dict(os.environ, PATH=str(self.bin)+os.pathsep+os.environ['PATH'])
        self.git(self.root, 'init', '-b', 'main', str(self.upstream))
        self.git(self.upstream, 'config', 'user.name', 'fixture')
        self.git(self.upstream, 'config', 'user.email', 'fixture@example.invalid')
        (self.upstream / 'PiSD/pisd').mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.upstream / 'run-pisd.sh')
        (self.upstream / 'PiSD/PiSD.py').write_text('from pathlib import Path\nimport sys\nPath("launched").write_text(" ".join(sys.argv[1:]))\n')
        (self.upstream / 'PiSD/pisd/__init__.py').write_text('version = 1\n')
        self.git(self.upstream, 'add', '.')
        self.git(self.upstream, 'commit', '-m', 'initial')
        self.git(self.root, 'clone', str(self.upstream), str(self.repo))
        self.git(self.repo, 'config', 'user.name', 'fixture')
        self.git(self.repo, 'config', 'user.email', 'fixture@example.invalid')
        self.git(self.repo, 'remote', 'set-url', 'origin', 'https://github.com/henrywork059/PiDrive.git')
        self.git(self.repo, 'config', 'url.'+str(self.upstream)+'.insteadOf', 'https://github.com/henrywork059/PiDrive.git')
        self.probe('pgrep', 'exit 1')
        self.probe('ss', 'exit 0')
        (self.upstream / 'PiSD/pisd/__init__.py').write_text('version = 2\n')
        self.git(self.upstream, 'commit', '-am', 'update')
        self.target = self.git(self.upstream, 'rev-parse', 'HEAD')

    def git(self, path, *args):
        return subprocess.check_output(['git', '-C', str(path), *args], stderr=subprocess.STDOUT, text=True).strip()

    def probe(self, name, body):
        p = self.bin / name
        p.write_text('#!/bin/sh\n'+body+'\n')
        p.chmod(0o755)

    def launch(self, *args):
        return subprocess.run(['bash', str(self.repo/'run-pisd.sh'), *args], cwd=self.root, env=self.env, stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=15)

    def assert_refused(self, result, phrase):
        self.assertNotEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn(phrase, result.stdout+result.stderr)
        self.assertFalse((self.repo/'PiSD/launched').exists())

    def test_detached_update_preserves_local_data(self):
        self.git(self.repo, 'switch', '--detach')
        data = self.repo/'PiSD/recordings'
        data.mkdir()
        (data/'keep.txt').write_text('keep')
        result = self.launch('--experimental-physical-overlay')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertEqual(self.git(self.repo, 'rev-parse', 'HEAD'), self.target)
        self.assertEqual(self.git(self.repo, 'branch', '--show-current'), 'main')
        self.assertEqual((self.repo/'PiSD/launched').read_text(), '--hardware --report-ready --experimental-physical-overlay')
        self.assertEqual((data/'keep.txt').read_text(), 'keep')
        self.assertIn(self.target, result.stdout)

    def test_dirty_source(self):
        (self.repo/'PiSD/PiSD.py').write_text('local')
        self.assert_refused(self.launch(), 'Tracked local changes')
        self.assertEqual((self.repo/'PiSD/PiSD.py').read_text(), 'local')

    def test_local_commit(self):
        self.git(self.repo, 'commit', '--allow-empty', '-m', 'local')
        self.assert_refused(self.launch(), 'outside origin/main')

    def test_existing_runtime(self):
        self.probe('pgrep', 'echo running; exit 0')
        self.assert_refused(self.launch(), 'Stop the existing runtime')

    def test_busy_port(self):
        self.probe('ss', 'echo LISTEN')
        self.assert_refused(self.launch(), 'Port 5050')

    def test_noninteractive_start(self):
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertEqual((self.repo/'PiSD/launched').read_text(), '--hardware --report-ready')
        self.assertNotIn('Type YES', result.stdout)

    def test_fetch_failure(self):
        self.git(self.repo, 'config', 'url.'+str(self.upstream)+'.insteadOf', 'unused')
        self.git(self.repo, 'config', 'url.'+str(self.root/'missing')+'.insteadOf', 'https://github.com/henrywork059/PiDrive.git')
        self.assert_refused(self.launch(), 'fatal:')

    def test_untracked_code(self):
        (self.repo/'PiSD/pisd/extra.py').write_text('local')
        self.assert_refused(self.launch(), 'Untracked PiSD source')

    def test_launcher_changed(self):
        with (self.upstream/'run-pisd.sh').open('a') as f:
            f.write('\n# new launcher\n')
        self.git(self.upstream, 'commit', '-am', 'new launcher')
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('restarting launcher checks automatically', result.stdout)
        self.assertEqual((self.repo/'PiSD/launched').read_text(), '--hardware --report-ready')
        self.assertEqual(self.git(self.repo, 'rev-parse', 'HEAD'), self.git(self.upstream, 'rev-parse', 'HEAD'))

    def test_invalid_argument(self):
        self.assert_refused(self.launch('--unexpected'), 'Usage:')

if __name__ == '__main__':
    unittest.main()
