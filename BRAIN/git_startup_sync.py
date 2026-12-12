"""Observe the review branch and apply only an explicitly reviewed SHA."""
import logging
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BRANCH = 'review/moac-integracao-cotidiana'
REMOTE_REF = 'refs/remotes/origin/' + BRANCH
ORIGIN = 'https://github.com/allyfranch84-blip/BRAINNET'
LOG = logging.getLogger('BRAINNET.Git')


def inspect_update(*, reviewed_sha=None, restore_startup_document=False,
                   startup_deadline=None, offline_fallback=False):
    env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'never'}

    def git(*args):
        result = subprocess.run(['git', '-C', str(ROOT), *args], env=env,
                                capture_output=True, text=True, check=True, timeout=12)
        return result.stdout.strip()

    try:
        branch = git('branch', '--show-current')
        local = git('rev-parse', 'HEAD')
        if git('remote', 'get-url', 'origin').removesuffix('.git') != ORIGIN:
            return {'status':'UNEXPECTED_ORIGIN','branch':branch,'local':local}
        # Network fetch is the only operation eligible for offline fallback.
        # Never treat a bad local checkout as a connectivity failure.
        try:
            timeout=12.0
            if startup_deadline is not None:
                timeout=min(24.0,startup_deadline-time.monotonic())
                if timeout<=0:raise subprocess.TimeoutExpired('git fetch',0)
            # No PIPE on the network child: Windows descendants may retain
            # pipe handles after timeout. Fetch cannot merge the worktree.
            with tempfile.TemporaryFile() as output:
                subprocess.run(['git','-C',str(ROOT),'fetch','--no-tags','origin',
                                f'refs/heads/{BRANCH}:{REMOTE_REF}'],env=env,
                               stdin=subprocess.DEVNULL,stdout=output,stderr=output,
                               check=True,timeout=timeout)
        except (OSError,subprocess.SubprocessError) as exc:
            if not offline_fallback:raise
            # Revalidate local identity/cleanliness, ignore cached remote ref.
            same=(git('branch','--show-current')==branch==BRANCH and
                  git('rev-parse','HEAD')==local and
                  git('remote','get-url','origin').removesuffix('.git')==ORIGIN)
            dirty=bool(git('status','--porcelain'))
            if same and not dirty and re.fullmatch('[a-f0-9]{40}',local):
                return dict(status='OFFLINE_LOCAL_READY',branch=branch,local=local,
                            remote=None,dirty=False,ahead=None,behind=None,
                            remote_verified=False,reason=type(exc).__name__)
            return dict(status='LOCAL_START_PRECONDITION_FAILED',branch=branch,
                        local=local,dirty=dirty,remote_verified=False)
        remote = git('rev-parse',REMOTE_REF)
        ahead,behind = map(int,git('rev-list','--left-right','--count',f'HEAD...{REMOTE_REF}').split())
        status = 'DIVERGED' if ahead and behind else 'UPDATE_AVAILABLE' if behind else 'CURRENT_OR_AHEAD'
        # Startup may discard only unstaged edits to this documented exception.
        # Never touch the index, another branch, or the periodic read-only observer.
        if restore_startup_document and branch == BRANCH and ahead == 0:
            document = 'leia antes.md'
            if (not git('diff', '--cached', '--name-only', '--', document)
                    and git('diff', '--name-only', '--', document)):
                git('restore', '--', document)
                LOG.info('[GIT_SYNC] Restored startup document: %s', document)
        dirty = bool(git('status', '--porcelain'))
        if (branch == BRANCH and not dirty and behind and not ahead and reviewed_sha == remote
                and re.fullmatch('[a-f0-9]{40}',reviewed_sha or '')):
            git('merge','--ff-only',remote)
            local,status = git('rev-parse','HEAD'),'UPDATED'
        result = dict(status=status,branch=branch,local=local,remote=remote,dirty=dirty,ahead=ahead,behind=behind)
        if dirty:
            result['reason'] = 'LOCAL_CHANGES_BLOCK_UPDATE' if behind else 'LOCAL_CHANGES_BLOCK_START'
            result['hint'] = 'Revise git status --short e preserve as mudanças locais antes de sincronizar.'
        return result
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return dict(status='CHECK_UNAVAILABLE',reason=type(exc).__name__)


def start_worker():
    stop = threading.Event()
    try:
        interval = max(60,int(os.getenv('BRAINNET_GIT_INTERVAL','60')))
    except ValueError:
        interval = 60

    def run():
        last = None
        while not stop.wait(interval):
            state = inspect_update()
            if state != last:
                LOG.info('[GIT_SYNC] %s',state)
                last = state

    threading.Thread(target=run,name='brainnet-git-observer',daemon=True).start()
    return stop


if __name__ == '__main__':
    print('[GIT_SYNC]',inspect_update(reviewed_sha=os.getenv('BRAINNET_REVIEWED_GIT_SHA')))
