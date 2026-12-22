"""Offline checks. No package manager, robot or physical display is used here."""
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess

import pytest
from tools import dependencies, desktop
import engine


def test_standard_and_recording_entries(tmp_path):
    entry = desktop.desktop_entry()
    assert 'Exec=/usr/bin/turtlerider --desktop --demo\n' in entry
    assert 'Exec=/usr/bin/turtlerider --desktop --record\n' in entry
    assert 'Exec=/usr/bin/turtlerider --desktop --demo --record\n' in entry
    assert 'Terminal=false' in entry
    checkout = tmp_path/'My Robot 50% "A"'
    text = desktop.desktop_entry(checkout)
    assert '50%%' in text
    assert 'My Robot' in text
    assert str(checkout/'web/turtlerider.svg') in text


def test_shortcut_stays_in_the_chosen_home_and_preserves_other_launchers(tmp_path,monkeypatch):
    apps = tmp_path/'data'
    folder = tmp_path/'Desktop'
    monkeypatch.setenv('XDG_DATA_HOME',str(apps))
    monkeypatch.setattr(desktop,'desktop_dir',lambda:folder)
    monkeypatch.setattr(desktop.shutil,'which',lambda _:None)
    desktop.install()
    desktop.install()
    launcher = folder/desktop.ENTRY
    assert launcher.read_text()==(apps/'applications'/desktop.ENTRY).read_text()
    assert os.access(launcher,os.X_OK)
    launcher.write_text('Another launcher')
    with pytest.raises(FileExistsError):
        desktop.install()
    assert launcher.read_text()=='Another launcher'


def test_demo_skips_robot_and_recording_packages(monkeypatch,tmp_path):
    monkeypatch.setattr(dependencies,'ROOT',tmp_path)
    monkeypatch.setattr(dependencies.shutil,'which',lambda _:None)
    monkeypatch.setattr(dependencies.importlib.util,'find_spec',lambda _:True)
    assert dependencies.missing(['--demo'])==[]
    assert dependencies.missing(['--demo','--record'])==['ffmpeg']
    assert set(dependencies.missing([]))==set(dependencies.ROBOT.values())
    (tmp_path/'.tools').mkdir()
    binary=tmp_path/'.tools/ffmpeg'
    binary.touch(mode=0o755)
    assert dependencies.missing(['--demo','--record'])==[]


def test_apt_receives_only_missing_packages(monkeypatch):
    missing = iter([['python3-pil'],[]])
    calls=[]
    monkeypatch.setattr(dependencies,'missing',lambda opts:next(missing))
    monkeypatch.setattr(dependencies.sys,'stdin',SimpleNamespace(isatty=lambda:True))
    monkeypatch.setattr(subprocess,'call',lambda args:calls.append(args) or 0)
    dependencies.main(['--demo','--port','12345'])
    assert calls==[['/usr/bin/sudo','/usr/bin/apt-get','install','--no-remove','--no-upgrade','-y','python3-pil']]


def test_no_authentication_when_ready_and_cancel_before_pkexec(monkeypatch):
    monkeypatch.setattr(dependencies.sys,'stdin',SimpleNamespace(isatty=lambda:False))
    monkeypatch.setenv('DISPLAY',':123')
    monkeypatch.setattr(dependencies.shutil,'which',lambda name:'/usr/bin/'+name)
    calls=[]
    monkeypatch.setattr(subprocess,'call',lambda args:calls.append(args) or 1)
    monkeypatch.setattr(dependencies,'missing',lambda opts:[])
    dependencies.main(['--demo'])
    assert not calls
    monkeypatch.setattr(dependencies,'missing',lambda opts:['python3-yaml'])
    with pytest.raises(SystemExit) as exc:
        dependencies.main(['--demo'])
    assert exc.value.code==2 and len(calls)==1 and calls[0][0]=='zenity'


def test_per_user_state_does_not_write_to_the_install_directory(tmp_path,monkeypatch):
    directory=tmp_path/'user-data'
    directory.mkdir()
    monkeypatch.setattr(engine,'ROOT',tmp_path/'package')
    monkeypatch.setattr(engine,'interfaces',lambda:[])
    monkeypatch.setattr(engine.Engine,'loop',lambda self:None)
    client=engine.Engine(True,data_root=directory)
    try:
        assert client.kind=='demo' and not client.auto_connect
        assert client.sessions_root==directory/'sessions'
        client.configure_robot(7)
        assert (directory/'config.json').is_file()
        assert not engine.ROOT.exists()
    finally:
        client.close()
