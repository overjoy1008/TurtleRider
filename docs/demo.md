# Demo 조작법

[README](../README.md) · [첫 설치 및 실행](../README.md#첫-설치-및-실행) · [두 번째 실행부터](../README.md#두-번째-실행부터)

실물 로봇 없이 창고에서 주행을 연습합니다. 출발점 **Home**을 떠나 **Dock A**를 저장하고 다시 돌아와 보세요.

## 1. Demo에서 Drive 선택

첫 화면 오른쪽의 **Demo** 탭을 선택하세요. **Ready**가 보이면 아래쪽의 빨간 **Drive** 버튼을 누르세요.

![Ubuntu 첫 화면 오른쪽에 선택된 Demo 탭과 Ready 상태, 하단의 빨간 Drive 버튼](ubuntu/start.png)

## 2. 주행하고 멈추기

왼쪽 위 **SAFE**를 선택하세요. **Keyboard ▾**를 누르면 사진처럼 화면에 조작 패드가 열립니다. 키보드로 바로 조작해도 됩니다.

![Demo 창고 화면의 왼쪽 위 Keyboard 패드와 SAFE, 오른쪽 위 ARM과 R STOP, 오른쪽 지도](guide/demo-drive.jpg)

- **W**로 전진하고 **S**로 후진합니다. **A**는 왼쪽 회전, **D**는 오른쪽 회전입니다.
- **W**를 잠깐 누른 뒤 손을 떼고 **R**로 멈추세요. 아래쪽 속도계가 **0 cm/s**와 **N**을 표시하는지 확인하세요.
- **Tab**으로 SAFE와 BOLD를 전환합니다. 일반 주행의 기본값인 **BOLD**에서는 장애물 앞에서 자동으로 멈추지 않습니다.

## 3. 현재 위치를 Marker로 저장

정차한 상태에서 **M**을 누르세요. **Marker name**에 `Dock A`를 입력하고 오른쪽 아래 **Save marker ＋**를 누르세요. 현재 위치 **X · Y**와 방향 **Heading**은 자동으로 채워집니다.

![Marker name에 Dock A를 입력하고 X, Y, Heading을 확인하는 Save marker 창](guide/demo-marker.png)

## 4. 지도에서 Home으로 복귀

오른쪽 위 지도를 누르면 **Markers** 목록이 열립니다. **Home**은 출발점이고 **Dock A**는 방금 저장한 위치입니다.

![지도를 펼치면 보이는 Home과 Dock A 두 행, 각 행 오른쪽의 이동 화살표](guide/demo-map.png)

**Home** 오른쪽의 **↗**를 누르면 출발점으로 자동 주행합니다. 도중에 멈추려면 **R**을 누르세요. 저장한 위치로 다시 가려면 **Dock A** 옆 **↗**를 누르세요. **×**는 해당 Marker를 삭제합니다.

## 5. ARM과 집게 조작

바퀴가 완전히 멈춘 뒤 오른쪽 위 **ARM OFF ▾ → On**을 선택하세요. **Torque ON**과 **Holding position**이 보이면 조작할 수 있습니다.

![ARM 패널에서 Torque ON, Holding position, Gripper open, Grip, Base yaw가 보이는 상태](guide/demo-arm.png)

- **← / →**로 팔을 좌우로 회전하고 **↑ / ↓**로 앞뒤 위치를 조정하세요.
- **Grip**을 누르면 집게가 닫힙니다. 버튼이 **Open fully**로 바뀌면 다시 눌러 집게를 여세요.
- **Gripper open**은 집게가 열린 정도, **Base yaw**는 팔의 좌우 각도입니다. 슬라이더를 놓으면 해당 값으로 움직입니다.

## 6. 저장하고 종료

**Esc** 또는 오른쪽 위 **☰**를 누르세요. **Save and return**을 선택하면 지도와 Marker를 저장하고 첫 화면으로 돌아갑니다. 왼쪽 **Exit**로 앱을 종료하세요.

![Paused 메뉴의 Resume, Save map and markers, Speed limits, Save and return과 Return without saving](guide/demo-save.png)

계속 연습하려면 **Save map and markers → Resume**을 선택하세요. **Drive**로 새 주행을 시작하면 새 지도가 만들어집니다. 저장한 지도와 Marker는 `sessions/<date-ID>/`에 남습니다.

[다음 · 로봇 연동하기 →](robot.md) · [HUD 읽는 법](hud.md) · [README로 돌아가기](../README.md)
