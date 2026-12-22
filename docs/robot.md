# 로봇 연동하기

[README](../README.md) · [Demo 조작법](demo.md) · [HUD 읽는 법](hud.md) · [문제 해결](#문제-해결)

로봇의 **기기 번호**만 입력하면 TurtleRider가 같은 네트워크에서 IP를 찾고 SSH로 로봇 이름을 확인합니다. 아래 예시의 기기는 **TB3-52**입니다. 다른 기기를 사용한다면 해당 번호를 입력하세요.

## 1. PC와 로봇 준비

- PC와 로봇을 팀에서 사용하는 **같은 Wi-Fi**에 연결하세요.
- 충전한 배터리로 전원을 공급하고 주행에 걸리는 케이블을 분리하세요. 주행 경로와 회전 공간을 비우고 Controller를 중립에 두세요.
- 로봇팔이 있다면 팔이 LiDAR 위로 떨어지지 않도록 단단한 받침으로 지지하고, 팔과 집게 주변에서 손과 물건을 치우세요.

<img src="guide/tb3-manipulator-mounted.jpg" width="420" alt="TurtleBot3 위에 장착된 원통형 LiDAR와 접힌 로봇팔, 집게의 위치">

### PC setup

**Robot → Drive**를 누르면 수동 주행에서도 Cartographer가 지도를 만들고 Nav2가 경로와 충돌 감시를 준비합니다. **Demo**에는 ROS 2나 Gazebo가 필요 없습니다.

1. Ubuntu 24.04에서 TurtleRider를 열고 **Robot** 탭을 선택하세요. **Robot number**가 보이면 PC 준비가 끝났습니다. [기기 번호 입력](#2-robot-탭-열기)으로 넘어가세요.
2. **Robot setup**이 보이면 **Missing packages**를 펼치세요. **Install missing packages**를 누르고 설치 목록과 Ubuntu 관리자 인증 요청을 확인하세요. 설치가 끝나면 **TurtleRider만 종료하고 다시 실행**하세요.
3. **Install missing packages**가 보이지 않고 `Enable the ROS 2 Jazzy apt repository`가 표시되면 [ROS 2 공식 안내](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html#enable-required-repositories)의 **Enable required repositories**에 따라 Ubuntu Universe와 `ros2-apt-source`를 설정하세요. Terminal에서 `sudo apt update`를 실행한 뒤 **Check again**을 누르세요.

![Robot setup에서 누락된 TurtleBot3 Cartographer와 Navigation2 패키지 두 개와 Install missing packages 버튼이 보이는 화면](guide/robot-setup.png)

*수업용 Workspace에 있는 패키지도 인식합니다. 사진처럼 두 패키지만 빠져 있으면 두 개만 설치 목록에 나옵니다.*

<details>
<summary>PC에서 확인하는 항목과 Terminal 설치 방법</summary>

- **기본 실행**에는 Python 3, NumPy, Pillow, PyYAML이 필요합니다. Ubuntu 패키지에는 GTK와 WebKit, SSH와 네트워크 도구, FFmpeg도 의존성으로 지정돼 있습니다. Git으로 실행하면 필요한 기본 패키지가 없을 때 설치 안내가 나옵니다.
- **실물 주행**은 ROS 2 Jazzy, Fast DDS, Cartographer ROS, Nav2, TurtleBot3의 `turtlebot3_lds_2d.lua`와 `waffle_pi.yaml`을 확인합니다. `/opt/ros/jazzy/setup.bash`와 PC의 `~/turtlebot3_ws/install/setup.bash`가 있으면 자동으로 불러옵니다.
- **PC 진단**은 Ubuntu 패키지에서 `turtlerider --check`, Git에서 `cd ~/TurtleRider` 후 `bash run.sh --check`로 실행합니다. 로봇에 접속하지 않습니다. [Demo와 녹화 확인](update.md#설치-확인)

수업용 Workspace가 없는 새 PC에서 직접 설치하려면 ROS 2 저장소를 등록한 뒤 아래 명령을 사용하세요. 기존 Workspace를 쓰고 있다면 **Robot** 탭에 표시되는 항목만 설치하세요.

```bash
sudo apt update
sudo apt install ros-jazzy-ros-base ros-jazzy-rmw-fastrtps-cpp ros-jazzy-tf2-ros-py \
  ros-jazzy-cartographer ros-jazzy-cartographer-ros \
  ros-jazzy-navigation2 ros-jazzy-nav2-bringup \
  ros-jazzy-turtlebot3-cartographer ros-jazzy-turtlebot3-navigation2
```

설치 후 앱을 다시 여세요. 이미 설치된 패키지가 계속 누락되거나 설정 파일 오류가 뜨면 수업용 Workspace가 오래된 설정을 먼저 불러오는지 확인하세요. [ROBOTIS PC Setup](https://emanual.robotis.com/docs/en/platform/turtlebot3/quick-start/)

</details>

### 로봇 준비

SSH 인증 후 Raspberry Pi에 설치된 주행 패키지와 설정을 확인합니다. **Robot setup · Missing**이 뜨면 표시된 항목을 로봇에서 먼저 준비하세요. PC의 설치 버튼은 Raspberry Pi의 패키지나 펌웨어를 바꾸지 않습니다.

- **Waffle Pi · LDS-03**에는 기기 번호에 맞는 SSH 계정, ROS 2 Jazzy, Fast DDS, 빌드한 `~/turtlebot3_ws`, `robot_state_publisher`와 `coin_d4_driver`가 필요합니다. 기본형은 `turtlebot3_bringup`, `turtlebot3_description`, `turtlebot3_node`도 확인합니다.
- **ARM** 기기는 호환 펌웨어와 로봇팔 설정, `ros2_control` 제어기, Xacro, DYNAMIXEL SDK가 필요합니다. 로봇팔 제어기를 새로 빌드할 때는 Pi에서 `colcon`, `cmake`, C++ 컴파일러를 확인합니다. 준비된 빌드는 재사용합니다.
- **카메라**는 `/camera/image_raw/compressed`를 사용합니다. 자동 실행에 필요한 `camera.launch.py`, `camera_ros`, `compressed_image_transport`가 빠지면 **Camera setup**으로 표시됩니다. `~/tb3_camera_ws`가 있으면 함께 사용합니다. 카메라 준비 여부는 주행 연결을 막지 않습니다.

같은 ROS Domain에서 주행이나 Mapping을 제어하는 다른 프로그램은 종료하세요.

## 2. Robot 탭 열기

**Ubuntu 패키지로 설치했다면** TurtleRider를 열고 오른쪽 **Robot** 탭을 선택하세요.

**Git으로 받았다면** Demo에서도 **Robot** 탭을 선택할 수 있습니다. 실물 모드로 바로 시작하려면 앱을 종료하고 Terminal에서 `cd ~/TurtleRider`로 이동하세요. 연결 도구를 직접 설치할 때만 첫 줄을 실행하세요.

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
