# 로봇 연동하기

[README](../README.md) · [Demo 조작법](demo.md) · [HUD 읽는 법](hud.md) · [문제 해결](#문제-해결)

로봇의 **기기 번호**만 입력하면 TurtleRider가 같은 네트워크에서 IP를 찾고 SSH로 로봇 이름을 확인합니다. 아래 예시의 기기는 **TB3-52**입니다. 다른 기기를 사용한다면 해당 번호를 입력하세요.

## 1. PC와 로봇 준비

- PC와 로봇을 팀에서 사용하는 **같은 Wi-Fi**에 연결하세요. Ubuntu 패키지 설치와 별도로 양쪽에 **ROS 2 Jazzy**와 TurtleBot3 환경을 준비하세요.
- 충전한 배터리로 전원을 공급하고 주행에 걸리는 케이블을 분리하세요. 주행 경로와 회전 공간을 비우고 Controller를 중립에 두세요.
- 로봇팔이 있다면 팔이 LiDAR 위로 떨어지지 않도록 단단한 받침으로 지지하고, 팔과 집게 주변에서 손과 물건을 치우세요.

<img src="guide/tb3-manipulator-mounted.jpg" width="420" alt="TurtleBot3 위에 장착된 원통형 LiDAR와 접힌 로봇팔, 집게의 위치">

<details>
<summary>처음 연결한다면 · ROS 2 환경 확인</summary>

PC에는 Ubuntu 24.04, ROS 2 Jazzy, Fast DDS, Cartographer ROS, Nav2와 TurtleBot3용 Cartographer 및 Navigation 패키지가 필요합니다. PC의 Terminal에서 아래 명령을 실행하면 로봇을 움직이지 않고 설치 상태를 확인할 수 있습니다.

```bash
source /opt/ros/jazzy/setup.bash
if [ -f ~/turtlebot3_ws/install/setup.bash ]; then source ~/turtlebot3_ws/install/setup.bash; fi
for pkg in cartographer_ros nav2_bringup turtlebot3_cartographer turtlebot3_navigation2; do
  ros2 pkg prefix "$pkg"
done
```

네 패키지의 경로가 각각 출력되는지 확인하세요. 누락된 패키지가 있으면 팀의 ROS 2 Workspace 설정을 먼저 확인하세요. 같은 ROS Domain에서 주행이나 Mapping을 제어하는 다른 프로그램은 종료하세요.

로봇에는 SSH, 기기 번호에 맞는 계정, ROS 2 Jazzy와 빌드된 `~/turtlebot3_ws`가 필요합니다. 기본 대상은 LDS-03을 사용하는 Waffle Pi입니다. 카메라를 사용할 때는 `/camera/image_raw/compressed`가 필요하며, `~/tb3_camera_ws`가 있으면 해당 환경을 사용합니다. 첫 연결에 펌웨어 업로드는 필요하지 않습니다.

</details>

## 2. Robot 탭 열기

**Ubuntu 패키지로 설치했다면** TurtleRider를 열고 오른쪽 **Robot** 탭을 선택하세요.

**Git으로 받았다면** 실행 중인 Demo를 **Esc → Save and return → Exit**로 종료하세요. 새 Terminal에서 `cd ~/TurtleRider`로 이동한 뒤, 처음 한 번은 연결 도구를 설치하고 `--demo`를 뺀 명령으로 실행하세요. 다른 위치에 받았다면 `run.sh`가 있는 폴더로 이동하세요.

```bash
sudo apt install openssh-client dnsutils iputils-ping iproute2 network-manager zenity
bash run.sh
```

다음부터는 [Robot 실행 명령](../README.md#두-번째-실행부터)만 사용하세요. 저장된 기기 번호가 있으면 재연결을 시도합니다.

![Robot 탭을 열었을 때 Robot number 입력칸에 흐리게 표시된 tb3-00](guide/robot-number.png)

**회색 `00`은 빈칸 표시입니다.** `tb3-` 뒤에 기기 번호만 입력하세요. 예를 들어 `52`를 입력하면 `tb3-52`와 Domain `82`가, `7`을 입력하면 `tb3-07`과 Domain `37`이 표시됩니다.

## 3. IP 검색과 SSH 인증

**Robot IP & ping**에 원하는 로봇 이름이 보이면 아래쪽 **Find IP & connect**를 한 번 누르세요. 사진은 52번을 입력한 직후로, 아직 **SSH connection**이 **Idle**입니다.

![52번 입력 후 Robot IP와 Domain 82, SSH connection의 Idle 상태, 하단의 Find IP & connect 버튼](guide/robot-connect.png)

1. **Wi-Fi interface**에서 PC의 연결을, **Robot IP & ping**에서 찾은 로봇 이름과 IP를 확인하세요.
2. 첫 연결에서 **Verify SSH host** 창이 뜨면 fingerprint를 팀에서 확인한 값과 대조하세요. 일치할 때만 **Verify and connect**를 선택하세요. 비밀번호 창에는 로봇 계정의 SSH 비밀번호를 입력하세요.
3. **SSH connection**에 대상 기기와 **Verified**가 표시되는지 확인하세요. 화면에 **Preparing arm control…** 문구가 보이면 준비가 끝나고 **Drive**가 활성화될 때까지 기다리세요.

## 4. 실물 주행 시작과 종료

주변이 비어 있는지 확인한 뒤 **Drive**를 누르세요. 왼쪽 위에 선택한 로봇 번호가 보이고 지도와 LiDAR가 갱신되면 **SAFE**를 선택하세요. **W**를 짧게 눌러 전진하고 **R**로 정지하세요.

![연결 후 왼쪽 위에 TB3-52가 보이고 화면 중앙에 실제 카메라 영상, 오른쪽에 지도가 보이는 HUD](tb3-52-drive.jpg)

*사진은 TB3-52의 BOLD 주행 예시입니다. BOLD는 장애물 앞에서 자동으로 멈추지 않습니다.*

- **급정지**는 Keyboard의 **R** 또는 지원되는 Controller의 **RC 6**입니다.
- **다른 로봇으로 변경**하려면 정차 후 **Esc → Save and return**으로 첫 화면에 돌아오세요. **Disconnect and change robot**을 누르고 새 번호를 입력하세요.
- **앱 종료**는 **Esc → Save and return → Exit** 순서입니다. **Reboot**와 **Shutdown**은 로봇의 전원을 제어합니다. 앱을 종료할 때 누르지 마세요.

## 로봇팔과 Controller

**ARM** 조작 전에는 정차 상태와 팔의 이동 공간을 확인하세요. **Off**를 선택하기 전에는 팔을 단단한 받침으로 지지하세요. TB3-52는 지지 자세로 이동한 뒤 4초에 걸쳐 Torque를 해제합니다. 전원 차단이나 모터 보호 정지 시에는 이 절차가 중단될 수 있습니다.

- **R**과 **Esc**는 팔을 멈추고 현재 자세를 유지하도록 요청합니다. 저장하거나 첫 화면으로 돌아가도 Torque는 유지됩니다. Wi-Fi가 끊겨도 이미 수락된 On/Off, 집게, 슬라이더 동작은 계속될 수 있습니다.
- **TB3-52**의 첫 번째 관절은 펌웨어에서 시계 방향으로 180° 보정돼 있습니다. 다른 로봇은 기기 기본값을 사용합니다. 52번의 자세 설정이나 펌웨어를 다른 기기에 복사하지 마세요. 호환되는 로봇팔이 없으면 **ARM** 메뉴가 표시되지 않습니다.
- **RC7** 기준으로 **6**은 급정지, **5 + 방향키**는 팔 조정, **3**은 집게, **4**는 팔 On/Off입니다. 정차 상태에서 **1**로 조작 모드를 변경합니다. 사용 전 Controller의 펌웨어 버전을 확인하세요.

## 문제 해결

- **IP를 찾지 못할 때**는 로봇 번호, 전원과 Wi-Fi를 확인하세요. 한 번의 검색에 5초 이상 걸릴 수 있습니다. 검색 도구는 수업용 스크립트가 있으면 이를 사용하고, 없으면 [프로젝트에 포함된 스크립트](../tools/find_robot.sh)를 사용합니다. Git으로 받았다면 프로젝트 폴더에서 `bash tools/find_robot.sh tb3-07`의 `tb3-07`을 해당 기기 이름으로 바꿔 확인할 수 있습니다.
- **SSH host key가 바뀌었다면** 연결을 중단하고 팀과 기기 정보를 다시 확인하세요.
- **Drive가 준비 중이라면** 첫 로봇팔 빌드와 초기 지도 생성이 끝날 때까지 기다리세요. 몇 분이 걸릴 수 있습니다. 기동이나 보드 재시작을 반복하지 마세요.
- **카메라 영상이 없다면** `/camera/image_raw/compressed`를 확인하세요. 앱이 5초마다 카메라 연결을 재시도합니다.
- **SCAN이나 POSE가 지연되면** 정차하고 ROS Domain과 위치 변환 정보, 양쪽 시스템 시각을 확인하세요. 센서가 복구된 뒤 다시 주행하세요.

[다음 · HUD 읽는 법 →](hud.md) · [주행 녹화와 MP4 복구](../README.md#주행-녹화하기) · [README로 돌아가기](../README.md)
