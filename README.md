# TurtleRider

TurtleBot3 Waffle Pi의 실시간 카메라 영상을 보며 주행하고, 지도를 만들고, 저장한 Marker로 돌아올 수 있는 주행 HUD입니다.

**[Ubuntu 24.04용 TurtleRider.deb 다운로드](https://github.com/overjoy1008/TurtleRider/releases/latest/download/TurtleRider.deb)** · [사진으로 보는 설치 방법](docs/ubuntu.md) · [두 번째 실행부터](#두-번째-실행부터)

![TB3-52 실주행 화면. 카메라 영상과 24cm/s 속도계, 지도, LiDAR, 차체 자세](docs/tb3-52-drive.jpg)

*TB3-52 실주행 중 Home에서 1.6m 떨어진 지점. 사진은 BOLD 주행 화면입니다. 첫 주행은 SAFE를 선택하세요.*

## Demo 첫 주행

**처음 한 번만 설치하세요.** Ubuntu 24.04에서 `TurtleRider.deb`를 열고 **App Center → Install**을 선택합니다. 필요한 Ubuntu 패키지는 함께 설치됩니다. 설치 후 **Super** 키를 누르고 `TurtleRider`를 검색해 실행하세요. Demo는 ROS 2나 실물 로봇 없이도 사용할 수 있습니다.

> 더블클릭했더니 `DEBIAN`, `usr` 폴더가 보이나요? 창을 닫고 설치 파일을 우클릭한 뒤 **Open With… → App Center → Open**을 선택하세요. [화면별 안내와 Terminal 설치 방법](docs/ubuntu.md)

<details>
<summary>Git으로 처음 설치하는 경우</summary>

`.deb`로 설치했다면 이 단계는 건너뛰세요. Git이 없으면 먼저 `sudo apt update && sudo apt install git`을 실행합니다.

```bash
cd ~
git clone https://github.com/overjoy1008/TurtleRider.git
cd TurtleRider
bash run.sh --demo
```

첫 실행 시 빠진 패키지만 확인해 Ubuntu에 설치를 요청합니다. Terminal에서 실행한 경우 주행 중에는 창을 열어 두세요. Git으로 받은 폴더에서도 `python3 tools/desktop.py --install`을 한 번 실행하면 바탕화면과 앱 목록에 아이콘이 생깁니다.

</details>

1. **Demo → Drive**를 누르고 왼쪽 위에서 **SAFE**를 선택하세요. **Tab**으로 모드를 바꿀 수 있습니다. 일반 주행의 기본값인 **BOLD**에서는 장애물 앞에서 자동으로 멈추지 않습니다.
2. **W / S**로 전진·후진, **A / D**로 좌우 회전, **R**로 급정지합니다. **Keyboard**를 누르면 화면에 조작 패드가 열립니다.
3. 정차 후 **M → Dock A 입력 → Save marker**로 위치를 저장합니다. 오른쪽 위 지도를 열고 **Home** 옆 **↗**를 누르면 출발점으로 돌아갑니다. **R**로 자동 주행을 취소할 수 있습니다.
4. 바퀴가 멈춘 상태에서 **ARM → On**을 누르고 준비가 끝날 때까지 기다리세요. **← / →**는 회전, **↑ / ↓**는 앞뒤 조정입니다. **Grip**으로 집게를 닫고 **Open fully**로 엽니다.
5. **Esc → Save and return**으로 지도와 Marker를 저장하고 첫 화면으로 돌아갑니다. **Exit**로 앱을 종료합니다.

### 두 번째 실행부터

**바탕화면의 TurtleRider 아이콘을 더블클릭**하세요. 아이콘이 없다면 앱 목록에서 TurtleRider를 열고 창 오른쪽 위 **Add to Desktop**을 한 번 누르세요. 매번 설치하거나 `git clone`을 반복할 필요가 없습니다.

앱은 **Demo** 탭에서 시작합니다. 연습은 **Drive**, 실물 연결은 **Robot** 탭을 선택하세요. 아이콘을 열기만 해서는 저장된 로봇에 연결되지 않습니다.

Terminal에서 실행할 때는 **실물 로봇에 연결하려면 `--demo`를 빼세요.** Git으로 설치했다면 새 Terminal에서 먼저 `cd ~/TurtleRider`를 실행하세요. 다른 위치에 받았다면 `run.sh`가 있는 폴더로 이동합니다.

| 실행 모드 | Ubuntu 패키지 설치 | Git 설치 |
| --- | --- | --- |
| Demo | `turtlerider --demo` | `bash run.sh --demo` |
| Robot | `turtlerider` | `bash run.sh` |
| Demo 녹화 | `turtlerider --demo --record` | `bash run.sh --demo --record` |
| Robot 녹화 | `turtlerider --record` | `bash run.sh --record` |

다른 명령으로 다시 실행할 때는 **Esc → Save and return → Exit**로 기존 창을 먼저 닫으세요. Terminal에서 일반 Robot 모드로 실행하면 마지막으로 선택한 로봇에 재연결을 시도합니다.

## 로봇 연동하기

실물 주행에는 [PC와 로봇의 ROS 2 Jazzy 환경](docs/robot.md)을 별도로 준비하세요. Ubuntu 패키지 자동 설치 범위에 ROS 2와 로봇의 설정은 포함되지 않습니다. PC와 로봇을 같은 Wi-Fi에 연결하고, 충전한 배터리를 사용하세요. 케이블을 분리하고 주행·회전 공간, 로봇팔 받침, Controller 중립 상태를 확인하세요.

1. **Robot** 탭에서 **Robot number**에 기기 번호를 입력하고 **Find IP & connect**를 누릅니다. 예를 들어 `7`은 `tb3-07`, ROS Domain ID는 `37`입니다. 첫 연결 시 SSH fingerprint를 팀과 대조한 뒤 승인하세요.
2. Hostname과 IP가 해당 로봇과 일치하고 **SSH connection**에 **Verified**가 표시되는지 확인합니다. **Preparing arm control…** 문구가 뜨면 완료될 때까지 기다리세요.
3. 주변이 비어 있을 때 **Drive**를 누르고 이동 전 **SAFE**를 선택하세요. 다른 로봇으로 바꾸려면 첫 화면에서 **Disconnect and change robot**을 누르고 새 번호로 검색하세요. 180° Arm 보정은 TB3-52에만 적용됩니다.

**급정지는 Keyboard의 R 또는 Controller의 RC 6입니다.** 로봇팔을 **Off**로 전환하기 전에 단단한 받침으로 지지하세요. 연결이 끊겨도 자동으로 Off가 되지 않습니다. 주행 종료에는 **Save and return**과 **Exit**를 사용하세요. **Reboot**와 **Shutdown**은 로봇 전원 제어 버튼입니다.

## HUD 읽는 법

![TB3-52 왼쪽 앞 25cm 경고와 원형 LiDAR의 빨간 점](docs/tb3-52-lidar.jpg)

*왼쪽 아래 LiDAR의 빨간 점과 왼쪽 경고창의 25cm는 같은 장애물을 가리킵니다. BOLD에서도 경고는 표시되지만 자동 제동은 작동하지 않습니다.*

| 표시 | 의미 |
| --- | --- |
| 중앙 속도계 · L / R | 직진 속도는 cm/s, 제자리 회전은 °/s로 표시합니다. **MAX**를 누르면 주행을 일시 정지하고 Speed limits를 엽니다. |
| LiDAR | 위쪽이 정면입니다. 차체 중심에서 35cm 이내의 점은 빨간색입니다. TB3-52는 접힌 로봇팔 때문에 정후방 30cm 이내의 점을 회색으로 표시하고 경고에서 제외하므로 후진 전에 뒤를 직접 확인하세요. 수신 지연 시 마지막 점은 3초간 흐리게 남았다가 사라집니다. 충돌 감시에는 실시간 데이터만 사용합니다. |
| CAM · SCAN · POSE | Camera FPS 또는 SIM, LiDAR와 위치 정보의 경과 시간입니다. 영상이 끊기면 5초마다 재연결을 시도합니다. **CAM**으로 직접 재시도할 수도 있습니다. |
| ROLL · PITCH · YAW | 좌우 기울기, 앞부분의 들림·숙임, IMU 기준 방향에서 회전한 각도입니다. `—`는 현재 측정값이 없다는 뜻입니다. |
| STOP | Keyboard로 조종 중이면 **R**, 지원되는 Controller에 제어권이 있으면 **RC 6**이 표시됩니다. |

## 주행 녹화

녹화에는 Chrome 또는 Chromium과 FFmpeg가 필요합니다. 앱 목록의 TurtleRider 아이콘을 우클릭해 **Record Demo** 또는 **Record Robot**을 선택하세요. Terminal에서는 [실행 표](#두-번째-실행부터)에서 `--record`가 붙은 명령을 선택하세요. 녹화 모드는 **SAFE**로 시작합니다.

1. **Drive**를 누르고 정차한 상태에서 **Guided recording** 또는 **Drive only**를 선택합니다. 화면 공유 창에서 **TurtleRider 탭만** 공유하세요. 오디오는 녹음하지 않습니다.
2. **Drive only**는 안내와 자동 Marker 없이 주행 화면을 녹화합니다. 지도에서 자동 주행을 시작하려면 먼저 녹화를 끝내세요. **Guided recording**은 Home에서 40cm 이상 이동 후 정차하면 **Dock A**를 저장합니다. 복귀 경로와 회전 공간이 비어 있을 때만 **Route clear · Go Home**을 선택하세요. BOLD에서는 **Route clear · SAFE + Go Home**으로 전환합니다.
3. **F9** 또는 **Esc → Finish recording**으로 종료하고 **MP4 saved**를 확인하세요. **New recording**으로 다시 녹화하거나 **Esc → Save and return**으로 주행을 마칠 수 있습니다.

저장 위치는 Ubuntu 패키지 설치 시 `~/.local/share/TurtleRider/`, Git 설치 시 프로젝트 폴더입니다. `XDG_DATA_HOME`을 지정했다면 패키지의 저장 위치는 `$XDG_DATA_HOME/TurtleRider/`입니다.

- `sessions/<date-ID>/`에 `map.pgm`, `map.yaml`, `markers.json`, `session.json`을 저장합니다.
- `recordings/<take>/`에 원본 WebM 클립과 최종 `TurtleRider.mp4`를 저장합니다.

[Robot 설정, 안전 수칙, 문제 해결과 녹화 복구](docs/robot.md)

## Offline tests

Git으로 받은 프로젝트에서 `python3-pytest`와 Node.js 18 이상을 준비한 뒤 로봇을 연결하지 않고 실행하세요.

```bash
python3 -m pytest -q tests
node tests/test_geometry.cjs
node tests/test_hud_delay.cjs
```

## Credits

[Manipulator hardware 패키지](manipulator_hardware/)에는 [Apache License 2.0](manipulator_hardware/LICENSE)이 적용되는 ROBOTIS 소프트웨어의 TurtleRider 수정본이 포함됩니다. Michroma는 [SIL Open Font License](web/fonts/OFL.txt)로 배포됩니다.
