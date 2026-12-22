"""Ubuntu application entry, per-user shortcut and native WebKit window."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ENTRY = 'TurtleRider.desktop'
ICON = ROOT/'web/turtlerider.svg'


def desktop_entry(root=None):
    if root is None:
        command, icon = '/usr/bin/turtlerider', 'turtlerider'
    else:
        # Exec uses Desktop Entry quoting, then percent field expansion. No shell.
        path = str(root/'run.sh')
        if any(c in path for c in '\r\n'):
            raise ValueError('Choose a single-line folder name.')
        quoted = ''.join(('\\' + c) if c in '\\"$`' else c for c in path)
        quoted = quoted.replace('\\', '\\\\').replace('%', '%%')
        command = f'/bin/bash "{quoted}"'
        icon = str(root/'web/turtlerider.svg').replace('\\', '\\\\')
    return f"""[Desktop Entry]
Type=Application
Name=TurtleRider
Comment=Drive a TurtleBot3 or practice in Demo
Exec={command} --desktop --demo
Icon={icon}
Terminal=false
StartupWMClass=TurtleRider
Categories=Education;
Keywords=TurtleBot;ROS;Robot;LiDAR;
Actions=RecordDemo;RecordRobot;
X-TurtleRider-Launcher=true

[Desktop Action RecordDemo]
Name=Record Demo
Exec={command} --desktop --demo --record

[Desktop Action RecordRobot]
Name=Record Robot
Exec={command} --desktop --record
"""


def desktop_dir():
    if shutil.which('xdg-user-dir'):
        path = subprocess.check_output(['xdg-user-dir','DESKTOP'], text=True).strip()
        if path and Path(path).is_absolute():
            return Path(path)
    return Path.home()/'Desktop'


def write_entry(path, text, desktop=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or (path.exists() and 'X-TurtleRider-Launcher=true' not in path.read_text()):
        raise FileExistsError(f'An unrelated file already exists: {path}')
    path.write_text(text)
    path.chmod(0o755 if desktop else 0o644)
    if desktop and shutil.which('gio'):
        trusted = subprocess.run(['gio','set',str(path),'metadata::trusted','true'],
                                 stderr=subprocess.DEVNULL)
        if trusted.returncode:
            print('Right-click the shortcut and select Allow Launching.')
    return path


def shortcut(entry):
    folder = desktop_dir()
    if folder == Path.home():
        raise ValueError('Desktop icons are disabled. Use Show Apps instead.')
    return write_entry(folder/ENTRY, entry, desktop=True)


def install():
    data = Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')
    text = desktop_entry(ROOT)
    print(write_entry(data/'applications'/ENTRY, text))
    if desktop_dir() != Path.home():
        print(shortcut(text))


def window(url):
    import gi
    gi.require_version('Gtk','3.0')
    gi.require_version('WebKit2','4.1')
    from gi.repository import GLib, Gtk, WebKit2

    GLib.set_prgname('TurtleRider')
    GLib.set_application_name('TurtleRider')
    win = Gtk.Window(title='TurtleRider')
    win.set_icon_from_file(str(ICON))
    win.set_default_size(1280,720)
    win.connect('destroy', Gtk.main_quit)
    bar = Gtk.HeaderBar(title='TurtleRider', show_close_button=True)
    win.set_titlebar(bar)
    if desktop_dir() != Path.home() and not (desktop_dir()/ENTRY).exists():
        add = Gtk.Button(label='Add to Desktop')
        def add_icon(button):
            try:
                entry = desktop_entry(None if ROOT == Path('/usr/share/turtlerider') else ROOT)
                shortcut(entry)
                button.hide()
            except (OSError, ValueError) as error:
                dialog = Gtk.MessageDialog(transient_for=win, modal=True, message_type=Gtk.MessageType.ERROR,
                                           buttons=Gtk.ButtonsType.CLOSE, text=str(error))
                dialog.run()
                dialog.destroy()
        add.connect('clicked', add_icon)
        bar.pack_end(add)
    view = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
    view.connect('context-menu', lambda *_: True)
    def external_guide(view, decision, kind):
        if kind != WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION:
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        decision.ignore()
        if uri == 'https://github.com/overjoy1008/TurtleRider/blob/main/docs/robot.md#pc-setup':
            Gtk.show_uri_on_window(win, uri, Gtk.get_current_event_time())
        return True
    view.connect('decide-policy', external_guide)
    win.add(view)
    win.show_all()
    view.grab_focus()
    view.load_uri(url)
    Gtk.main()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--install', action='store_true', help='Add this checkout to Show Apps and Desktop')
    modes.add_argument('--window', metavar='URL', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.install:
        install()
    else:
        window(args.window)
