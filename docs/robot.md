# Robot setup and troubleshooting

[Back to the first drive](../README.md)

## Before connecting

- Use Ubuntu 24.04 with ROS 2 Jazzy, Fast DDS, Cartographer ROS, Nav2, and the TurtleBot3 Cartographer and navigation packages. The launcher sources `/opt/ros/jazzy/setup.bash` and `~/turtlebot3_ws/install/setup.bash` when available. Demo only needs the three Python packages in the README.
- The robot needs SSH, its matching course account, ROS 2 Jazzy and a built `~/turtlebot3_ws`. The current launch targets Waffle Pi with LDS-03. A compressed JPEG camera feed is optional. The launcher uses the camera overlay in `~/tb3_camera_ws` when present.
- Work on a team-approved Wi-Fi network. Have the robot's SSH fingerprint and password available privately. Do not share password files, personal settings or session logs in a team bundle.
- Drive on a charged robot battery with no trailing cables. Check the floor, turning space and emergency stop. For an arm, confirm rigid support above the LiDAR and a clear motion envelope. Keep hands and objects away from the gripper.

To check the workstation without moving a robot, run the following in Terminal.

```bash
source /opt/ros/jazzy/setup.bash
if [ -f ~/turtlebot3_ws/install/setup.bash ]; then source ~/turtlebot3_ws/install/setup.bash; fi
for pkg in cartographer_ros nav2_bringup turtlebot3_cartographer turtlebot3_navigation2; do
  ros2 pkg prefix "$pkg"
done
```

Each command should print an installation directory. Ask your team for the matching workspace if a package is missing. Close competing mapping, Nav2 or drive sessions on the same domain before Drive.

## Number, IP and login

Numbers 1–202 map to `tb3-NN` and ROS domain `30 + N`. TurtleRider uses the course discovery script, or the [bundled copy](../tools/find_robot.sh), then verifies the SSH hostname. It never falls back to another robot's IP. Discovery may take longer than five seconds. A running attempt finishes before the next starts. **Disconnect** stops retries.

| Symptom | Next step |
| --- | --- |
| No IP | Check the number, Wi-Fi and robot startup. From the project folder, try `bash tools/find_robot.sh tb3-07` with your own hostname on the authorized network. |
| Host key changed | Stop and confirm the identity with the team. Do not bypass host verification. |
| No window opens | Check that Chrome or Chromium is installed. Run the launcher from a graphical desktop and check the terminal for startup errors. |
| Drive still preparing | Wait for bringup and the initial map. A first arm build may take several minutes. Do not repeatedly restart the board. |
| No camera | Check `/camera/image_raw/compressed`. Only the camera retries. A slow attempt finishes before another starts. |
| Missing data or delayed scan | Stop. The last scan dims during a brief gap. After three continuous seconds the HUD clears it and shows a warning. Check the ROS domain, transforms and clock sync on both machines. Never use BOLD to bypass a fault. |
| Recording won't start | Use Chrome or Chromium and the tab running TurtleRider. Release the controller, select **Esc → Resume** and wait for fresh pose, scan and wheel feedback. Manual recording supports SAFE and BOLD. Check FFmpeg and at least 1 GB of free space. |
| Export interrupted | Keep every WebM file together. Run `python3 recording.py recordings/<take>` using the actual folder name. |

## Controls and safety

**SAFE** and navigation use sensor checks, velocity smoothing and collision monitoring. **BOLD** sends manual commands without automatic obstacle braking. Release the keys to decelerate. Press **R** to stop or **Esc** to pause. A manual driving key cancels the current navigation goal. Home and markers are poses on the current map. A new drive starts a new map.

The RC7 controller uses **6** for emergency stop, **5 + arrows** for arm adjustment, **3** for the gripper and **4** for arm On/Off. **1** switches remote profiles when stopped. Release the controller and wait for a full stop before requesting keyboard control. Verify the installed controller version before relying on these mappings.

**TB3-52** has a 180° clockwise joint-one correction already applied in firmware. The base slider reports angles relative to that zero. Other numbers keep their device defaults. A stock base without compatible arm feedback has no arm controls. Never copy the supported pose or firmware from 52 to another robot. The TB3-52 LiDAR mount also has its own provisional -5 mm offset.

An arm can finish an accepted one-shot command even if Wi-Fi drops. **R** or **Esc** requests a hold. The gripper estimates contact from stalled motion. It cannot identify an object. Confirm rigid support and clearance before requesting **Off**. TB3-52 moves to its supported pose before a four-second release. Power loss or hardware protection can interrupt that sequence.

Saving or returning to the lobby leaves arm torque held. **Reboot** and **Shutdown** are separate operating-system actions requiring authorization and physical support. No firmware upload is part of a first drive.

## Recording workflow

Only the shared app tab is recorded. Select the matching tab in the browser prompt. The camera scene may contain private material, so review the MP4 before sharing.

Choose **Drive only** for a continuous manual run with the normal HUD. While recording, map navigation is unavailable. Finish the take before navigating from the map. Choose **Guided recording** to include a supervised return to Home. Long stationary waits can pause a guided take. An input resumes capture.

The guide never drives forward or issues arm movements for you. It saves the outbound pose after a full stop. You may film manual driving in BOLD without automatic braking. **Route clear · SAFE + Go Home** switches to SAFE before requesting navigation. In SAFE the button reads **Route clear · Go Home**. Supervise the entire trip. **R** cancels the goal. If canceled, navigation needs a new user action. If you cannot confirm clearance, use **F9** to finish early.

Use **F9** or **Esc → Finish recording** to save. The export combines the available chapters in order and preserves the original WebM files. It writes a silent 1920 × 1080 H.264 video at 30 fps. Keep the app open until the export finishes. Choose **New recording** for another take. If the controller shows STOP, release all controls and choose **Resume keyboard**. Use **Esc → Save and return**, then **Exit**, when you are done.
