# TurtleRider 업데이트

먼저 정차하고 녹화 중이라면 **F9 → MP4 saved**를 확인하세요. **Esc → Save and return → Exit**로 앱을 닫은 뒤 **처음 설치한 방법 하나만** 따라 하세요.

## Ubuntu 패키지로 설치했다면

1. [최신 TurtleRider.deb 다운로드](https://github.com/overjoy1008/TurtleRider/releases/latest/download/TurtleRider.deb)를 누르세요. 기존 앱은 삭제할 필요가 없습니다.
2. **Files → Downloads**에서 방금 받은 파일을 우클릭하고 **Open With… → App Center → Open**을 선택하세요. [화면별 안내](ubuntu.md)
3. 새 버전인지 확인한 뒤 **Update** 또는 **Install**을 누르세요. 설치가 끝나면 기존 바탕화면 아이콘이나 **Super → TurtleRider**로 실행하세요.

App Center에서 업데이트가 안 되면 Terminal에서 아래 명령을 실행하세요. 파일명에 `(1)`이 붙었다면 두 번째 줄을 `sudo apt install "./TurtleRider (1).deb"`로 바꾸세요.

```bash
cd "$(xdg-user-dir DOWNLOAD)"
sudo apt install ./TurtleRider.deb
dpkg-query -W turtlerider
```

마지막 줄에 나온 버전을 [최신 Release](https://github.com/overjoy1008/TurtleRider/releases/latest)와 비교하세요. GitHub에서 받은 앱은 Ubuntu의 일반 `apt upgrade`만으로 새 Release를 받지 않습니다.

## Git으로 받았다면

처음 Clone한 폴더에서 최신 코드를 받으세요. 다른 위치에 받았다면 첫 줄의 경로만 바꾸세요.

```bash
cd ~/TurtleRider
git pull --ff-only
bash run.sh --check --demo
```

**PC packages OK · Demo**가 나오면 `bash run.sh --demo`로 연습하세요. 실물 연결은 같은 폴더에서 `bash run.sh`로 실행하세요. 로컬 수정 때문에 업데이트가 멈추면 `git status`로 변경 파일을 확인하고 수정본을 먼저 보관하세요.

## 설치 확인

업데이트 후 앱 왼쪽 [System check](robot.md#pc-setup)에서 **This PC**와 **Robot**을 각각 점검하세요. 이전 버전에 이 버튼이 없다면 먼저 위 방법으로 업데이트하세요.

Terminal에서 아래 명령을 사용하면 PC만 점검합니다. 패키지를 설치하거나 로봇에 연결하지 않습니다.

- **Ubuntu 패키지**는 `turtlerider --check`로 실물 주행 환경을 확인하세요.
- **Git**은 `cd ~/TurtleRider`로 이동한 뒤 `bash run.sh --check`를 실행하세요.
- **Demo만** 확인하려면 명령 끝에 `--demo`를 붙이세요. **녹화**도 확인하려면 `--record`를 추가하세요. 예를 들어 `turtlerider --check --demo --record`는 ROS 2 없이 Demo 녹화 환경을 확인합니다.

**Missing PC packages**가 표시되면 [Robot 탭에서 설치](robot.md#pc-setup)하세요. Demo의 기본 패키지가 빠졌다면 `--check`를 빼고 다시 실행해 Ubuntu 설치 안내를 따르세요.

같은 방식으로 업데이트하면 설정, 조작 키, 지도, Marker와 녹화는 기존 폴더에 남습니다. Ubuntu 패키지는 기본적으로 `~/.local/share/TurtleRider/`, Git은 기존 Clone 폴더를 사용합니다. 설치 방식을 바꾸면 저장 위치도 달라집니다.

[다시 실행하기](../README.md#두-번째-실행부터) · [로봇 연동하기](robot.md) · [README](../README.md)
