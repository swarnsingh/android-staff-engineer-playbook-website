#!/usr/bin/env python3
"""Check the exact commits of a branch push before they leave this computer. Opt-in, local and free.

    python3 website/tools/push_check.py install        # turn the pre-push hook on for this clone and all its worktrees
    python3 website/tools/push_check.py status         # say whether it is on
    python3 website/tools/push_check.py remove         # turn it off again
    python3 website/tools/push_check.py verify COMMIT  # run the same check by hand

The check exports the commit with `git archive` to a temporary folder and works only there, with that commit's own
tools. Uncommitted edits, untracked files and the branch that is checked out cannot change the result. It runs the real
build with its publication gate, the navigation check and the destination check. It never refreshes evidence, uses the
network, or edits the repository. External links are not checked here: run `dev.py links` for those.

`git push --no-verify` skips the hook. Agents need the owner's approval to use it.
"""
import os
import re
import shlex
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

TOOL = 'website/tools/push_check.py'
MARK = '# playbook-website pre-push hook'
LAUNCHER = '''#!/bin/sh
{mark}: installed by {tool}. To turn it off: python3 {tool} remove
# Each pushed branch is checked with the {name} of its own commit. Skip once with: git push --no-verify
python={python}
zero='^0*$'
if [ ! -x "$python" ]; then
  echo "pre-push: $python is missing, so nothing was checked. Push stopped." >&2
  echo "pre-push: run '{tool} install' again with a Python that has website/requirements.txt." >&2
  exit 1
fi
work=$(mktemp -d "${{TMPDIR:-/tmp}}/pre-push.XXXXXX") || exit 1
trap 'rm -rf "$work"' EXIT
trap 'exit 130' HUP INT TERM
cat > "$work/refs"
checked=' '
while read -r local_ref commit remote_ref remote_commit; do
  [ -n "$commit" ] || continue
  if echo "$commit" | grep -q "$zero"; then echo "pre-push: deleting $remote_ref, nothing to check." >&2; continue; fi
  case "$remote_ref" in
    refs/heads/*) ;;
    *) echo "pre-push: $remote_ref is not a branch, so it is not checked." >&2; continue ;;
  esac
  case "$checked" in *" $commit "*) continue ;; esac
  if ! git show "$commit:{tool}" > "$work/{name}" 2>/dev/null; then
    echo "pre-push: commit $commit for $remote_ref has no {tool}, so it cannot be checked. Push stopped." >&2
    echo "pre-push: bring the branch up to date with main, or skip once with: git push --no-verify" >&2
    exit 1
  fi
  "$python" "$work/{name}" verify "$commit" "$remote_ref" < /dev/null >&2 || exit 1
  checked="$checked$commit "
done < "$work/refs"
'''


def git(*args, **options):
    return subprocess.run(['git', *args], capture_output=True, text=True, **options)


def clean_environment():
    """The caller's environment without the variables Git sets for hooks; they would point at the wrong repository."""
    local = git('rev-parse', '--local-env-vars').stdout.split()
    return {k: v for k, v in os.environ.items() if k not in local and not k.startswith('GIT_')}


def steps(tree):
    """(name, command) for each part of the check, using the tools of the commit itself."""
    dev = (tree / 'website/tools/dev.py').read_text(encoding='utf-8')
    base = re.search(r"^PROJECT_BASE = '([^']+)'", dev, re.M)[1]
    missing = [name for name in ('navigation', 'destinations') if f"'{name}': {name}" not in dev]
    if missing:
        raise LookupError(f'its dev.py has no {" or ".join(missing)} check')
    return base, [('build with the publication gate', [sys.executable, 'website/scripts/build.py']),
                  ('navigation', [sys.executable, 'website/tools/dev.py', 'navigation']),
                  ('link destinations', [sys.executable, 'website/tools/dev.py', 'destinations'])]


def stop(process):
    """End a check and everything it started. The browser scripts close Chrome first and may still write a result."""
    for sent, patience in ((signal.SIGTERM, 10), (signal.SIGKILL, 2)):
        end = time.time() + patience
        try:
            os.killpg(process.pid, sent)
            while time.time() < end:
                process.poll()
                os.killpg(process.pid, 0)   # raises once nothing of the group is left
                time.sleep(0.05)
        except (ProcessLookupError, PermissionError):
            break
    process.wait()


