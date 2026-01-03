# NoiseGuard (Windows 11)

Windows 11에서 **소음 감지 → 3회 경고 Toast → 4회째 인터넷 차단(방화벽) → 복구 후 재감지**를 수행하는 서비스 + 트레이 앱 + Web UI 구조입니다.

## 구성
- **서비스(NoiseGuardSvc)**: 오디오 모니터링, 카운팅, 방화벽 차단/복구, 로깅, 설정 저장, 로컬 API 제공
- **트레이 앱(NoiseGuardTray)**: 상태 표시, 설정 변경, 일시정지/재개, 서비스 제어, Toast 표시
- **Web UI (/ui)**: 즉시 차단/해제, 상태 표시, 설정 변경 (PWA 지원)

## 프로젝트 구조
```
noise_guard/
  service/
    noise_guard_service.py
    core/
      audio_monitor.py
      device_select.py
      wifi_control.py
      state_machine.py
      config.py
      api_server.py
      logging_setup.py
  tray/
    noise_guard_tray.py
    notifier.py
    ui.py
    service_client.py
  shared/
    models.py
    constants.py
  installer/
    install_service.ps1
    uninstall_service.ps1
    install_tray_autostart.ps1
  requirements.txt
  README.md
```

## 핵심 가정 및 한계
- **70 dB SPL** 절대값은 캘리브레이션 없이는 보장 불가 → **dBFS + 사용자 보정 오프셋**(`user_offset_db`) 지원.
- USB 헤드셋 연결/해제 등 장치 인덱스 변동을 피하기 위해 **장치 이름 정규식**으로 내장 마이크를 선택합니다.
- 서비스는 UI를 직접 띄우지 않으며, Toast는 **트레이 앱에서 표시**합니다.
- 차단은 **아웃바운드만** 적용하며, NoiseGuard 서비스/트레이만 예외 허용합니다.

## 설치/실행 가이드

### 1) Python 환경(개발/테스트)
```
python -m pip install -r requirements.txt
```
Toast 알림은 `winotify`를 사용합니다.

서비스를 콘솔에서 테스트(개발용):
```
python service\noise_guard_service.py console
```

트레이 앱 실행:
```
python tray\noise_guard_tray.py
```

### 2) 배포(권장: pyinstaller)
서비스 exe (예시):
```
pyinstaller --noconsole --onefile --hidden-import win32timezone service\noise_guard_service.py -n NoiseGuardSvc
```
트레이 exe (예시):
```
pyinstaller --noconsole --onefile tray\noise_guard_tray.py -n NoiseGuardTray
```

### 3) 서비스 설치 (기본안: pywin32)
- **권장**: EXE 자체의 install/start 명령 사용
```
powershell -ExecutionPolicy Bypass -File installer\install_service.ps1 -ServiceExePath "C:\Program Files\NoiseGuard\NoiseGuardSvc.exe"
```
제거:
```
powershell -ExecutionPolicy Bypass -File installer\uninstall_service.ps1 -ServiceExePath "C:\Program Files\NoiseGuard\NoiseGuardSvc.exe"
```

**대안**: NSSM/WinSW로 서비스 래핑 가능 (문서화 목적)
- NSSM: `nssm install NoiseGuardSvc C:\Program Files\NoiseGuard\NoiseGuardSvc.exe`
- WinSW: XML 설정으로 등록

### 4) 트레이 자동 시작
```
powershell -ExecutionPolicy Bypass -File installer\install_tray_autostart.ps1 -TrayExePath "C:\Program Files\NoiseGuard\NoiseGuardTray.exe"
```

## 권한/UAC 주의
- Wi-Fi 비활성화/활성화는 **관리자 권한**이 필요합니다.
- 서비스 설치/제거, 방화벽 포트 개방도 관리자 권한 필요.

## 설정 파일 및 로그
- 설정: `C:\ProgramData\NoiseGuard\config.json`
- 로그: `C:\ProgramData\NoiseGuard\logs\service.log`
- Edge 경로 오버라이드: `edge_exe_path`에 `msedge.exe` 전체 경로 지정
- Web UI 로그인 계정: `C:\ProgramData\NoiseGuard\auth.json` (해시 저장)
- JWT secret/만료시간은 `auth.json`에 저장됩니다 (`jwt_exp_hours`, 기본 24)
- 최초 실행 시 `auth.json`이 자동 생성됩니다.
- 비밀번호는 bcrypt 해시로 저장되며 평문 저장되지 않습니다.

