# Ubuntu 24.04에서 TurtleRider 설치하기

**[TurtleRider.deb 다운로드](https://github.com/overjoy1008/TurtleRider/releases/latest/download/TurtleRider.deb)** · [설치 후 첫 주행](../README.md#demo-첫-주행) · [이미 설치했다면](../README.md#두-번째-실행부터)

Ubuntu PC에 한 번만 설치하면 됩니다. 아래 사진은 Ubuntu 24.04의 영어 메뉴 기준입니다. 설치할 때는 필요한 패키지를 내려받을 인터넷 연결과 Ubuntu 관리자 인증이 필요합니다.

## 1. Downloads에서 설치 파일 열기

**Files → Downloads**에서 `TurtleRider.deb`를 더블클릭하세요. **App Center**에 초록색 **Install** 버튼이 보이면 [3단계](#3-app-center에서-install-선택)로 이동하세요.

![Files의 Downloads 폴더에서 선택한 TurtleRider.deb](ubuntu/downloads-view.png)

## 2. DEBIAN과 usr 폴더가 보일 때

아래처럼 `DEBIAN`과 `usr` 폴더나 `control.tar`, `data.tar` 파일이 보이면 **File Roller**가 설치 파일의 내부를 보여 주는 중입니다. **Extract…** 버튼을 누르지 말고 이 창을 닫으세요.

![File Roller로 열었을 때 나타나는 DEBIAN과 usr 폴더, 왼쪽 위 Extract 버튼](ubuntu/archive-final.png)

**Downloads**에서 `TurtleRider.deb`를 **우클릭 → Open With…** 하세요. 맨 위의 **Open With File Roller** 바로 아래 항목입니다.

![TurtleRider.deb를 우클릭한 메뉴에서 두 번째 Open With 항목](ubuntu/download-right.png)

**Recommended Apps** 아래에서 주황색 **App Center**를 선택하고 오른쪽 위 **Open**을 누르세요. 다음부터 모든 `.deb` 파일을 이 앱으로 열고 싶을 때만 하단의 **Always use for this file type**을 켜세요.

![Open File 창에서 선택한 App Center와 오른쪽 위 Open 버튼](ubuntu/app-choice.png)

**App Center가 목록에 없다면** [Terminal 설치 방법](#app-center가-없을-때)으로 이동하세요. 앱 선택 메뉴는 [Ubuntu의 파일 연결 안내](https://help.ubuntu.com/stable/ubuntu-help/files-open.html.en)에서도 확인할 수 있습니다.

## 3. App Center에서 Install 선택

상단의 패키지 이름이 **turtlerider**인지 확인하세요. GitHub에서 직접 받은 패키지라 **Unknown publisher**와 **Potentially unsafe** 경고가 표시될 수 있습니다. [공식 Release](https://github.com/overjoy1008/TurtleRider/releases/latest)에서 받은 파일인지 확인한 뒤 **Install**을 누르세요.

![Ubuntu App Center에서 연 turtlerider 패키지, 외부 패키지 경고와 초록색 Install 버튼](ubuntu/install.png)

Ubuntu의 설치 확인 창에서 인증하고 설치가 끝날 때까지 기다리세요. 이때 필요한 비밀번호는 **이 PC의 관리자 비밀번호**입니다. 로봇의 SSH 연결은 나중에 진행합니다. Ubuntu가 Python, GTK, WebKit, FFmpeg 등 필요한 패키지를 함께 설치합니다.

## 4. 첫 실행과 바탕화면 아이콘

**Super** 키를 누르고 `TurtleRider`를 검색한 뒤 **Enter**를 누르세요. 아래처럼 **Demo** 탭과 **Ready**가 보이면 실행 성공입니다.

![TurtleRider 첫 화면. 창 오른쪽 위 Add to Desktop, 오른쪽 Demo 탭과 빨간 Drive 버튼](ubuntu/start.png)

- **오른쪽 위 Add to Desktop**을 한 번 누르면 바탕화면에 바로가기가 생깁니다. 아이콘이 이미 있으면 이 버튼은 표시되지 않습니다.
- **Demo → Drive**로 연습을 시작하세요. 주행 전에 왼쪽 위 **SAFE**를 선택하세요.
- 실물 로봇은 [Robot 연결 준비](robot.md)를 마친 뒤 **Robot → Robot number → Find IP & connect**로 연결하세요.

![Ubuntu 바탕화면의 TurtleRider 속도계 아이콘](ubuntu/shortcut.png)

다음부터는 위 **TurtleRider 아이콘을 더블클릭**하세요. 아이콘이 실행되지 않고 **Allow Launching**이 보이면 우클릭해서 해당 항목을 한 번 선택하세요. 바탕화면 아이콘 표시를 꺼 둔 환경에서는 **Super → TurtleRider**로 실행할 수 있습니다.

## App Center가 없을 때

`TurtleRider.deb`를 다운로드한 뒤 **Ctrl + Alt + T**로 Terminal을 여세요. 아래 명령을 차례대로 실행합니다. 두 번째 줄의 `./`까지 포함하세요.

```bash
cd "$(xdg-user-dir DOWNLOAD)"
sudo apt install ./TurtleRider.deb
```

![Downloads로 이동한 뒤 sudo apt install ./TurtleRider.deb를 입력한 Terminal](ubuntu/terminal.png)

비밀번호를 입력해도 글자가 표시되지 않습니다. 입력 후 **Enter**를 누르세요. 설치할 패키지 목록을 확인하고 계속할지 묻는다면 **Y → Enter**를 누릅니다.

- **파일을 찾을 수 없을 때** — 내려받은 폴더와 파일명을 확인하세요. 이름에 `(1)`이 붙었다면 실제 파일명에 맞춰 `sudo apt install "./TurtleRider (1).deb"`처럼 실행합니다.
- **패키지 목록이 오래됐을 때** — 인터넷 연결을 확인하고 `sudo apt update`를 실행한 뒤 설치 명령을 다시 시도하세요.
- **파일을 확인하려면** — `sha256sum TurtleRider.deb` 결과를 같은 [Release](https://github.com/overjoy1008/TurtleRider/releases/latest)의 `SHA256SUMS`와 비교하세요. 출처가 다르거나 값이 일치하지 않으면 설치를 중단하세요. [Ubuntu의 로컬 패키지 검증 안내](https://documentation.ubuntu.com/security/software-integrity/archive-verification/)도 참고할 수 있습니다.

설치가 끝나면 [4단계에서 앱 실행](#4-첫-실행과-바탕화면-아이콘)으로 이어집니다.

[README로 돌아가기](../README.md)