def verify(commit, ref=''):
    found = git('rev-parse', '--verify', '--quiet', f'{commit}^{{commit}}')
    if found.returncode:
        print(f'pre-push: {commit} is not a commit here. Not checked.')
        return False
    commit, started = found.stdout.strip(), time.time()
    print(f'pre-push: checking commit {commit[:12]}{" for " + ref if ref else ""}. Uncommitted changes are not included.', flush=True)
    with tempfile.TemporaryDirectory(prefix='push-check-') as folder:
        tree = Path(folder).resolve() / 'commit'
        archive = Path(folder) / 'commit.tar'
        export = git('archive', '--format=tar', '-o', str(archive), commit)
        if export.returncode:
            print('pre-push: the commit could not be exported. Push stopped.\n' + export.stderr)
            return False
        with tarfile.open(archive) as tar:
            tar.extractall(tree, filter='data')
        archive.unlink()
        try:
            base, todo = steps(tree)
        except (OSError, TypeError, LookupError) as error:
            print(f'pre-push: this commit cannot be checked: {error}. Push stopped.')
            return False
        environment = {**clean_environment(), 'SITE_BASE': base, 'PYTHON': sys.executable, 'PYTHONDONTWRITEBYTECODE': '1'}
        for name, command in todo:
            at = time.time()
            process = subprocess.Popen(command, cwd=tree, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
            try:
                output = process.communicate()[0]
            except BaseException:
                stop(process)
                raise
            lines = [line for line in output.splitlines() if line.strip() and 'full log:' not in line]   # that log goes with the folder
            print(f'  {"FAIL" if process.returncode else "PASS"}  {name} ({time.time() - at:.0f} s)', flush=True)
            if process.returncode:
                print('\n'.join('      ' + line[:300] for line in lines[-20:]))
                print(f'pre-push: commit {commit[:12]} failed "{name}". Push stopped; nothing was sent.\n'
                      'pre-push: fix it in a new commit, or skip this check once with: git push --no-verify')
                return False
    print(f'pre-push: commit {commit[:12]} passed in {time.time() - started:.0f} s. External links were not checked.')
    return True


def hook_file():
    return Path(git('rev-parse', '--path-format=absolute', '--git-path', 'hooks/pre-push').stdout.strip())


def ours(file):
    return file.is_file() and MARK in file.read_text(encoding='utf-8', errors='replace')


def launcher():
    return LAUNCHER.format(mark=MARK, tool=TOOL, name=Path(TOOL).name, python=shlex.quote(sys.executable))


def install():
    custom = git('config', '--show-scope', '--get', 'core.hooksPath').stdout.strip()
    if custom:
        sys.exit(f'core.hooksPath is set ({custom}), so hooks live in a folder other repositories may share. Nothing was installed.')
    file = hook_file()
    if (file.exists() or file.is_symlink()) and not ours(file):
        sys.exit(f'{file} already exists and is not this hook. Nothing was changed; add the check to it by hand if you want both.')
    try:
        import markdown_it  # noqa: F401  the build needs it, so find out now and not during a push
    except ImportError:
        sys.exit(f'{sys.executable} does not have website/requirements.txt installed. Run this with the Python that builds the site.')
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(launcher(), encoding='utf-8')
    file.chmod(0o755)
    print(f'Installed {file}\nIt checks every branch push from this clone and all of its worktrees, in two to three minutes.')


def status():
    file = hook_file()
    if not ours(file):
        print('Off.' + (f' {file} is another hook.' if file.exists() else ''))
    elif git('config', '--get', 'core.hooksPath').stdout.strip():
        print('Installed, but core.hooksPath now points elsewhere, so Git does not run it.')
    elif not os.access(file, os.X_OK):
        print(f'Installed, but {file} is not executable, so Git does not run it.')
    else:
        print('On.' if file.read_text(encoding='utf-8') == launcher() else 'On, with another version or Python. Run install again to refresh it.')


def remove():
    file = hook_file()
    if not ours(file):
        sys.exit('This hook is not installed. Nothing was changed.')
    file.unlink()
    print(f'Removed {file}')


def main(argv):
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(130))
    if argv[:1] == ['verify'] and len(argv) in (2, 3):
        return 0 if verify(*argv[1:]) else 1
    if len(argv) != 1 or argv[0] not in ('install', 'status', 'remove'):
        sys.exit(__doc__)
    {'install': install, 'status': status, 'remove': remove}[argv[0]]()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
