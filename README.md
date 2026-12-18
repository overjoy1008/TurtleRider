# TurtleRider

Drive a TurtleBot3 Waffle Pi from its camera feed, build a map and send it back to saved places.

![TB3-52 driving at 24 cm/s with its live camera feed, map, LiDAR and orientation readings](docs/tb3-52-drive.jpg)

*Real run on TB3-52. The robot is moving at 24 cm/s, 1.6 m from Home. This run used BOLD. Choose SAFE for your first drive.*

**Try Demo first.** It runs on Ubuntu 24.04 without ROS, a robot or a network connection once the packages are installed.

## First drive

On GitHub, select **Code → Download ZIP**. Extract the archive and open Terminal in the folder that contains `run.sh`. Run the following commands.

```bash
sudo apt update
sudo apt install python3-numpy python3-pil python3-yaml
bash run.sh --demo
```

Chrome or Chromium opens automatically. If no window opens, visit [127.0.0.1:8768](http://127.0.0.1:8768) in a browser on this computer. Keep the terminal open. If your port is busy, use the address printed by the launcher.

1. Select **Drive**. The map starts at **Home**. Choose **SAFE** at the top left. **Tab** toggles the profile. Normal sessions start in **BOLD**, which has **no automatic obstacle braking**.
2. Hold **W** briefly, release it, then press **R** to stop. **S** reverses. **A / D** steer. Select **Keyboard** to reveal the on-screen pad.
3. Press **M**, name the position `Dock A` and select **Save marker**. Open the map. Select **↗** beside **Home** and watch the route. **R** cancels navigation.
4. With the wheels stopped, open **ARM → On**. Wait for the ready pose. Use **← / →** to rotate and **↑ / ↓** to adjust reach. Try **Grip**, **Open fully** or a slider.
5. Press **Esc → Save and return**. Look for `map.pgm`, `map.yaml`, `markers.json` and `session.json` under `sessions/<date-ID>/`. Choose **Exit** to close TurtleRider.

## Read the HUD

![Live TB3-52 front-left proximity warning at 25 cm and matching red LiDAR return](docs/tb3-52-lidar.jpg)

*On the same run, the red mark on the upper left of the LiDAR circle matches the front-left warning at 25 cm. The warning remains visible in BOLD, which does not brake automatically.*

| Display | What to look for |
| --- | --- |
| Center and L / R | Speed in cm/s, or °/s during a pivot. **MAX** pauses driving and opens speed limits. |
| LiDAR | Forward is up. Red marks returns within 35 cm of the base center. TB3-52 shows rear returns up to 30 cm in gray to avoid alerts from the arm. During a delay, the last scan dims for three seconds before clearing. Collision monitoring always uses live data. |
| CAM · SCAN · POSE | Camera fps or SIM, scan age and pose age. Missing camera frames trigger a retry every five seconds. **CAM** also retries manually. |
| ROLL · PITCH · YAW | Lower side, nose up/down and rotation relative to IMU zero. A dash means no current reading. |
| Stop | **R** on the keyboard. **RC 6** when a supported controller has control. |

## Connect a real robot

Use a [prepared ROS 2 Jazzy workstation and robot](docs/robot.md). Drive on a charged battery with no trailing cables. Join the same authorized Wi-Fi as the robot. Clear the route, support any arm and keep the controller idle. Install the three demo dependencies above first.

```bash
sudo apt install openssh-client dnsutils iputils-ping iproute2 network-manager zenity
bash run.sh
```

1. Enter the robot number, then select **Find IP & connect**. For example, `7` selects `tb3-07` on ROS domain `37`. Verify the SSH fingerprint with your team before accepting it.
2. Check the hostname, IP and **Verified** status. Wait for arm preparation if shown. Select **Drive** only when the area is safe. Select **SAFE** before moving.
3. To switch robots, return to the lobby, change the number and search again. The last selection reconnects on normal startup. TB3-52 alone uses its existing 180° arm calibration.

**Stop with R or RC 6.** Keep the arm physically supported before **Off**. A lost connection is never an Off request. Do not use Reboot or Shutdown to end a drive.

## Record a video

Install FFmpeg once with `sudo apt install ffmpeg`. Use a Chrome or Chromium tab. For an offline rehearsal run `bash run.sh --demo --record`. For a prepared real robot run `bash run.sh --record`.

1. Connect, complete the safety checks and select **Drive**. While stationary, click **Guided recording** or **Drive only**. Share **this TurtleRider tab**. Audio is off. Recording mode starts in SAFE.
2. **Drive only** captures the normal HUD continuously. It adds no prompts or automatic markers. Finish the take before starting navigation from the map. **Guided recording** saves **Dock A** after you move at least 40 cm from Home and stop. Check the route and turning space before selecting **Route clear · Go Home**. In BOLD, **Route clear · SAFE + Go Home** switches to SAFE for navigation.
3. Press **F9** or choose **Esc → Finish recording**. Wait for **MP4 saved**. Each take keeps its own WebM clips and `TurtleRider.mp4` in `recordings/<take>/`. Choose **New recording** for another take or **Esc → Save and return** to end the session.

[Robot setup, safety, troubleshooting and export recovery](docs/robot.md)


## Offline tests

Install `python3-pytest` and Node.js 18 or newer. From the project directory, run the following checks without a connected robot.

```bash
python3 -m pytest -q tests
node tests/test_geometry.cjs
node tests/test_hud_delay.cjs
```

## Credits

The [manipulation hardware package](manipulator_hardware/) includes TurtleRider adaptations of ROBOTIS software under the [Apache License 2.0](manipulator_hardware/LICENSE). Michroma is distributed under the [SIL Open Font License](web/fonts/OFL.txt).
