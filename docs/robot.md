# 로봇 연동하기

[README](../README.md) · [Demo 조작법](demo.md) · [HUD 읽는 법](hud.md) · [문제 해결](#문제-해결)

로봇의 **기기 번호**만 입력하면 TurtleRider가 같은 네트워크에서 IP를 찾고 SSH로 로봇 이름을 확인합니다. 아래 예시의 기기는 **TB3-52**입니다. 다른 기기를 사용한다면 해당 번호를 입력하세요.

## 1. PC와 로봇 준비

- PC와 로봇을 팀에서 사용하는 **같은 Wi-Fi**에 연결하세요.
- 충전한 배터리로 전원을 공급하고 주행에 걸리는 케이블을 분리하세요. 주행 경로와 회전 공간을 비우고 Controller를 중립에 두세요.
- 로봇팔이 있다면 팔이 LiDAR 위로 떨어지지 않도록 단단한 받침으로 지지하고, 팔과 집게 주변에서 손과 물건을 치우세요.

<img src="guide/tb3-manipulator-mounted.jpg" width="420" alt="TurtleBot3 위에 장착된 원통형 LiDAR와 접힌 로봇팔, 집게의 위치">

### PC setup

**Demo**는 ROS 2 없이 실행됩니다. 실물 **Drive**는 수동 주행에서도 Cartographer로 지도를 만들고 Nav2로 경로와 충돌 감시를 준비합니다.

첫 화면 왼쪽 **System check → This PC**를 누르세요. 진단만으로 패키지가 설치되거나 로봇이 움직이지 않습니다.

![TurtleRider 첫 화면 왼쪽 로고와 Exit 사이의 System check 버튼](guide/system-check.png)

1. **PC ready**가 나오면 [로봇 점검](#로봇-준비)으로 넘어가세요. **Setup needed**가 보이면 주황색으로 표시한 항목을 확인하세요.
2. **Review packages → Install on PC**를 누르세요. 자동으로 열린 Terminal에서 대상이 **This PC**인지 확인하고 `Y`와 **Enter**를 누르세요. 인증 요청이 뜨면 PC의 관리자 비밀번호를 입력하세요. 별도로 명령을 입력할 필요는 없습니다.
3. 설치 후 다시 점검합니다. **Restart TurtleRider**가 보이면 앱만 종료하고 다시 실행하세요. **Check again**으로 결과를 다시 확인할 수도 있습니다.

![수업용 Workspace를 불러오지 않은 PC에서 Mapping과 Navigation 패키지 두 개가 빠진 진단 화면](guide/check-pc.png)

- **Restore code**는 누락된 검색 스크립트, ROS launch 파일과 ARM 제어기 소스를 GitHub에서 받고 SHA-256을 확인합니다. 기존 파일은 덮어쓰지 않습니다.
- **Install recording tools**는 녹화에 필요한 Chromium 또는 FFmpeg가 빠졌을 때 표시됩니다. Chrome이 있으면 Chromium을 추가하지 않습니다.
- 설치하려면 인터넷 연결과 설치 대상의 관리자 권한이 필요합니다. Ubuntu 24.04에서는 필요할 때 [ROS 2 공식 저장소](https://github.com/ros-infrastructure/ros-apt-source/releases/tag/1.3.0)와 Ubuntu Universe도 설정합니다. 설치를 취소하려면 확인 창에서 `N`과 **Enter**를 누르세요.

<details>
<summary>Robot 탭에서 바로 설치하기</summary>

**Robot** 탭도 연결 전에 PC를 점검합니다. **Install missing packages**를 누르면 같은 설치 절차가 시작됩니다. 수업용 Workspace에서 불러온 패키지는 중복 설치하지 않습니다.

![Robot setup에서 누락된 TurtleBot3 Cartographer와 Navigation2 패키지 및 Install missing packages 버튼](guide/robot-setup.png)

</details>

<details>
<summary>PC에서 확인하는 항목과 Terminal 설치 방법</summary>

- **기본 실행**에는 Python 3, NumPy, Pillow, PyYAML이 필요합니다. Ubuntu 패키지에는 GTK와 WebKit, SSH와 네트워크 도구, FFmpeg도 의존성으로 지정돼 있습니다. Git으로 실행하면 필요한 기본 패키지가 없을 때 설치 안내가 나옵니다.
- **실물 주행**은 ROS 2 Jazzy, Fast DDS, Cartographer ROS, Nav2, TurtleBot3의 `turtlebot3_lds_2d.lua`와 `waffle_pi.yaml`을 확인합니다. `/opt/ros/jazzy/setup.bash`와 PC의 `~/turtlebot3_ws/install/setup.bash`가 있으면 자동으로 불러옵니다.
- **PC 진단**은 Ubuntu 패키지에서 `turtlerider --check`, Git에서 `cd ~/TurtleRider` 후 `bash run.sh --check`로 실행합니다. 로봇에 접속하지 않습니다. [Demo와 녹화 확인](update.md#설치-확인)

수업용 Workspace가 없는 새 PC에서 직접 설치하려면 ROS 2 저장소를 등록한 뒤 아래 명령을 사용하세요. 기존 Workspace를 쓰고 있다면 **System check**에 표시되는 항목만 설치하세요. 자동 설정이 안 되면 [ROS 2 저장소 등록 방법](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html#enable-required-repositories)을 확인하세요.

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

1. 첫 화면의 **System check → Robot**을 누르고 기기 번호를 입력하세요. 예를 들어 7번은 `7`을 입력합니다. **Check robot**을 누르면 같은 Wi-Fi에서 로봇을 찾고 [SSH 인증](#3-ip-검색과-ssh-인증) 후 Raspberry Pi를 점검합니다. PC에 ROS 2가 없어도 네트워크 도구와 SSH가 준비돼 있으면 점검할 수 있습니다.
2. 누락 항목이 있으면 **Install on TB3-07**처럼 표시된 버튼에서 **내 로봇 번호**를 확인하세요. Terminal에서도 대상과 패키지를 확인하고 `Y`와 **Enter**를 누르세요. 인증 요청이 뜨면 **로봇 계정의 sudo 비밀번호**를 입력하세요.
3. 설치 후 같은 로봇을 다시 점검합니다. **Robot software ready**가 나오면 **Use TB3-07**을 눌러 연결 화면에 번호를 채우세요. 실제 주행은 연결을 마친 뒤 **Drive**를 눌러야 시작됩니다.

![Robot 탭에서 번호 7을 입력한 상태와 오른쪽 아래 Check robot 버튼](guide/check-robot.png)

**기본형 Waffle Pi · LDS-03**은 ROS 2 Jazzy, Fast DDS, `coin_d4_driver`, `robot_state_publisher`, TurtleBot3 드라이버와 로봇 모델을 점검합니다. 기존 `~/turtlebot3_ws`가 있으면 우선 사용하고, 없는 기본형은 Ubuntu 패키지로 준비할 수 있습니다. Raspberry Pi에 Ubuntu 24.04, Python 3, SSH와 로그인 계정이 먼저 준비돼 있어야 합니다.

**ARM**은 제어기 라이브러리와 빌드 도구, 로봇별 설정을 확인합니다. 정상 연결 시 준비된 ARM 제어기를 재사용하거나 앱에 포함된 소스를 전송해 빌드합니다. **Robot-specific files**가 표시되면 해당 기기의 보정 파일, 제어기 설정과 펌웨어 확인 기록을 담당자와 확인하세요. 다른 기기의 설정을 복사하지 마세요. 자가진단은 펌웨어 업로드, 보드 재시작, 모터 조작을 하지 않습니다.

**Install optional tools**에서 Camera와 Power controls에 필요한 추가 패키지를 확인할 수 있습니다. Camera는 `/camera/image_raw/compressed`를 사용하며 `~/tb3_camera_ws`가 있으면 함께 확인합니다. Power controls는 `sudo`, `systemd-run`, `shutdown`, `fuser`와 ARM용 Python 라이브러리를 점검합니다. 실제 전원 제어 권한은 요청할 때 확인합니다.

**Robot services are running**이 표시되면 설치가 보류됩니다. 제어기를 강제 종료하지 마세요. 주행을 마치고 팔을 안전하게 지지한 상태에서 로봇 담당자와 점검하세요. 같은 ROS Domain에서 주행이나 Mapping을 제어하는 다른 프로그램도 확인하세요.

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

- **Drive could not start**가 뜨면 열린 **System check**에서 **This PC**와 **Robot**을 확인하세요. 패키지가 빠진 쪽에서 **Install on PC** 또는 **Install on TB3-번호**를 누르고 Terminal에서 목록과 대상을 확인하세요. 누락된 프로젝트 파일은 **Restore code**로 복구하세요. 완료 후 **Find IP & connect → Drive**로 다시 시작하세요. 주행은 자동으로 재개되지 않습니다.
- **양쪽이 Ready**라면 상단의 원인 안내와 **Logs**에 표시된 폴더의 `startup.log`를 확인하세요. 지도 생성 중 멈췄다면 `mapping.log`, LiDAR와 TF를 확인하세요. 실행 중인 다른 제어기가 있다면 담당자와 먼저 확인하세요.
- **ARM 준비 중 SSH 연결이 끊겼다면** 같은 번호로 **Robot → Check again**을 누르세요. **Matching controller build found**가 보이면 재연결 시 기존 빌드를 사용합니다.
- **Reboot 또는 Shutdown 인증**은 SSH 로그인과 별개입니다. **Robot sudo password** 창에는 표시된 로봇 계정의 관리자 비밀번호를 입력하세요. 인증을 취소하거나 권한 확인에 실패하면 팔의 전원 준비 절차와 전원 명령을 진행하지 않습니다. 로봇 계정에 권한이 없다면 담당자에게 문의하세요.
- **Review robot software**가 보이면 버튼을 눌러 누락 항목을 확인하세요. 추가 설치를 마친 뒤 **Find IP & connect**로 다시 연결하세요.
- **설치가 중단됐을 때**는 Terminal의 오류를 확인하세요. 인터넷과 대상 기기의 저장 공간, 관리자 권한을 확인하고 **Check again**을 누르세요. 이미 설치된 항목이 계속 누락으로 표시되면 기존 Workspace의 경로와 버전을 확인하세요.

- **IP를 찾지 못할 때**는 로봇 번호, 전원과 Wi-Fi를 확인하세요. 한 번의 검색에 5초 이상 걸릴 수 있습니다. 검색 도구는 수업용 스크립트가 있으면 이를 사용하고, 없으면 [프로젝트에 포함된 스크립트](../tools/find_robot.sh)를 사용합니다. Git으로 받았다면 프로젝트 폴더에서 `bash tools/find_robot.sh tb3-07`의 `tb3-07`을 해당 기기 이름으로 바꿔 확인할 수 있습니다.
- **SSH host key가 바뀌었다면** 연결을 중단하고 팀과 기기 정보를 다시 확인하세요.
- **Drive가 준비 중이라면** 첫 로봇팔 빌드와 초기 지도 생성이 끝날 때까지 기다리세요. 몇 분이 걸릴 수 있습니다. 기동이나 보드 재시작을 반복하지 마세요.
- **카메라 영상이 없다면** `/camera/image_raw/compressed`를 확인하세요. 앱이 5초마다 카메라 연결을 재시도합니다.
- **SCAN이나 POSE가 지연되면** 정차하고 ROS Domain과 위치 변환 정보, 양쪽 시스템 시각을 확인하세요. 센서가 복구된 뒤 다시 주행하세요.

[다음 · HUD 읽는 법 →](hud.md) · [주행 녹화와 MP4 복구](../README.md#주행-녹화하기) · [README로 돌아가기](../README.md)
