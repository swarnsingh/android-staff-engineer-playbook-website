"""The pre-push hook must judge the pushed commit and nothing else. Every push here goes to a throwaway local repository."""
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / 'tools/push_check.py'
# Quick stand-ins for the real build and browser checks. The build fails when the commit's page says "broken".
BUILD = '''import os, pathlib, subprocess, sys
print('site base', os.environ['SITE_BASE'])
if [k for k in os.environ if k.startswith('GIT_')]: sys.exit('Git variables of the hook reached the check')
if subprocess.run(['git', 'rev-parse'], capture_output=True).returncode == 0: sys.exit('the check runs inside a repository')
if pathlib.Path('late.py').exists(): subprocess.run([sys.executable, 'late.py'])
if 'broken' in pathlib.Path('page.md').read_text(): sys.exit('page.md is broken')
'''
# Like a browser script: it outlives the signal for a moment and then writes its result.
LATE = '''import os, signal, time
here, stopped = os.getcwd(), []
signal.signal(signal.SIGTERM, lambda *_: stopped.append(True))
open('ready', 'w').close()
for _ in range(600):
    if stopped: break
    time.sleep(0.05)
time.sleep(0.5)
os.makedirs(here + '/late/result')
'''
DEV = '''import pathlib, sys
PROJECT_BASE = '/site/'
if False: {'navigation': navigation, 'destinations': destinations}
sys.exit(f'{sys.argv[1]} failed' if f'bad {sys.argv[1]}' in pathlib.Path('page.md').read_text() else 0)
'''


class PushTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        (self.root / 'tmp').mkdir()
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith('GIT_')}, 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_SYSTEM': os.devnull, 'TMPDIR': str(self.root / 'tmp')}
        self.repo = self.root / 'repo'
        self.run_git('init', '-q', '--bare', 'remote.git', at=self.root)
        self.run_git('init', '-q', '-b', 'main', 'repo', at=self.root)
        self.run_git('config', 'user.name', 'Test')
        self.run_git('config', 'user.email', 'test@example.invalid')
        self.run_git('remote', 'add', 'origin', str(self.root / 'remote.git'))
        self.commit('good', {'page.md': 'fine', 'website/scripts/build.py': BUILD, 'website/tools/dev.py': DEV, 'website/tools/push_check.py': TOOL.read_text()})

    def run_git(self, *args, at=None, ok=True):
        result = subprocess.run(['git', *args], cwd=at or self.repo, env=self.env, capture_output=True, text=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def commit(self, message, files):
        for name, text in files.items():
            file = self.repo / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        self.run_git('add', '-A')
        self.run_git('commit', '-q', '-m', message)

    def tool(self, *args, at=None, python=sys.executable):
        return subprocess.run([python, str(TOOL), *args], cwd=at or self.repo, env=self.env, capture_output=True, text=True)

    def install(self):
        result = self.tool('install')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.hook = self.repo / '.git/hooks/pre-push'

    def remote(self):
        return dict(reversed(line.split(' ')) for line in self.run_git('for-each-ref', '--format=%(objectname) %(refname)', at=self.root / 'remote.git').stdout.splitlines())

    def head(self, name='HEAD'):
        return self.run_git('rev-parse', name).stdout.strip()

    def assertRefused(self, result, reason, before):
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn(reason, result.stderr)
        self.assertEqual(self.remote(), before)

    def test_a_good_commit_is_checked_and_pushed(self):
        self.install()
        result = self.run_git('push', 'origin', 'main')
        for text in (f'checking commit {self.head()[:12]} for refs/heads/main', 'PASS  build with the publication gate', 'PASS  navigation', 'PASS  link destinations', 'External links were not checked'):
            self.assertIn(text, result.stderr)
        self.assertEqual(self.remote(), {'refs/heads/main': self.head()})
        self.assertEqual(list((self.root / 'tmp').iterdir()), [], 'temporary files remain')

    def test_each_failing_check_stops_the_push(self):
        self.install()
        for page, reason in (('broken', 'page.md is broken'), ('bad navigation', 'navigation failed'), ('bad destinations', 'destinations failed')):
            with self.subTest(page):
                self.commit(page, {'page.md': page})
                self.assertRefused(self.run_git('push', 'origin', 'main', ok=False), reason, {})
                self.assertEqual(list((self.root / 'tmp').iterdir()), [], 'temporary files remain')

    def test_only_the_commit_counts_and_not_the_files_on_disk(self):
        self.install()
        (self.repo / 'page.md').write_text('broken, but not committed')
        (self.repo / 'website/scripts/build.py').unlink()
        self.run_git('push', 'origin', 'main')
        self.run_git('checkout', '-q', '.')
        self.commit('bad', {'page.md': 'broken'})
        (self.repo / 'page.md').write_text('fine, but not committed')
        self.run_git('add', '-A')
        self.assertRefused(self.run_git('push', 'origin', 'main', ok=False), 'page.md is broken', {'refs/heads/main': self.head('HEAD~1')})

    def test_the_pushed_branch_is_checked_and_not_the_open_one(self):
        self.install()
        self.run_git('checkout', '-q', '-b', 'bad')
        self.commit('bad', {'page.md': 'broken'})
        self.run_git('push', 'origin', 'main')
        self.run_git('checkout', '-q', 'main')
        self.assertRefused(self.run_git('push', 'origin', 'bad', ok=False), 'page.md is broken', {'refs/heads/main': self.head()})
        self.assertRefused(self.run_git('push', 'origin', 'main:fine', 'bad', ok=False), 'page.md is broken', {'refs/heads/main': self.head()})

    def test_one_commit_on_two_branches_is_checked_once(self):
        self.install()
        result = self.run_git('push', 'origin', 'main', 'main:copy')
        self.assertEqual(result.stderr.count('checking commit'), 1)
        self.assertEqual(set(self.remote()), {'refs/heads/main', 'refs/heads/copy'})

    def test_deletions_and_tags_are_skipped_and_say_so(self):
        self.run_git('push', 'origin', 'main', 'main:old')
        self.install()
        self.assertIn('deleting refs/heads/old, nothing to check', self.run_git('push', 'origin', ':old').stderr)
        self.run_git('tag', 'v1')
        result = self.run_git('push', 'origin', 'v1')
        self.assertIn('refs/tags/v1 is not a branch, so it is not checked', result.stderr)
        self.assertNotIn('PASS', result.stderr)

    def test_a_commit_that_cannot_be_checked_is_refused(self):
        self.install()
        (self.repo / 'website/tools/push_check.py').unlink()
        self.commit('without the checker', {})
        self.assertRefused(self.run_git('push', 'origin', 'main', ok=False), 'has no website/tools/push_check.py, so it cannot be checked', {})
        self.commit('without the destination check', {'website/tools/push_check.py': TOOL.read_text(), 'website/tools/dev.py': DEV.replace("'destinations': destinations", '')})
        self.assertRefused(self.run_git('push', 'origin', 'main', ok=False), 'its dev.py has no destinations check', {})

    def test_a_linked_worktree_uses_the_same_hook(self):
        self.install()
        self.run_git('worktree', 'add', '-q', '-b', 'side', str(self.root / 'side'))
        (self.root / 'side/page.md').write_text('broken')
        self.run_git('commit', '-qam', 'bad', at=self.root / 'side')
        self.assertRefused(self.run_git('push', 'origin', 'side', at=self.root / 'side', ok=False), 'page.md is broken', {})
        self.assertEqual(self.tool('status', at=self.root / 'side').stdout.strip(), 'On.')

    def test_no_verify_skips_the_hook(self):
        self.install()
        self.commit('bad', {'page.md': 'broken'})
        self.assertNotIn('pre-push', self.run_git('push', '--no-verify', 'origin', 'main').stderr)

    def test_a_missing_python_stops_the_push(self):
        self.install()
        self.hook.write_text(self.hook.read_text().replace('python=' + shlex.quote(sys.executable), 'python=/nowhere/python'))
        self.assertRefused(self.run_git('push', 'origin', 'main', ok=False), '/nowhere/python is missing, so nothing was checked', {})

    def test_another_hook_is_never_changed(self):
        hook = self.repo / '.git/hooks/pre-push'
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\necho mine\n')
        for command, message in (('install', 'already exists and is not this hook'), ('remove', 'not installed')):
            result = self.tool(command)
            self.assertEqual((result.returncode, hook.read_text()), (1, '#!/bin/sh\necho mine\n'))
            self.assertIn(message, result.stderr)
        self.assertIn('is another hook', self.tool('status').stdout)

    def test_a_shared_hooks_folder_is_left_alone(self):
        self.run_git('config', 'core.hooksPath', str(self.root / 'shared'))
        result = self.tool('install')
        self.assertEqual(result.returncode, 1)
        self.assertIn('core.hooksPath is set', result.stderr)
        self.assertFalse((self.root / 'shared').exists())

    def test_install_status_and_remove(self):
        self.assertEqual(self.tool('status').stdout.strip(), 'Off.')
        self.install()
        self.assertEqual(self.tool('status').stdout.strip(), 'On.')
        self.assertEqual(self.tool('install').returncode, 0)
        self.hook.chmod(0o644)
        self.assertIn('not executable', self.tool('status').stdout)
        self.hook.chmod(0o755)
        self.assertEqual(self.tool('remove').returncode, 0)
        self.assertFalse(self.hook.exists())

    def test_an_interrupted_check_leaves_nothing_behind(self):
        # A shell starts background commands with SIGINT ignored, and the check would inherit that from the tests.
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))
        self.commit('slow', {'late.py': LATE})
        check = subprocess.Popen([sys.executable, str(TOOL), 'verify', 'HEAD'], cwd=self.repo, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        end = time.time() + 20
        while time.time() < end and not list((self.root / 'tmp').glob('*/commit/ready')):
            time.sleep(0.05)
        self.assertTrue(list((self.root / 'tmp').glob('*/commit/ready')), 'the check never started')
        os.killpg(check.pid, signal.SIGINT)
        self.assertNotEqual(check.wait(20), 0)
        time.sleep(0.7)
        self.assertEqual(list((self.root / 'tmp').iterdir()), [])

    def test_verify_by_hand(self):
        self.assertEqual(self.tool('verify', 'HEAD').returncode, 0)
        self.assertIn('is not a commit here', self.tool('verify', 'nowhere').stdout)
        self.assertEqual(self.tool('verify', 'nowhere').returncode, 1)


if __name__ == '__main__':
    unittest.main()
