#!/usr/bin/env python3
"""Read the local robot password into OpenSSH's askpass pipe."""
import html
import os
from pathlib import Path
import subprocess
import sys
prompt=sys.argv[1] if len(sys.argv)>1 else 'SSH authentication'
if any(word in prompt.lower() for word in ('yes/no','authenticity','fingerprint')):
    result=subprocess.run(['zenity','--question','--title=TurtleRider · Verify SSH host','--width=560',
                           '--text='+html.escape(prompt),'--ok-label=Verify and connect','--cancel-label=Cancel'])
    if result.returncode==0:print('yes')
    raise SystemExit(result.returncode)
# The original local password belongs to TB3-52. Prompt for other robots.
host=os.environ.get('TURTLERIDER_HOST','')
password_file=Path(__file__).resolve().parent/'.ssh-password'
if host=='tb3-52' and 'password' in prompt.lower() and password_file.is_file():
    print(password_file.read_text().rstrip('\r\n'))
    raise SystemExit(0)
result=subprocess.run(['zenity','--password','--title=TurtleRider · Robot SSH password'],capture_output=True,text=True)
if result.returncode==0:print(result.stdout.strip())
raise SystemExit(result.returncode)
