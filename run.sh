#!/usr/bin/env bash
set -eo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

desktop=false
# Prefer the native window on a stock Ubuntu desktop with no Chrome installed.
if [[ " $* " != *" --record "* && " $* " != *" --no-browser "* && " $* " != *" --desktop "* &&
      -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] &&
   ! command -v google-chrome >/dev/null && ! command -v chromium >/dev/null; then
  export TURTLERIDER_NATIVE=1
fi
if [[ " $* " == *" --desktop "* ]]; then
  desktop=true
  # Keep errors visible when started from the application menu without a terminal.
  trap 'rc=$?; if (( rc != 0 && rc != 2 )); then zenity --error --title=TurtleRider --text="TurtleRider could not start. Close any other TurtleRider window and check the required packages." || true; fi' EXIT
fi
if [[ " $* " != *" --check "* ]]; then
  /usr/bin/python3 tools/dependencies.py "$@"
fi
if [[ " $* " != *" --demo "* || " $* " != *" --record "* ]]; then
  if [[ -f /opt/ros/jazzy/setup.bash ]]; then source /opt/ros/jazzy/setup.bash || echo "Check the ROS 2 Jazzy environment." >&2; fi
  if [[ -f "$HOME/turtlebot3_ws/install/setup.bash" ]]; then source "$HOME/turtlebot3_ws/install/setup.bash" || echo "Check the TurtleBot3 workspace." >&2; fi
fi
if [[ " $* " == *" --check "* ]]; then
  exec /usr/bin/python3 -m tools.robot_setup "$@"
fi
if [[ " $* " == *" --record "* && " $* " != *" --no-browser "* ]]; then
  problem=$(/usr/bin/python3 -c 'from tools.dependencies import recording_problem; print(recording_problem())')
  if [[ -n "$problem" ]]; then
    echo "$problem" >&2
    if "$desktop"; then zenity --error --title=TurtleRider --text="$problem"; fi
    exit 2
  fi
fi
if "$desktop"; then
  /usr/bin/python3 app.py "$@"
else
  exec /usr/bin/python3 app.py "$@"
fi
