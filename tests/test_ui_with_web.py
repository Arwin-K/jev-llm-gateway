"""`make ui` wrapper: starts the local SearXNG before the chat and removes it afterwards.

Runs the real script with stand-in `docker`, `curl` and chat commands on PATH; nothing touches Docker."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ('ui_with_web.sh', 'searxng_secret.sh', 'searxng_wait.sh')

DOCKER = """#!/bin/sh
echo "docker $*" >> "$STATE/log"
case "$1" in
  info) [ -f "$STATE/docker_down" ] && exit 1; exit 0 ;;
  compose)
    case "$*" in
      *" up "*|*" up") [ -f "$STATE/up_fails" ] && exit 1; touch "$STATE/up"; exit 0 ;;
      *" down"*) rm -f "$STATE/up"; exit 0 ;;
    esac ;;
esac
"""
CURL = """#!/bin/sh
echo "curl $*" >> "$STATE/log"
[ -f "$STATE/up" ]
"""


def run(tmp_path, ui='exit 0', web='auto', flags=()):
    work, state, bin_dir = tmp_path / 'work', tmp_path / 'state', tmp_path / 'bin'
    for d in (work / 'scripts', work / 'deploy' / 'searxng', state, bin_dir):
        d.mkdir(parents=True, exist_ok=True)
    for name in SCRIPTS:
        shutil.copy(ROOT / 'scripts' / name, work / 'scripts' / name)
    for name, body in (('docker', DOCKER), ('curl', CURL)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    for flag in flags:
        (state / flag).touch()
    (state / 'log').touch()
    chat = bin_dir / 'fake-chat'
    chat.write_text(f'#!/bin/sh\necho chat >> "$STATE/log"\n{ui}\n')
    chat.chmod(0o755)
    env = dict(os.environ, PATH=f'{bin_dir}:{os.environ["PATH"]}', STATE=str(state), LAYA_GATEWAY_WEB=web,
               LAYA_UI_COMMAND=str(chat))
    done = subprocess.run(['sh', 'scripts/ui_with_web.sh'], cwd=work, env=env, capture_output=True, text=True,
                          timeout=30)
    calls = [line for line in (state / 'log').read_text().splitlines() if not line.startswith('curl')]
    return done, calls, state


def test_starts_searxng_before_the_chat_and_removes_it_after(tmp_path):
    done, calls, state = run(tmp_path, ui='exit 3')
    assert done.returncode == 3  # the chat's own exit status is kept
    assert calls[0] == 'docker info'
    assert calls[1].endswith('up -d') and calls[2] == 'chat' and calls[3].endswith('down')
    assert not (state / 'up').exists()
    assert 'SearXNG ready' in done.stderr and 'Stopping SearXNG' in done.stderr
    secret = (tmp_path / 'work' / 'deploy' / 'searxng' / 'searxng.env')
    assert secret.read_text().startswith('SEARXNG_SECRET=') and oct(secret.stat().st_mode)[-3:] == '600'


def test_container_is_removed_when_the_chat_is_killed(tmp_path):
    done, calls, state = run(tmp_path, ui='kill -TERM $PPID; sleep 1')
    assert done.returncode == 143
    assert calls[-1].endswith('down') and not (state / 'up').exists()


@pytest.mark.parametrize('web, flags, message', [
    ('off', (), ''),
    ('auto', ('up',), 'already running'),
    ('auto', ('docker_down',), 'Docker is not running'),
])
def test_leaves_docker_alone_when_web_is_off_running_or_unavailable(tmp_path, web, flags, message):
    done, calls, state = run(tmp_path, web=web, flags=flags)
    assert done.returncode == 0 and 'chat' in calls
    assert not any(' up ' in c + ' ' or c.endswith('down') for c in calls)
    assert message in done.stderr
    if 'up' in flags:
        assert (state / 'up').exists()  # someone else's instance keeps running


def test_chat_still_opens_when_searxng_fails_to_start(tmp_path):
    done, calls, state = run(tmp_path, flags=('up_fails',))
    assert done.returncode == 0 and 'chat' in calls
    assert 'continuing without web access' in done.stderr
    assert calls[-1].endswith('down')  # any partial container is cleaned up
