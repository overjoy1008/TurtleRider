#!/usr/bin/env bash
set -eo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if ! /usr/bin/python3 -c 'import numpy, PIL.Image, yaml' 2>/dev/null; then
  printf '%s\n' 'Install the Python packages first, then rerun this command.' \
    'sudo apt install python3-numpy python3-pil python3-yaml' >&2
  exit 1
fi
if [[ " $* " == *" --demo "* && " $* " == *" --record "* ]]; then
  exec /usr/bin/python3 app.py "$@"
fi
if [[ -f /opt/ros/jazzy/setup.bash ]]; then source /opt/ros/jazzy/setup.bash; fi
if [[ -f "$HOME/turtlebot3_ws/install/setup.bash" ]]; then source "$HOME/turtlebot3_ws/install/setup.bash"; fi
exec /usr/bin/python3 app.py "$@"
