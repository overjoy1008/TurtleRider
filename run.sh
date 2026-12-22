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
/usr/bin/python3 tools/dependencies.py "$@"
if [[ " $* " != *" --demo "* || " $* " != *" --record "* ]]; then
  if [[ -f /opt/ros/jazzy/setup.bash ]]; then source /opt/ros/jazzy/setup.bash; fi
  if [[ -f "$HOME/turtlebot3_ws/install/setup.bash" ]]; then source "$HOME/turtlebot3_ws/install/setup.bash"; fi
fi
if "$desktop"; then
  if [[ " $* " == *" --record "* ]] && ! command -v google-chrome >/dev/null && ! command -v chromium >/dev/null; then
    zenity --error --title=TurtleRider --text="Install Chrome or Chromium to record a tab."
    exit 2
  fi
  /usr/bin/python3 app.py "$@"
else
  exec /usr/bin/python3 app.py "$@"
fi