기본 설정 예시:
```
{
  "threshold_db": 70.0,
  "user_offset_db": 70.0,
  "block_seconds": 120,
  "debounce_seconds": 1.0,
  "cooldown_seconds": 10.0,
  "internal_mic_name_regex": "Microphone Array|Internal|Built-in|내장|Array|Mikrofonrekke.*Intel",
  "audio_source": "tray",
  "allow_lan": false,
  "api_token": "",
  "service_exe_path": "C:\\\\Program Files\\\\NoiseGuard\\\\NoiseGuardSvc.exe",
  "tray_exe_path": "C:\\\\Program Files\\\\NoiseGuard\\\\NoiseGuardTray.exe",
  "firewall_group_name": "NoiseGuard Internet Block"
}
```

## 방화벽 차단 모드 (중요)
기본 구현은 **방화벽 규칙 그룹 토글** 방식입니다.
- 그룹명 기본값: `NoiseGuard Internet Block`
- 차단 모드 ON: 아웃바운드 Block + NoiseGuard 서비스/트레이 + Microsoft Edge만 Outbound Allow
- 차단 모드 OFF: 해당 그룹 규칙 비활성화

대안: `DefaultOutboundAction` 토글 방식(프로파일별) — 사용자의 기존 정책을 훼손할 수 있어 기본안 실패 시에만 사용 권장.
현재 구현은 기본안만 포함하며, allow 규칙이 적용되지 않는 환경에서는 수동으로 DefaultOutboundAction 방식 테스트를 권장합니다.

단독 테스트:
```
powershell -ExecutionPolicy Bypass -File installer\\test_firewall.ps1
```

## 원격 제어 (LAN)
- 기본값은 **OFF** (127.0.0.1 바인딩).
- 트레이 설정에서 **LAN 제어 ON** 시 `0.0.0.0:8787` 바인딩 (서비스 재시작 필요).
- **JWT 로그인 필수** (auth.json의 admin 계정).
- 외부 인터넷 노출 금지. 필요 시 VPN(Tailscale 등) 권장.
 - Tailscale 사용 시, Tailscale IP로 접속하여 Web UI/API 사용 가능 (토큰 필수).

## Web UI (PWA)
- `http://127.0.0.1:8787/ui`
- 로그인 후 JWT 사용 (localStorage 저장)
- 기본 계정: `admin` / `1234` (변경 권장)
- 비밀번호 변경은 Web UI에서 가능
 - 트레이 앱도 Login 메뉴에서 인증 후 상태 조회 가능
- Block Now / Unblock Now 버튼 제공
- 상태 및 설정 변경 가능

방화벽 허용 예시:
```
netsh advfirewall firewall add rule name="NoiseGuard API" dir=in action=allow protocol=TCP localport=8787
```

## API 요약
- `POST /api/login` (JWT 발급)
- `POST /api/logout`
- `POST /api/change_password`
- `GET /api/status` 상태 조회 (JWT 필요)
- `POST /api/config` 설정 변경
- `POST /api/pause`, `POST /api/resume`
- `POST /api/trigger_test_toast`
- `POST /api/block_on`, `POST /api/block_off`
- `POST /api/block_now`, `POST /api/unblock_now`
- `GET /api/events` (SSE)

## 장치 선택 문제 해결
- `config.json`의 `internal_mic_name_regex`를 변경해 내장 마이크 이름과 매칭되도록 조정하세요.
- 기본값: `Microphone Array|Internal|Built-in|내장|Array|Mikrofonrekke.*Intel`

## 동작 흐름
1. 오디오 모니터링 (내장 마이크 고정)
2. threshold 초과 + debounce 조건 충족 시 카운트
3. 1~3회 Toast 경고
4. 4회째 방화벽 차단 모드 2분
5. 복구 후 카운터 리셋

## 오디오 캡처 위치
- 기본값: **트레이 앱이 오디오 캡처** (서비스 계정 문제 회피)
- `config.json`의 `audio_source` 값으로 제어 (`tray` 또는 `service`)

## 테스트 체크리스트
- 차단 모드 ON: 브라우저 인터넷 불가
- NoiseGuardTray에서 상태 조회/설정 변경 가능
- 2분 후 인터넷 복구
- 규칙 그룹이 중복 없이 정리됨

## 보안 주의
- LAN 제어를 켤 경우 계정/비밀번호를 외부에 공유하지 마세요.
- 외부 노출 금지, 필요 시 VPN 사용 권장.
