# TurtleRider

TurtleBot3 Waffle Pi의 카메라 영상을 보며 주행하고, 지도를 만들고, 저장한 Marker로 돌아오는 실시간 주행 HUD입니다.

[첫 설치 및 실행](#첫-설치-및-실행) · [두 번째 실행부터](#두-번째-실행부터) · [Demo 조작법](docs/demo.md) · [로봇 연동하기](docs/robot.md) · [HUD 읽는 법](docs/hud.md) · [주행 녹화하기](#주행-녹화하기)

![TB3-52 실주행 중 카메라 영상과 속도계, 지도, LiDAR, IMU가 보이는 TurtleRider HUD](docs/tb3-52-drive.jpg)

*TB3-52 실주행 · BOLD 모드에서 전진 속도 24 cm/s, 출발점까지 1.6 m. 첫 주행은 SAFE로 시작하세요.*

## 첫 설치 및 실행

Ubuntu 24.04에서 아래 두 방법 중 하나를 선택하세요. 이미 설치했다면 [업데이트 방법](docs/update.md)을 확인하세요.

**Demo**는 ROS 2와 실물 로봇 없이 실행됩니다. 실물 주행 전에는 첫 화면 왼쪽 **System check**에서 PC와 로봇을 각각 점검하고 누락된 항목을 설치하세요. [자가진단 안내](docs/robot.md#pc-setup)

### Ubuntu 패키지(.deb)

**[TurtleRider.deb 다운로드](https://github.com/overjoy1008/TurtleRider/releases/latest/download/TurtleRider.deb)** · [화면별 안내와 Terminal 설치 방법](docs/ubuntu.md)

설치 후 **Super** 키를 누르고 `TurtleRider`를 검색해 실행하세요. 오른쪽 위 **Add to Desktop**을 누르면 바탕화면에 바로가기가 생깁니다.

### Git으로 설치

홈 폴더에서 Terminal을 여세요. Git이 없으면 먼저 `sudo apt update && sudo apt install git`을 실행하세요.

```bash
git clone https://github.com/overjoy1008/TurtleRider.git
cd TurtleRider
sudo apt update
sudo apt install python3-numpy python3-pil python3-yaml
bash run.sh --demo
```

TurtleRider가 자동으로 열립니다. 주행 중에는 Terminal을 열어 두세요. 바탕화면 아이콘도 만들려면 앱을 종료한 뒤 같은 폴더에서 `python3 tools/desktop.py --install`을 한 번 실행하세요.

설치 방법에 관계없이 첫 화면에서 **Demo → Drive**를 누르면 연습을 시작합니다. [사진으로 첫 주행 따라 하기](docs/demo.md)

## 두 번째 실행부터

**Ubuntu 패키지로 설치했다면** 바탕화면의 **TurtleRider**를 더블클릭하세요. 아이콘이 없으면 **Super → TurtleRider**로 실행하세요. 연습할 때는 **Demo**, 실물에 연결할 때는 **Robot**을 선택하세요.

**Git으로 받았다면** 새 Terminal에서 아래 두 가지 중 하나만 실행하세요. 첫 줄의 `cd`는 `run.sh`가 있는 폴더로 이동하는 명령입니다. 예를 들어 Documents에 받았다면 첫 줄을 `cd ~/Documents/TurtleRider`로 바꾸세요.

**Demo로 연습할 때**

```bash
cd ~/TurtleRider
bash run.sh --demo
```

**실물 로봇에 연결할 때**는 `--demo`를 빼세요. 처음이라면 [연결 준비](docs/robot.md)를 먼저 확인하세요. 저장된 번호가 있으면 해당 로봇에 재연결을 시도합니다.

```bash
cd ~/TurtleRider
bash run.sh
```

## Demo 조작법

연습장에서 **WASD**로 주행하고 **R**로 멈춰 보세요. [사진으로 보기 →](docs/demo.md)

## 로봇 연동하기

PC와 로봇을 같은 Wi-Fi에 연결하세요. **Robot** 탭에서 PC 점검이 끝나면 기기 번호를 입력하세요. [사진으로 보기 →](docs/robot.md)

**Drive** 시작에 실패하면 **System check**가 자동으로 열립니다. **This PC**와 **Robot**에서 누락 항목을 확인하고 필요한 쪽에 설치하세요. [문제 해결 →](docs/robot.md#문제-해결)

## HUD 읽는 법

원형 **LiDAR**의 빨간 점은 가까운 장애물이 있는 방향을 나타냅니다. [사진으로 보기 →](docs/hud.md)

## 주행 녹화하기

Chrome 또는 Chromium, FFmpeg(`libx264`), 여유 공간 1 GB 이상이 필요합니다. [녹화 환경 확인](docs/update.md#설치-확인) 후 실행 중인 TurtleRider를 종료하고 녹화 모드로 다시 여세요.

- **Ubuntu 패키지**는 앱 목록에서 **TurtleRider**를 우클릭한 뒤 **Record Demo** 또는 **Record Robot**을 선택하세요.
- **Git**은 Terminal에서 `cd ~/TurtleRider`로 이동하세요. FFmpeg가 없으면 `sudo apt install ffmpeg`를 한 번 실행하세요. Demo 녹화는 `bash run.sh --demo --record`, 실물 녹화는 `bash run.sh --record`로 시작합니다.

1. 실물 녹화라면 [로봇에 연결](docs/robot.md)하고 배터리 주행, 케이블 분리, 경로와 회전 공간, Controller 중립, 로봇팔 받침을 확인한 뒤 해당 항목을 체크하세요. 준비가 끝나면 **Drive**를 누르세요.
2. 정차한 상태에서 녹화 방식을 선택하고 화면 공유 창에서 **TurtleRider 탭만** 공유하세요. 녹화는 **SAFE**로 시작하며 소리는 녹음하지 않습니다.
   - **Drive only**는 직접 주행하는 장면을 녹화합니다. 지도에서 자동 주행을 시작하려면 먼저 녹화를 끝내세요.
   - **Guided recording**은 Home에서 40 cm 이상 떨어진 곳에 정차하면 **Dock A**를 저장합니다. 경로와 회전 공간이 비었을 때만 **Route clear · Go Home**을 누르세요. BOLD에서는 **Route clear · SAFE + Go Home**으로 표시됩니다. 복귀 중 **R**로 중단할 수 있습니다.
3. **F9** 또는 **Esc → Finish recording**을 누르세요. **MP4 saved**가 뜰 때까지 앱을 열어 두세요. 다시 찍으려면 **New recording**, 종료하려면 **Esc → Save and return → Exit**를 선택하세요.

**완성된 영상**은 `recordings/<take>/TurtleRider.mp4`에 저장됩니다. 같은 폴더에 원본 WebM 클립도 남습니다. 공유 전에는 카메라 영상에 개인 정보가 담겼는지 확인하세요.

- Ubuntu 패키지의 기본 폴더는 `~/.local/share/TurtleRider/`입니다. `XDG_DATA_HOME`을 설정했다면 `$XDG_DATA_HOME/TurtleRider/`입니다.
- Git의 기본 폴더는 `run.sh`가 있는 TurtleRider 폴더입니다.

지도와 Marker는 같은 기본 폴더의 `sessions/<date-ID>/` 안에 `map.pgm`, `map.yaml`, `markers.json`, `session.json`으로 저장됩니다.

<details>
<summary>녹화가 시작되지 않거나 MP4 저장이 중단된 경우</summary>

Controller와 키보드에서 손을 떼고 **Esc → Resume**을 누르세요. **STOP** 상태라면 정차 후 **Resume keyboard**를 선택하세요. 바퀴, LiDAR, 위치 정보가 갱신되는지 확인하세요.

내보내기가 중단됐다면 원본 WebM 클립을 같은 폴더에 보관하세요. 아래 명령의 `<take>`를 실제 녹화 폴더 이름으로 바꾸세요.

- Ubuntu 패키지에서 기본 경로를 사용한다면 `python3 /usr/share/turtlerider/recording.py ~/.local/share/TurtleRider/recordings/<take>`
- Git으로 받았다면 `cd ~/TurtleRider`로 이동한 뒤 `python3 recording.py recordings/<take>`

</details>

---

<details>
<summary>Offline tests</summary>

Git으로 받은 프로젝트에서 `python3-pytest`와 Node.js 18 이상을 준비한 뒤 로봇을 연결하지 않고 실행하세요.

```bash
cd ~/TurtleRider
python3 -m pytest -q tests
node tests/test_geometry.cjs
node tests/test_hud_delay.cjs
```

</details>

**Credits** · [Manipulator hardware 패키지](manipulator_hardware/)에는 [Apache License 2.0](manipulator_hardware/LICENSE)이 적용되는 ROBOTIS 소프트웨어의 TurtleRider 수정본이 포함됩니다. Michroma는 [SIL Open Font License](web/fonts/OFL.txt)로 배포됩니다.
