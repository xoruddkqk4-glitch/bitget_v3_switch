# week_00-bitget_v3_switch

비트겟 선물 V3 API 기반 **SOXL/USDT 무손절 롱/숏 DCA 헤지모드 자동매매 시스템**

---

## 📌 1. 시스템 개요 (System Overview)

* **대상 거래소 및 종목:** Bitget USDT 선물 마켓 — `SOXL/USDT:USDT`
* **거래 환경 설정:**
  * **레버리지:** 1X (1배율 저위험 운용)
  * **마진 모드:** Cross (교차 마진)
  * **포지션 모드:** Hedge Mode (롱/숏 독립 동시 보유)
* **타임프레임:** 일봉 (Daily Candle, 매일 00:00 UTC / 09:00 KST 일봉 마감 시점 1회 스케줄링 실행)
* **핵심 운용 컨셉:**
  * **A 전략 (Long DCA):** 음봉/급락 시 2회 더미 소진 후 동적 분할 매수 $\rightarrow$ 60일선 조건부 독립 익절
  * **B 전략 (Short DCA):** 양봉/급등 시 2회 더미 소진 후 동적 분할 숏 진입 $\rightarrow$ 60일선 대칭 조건부 독립 익절
  * **Hedge Mode 무손절 독립 운용:** 강제 스위칭 손절 없이, A/B 각 전략이 자신의 청산 목표가에 도달할 때까지 독립적으로 버텨서 익절 탈출

---

## 🛡️ 2. 자금 관리 및 더미(Dummy) 메커니즘

1. **양방향 헤지 동적 1.0 Unit 산출 공식:**
   $$\text{Current Unit Size (\$)} = 
   \begin{cases} 
   \cfrac{\text{Free Margin (실시간 가용 잔고)}}{10.0}, & \text{if 상대편 포지션 보유 중 (양방향 헤지, opposite\_qty > 0)} \\[10pt]
   \cfrac{\text{Total Balance (총 평가 잔고)}}{10.0}, & \text{if 상대편 포지션 없음 (단일 포지션, opposite\_qty = 0)}
   \end{cases}$$
   * 매 진입 시점마다 실시간 잔고를 수집하여 상대편 포지션 유무에 따라 1 Unit 기본 금액을 동적으로 재계산합니다.
   * **최소 주문금액 가드:** 주문금액이 최소 한도(`MIN_ORDER_USD = 5.0 USDT`) 미만일 경우 안전 스킵(Skip)합니다.

2. **유닛 가중치 (실제 매수 회차 기준):**
   * **더미 1~2회차:** $\$0$ (0원 매수, 더미 카운트만 소진)
   * **실제 매수 1~4회차 (`executed_units`: 0~3):** $1.0 \times \text{Unit Size}$ (기본 1 유닛)
   * **실제 매수 5회차 이상 (`executed_units` $\ge 4$):** $1.25 \times \text{Unit Size}$ (비중 확대 유닛 적용)

3. **더미(Dummy) 방어 시스템 및 미완성 더미 리셋:**
   * 새 싸이클 시작 후 진입 조건이 충족되더라도 **1~2회차 신호는 0원 매수(더미 소진)** 처리합니다.
   * **3회차 신호부터 실제 1.0 Unit 주문**을 집행하여, 초입 물리거나 뇌동매매되는 현상을 구조적으로 방지합니다.
   * **더미 상태 목표가 도달 시 싸이클 종료 및 리셋:**
     * 더미 매수 상태(`dummy_count > 0, executed_units == 0`)에서 목표 가격에 도달할 경우, 거래소 실주문 없이 더미 카운트를 `0 / 2`로 초기화하고 현재 싸이클을 종료(가상 완료)한 뒤 새로운 싸이클(`cycle_id + 1`)을 개시합니다.
   * **상대 전략 최초 실전 매수(`BUY_UNIT 1회차`) 체결 시 미완성 더미 리셋:**
     * 어느 한쪽 전략이 새로운 싸이클의 최초 1회차 실전 매수를 체결하면(`executed == 1`), 반대편 전략에 과거 노이즈로 누적되어 있던 미완성 유령 더미(`executed_units == 0 and dummy_count > 0`)를 즉시 **`0 / 2`로 초기화**합니다.
     * 단, 최초 1회차 체결 이후(2회차 이상 추가 매수 진행 중)에 새롭게 발생하는 반대편 더미는 정상적인 헷지(Hedge) 성격의 더미이므로 **리셋되지 않고 안전하게 보존**됩니다.
     * 익절 청산(`SELL_CLEAR`) 시에도 반대편 더미를 초기화하지 않고 그대로 유지합니다.

4. **매도 우선 원칙:**
   * 당일 매도(청산)와 매수 신호가 동시 발생할 경우 **매도를 우선 실행**합니다.
   * 청산 완료 당일 발생한 매수 신호는 **신규 싸이클의 1차 더미**로 이관 처리합니다.

5. **더미(2차) 및 실제 매수(10차) 단일 트랙 시각 인디케이터:**
   * 텔레그램 일일 보고서 및 주문 집행 로그에서 현재 진행 상태를 직관적으로 파악할 수 있도록 단일 트랙 바 제공:
     * `• 매수 차수: [더미: 🟨⬛ ┆ 실제: ⬛⬛⬛⬛⬛⬛⬛⬛⬛⬛] (더미 1/2, 실제 0/10)`
   * 기본적으로 선명한 노란색(`🟨`)과 검정색(`⬛`) 고대비 사각 블록을 적용하며, 설정(`config.py`)에 따라 체크 박스(`☑️`, `⬜`)로도 손쉽게 교체 가능

---

## 📈 3. 전략별 세부 매매 조건

### **A 전략: Long DCA (`strategy/strategy_a_long.py`)**
1. **진입 조건 (`전일비 < 0%` 필수 AND 아래 OR 조건, `ENTRY_DAILY_DIRECTION_FILTER=True` 기본):**
   * 전일 대비 하락($\text{종가}/\text{전일종가} - 1 < 0$) 상태에서:
   * 음봉 $\le -1.5\%$ ($\text{종가}/\text{시가} - 1 \le -0.015$) **OR**
   * 전일 대비 등락률 $\le -3.0\%$ ($\text{종가}/\text{전일종가} - 1 \le -0.030$)
2. **2단계 스마트 트레일링 청산 규칙:**
   * **1단계 확인 (15:54 ~ 15:59 ET, 미국 SOXL 현물 장마감 직전 기준):**
     * **60일선 상승 중:** Target = $SMA_5 \times 1.02$ 이상 다다를 때 $\rightarrow$ **2단계 감시 모드 돌입** (`trailing_mode = True`, 보존선 설정)
     * **60일선 하락 & 완만한 하락 ($\text{낙폭률} > -30\%$):** 현재가가 Target = $SMA_5 \times 0.99$ 이상으로 회복할 때 $\rightarrow$ **즉시 시장가 전량 청산 (반등 시 빠른 본탈)**
     * **60일선 하락 & 과낙폭 ($\text{낙폭률} \le -30\%$):** Target = $SMA_5 \times 1.03$ 이상 다다를 때 $\rightarrow$ **2단계 감시 모드 돌입** (과낙폭 반등 추세 감시)
   * **2단계 5분 주기 감시 (Crontab `3-59/5 * * * *`, `STAGE2_EXIT_MODE=atr_trailing` 기본):**
     * **ATR 고점 트레일링:** 실시간 현재가 $\le$ 2단계 최고가(`trailing_extreme`) $-$ $\text{clamp}(\text{일봉 } ATR_{14} \times 1.0,\; 3\%,\; 12\%)$ **OR**
     * **이익 방어:** 실시간 현재가 $\le$ 최소 이익 보존선(`trailing_base_price × 0.998`) 하회 시 $\rightarrow$ **롱 잔량 익절 청산!** (`STAGE2_EXIT_MODE=ma_cross` 롤백 시 1H 완성봉 5MA 이탈 사용)
     * **보존선 래칫:** 감시 중 일봉 재평가 목표가가 더 높으면 보존선을 상향 (하향 없음) 및 일봉 ATR 최신화

---

### **B 전략: Short DCA (`strategy/strategy_b_short.py`)**
1. **진입 조건 (`전일비 > 0%` 필수 AND 아래 OR 조건, `ENTRY_DAILY_DIRECTION_FILTER=True` 기본):**
   * 전일 대비 상승($\text{종가}/\text{전일종가} - 1 > 0$) 상태에서:
   * 양봉 $\ge +1.5\%$ ($\text{종가}/\text{시가} - 1 \ge +0.015$) **OR**
   * 전일 대비 등락률 $\ge +3.0\%$ ($\text{종가}/\text{전일종가} - 1 \ge +0.030$)
2. **2단계 스마트 트레일링 청산 규칙 (대칭 구조):**
   * **1단계 확인 (15:54 ~ 15:59 ET, 미국 SOXL 현물 장마감 직전 기준):**
   * **60일선 상승 중 (단기 눌림):** Target = $SMA_5 \times 0.98$ 이하 다다를 때 $\rightarrow$ **2단계 감시 모드 돌입** (`trailing_mode = True`, 보존선 설정)
   * **60일선 하락 & 완만한 반등 ($\text{반등폭} < +30\%$):** Target = $SMA_5 \times 1.01$ 이하 다다를 때 $\rightarrow$ **즉시 시장가 전량 청산 (빠른 본탈/약손절)**
   * **60일선 하락 & 과반등 후 깊은 눌림 ($\text{반등폭} \ge +30\%$):** Target = $SMA_5 \times 0.97$ 이하 다다를 때 $\rightarrow$ **2단계 감시 모드 돌입** (눌림 추세 감시)
   * **2단계 5분 주기 감시 (Crontab `3-59/5 * * * *`, `STAGE2_EXIT_MODE=atr_trailing` 기본):**
     * **ATR 저점 트레일링:** 실시간 현재가 $\ge$ 2단계 최저가(`trailing_extreme`) $+$ $\text{clamp}(\text{일봉 } ATR_{14} \times 1.0,\; 3\%,\; 12\%)$ **OR**
     * **이익 방어:** 실시간 현재가 $\ge$ 최소 이익 보존 상한선(`trailing_base_price × 1.002`) 상회 시 $\rightarrow$ **숏 잔량 익절 청산!** (`STAGE2_EXIT_MODE=ma_cross` 롤백 시 1H 완성봉 5MA 돌파 사용)
     * **보존선 래칫:** 감시 중 일봉 재평가 목표가가 더 낮으면 보존선을 하향 (상향 없음) 및 일봉 ATR 최신화


---

## 🗂️ 4. 프로젝트 패키지 구조 (Package Structure)

```text
week_00-bitget_v3_switch/
├── docs/                                  # 계획서 및 명세서 전용 격리 폴더
│   ├── prd/
│   │   └── bitget_v3_switch_prd.md         # 요구사항 명세서 (PRD)
│   └── implementation/
│       └── implementation_plan.md         # 아키텍처 및 상세 구현 계획서
│
├── .agents/                               # 에이전트 실행 규칙 및 특화 스킬 세트
│   ├── rules/
│   │   └── rules.md                       # 터미널 고속 검증 및 커밋 정책
│   └── skills/
│       ├── ask/SKILL.md                   # /ask (코드 수정 없는 질의/계획 모드)
│       ├── apply/SKILL.md                 # /apply (계획서 소스 코드 즉시 반영 모드)
│       ├── git-commit/SKILL.md            # /git-commit (README 이력 갱신 및 커밋/푸시)
│       └── scratchpad/SKILL.md            # /scratchpad (브라우저 시각 검증 모드)
│
├── api/                                   # 거래소 API 연동 계층
│   ├── __init__.py
│   ├── bitget_client.py                   # ccxt 선물 래퍼 (Hedge Mode, 잔고, OHLCV, 모의매매)
│   └── ls_client.py                       # LS 공통모듈 어댑터 (미국 SOXL 현물 일봉·현재가·개장 판정)
│
├── strategy/                              # 지표 계산 및 A/B 전략 로직
│   ├── __init__.py
│   ├── base.py                            # 전략 기본 추상 클래스 (BaseStrategy)
│   ├── indicator.py                       # SMA5, SMA60, 낙폭률/반등폭 산출 모듈
│   ├── strategy_a_long.py                 # Strategy A (Long DCA 조건 판단)
│   └── strategy_b_short.py                # Strategy B (Short DCA 조건 판단)
│
├── manager/                               # 사이클 영속성 및 주문 제어 계층
│   ├── __init__.py
│   ├── cycle_manager.py                   # 더미 및 가중 유닛, 원자적 state.json 제어
│   └── trader.py                          # 매도 우선 원칙 및 주문 집행 통합 오케스트레이터
│
├── utils/                                 # 공용 유틸리티 계층
│   ├── __init__.py
│   ├── logger.py                          # 10MB 자동 로테이팅 및 콘솔 로거
│   ├── excel_logger.py                    # trade_history.xlsx 누적 기록기
│   └── notifier.py                        # 텔레그램 일일 보고 및 에러 알림기
│
├── config.py                              # 시스템 전역 파라미터 및 환경 설정
├── state.json                             # A/B 전략 사이클, 더미, 평단가 영속 파일
├── trade_history.xlsx                     # 거래/더미 이력 엑셀 파일 (자동 생성)
├── main.py                                # 일봉 마감 실행 파이프라인 엔트리 포인트
├── AGENTS.md                              # 프로젝트 루트 상시 규칙 파일
├── .env.example                           # 환경변수 템플릿
├── .gitignore                             # 보안 파일 및 캐시 무시 설정
└── README.md                              # 프로젝트 종합 문서 및 누적 업데이트 이력
```

---

## 🚀 5. 실행 방법 (Usage)

### 1) 환경 설정 (`.env`)
`.env.example` 파일을 복사하여 `.env`를 생성하고 실제 API 키와 텔레그램 토큰을 설정합니다:
```bash
cp .env.example .env
```
*(※ `PAPER_TRADING=true` 설정 시 실제 주문 없이 가상 잔고로 안전하게 파이프라인을 테스트할 수 있습니다.)*

### 2) 단일 즉시 실행 (일봉 1차 테스트용)
```bash
python main.py --run-once
```

### 3) Crontab 5분 주기 실행 (권장: 1차 평가 + 2차 감시 자동화)
리눅스/서버 환경의 `crontab -e`에 5분 주기(`3-59/5 * * * *`)로 등록합니다:
```cron
3-59/5 * * * * cd /var/autobot/bitget_v3_switch && /usr/bin/python3 -u main.py --cron >> /var/autobot/bitget_v3_switch/logs/cron.log 2>&1
```
* **15:54 ~ 15:59 ET (미국장 마감 직전, 서머타임 자동 / 조기폐장일 12:54 ~ 12:59 ET 자동 대응):** 일봉 1차 평가 및 매수 진입 파이프라인 1회 가동 (`3-59/5` 기준 15:58 틱, `*/5` 기준 15:55 틱)
  * `DAILY_SIGNAL_SOURCE=bitget` 롤백 시에는 기존대로 09:10 ~ 09:30 KST
* **그 외 시간대:** 2단계 트레일링 활성 시에만 1시간봉 감시 수행, 비활성 시 **0.1초 즉시 무부하 종료**

### 3-1) 데이터 흐름 (신호 = 미국 현물 / 주문·2단계 = Bitget 선물)
| 구분 | 소스 |
|---|---|
| 일봉 신호 (시가·종가·SMA5·SMA60·ATR14·캔들 등락률·전일비·낙폭/반등) | 미국 SOXL 현물 일봉 (`LS_API_Helper_US_new.GetOhlcv(source="yf_auto")`) + LS 현재가 |
| 판정 봉 | 15:5x ET 조회 시 당일 진행 봉(`iloc[-1]`), 종가는 LS 현재가로 치환 / `candle_date` = ET 거래일(`YYYY-MM-DD`) |
| 주문 수량·기준가·최소 주문금액·평가손익 | Bitget 선물 현재가 (`bitget_client.fetch_last_price`) |
| 2단계 ATR 고점/저점 트레일링 감시·포지션 대조 | Bitget 선물 (일봉 ATR·보존선은 평가 시점 베이시스로 환산) |

* 실전 모드에서 LS 일봉 수집 실패 시 Bitget으로 자동 대체하지 않고 중단 + 경보합니다 (신호 소스가 섞이면 SMA 기준이 바뀜).
* 당일 봉 날짜가 오늘(ET)이 아니면 휴장/데이터 지연으로 보고 평가를 건너뜁니다 (텔레그램 경고 1회).
* 롤백: `.env`에 `DAILY_SIGNAL_SOURCE=bitget` → 기존 09:10 KST Bitget 1D 경로로 복귀 (코드 변경 불필요).
* 일봉 평가 지표는 `state.json`의 `daily_indicators`에 기록되어 대시보드 STATE_SYNC로 전송됩니다.

### 4) 상시 백그라운드 스케줄러 실행 (데몬 모드)
```bash
python main.py --loop
```
* 프로세스를 계속 띄워두고 5분마다 자동으로 틱을 감시합니다.

### 5) 엑셀 손익차트(종합 / V3+ / V3-) 수동 갱신
```bash
python main.py --update-chart
```
* `trade_history.xlsx` 내 매매 기록을 기반으로 상단 통합 KPI 카드 및 3종 콤보 차트(종합/V3+/V3-)를 즉시 재빌드하여 갱신합니다.

---

## 🌐 6. AWS EC2 실전 배포 및 Crontab 설정 가이드

AWS Ubuntu 서버(예: `t3.micro` 프리티어)에서 24시간 365일 무중단으로 자동매매를 구동하는 상세 가이드입니다.

### 1) 서버 생성 및 타임존(Asia/Seoul) 설정
```bash
# 1. 서버 SSH 접속
ssh -i your-key.pem ubuntu@<EC2_공인_IP>

# 2. 서버 타임존을 서울 시각(KST)으로 변경
sudo timedatectl set-timezone Asia/Seoul
date  # KST 확인
```

### 2) 필수 패키지 설치 및 가상환경 구성
```bash
# 시스템 업데이트 및 도구 설치
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-pip python3-venv git

# 프로젝트 클론 및 가상환경 생성
git clone https://github.com/xoruddkqk4-glitch/bitget_v3_switch.git
cd bitget_v3_switch
python3 -m venv venv
source venv/bin/activate

# 의존성 패키지 설치
pip install --upgrade pip
pip install -r requirements.txt
```

### 3) 실전 환경변수 설정 (`.env`)
```bash
cp .env.example .env
nano .env
```
* `BITGET_API_KEY`, `BITGET_SECRET`, `BITGET_PASSPHRASE` 입력
* `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` 입력
* **`PAPER_TRADING=false`** (실제 주문 집행을 위해 반드시 `false`로 변경!)

### 3-1) LS 설정 파일 링크 (일봉 신호 소스 = LS, 필수)
`LS_Common_new.py`는 설정 파일(`./myLS_StockInfo.yaml`)과 토큰(`./ls_real_token.json`)을 **현재 작업 폴더 기준 상대경로**로 읽습니다. 크론·수동 실행 모두 반드시 봇 루트에서 실행하세요.
```bash
ln -s /home/ec2-user/myLS_StockInfo.yaml /var/autobot/bitget_v3_switch/myLS_StockInfo.yaml
chmod 600 /home/ec2-user/myLS_StockInfo.yaml
```
* 로컬의 `myLS_StockInfo.yaml`·`ls_real_token.json`은 서버로 업로드하지 않습니다 (링크 덮어쓰기 방지, `.gitignore` 등록됨).
* 크론은 yaml을 읽을 수 있는 `ec2-user` crontab에 등록합니다.
* 같은 앱키를 쓰는 봇과 토큰 동시 재발급을 피하도록 실행 시각을 분리합니다 (장기투자 15:54 / 떨사오팔 15:56 / v3-switch 15:58).

배포 전 점검:
```bash
cd /var/autobot/bitget_v3_switch
ls -l myLS_StockInfo.yaml                     # -> /home/ec2-user/myLS_StockInfo.yaml
python3 -c "import LS_Common_new as c; c.SetChangeMode('REAL'); import LS_API_Helper_US_new as u; print('현재가', u.GetCurrentPrice('SOXL')); print(u.GetOhlcv('US','SOXL',5,source='yf_auto').tail(3)); print('장중', u.IsMarketOpen())"
PAPER_TRADING=true python3 main.py --run-once --force
```

### 4) Crontab 5분 주기 등록
```bash
crontab -e
```
맨 하단에 다음 1줄을 등록합니다 (경로는 `pwd` 및 `which python` 확인값 기준):
```cron
3-59/5 * * * * cd /var/autobot/bitget_v3_switch && /usr/bin/python3 -u main.py --cron >> /var/autobot/bitget_v3_switch/logs/cron.log 2>&1
```

### 5) 로그 실시간 모니터링
```bash
# 크론탭 실행 틱 로그 확인
tail -f /home/ubuntu/bitget_v3_switch/logs/cron.log

# 트레이딩 체결 상세 로그 확인
tail -f /home/ubuntu/bitget_v3_switch/logs/trading.log
```

---

## 📜 변경 및 업데이트 이력 (Cumulative Update History)
- 본 섹션은 `.agents/rules/rules.md` (Rule 4)에 따라 `/git-commit` 실행 시마다 최하단에 누적 기록됩니다.

## [2026-10-07 00:12] 업데이트 이력 (Commit ID: b1a2f34)
- **수정 내용**: 
  - `.agents` 에이전트 실행 규칙 및 커스텀 스킬(`apply`, `ask`, `git-commit`, `scratchpad`) 프로젝트 적용
  - 프로젝트 전역 실행 규칙 파일(`AGENTS.md`) 및 환경 보호 설정(`.gitignore`) 생성
  - 비트겟 V3 스위치 자동매매 시스템 요구사항 명세서(`bitget_v3_switch_prd.md`) 등록
  - GitHub 원격 저장소(`https://github.com/xoruddkqk4-glitch/bitget_v3_switch`) 연동 및 Git 초기화
- **검증 결과**:
  - Git remote 및 `main` 브랜치 설정 정상 검증 완료
  - `.gitignore` API 키 및 환경 파일 격리 규칙 검증 완료
  - 프로젝트 규칙 및 스킬 인식 상태 정상 확인

## [2026-10-07 00:30] 업데이트 이력 (Commit ID: 5d754bf)
- **수정 내용**: 
  - 계획서 파일 격리 보관 정책 수립 및 문서 재배치 (`docs/prd/bitget_v3_switch_prd.md`, `docs/implementation/implementation_plan.md`)
  - 에이전트 실행 규칙(`AGENTS.md`, `rules.md`, `ask/SKILL.md`, `apply/SKILL.md`)에 `docs/` 계획서 격리 원칙 반영
  - 비트겟 V3 스위치 일봉 헤지모드 무손절 DCA 자동매매 시스템 전체 모듈 구현:
    - `config.py` & `.env.example`: 10분할 동적 유닛, 2회 더미 방어, 1.25x 가중치, A/B 전략 파라미터, 모의매매 플래그
    - `utils/`: 일자별 파일 로테이션 로깅(`logger.py`), PRD 규격 엑셀 누적 기록기(`excel_logger.py`), 텔레그램 알림기(`notifier.py`)
    - `api/bitget_client.py`: ccxt 선물 래퍼 (Hedge Mode, Cross Margin, 1X 레버리지, 실시간 잔고/일봉 수집 및 모의 매매 지원)
    - `strategy/`: 추상 클래스(`base.py`), 지표 계산기(`indicator.py` - SMA5, SMA60 방향, 낙폭률/반등폭), Strategy A Long(`strategy_a_long.py`), Strategy B Short(`strategy_b_short.py`)
    - `manager/`: 원자적 상태 파일(`state.json`), 사이클 및 더미 제어(`cycle_manager.py`), 매도 우선 원칙 오케스트레이터(`trader.py`)
    - `main.py`: 일봉 마감(09:00 KST / 00:00 UTC) 단일 실행(`--run-once`) 및 상시 스케줄링(`--loop`) 엔트리 포인트
- **검증 결과**:
  - `python -m compileall -q .` 정적 구문 컴파일 검증 통과 (에러 0건)
  - `python main.py --run-once` 실전 모의 파이프라인 정상 구동 검증 (Bitget 실제 일봉 90개 수집, 지표 산출, 포지션 평가, 엑셀 및 상태 파일 기록 정상 확인)

## [2026-10-07 00:33] 업데이트 이력 (Commit ID: 1621b0d)
- **수정 내용**: 
  - `README.md` 문서 전면 개편: 계획서(PRD 및 구현 계획서) 기반 시스템 개요, 자금 관리 및 더미 방어 메커니즘, A/B 전략 매매 조건, 상세 패키지 디렉터리 구조 및 실행 가이드 추가
- **검증 결과**:
  - 문서 마크다운 렌더링 및 디렉터리/파일 경로 일치 검증 완료

## [2026-10-07 16:42] 업데이트 이력 (Commit ID: 04df543)
- **수정 내용**: 
  - V3+ (Long DCA) 및 V3- (Short DCA) 전략에 **2단계 스마트 트레일링 매도(청산) 시스템** 구현 및 연동:
    - **1단계 확인 (09:10~09:15 KST):** 상승장 익절 및 과낙폭/과반등 익절 시 조기 청산 대신 `trailing_mode` 활성화 및 최소 이익 보존선 설정, 완만한 하락/반등 본탈은 즉시 청산
    - **2단계 5분 주기 감시:** 롱은 4시간봉 5MA 하향 이탈 or 보존선 하회 시 전량 매도, 숏은 4시간봉 5MA 상향 돌파 or 보존선 상회 시 전량 청산
  - `config.py`: 4시간봉 타임프레임(`TIMEFRAME_4H`, `CANDLE_LIMIT_4H`, `SMA_4H_PERIOD`), 일봉 1차 평가 시간 윈도우(09:10~09:15 KST), 슬리피지 버퍼(0.2%) 설정 추가
  - `strategy/indicator.py`: 4시간봉 5MA 산출 및 롱 하향 이탈/숏 상향 돌파 감지 메서드(`calculate_4h`) 구현
  - `strategy/strategy_a_long.py` & `strategy/strategy_b_short.py`: 1차 평가(`check_stage1_exit_signal`) 및 2차 평가(`check_stage2_exit_signal`) 분리 구현
  - `manager/cycle_manager.py` & `state.json`: 트레일링 모드 및 보존선 영속 필드 추가, 청산 리셋 연동
  - `manager/trader.py`: 트레일링 활성 전략 신규 매수 진입 방지 및 5분 주기 전용 감시 파이프라인(`process_stage2_monitoring`) 구현
  - `main.py`: Crontab(`*/5 * * * *`) 최적화 초경량 틱 모드(`--cron`), 5분 상시 루프(`--loop`), 2단계 감시 테스트(`--stage2`) 추가
- **검증 결과**:
  - `python -m py_compile` 전 파일 구문 컴파일 오류 0건 통과
  - `python main.py --cron` 5분 틱 모드 검증 완료 (트레일링 미활성 시 0.1초 만에 무부하 정상 종료)
  - `python main.py --run-once` 실제 Bitget SOXL 캔들 수집 및 일봉 1차 파이프라인 정상 가동 확인
  - `python main.py --stage2` 4시간봉 2단계 트레일링 파이프라인 구동 검증 완료

## [2026-10-07 17:52] 업데이트 이력 (Commit ID: 802d580)
- **수정 내용**: 
  - `requirements.txt` 패키지 의존성 파일 신규 생성 (`ccxt`, `pandas`, `python-dotenv`, `openpyxl`, `requests`)
  - `README.md`에 AWS EC2 실전 배포 및 Crontab 5분 주기 등록 상세 가이드(섹션 6) 추가
- **검증 결과**:
  - `requirements.txt` 라이브러리 정합성 확인
  - 마크다운 문서 렌더링 및 명령어 유효성 검증 완료

## [2026-10-07 18:20] 업데이트 이력 (Commit ID: 2a206aa)
- **수정 내용**: 
  - **계좌 총 평가 잔고 및 1.0 Unit 기본 금액 표기**:
    - 거래소 실시간 계좌 총 평가 잔고(`total_balance`)와 분할 계산된 1.0 Unit 기본 금액(`unit_base_usd = total_balance / UNIT_DIVISOR`)을 일봉 마감 보고 및 청산 보고 텔레그램 상단에 명시
  - **한국 서울 기준 시간(KST, UTC+9) 일원화**:
    - `api/bitget_client.py`: 일봉 캔들 타임스탬프(UTC)를 서울 시간(`Asia/Seoul`, `UTC+9`)으로 변환하여 `candle_date`에 저장
    - `main.py`: 보고 기준 일시, 일봉 기준일, 시스템 에러 발생 시각을 모두 `YYYY-MM-DD HH:MM:SS KST`로 일원화
    - `manager/trader.py`: 2단계 트레일링 청산 발생 시 알림 기준 일시를 KST로 일원화
    - `manager/cycle_manager.py`: `state.json` 내 `last_updated` 타임스탬프를 KST 시간으로 기록
  - **각 전략별 실시간 수익금(평가손익 및 누적 실현손익) 상세 표기**:
    - 전략 A(Long DCA) / 전략 B(Short DCA)별로 현재 보유 포지션의 미실현 평가손익(`+$XX.XX USD (+X.XX%)` 또는 `$0.00 USD (0.00%) [포지션 없음]`) 계산 및 출력
    - 청산 시 확정 손익을 영속 저장하기 위해 `manager/cycle_manager.py`에 `record_cycle_realized_pnl()` 메서드와 `cumulative_realized_pnl`, `last_realized_pnl`, `last_realized_pct` 필드 추가
    - 일봉 보고 메시지에 각 전략별 누적 실현손익 및 직전 청산 확정 수익 표기
    - 2단계 트레일링 청산 알림에도 확정 수익금 및 수익률 명시
- **검증 결과**:
  - `python -m py_compile` 전 파일 구문 컴파일 오류 0건 통과
  - `python main.py --run-once` 테스트 실행을 통해 텔레그램 실제 메시지 전송 및 KST 타임스탬프, 평가 잔고, 1 unit 기본 금액, 전략별 수익금 정보 표기 정상 검증 완료

## [2026-10-07 18:25] 업데이트 이력 (Commit ID: ea039b0)
- **수정 내용**: 
  - **런타임 상태 및 히스토리 데이터 Git 추적 제외**:
    - `.gitignore`에 `state.json`, `*.tmp`, `trade_history.xlsx` 등록
    - `git rm --cached`를 통해 실서버(AWS EC2) 런타임 데이터 파일들을 Git 추적 인덱스에서 안전하게 제거
    - AWS EC2 환경에서 봇 동작 중 `git pull origin main` 수행 시 로컬 상태 파일 충돌(conflict) 원천 차단 및 실서버 포지션/평단가 데이터 보호
  - **참조용 기본 상태 템플릿 생성**:
    - 신규 클론 환경 참고용 `state.example.json` 템플릿 파일 추가
- **검증 결과**:
  - `git rm --cached` 수행 후 로컬 물리 파일(`state.json`, `trade_history.xlsx`) 무결성 및 보존 확인 완료
  - `python -m py_compile` 전 파일 구문 컴파일 오류 0건 통과

## [2026-10-07 18:46] 업데이트 이력 (Commit ID: 5e91b2c)
- **수정 내용**: 
  - `떨사오팔봇` 엑셀 양식을 준용한 비트겟 V3 스위치 맞춤형 **'손익차트' 시트 및 3종 콤보 차트 대시보드** 구현:
    - `utils/excel_logger.py`:
      - `TradeHistory` 시트 스키마에 `실현손익 ($)`, `수익률 (%)` 수치 컬럼 추가 및 하위 호환 정규식 파싱(Fallback) 지원
      - `손익차트` 워크시트 자동 생성 및 상단 통합 KPI 요약 카드(누적 실현손익, 청산 완료 건수, 미청산 보유 현황, 기준시각 KST) 배치
      - 일자별 종합 / V3+(Long DCA) / V3-(Short DCA) 일일 손익 및 누적 손익 상세 집계 테이블(A8:G...) 자동 기록
      - `openpyxl` 콤보 차트(BarChart 일일손익 + LineChart 누적손익) 3종 생성 및 앵커링:
        * 차트 1: 종합 실현손익 추이 (`I2`, Royal Blue / Crimson Red)
        * 차트 2: V3+ 전략 (Long DCA) 실현손익 추이 (`I18`, Sky Blue / Navy Blue)
        * 차트 3: V3- 전략 (Short DCA) 실현손익 추이 (`I34`, Soft Orange / Deep Amber)
        * X축 날짜 세로 90도 회전(`rot="-5400000"`), Y축 천단위 구분(`#,##0`), 범례 우측 배치, 폰트 및 테두리 완비
    - `manager/trader.py`:
      - 일봉 1차 즉시 청산 및 4H 2단계 트레일링 청산 집행 시 `excel.append_record`에 확정 `realized_pnl`과 `pnl_pct` 수치 전달 연동
    - `main.py`:
      - 일봉 마감 파이프라인(`run_pipeline`) 완료 시 `excel_logger.update_pnl_chart()` 자동 갱신 연동
      - CLI 인자 `--update-chart` 추가로 언제든 손익차트 시트만 즉시 재빌드/갱신 지원
    - `docs/implementation/pnl_chart_implementation_plan.md`: 손익차트 상세 설계 및 구현 계획서 문서화
- **검증 결과**:
  - `python -m py_compile main.py manager/trader.py utils/excel_logger.py` 구문 컴파일 에러 0건 통과
  - `python main.py --update-chart` CLI 테스트 실행 및 `trade_history.xlsx` 내 '손익차트' 시트 정상 생성 검증 완료

## [2026-10-09 16:55] 업데이트 이력 (Commit ID: 4ea1e1d)
- **수정 내용**: 
  - **일봉 마감 신호 평가 기준점 정상화 (당일 미완성봉 -> 전일 마감 완성봉)**:
    - 문제 원인: 기존 코드가 당일 아침 막 열린 미완성 일봉(`df.iloc[-1]`)을 기준으로 등락률을 산출하여, 전일 발생한 대폭락(-11.13%)이 누락되고 매수/더미 신호가 발생하지 않던 결함 확인
    - `strategy/indicator.py`:
      * `candle_change`(음봉/양봉 여부) 및 `daily_change`(전일비 등락률) 산출 기준을 방금 09:00 마감 완료된 **전일 완성봉(`df.iloc[-2]`)** 및 전전일 종가(`df.iloc[-3]`)로 변경
      * 일봉 5일선(`sma5`), 60일선(`sma60`) 및 60일선 상승 추세 판정도 전일 마감 완성봉 기준으로 일원화
      * 신호 발생 후 주문 집행 및 평가손익 계산에 사용되는 `current_price`는 오늘 실시간 현재가(`df.iloc[-1]`)를 유지
      * 지표 딕셔너리의 `candle_date`에 평가 대상 완성봉 일시(`df['datetime'].iloc[-2]`) 명시
    - `main.py`:
      * 텔레그램 일일 보고서 템플릿에 `일봉 기준일: YYYY-MM-DD (전일 마감 완성봉)` 및 `실시간 현재가 / 기준봉 종가`를 분리하여 명확하게 표기하도록 개선
    - `README.md`: 섹션 3의 A/B 전략 진입 조건 설명에 전일 마감 완성봉 기준 명시
    - `docs/implementation/implementation_plan.md`: 전일 완성봉 기준점 정상화 상세 분석 및 구현 계획서 작성
- **검증 결과**:
  - `python -m py_compile strategy/indicator.py main.py manager/trader.py` 구문 검사 오류 0건 통과
  - Bitget 실제 `SOXL/USDT:USDT` 90일 일봉 데이터 주입 단위 테스트 수행:
    * 기준 완성봉 일시: `2026-10-08 09:00:00 (KST)`
    * 캔들 등락률: `-11.13%`, 전일 대비 등락률: `-11.13%` (어제 폭락 정상 포착)
    * 롱 진입 신호 판정: `Entry signal met: True` (음봉 하락 및 전일비 급락 동시 충족으로 정상 발생 확인)

## [2026-10-10 14:05] 업데이트 이력 (Commit ID: 9b52c7c)
- **수정 내용**: 
  - **더미(2차) 및 실제 매수(10차) 단일 트랙 하이브리드 시각 인디케이터 구현**:
    - `utils/formatters.py` (신규):
      * `format_progress_single_track(dummy_count, executed_units, max_dummy=2, max_units=10)` 함수 구현
      * 하나의 일체형 대괄호 트랙 안에 더미 2칸과 실제 매수 10칸을 구분선(`┆`)으로 연결하고, 우측에 수치 카운트(`(더미 X/2, 실제 Y/10)`)를 병기하는 단일 트랙 하이브리드 인디케이터 바 구현
    - `config.py`:
      * `PROGRESS_FILLED_ICON`: 체결 완료/소진 차수 아이콘 (기본값: 노란색 사각 블록 `🟨`)
      * `PROGRESS_EMPTY_ICON`: 미체결/빈 슬롯 차수 아이콘 (기본값: 검정색 사각 블록 `⬛`)
      * 사용자 선호에 따라 체크 박스(`☑️`, `✅`) 및 빈 네모(`⬜`)로 즉시 스위칭 가능하도록 설정 분리
    - `utils/__init__.py`:
      * `format_progress_single_track` 외부 export 추가
    - `main.py`:
      * 텔레그램 일봉 마감 보고서(`summary_msg`)의 전략 A(Long DCA) 및 전략 B(Short DCA) 블록에 `• 매수 차수:` 시각화 바 라인 추가
    - `manager/trader.py`:
      * 일일 주문 집행 로그(`execution_logs`)의 더미 소진 완료, 1차 더미 이관 및 실전 매수 체결 시 실시간 차수 인디케이터 연동
    - `docs/implementation/implementation_plan.md`:
      * 단일 트랙 인디케이터 설계 및 진행 단계별 텔레그램 메시지 예시 문서화
    - `README.md`:
      * 섹션 2 '자금 관리 및 더미 메커니즘'에 단일 트랙 시각 인디케이터 안내 명시
- **검증 결과**:
  - `python -m py_compile config.py utils/formatters.py utils/__init__.py manager/trader.py main.py` 전 파일 구문 컴파일 오류 0건 통과
  - 0단계 초기 상태부터 12단계 풀매수 완료까지 단계별 인디케이터 문자열 생성 및 정렬 정상 동작 검증 완료

## [2026-10-11 12:10] 업데이트 이력 (Commit ID: a76c82c)
- **수정 내용**: 
  - **양방향 헤지 동적 자금 관리 (Free Margin 1/10 & Total Balance 1/10) 구현**:
    - 상대편 포지션 보유 중(`opposite_qty > 0`, 양방향 헤지 상태): 남은 **가용 잔고(Free Margin)의 1/10**을 기본 유닛으로 계산하여 가용 잔고 안에서 안정적인 10차수 DCA 분할 매수 지속
    - 상대편 포지션 미보유(`opposite_qty == 0`, 단일 포지션 상태): **총 평가 잔고(Total Balance)의 1/10**을 기본 유닛으로 계산
    - 한쪽 포지션 익절 청산 완료 시 잔여 포지션의 후속 차수는 단일 포지션 기준으로 자동 복귀되어 **마틴게일식 대형 유닛이 투입되는 평단가 희석 효과** 달성
    - `config.py`: Bitget 선물 최소 주문 한도(`MIN_ORDER_USD = 5.0`) 상수 추가
    - `api/bitget_client.py`: `fetch_account_balance()` 메서드 구현 (총 평가 잔고 및 실시간 가용 잔고 동시 반환, 모의 매매 시 실감형 가용 잔고 산출)
    - `manager/trader.py`:
      * 롱/숏 실전 매수 진입부에서 상대편 포지션 보유 여부 검사 및 `unit_base_usd` 동적 분기
      * 주문 금액이 5 USDT 미만일 경우 `Insufficient Margin` 방지 및 안전 스킵(`MIN_ORDER_USD` 가드)
    - `main.py`: 일봉 마감 텔레그램 보고서에 실시간 가용 잔고 및 단일/헤지 기준 1.0 Unit 기본 금액 동시 표기
  - **상대 전략 실제 매수(`BUY_UNIT`) 체결 시 미완성 더미 0/2 즉시 초기화 메커니즘 구축**:
    - 과거 단발성 노이즈로 누적된 유령 더미(Ghost Dummy)가 추세 반전 시 방어벽을 조기 소진하는 결함 원천 차단
    - 어느 한쪽 전략이 실제 매수를 체결하면, 반대편 전략의 미완성 더미(`executed_units == 0 and dummy_count > 0`)를 즉시 **`0 / 2`로 리셋**하여 시장 국면 전환 반영
    - 익절 청산(`SELL_CLEAR`) 시에는 반대편 더미를 유지하며, 상대 매수 체결 이후 발생한 신호는 정상 더미로 누적
    - `manager/cycle_manager.py`: `reset_incomplete_dummy()` 메서드 구현 및 상태 파일(`state.json`) 원자적 저장
    - `manager/trader.py`: 실전 매수 체결 직후 상대 전략 미완성 더미 초기화 호출 및 텔레그램 로그/엑셀 이력 기록 연동
    - `utils/excel_logger.py`: `RESET_DUMMY` 이벤트 스타일(연노랑 배경) 추가
  - **문서 체계 정비**:
    - `docs/` 디렉터리에 작성 일시(KST)가 포함된 타임스탬프 형식으로 계획서 이관:
      * `docs/20261007_1846_pnl_chart_implementation_plan.md`
      * `docs/20261010_1402_indicator_implementation_plan.md`
      * `docs/20261011_1154_dynamic_unit_implementation_plan.md`
    - 빈 `docs/implementation/` 디렉터리 정리 및 `/apply`, `/ask` 스킬 참조 경로 최신화
    - `docs/prd/bitget_v3_switch_prd.md` & `README.md`: 섹션 2 자금 관리 및 더미 메커니즘 수식/명세 갱신
- **검증 결과**:
  - `python -m py_compile config.py api/bitget_client.py manager/cycle_manager.py manager/trader.py utils/excel_logger.py main.py` 구문 컴파일 오류 0건 통과
  - `unittest` 기반 잔고 산출 및 미완성 더미 리셋(`executed_units == 0` 대상만 정확히 초기화) 단위 검증 완료
  - `python main.py --run-once` 일봉 마감 파이프라인 단일 실행 테스트: 실시간 잔고 조회, 단일/헤지 1.0 Unit 산출, 텔레그램 메시지 발송, 엑셀 갱신 전 과정 정상 동작 검증 완료

## [2026-10-11 12:28] 업데이트 이력 (Commit ID: 61986df)
- **수정 내용**: 
  - **텔레그램 일봉 마감 보고서 명칭 정비 ('1차' 삭제)**:
    - 텔레그램 일일 보고서 헤더 명칭을 `📊 [Bitget V3 Switch 일봉 1차 마감 보고]`에서 `📊 [Bitget V3 Switch 일봉 마감 보고]`로 변경하여 직관성 및 명확성 제고
    - `main.py` 및 `config.py`의 '일봉 1차 평가/실행' 관련 주석 및 로그 표기를 '일봉 마감 평가/실행'으로 일관되게 정돈
  - **전략별 매수/미매수 판정 사유 상세화 및 집행 내역 블록 집중 표기**:
    - `strategy/strategy_a_long.py` & `strategy/strategy_b_short.py`: `check_entry_signal()`에서 단순 미충족 문구 대신 실제 일봉 등락률과 기준 임계값을 비교한 구체적 수치 사유 반환 (예: `음봉 하락 미달(+0.59% > -1.5%) & 전일비 급락 미달(+0.59% > -3.0%)`, `양봉 상승 미달(+0.59% < +1.5%) & 전일비 급등 미달(+0.59% < +3.0%)`)
    - `manager/trader.py`: 일봉 마감 싸이클 내 전략 A(롱) 및 전략 B(숏)의 판정 상태(조건 미충족, 트레일링 감시 스킵, 더미 소진/이관, 실전 매수 체결, 최소주문금액 미달) 및 상세 사유를 `last_eval_a`, `last_eval_b`에 보관
    - `main.py`: 전략 A/B 블록의 중복 문구를 제거하여 포지션/수익률 현황에만 집중하고, `[금일 집행 내역]` 블록에 전략별 당일 매수/미매수 사유를 단일 집중 표기
  - **텔레그램 HTML 엔티티 이스케이프 및 안전 전송 폴백 구축**:
    - `main.py`: 부등호(`<`, `>`) 및 `&` 기호가 텔레그램 HTML 파서와 충돌하지 않도록 `escape_tg()`를 적용해 안전하게 렌더링
    - `utils/notifier.py`: Telegram API에서 400 Bad Request(HTML 파싱 오류) 발생 시 태그를 자동 제거하고 일반 텍스트 모드로 즉시 재전송하는 Fallback 안전장치 추가
- **검증 결과**:
  - `python -m py_compile config.py strategy/strategy_a_long.py strategy/strategy_b_short.py manager/trader.py main.py utils/notifier.py` 구문 컴파일 오류 0건 통과
  - `python main.py --run-once` 실제 파이프라인 단일 실행을 통한 텔레그램 메시지 생성 및 전송 검증 완료 (`[Notifier] 텔레그램 메시지 전송 성공`)
  - 전략별 매수 미달 사유 및 수치 비교값의 정상 출력 확인 완료

## [2026-10-12 21:05] 업데이트 이력 (Commit ID: ed5e504)
- **수정 내용**: 
  - **헤지모드 실주문 파라미터 적용 및 계정 검증 (`api/bitget_client.py`, `config.py`)**:
    - `hedged=True` 및 청산 시 `reduceOnly=True` 설정으로 Bitget Hedge Mode 시장가 주문(롱 진입 buy/롱 청산 sell, 숏 진입 sell/숏 청산 buy) 체결 보장
    - `_verify_account_mode()` 구현: `posMode='hedge_mode'`, `marginMode='cross'`, 레버리지 1x, 계약단위(`contractSize=1`)를 엄격 검증하여 거래소 환경 불일치 시 사전 차단
  - **실전 모드 가짜 데이터/모의 잔고 매매 원천 차단 (`api/exceptions.py`, `utils/mock_data.py`, `config.py`)**:
    - 실전 모드(`PAPER_TRADING=false`)에서 필수 API 설정 누락 검증(`validate_live_config()`) 실패 시 프로세스 즉시 종료 (Exit Code 2)
    - 시세/잔고/포지션 조회 실패 시 모의 데이터나 가상 잔고로 임의 대체하는 폴백을 전면 제거하고 `DataUnavailableError` 발생으로 안전 중단
  - **주문 → 체결 확인 → 상태/손익/엑셀 기록 순서 일원화 (`api/bitget_client.py`, `manager/trader.py`)**:
    - 시장가 주문 발송 후 `_confirm_order()`로 실제 체결 여부 및 실체결가·수량·수수료를 확인한 `OrderResult` 반환
    - 체결 확인된 수량과 금액에 대해서만 `state.json` 및 `trade_history.xlsx`에 반영하여 부분체결 및 미체결 시의 상태 왜곡 방지
  - **거래소 실제 포지션 대조(Reconciliation) 및 매매 차단 시스템 구축 (`manager/reconciler.py`, `main.py`)**:
    - 일봉 마감 및 2단계 트레일링 감시 시점에 거래소 실제 포지션과 `state.json`의 수량/평단을 자동 대조
    - 불일치(`MISMATCH`) 발생 시 해당 전략만 매매를 차단하고 텔레그램 경보 발송
    - `--reconcile` (대조 결과 출력) 및 `--adopt-exchange` (거래소 포지션 강제 채택 및 복구) CLI 명령어 지원
  - **롱 "완만한 하락장 본전탈출" 조건 개선 (`strategy/strategy_a_long.py`)**:
    - 기존 `<=`(하락 시 추가 청산)에서 `>=`(반등 시 본전 탈출)로 조건식 수정: `current_price >= target_price` (`SMA5 * 0.99` 이상으로 회복 시 즉시 전량 청산)
  - **동적 자금 분할 1/12 적용 및 최대 10회차 상한/가용잔고 상한 (`config.py`, `utils/formatters.py`, `manager/cycle_manager.py`, `manager/trader.py`)**:
    - `UNIT_DIVISOR = 12.0` 적용: 1~4회차(1.0x×4) + 5~10회차(1.25x×6) = 11.5 Unit 소요에 맞춰 0.5 Unit의 안전 버퍼 확보
    - `MAX_EXECUTED_UNITS = 10` 상한 설정으로 최대 10회차 도달 시 추가 매수 중단(`SKIPPED_MAX_UNITS`)
    - `MARGIN_SAFETY_RATIO = 0.95` 적용: 1회 주문금액이 `가용 잔고 × 레버리지 × 0.95`를 초과하지 않도록 자동 제한
    - 단일 트랙 진행바 인디케이터가 10칸(`MAX_EXECUTED_UNITS`)으로 안정적으로 렌더링되도록 수정
  - **2단계 트레일링 보존선 래칫(Ratchet) 메커니즘 구축 (`manager/cycle_manager.py`, `manager/trader.py`, `utils/excel_logger.py`)**:
    - 트레일링 감시 중 일봉 재평가 시 유리한 방향으로만 보존선 갱신(롱: 상향, 숏: 하향). 불리한 가격이나 `IMMEDIATE_EXIT` 결과는 무시하고 포지션 유지
    - 엑셀 기록 시 `TRAIL_RATCHET` 이벤트(연노랑 배경) 연동
  - **4시간봉 2단계 판정 기준 개선 (`strategy/indicator.py`, `strategy/strategy_a_long.py`, `strategy/strategy_b_short.py`)**:
    - `STAGE2_SIGNAL_MODE = "closed_candle"` 기본 적용: 5분마다 실시간가로 최소 보존선 이탈을 즉각 방어하면서, 4H 5MA 추세 이탈은 휩쏘(노이즈) 방지를 위해 마감된 4H 완성봉 종가 기준으로 판정
    - 트레일링 돌입 이후 마감된 4H 봉만 이탈 판정에 인정하도록 타임스탬프 필터링 적용
  - **상태 파일 원자적 저장 및 백업/보호 (`manager/cycle_manager.py`)**:
    - `state.json` 저장 시 임시 파일(`state.tmp`) 작성 후 원자적 교체(`replace`)
    - 저장 전 직전 정상본을 `state.bak.json`에 보관, 손상 발생 시 `state.corrupt_YYYYMMDD_HHMMSS.json`으로 백업하고 덮어쓰기 방지
  - **문서 동기화 및 계획서 보관 (`docs/prd/bitget_v3_switch_prd.md`, `README.md`, `docs/`)**:
    - PRD 및 README에 변경된 1/12 분할 수식, 완만한 하락 본탈 조건, 2단계 트레일링/래칫 규칙 최신화
    - LLM 실행용 Phase 1 및 Phase 2 계획서 보관
- **검증 결과**:
  - `python -m py_compile` 전 파일 컴파일 에러 0건 통과
  - 1/12 분할 계산 및 가용잔고 상한(`MARGIN_SAFETY_RATIO`) 주문 축소 검증 완료
  - 최대 10회차 도달 시 `SKIPPED_MAX_UNITS` 매수 중단 검증 완료
  - 트레일링 돌입 후 보존선 상향 래칫 및 일봉 즉시탈출 신호 무시 검증 완료
  - 4H 진행 중 캔들 노이즈 방어 및 마감 완성봉 이탈 시 정상 청산 검증 완료

## [2026-10-15 09:32] 업데이트 이력 (Commit ID: aa35c58)
- **수정 내용**: 
  - **상대 전략 최초 실전 매수(1회차) 체결 시에만 미완성 더미 리셋 발동 (`manager/trader.py`, `manager/cycle_manager.py`)**:
    - 기존에 실전 매수 회차와 무관하게 매 체결(`_execute_buy`)마다 `reset_incomplete_dummy()`가 호출되어, 롱 1차 체결 후 헷지 목적으로 정상 적립된 숏 1차 더미가 롱 2차 추가 매수 시 불필요하게 0/2로 초기화되던 결함 수정
    - `manager/trader.py`: 체결 회차가 최초 1회차(`executed == 1`)일 때만 상대 전략 과거 유령 더미 초기화를 수행하도록 조건문 강화
    - 롱 2회차 이후 추가 매수(물타기) 시 반대편에서 정상적으로 누적된 숏 헷지 더미는 안전하게 보존 보장
    - `manager/cycle_manager.py`: `reset_incomplete_dummy()`의 독스트링 및 실행 로그를 최초 1회차 실전 매수 맥락에 맞게 명확히 갱신
  - **README 본문 및 설계 명세 동기화 (`README.md`)**:
    - 섹션 2 '자금 관리 및 더미 메커니즘'의 미완성 더미 리셋 규칙에 "최초 1회차 실전 매수 체결 시에만 발동하며, 2회차 이후 반대편 헷지 더미는 보존된다"는 명세를 명확히 반영
- **검증 결과**:
  - `python -m py_compile manager/trader.py manager/cycle_manager.py` 구문 오류 0건 통과
  - 임시 상태 기반 로직 단위 테스트:
    1. 롱 1차 매수 체결(`executed == 1`): 상대 숏 더미 `0 / 2`로 정상 리셋 확인
    2. 숏 헷지 더미 1차 적립 (`dummy_count = 1`)
    3. 롱 2차 매수 체결(`executed == 2`): 숏 헷지 더미 1차(`dummy_count = 1`)가 리셋되지 않고 유지됨 확인 (테스트 전체 통과)

## [2026-10-20 16:17] 업데이트 이력 (Commit ID: 96dcdb9)
- **수정 내용**:
  - **UNIT_DIVISOR 15로 상향 (`config.py`)**:
    - 보유금 추가 계획에 따라 `UNIT_DIVISOR`를 12.0 → 15.0으로 변경
    - 1 Unit 기준금액이 줄어들어 회차당 매수금 감소, 더 많은 분할 매수 여력 확보
  - **텔레그램 일봉 보고서 '금일 집행 내역' 필터링 (`main.py`)**:
    - 동시에 롱/숏 진입 불가하므로, 실제 매수(`BUY_EXECUTED`)가 발생한 포지션만 표시
    - 양쪽 모두 실전 매수 미발생 시 `(금일 실전 매수 집행 없음)` 출력
  - **텔레그램 보고서 포지션 대조 아래 수익률/수익금 요약 추가 (`main.py`)**:
    - 포지션 대조 줄 바로 아래에 보유 중인 포지션의 수량, 평단가, 평가손익(USD, %) 한 줄 요약 표시
    - 예: `└ 롱: 1.4300 Qty @ $114.50 → +5.23 USD (+3.15%)`
    - 보유 포지션 없으면 `└ 보유 포지션 없음` 출력
- **검증 결과**:
  - `python -m py_compile config.py` 구문 오류 0건 통과
  - `python -m py_compile main.py` 구문 오류 0건 통과

## [2026-10-20 20:57] 업데이트 이력 (Commit ID: a4dde33)
- **수정 내용**:
  - **MAX_EXECUTED_UNITS 10 → 13 확대 (`config.py`)**:
    - 싸이클당 실제 매수 최대 회차를 10에서 13으로 확대
    - `UNIT_DIVISOR=15.0` 유지, 가중치 합산 15.25 Unit(101.7%) — 동적 잔고 축소로 실운영 안전
    - `WEIGHTED_UNIT_THRESHOLD=4`, `WEIGHT_NORMAL=1.0`, `WEIGHT_BOOST=1.25` 유지 (Original PRD 2단계 가중치 구조 계승)
    - $10,000 기준 -3% 연속 하락 시뮬레이션: 13회차까지 전부 체결 확인, 잔여 여력 $426(4.3%)
  - **진행바 아이콘 12칸 → 15칸 (`utils/formatters.py`)**:
    - docstring 예시를 더미 2칸 + 실제 13칸 = 총 15칸으로 업데이트
    - `max_units` 기본값은 `int(MAX_EXECUTED_UNITS)` 참조이므로 자동 반영
  - **영향 없는 파일 (config import 자동 반영)**:
    - `manager/cycle_manager.py`, `manager/trader.py`, `main.py`: 최대 회차 판정·메시지 표시 자동 반영
    - `state.json`: 스키마 변경 없음, 기존 `executed_units=2` 그대로 3회차부터 이어서 작동
- **검증 결과**:
  - `python -m py_compile config.py` 구문 오류 0건 통과
  - `python -m py_compile utils/formatters.py` 구문 오류 0건 통과
  - 설정값 확인: `UNIT_DIVISOR=15.0, MAX_EXECUTED_UNITS=13, WEIGHTED_UNIT_THRESHOLD=4, WEIGHT_NORMAL=1.0, WEIGHT_BOOST=1.25`

## [2026-10-22 10:10] 업데이트 이력 (Commit ID: ead0a03)
- **수정 내용**:
  - **2단계 트레일링 돌입 시 최소 이익 보존선(base_price) 기준 개선 (`manager/trader.py`)**:
    - 기존 수식 목표가(`target_price`) 대신, 1차 조건 충족 시점의 실제 체결 가능 시장가(`current_price`)를 반영하도록 보존선 산출 로직 개편
    - **롱 (Strategy A):** `effective_base = max(current_price, target_price)` (밤새 갭상승 시 오리지널 매도 가격을 하한선으로 확보)
    - **숏 (Strategy B):** `effective_base = min(current_price, target_price)` (밤새 급락 시 오리지널 숏 매도 가격을 상한선으로 확보)
    - 2단계 추세 감시 중 주가가 1차 매도가(버퍼 0.2%) 아래로 꺾일 경우 즉시 시장가 방어 매도가 발동되어 오리지널 수익을 100% 온전하게 지키는 비대칭 수익 구조 확립
  - **일봉 재평가 래칫(Ratchet) 갱신 시 시장가 반영 (`manager/trader.py`)**:
    - 트레일링 진행 중 다음날 아침 일봉 마감 재평가 시에도 신규 보존선 후보에 `candidate_base = max(current_price, target_price)` (롱) / `min(...)` (숏)을 적용하여 유리한 방향으로 래칫 갱신 연동
- **검증 결과**:
  - `python -m py_compile manager/trader.py main.py` 구문 오류 0건 통과
  - 롱/숏 단위 로직 시뮬레이션:
    1. 롱 진입 시: 목표가 $100.10 대비 현재가 $106.17 -> 보존선 `$106.17` 정상 산출 (PASS)
    2. 숏 진입 시: 목표가 $98.16 대비 현재가 $95.00 -> 보존선 `$95.00` 정상 산출 (PASS)

## [2026-10-22 12:05] 업데이트 이력 (Commit ID: d80d1dc)
- **수정 내용**:
  - **텔레그램 일봉 마감 보고서 포맷 개편 (A안 액션 중심형 스마트 리포트 적용)**:
    - **정보 중복 완전 해소**: 상단 대조와 전략별 블록에 중복 표시되던 포지션 수량·평단·손익을 전략 카드에만 단 1회 표시하고, 게이지 바 중복 출력을 제거
    - **핵심 변동률(-5.87%) 최상단 독립 강조**: 보고서 상단 `🔥 [핵심 지표]` 블록의 첫 행에 당일 매매 트리거인 전일 완성봉 변동률(`🔻 -5.87% (종가 $98.70)`)을 굵게 배치
    - **용어 일원화 ('소진' → '진입')**: 수동적인 '더미 소진' 표현을 시스템 전체 흐름에 맞추어 **'더미 진입'**, **'더미 1/2 진입'**으로 전면 통일 (`utils/formatters.py`, `manager/trader.py`, `main.py`)
    - **전략별 판단 결과 3단계 순서 통일 (`진입 → 청산 → 조치`)**: 롱/숏 전략 모두 당일 조건 충족 여부와 그에 따른 조치 사항을 일관된 흐름으로 브리핑하도록 `manager/trader.py`의 `_set_eval()` 구조 확장 및 `main.py` 매핑 완료
    - **스마트폰 모바일 줄바꿈 방지 최적화**: 1행 1정보 원칙 적용, 차수 텍스트와 순수 게이지 바(`only_bar=True`)를 2행으로 분리하여 좁은 모바일 화면에서도 꺾임 없이 완벽한 시인성 확보
    - **헤더 축약 및 포지션별 유닛 명시**: 불필요한 기준일시/종목 행을 제거하고, `1.0 Unit` 금액에 현재 포지션 상태를 반영한 `단일(롱) / 헤지(숏)` 동적 라벨링 적용
- **검증 결과**:
  - `python -m py_compile utils/formatters.py manager/trader.py main.py` 구문 오류 0건 통과
  - `format_progress_single_track(1, 0, only_bar=True)` 단위 기능 테스트 정상 통과
  - 원격 EC2 실서버(`/var/autobot/bitget_v3_switch`) SCP 전송 및 `venv` 환경 구문 검증 완료

## [2026-10-22 21:56] 업데이트 이력 (Commit ID: 4abfee8)
- **수정 내용**:
  - **구글 스프레드시트 비동기 Webhook 체결 로거 신규 구현 (`sheets_logger.py`)**:
    - Google Apps Script Webhook URL로 매수/매도/더미 체결 데이터(`log_trade`) 및 일별 자산 스냅샷(`log_snapshot`) 전송 모듈 구축
    - 3초 타임아웃 및 try...except 예외 격리를 적용하여 네트워크 지연이나 구글 API 응답 지연 시에도 기존 매매 루프 및 로컬 엑셀 원장 저장 완벽 보장
    - `strategy_name="v3-switch"`, `exchange="Bitget"` 기본값 연동
  - **로컬 엑셀 원장 기록 시 구글 시트 자동 동기화 (`utils/excel_logger.py`)**:
    - `ExcelLogger.append_history()` 내부에서 로컬 엑셀 저장 직후 `sheet_logger.log_trade()` 호출 연동
    - 이벤트 유형(`BUY`, `BUY_DUMMY`, `SELL`), 체결가, 수량, 실현손익(USD), 수익률(%), 차수 라벨(`{strategy_name} {unit_label}`), 비고(`[{dummy_status}] {note}`) 정규화 매핑 전송
    - 전송 실패 시에도 경고 로그만 남기고 로컬 엑셀 무결성 보장
- **검증 결과**:
  - `python -m py_compile sheets_logger.py utils/excel_logger.py main.py` 구문 오류 0건 통과
  - 원격 EC2 실서버(`/var/autobot/bitget_v3_switch`) 파일 전송(`scp`) 및 가상환경 문법 검증 통과

## [2026-10-22 23:42] 업데이트 이력 (Commit ID: 37e62fc)
- **수정 내용**:
  - **구글 스프레드시트 체결 기록 전송 시 한국 표준시(KST) 타임스탬프 적용 (`sheets_logger.py`)**:
    - EC2 서버 시스템 환경(기본 UTC 등)에 구애받지 않고 구글 시트에 전송되는 체결 일시(`timestamp`)가 한국 표준시(KST, UTC+9)로 정확히 기록되도록 명시적 타임존(`timezone(timedelta(hours=9))`) 적용
    - `now_str = timestamp or datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")` 로직 개편
- **검증 결과**:
  - `python -m py_compile sheets_logger.py` 로컬 구문 검증 완료 (오류 0건)
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch`) SCP 파일 전송 및 venv 환경 구문 검증 완료
  - EC2 crontab 5분 틱 감시 정상 구동 확인

## [2026-10-23 09:48] 업데이트 이력 (Commit ID: e6a77dd)
- **수정 내용**:
  - **스마트 하이브리드 익절 기능 도입 (`config.py`, `strategy/strategy_a_long.py`, `strategy/strategy_b_short.py`)**:
    - 완만한 장세 본전 탈출 조건(숏: 60일선 하락장 & 반등폭 < 30%의 SMA5*1.01 도달 / 롱: 60일선 하락장 & 낙폭률 > -30%의 SMA5*0.99 회복)에서 무조건 즉시 전량 청산하던 기존 로직 개선
    - `HYBRID_TRAILING_MIN_PNL_PCT = 5.0` 설정 상수를 추가하여, 목표가 도달 시점의 미실현 수익률이 +5.0% 이상인 경우 즉시 청산하지 않고 `ENTER_STAGE2`(2단계 4시간봉 5MA 트레일링 감시)로 승격하여 추가 추세 익절을 극대화하도록 개선
    - 수익률이 +5.0% 미만인 본전/약수익 구간에서는 기존대로 `IMMEDIATE_EXIT`를 실행하여 슬리피지 및 반등 위험 없는 안전 본탈 보장
    - 롱(A)과 숏(B) 양방향 대칭 적용 완료
- **검증 결과**:
  - `python -m py_compile config.py strategy/strategy_a_long.py strategy/strategy_b_short.py manager/trader.py main.py` 구문 검증 완료 (오류 0건)
  - 롱/숏 단위 로직 시뮬레이션(고수익 시 `ENTER_STAGE2`, 본탈 구간 시 `IMMEDIATE_EXIT`) 검증 통과 (4건 모두 통과)

## [2026-10-23 09:55] 업데이트 이력 (Commit ID: bb01fe2)
- **수정 내용**:
  - **단독 청산 알림 즉시 발송 (`manager/trader.py`)**:
    - 1차 일봉 마감 청산 및 2차 트레일링 청산 구분 없이, 포지션 전량 청산 완료 즉시 `🎉 [Bitget V3 Switch {label} {익절/본탈/손절} 청산 보고]` 단독 알림 텔레그램 발송 추가
    - 체결 일시, 종목, 청산 사유, 체결 상세(수량, 체결가, 수수료), 확정 손익(USD, %), 계좌 총 잔고 정보 포함
  - **일봉 종합 보고서 청산 실적 최우선 강조 포맷 개선 (`main.py`, `manager/trader.py`)**:
    - 당일 청산 발생 시 진입 평가 신호에 덮어씌워져 `관망 (신호 미발생)`으로 묻히던 현상을 해결하고, 헤드라인에 `🔴 전략 B (숏): [익절 청산 완료] (+21.44%)`가 최우선 표기되도록 로직 개선
    - 청산 완료 당일 신규 진입 신호 발생 시 `[익절 청산 완료] (+21.44%) → 더미 1차 이관 (1/2)`로 청산 실적이 선두에 표기되도록 지원
    - 상단 `🔥 [핵심 지표]`의 평가손익 항목에 `숏 익절완료 (+31.34 USD, +21.44%)`, 하단 `📦 [보유 현황]`에 `미보유 (당일 익절 청산 완료)` 명시
- **검증 결과**:
  - `python -m py_compile main.py manager/trader.py` 구문 검증 완료 (오류 0건)
  - 당일 청산 상태에서의 메시지 렌더링 단위 테스트 통과
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch`) SCP 파일 전송 및 venv 환경 구문 검증 완료

## [2026-10-23 21:28] 업데이트 이력 (Commit ID: 72dd29b)
- **수정 내용**:
  - **구글 스프레드시트 비동기 로거 HTTP 커넥션 풀링(Connection Pooling) 적용 (`sheets_logger.py`)**:
    - `requests.Session()` 인스턴스를 도입하여 매 Webhook 호출 시마다 발생하던 TCP 3-Way Handshake 및 TLS 핸드셰이크 오버헤드 제거
    - 체결 기록(`log_trade`) 및 스냅샷(`log_snapshot`) 전송 지연 시간 대폭 단축
  - **봇 내부 상태 비동기 동기화 메서드 구현 (`sheets_logger.py`)**:
    - `log_bot_state(state_data, strategy_name)` 메서드 신규 추가: 쿨링다운, 공백 예약, 잔고부족 차수 등 봇 내부 상태를 대시보드/구글 시트로 안전하게 비동기 전송
    - 타임아웃(2초) 및 개별 try...except 예외 격리를 통해 전송 실패 시에도 메인 매매 루프 완벽 보장
  - **대용량 원장 데이터 관리 및 속도 최적화를 위한 원격 관리/진단 기능 확장 (`sheets_logger.py`)**:
    - `trigger_monthly_archive(min_retain_rows, target_month)`: 원장 월별 탭 자동 아카이브 원격 실행
    - `trigger_yearly_sharding(target_year)`: 원장 연도별 파일 분리(샤딩) 원격 실행
    - `diagnose_capacity()`: 원장 용량 및 건강도 진단 원격 조회
- **검증 결과**:
  - `python -m py_compile sheets_logger.py utils/excel_logger.py main.py` 전 파일 구문 컴파일 오류 0건 통과
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch`) SCP 파일 전송 및 원격 가상환경 문법 검증 완료

## [2026-10-24 11:04] 업데이트 이력 (Commit ID: 3687fb0)
- **수정 내용**:
  - **구글 시트 웹훅 설정 보안 강화 및 공통 환경변수 통합 로더 구현 (`sheets_logger.py`)**:
    - 소스 코드 내 하드코딩된 웹훅 URL 및 인증 토큰 제거
    - 서버 공통 설정 파일(`/var/autobot/gsheet.env`) 자동 로딩 기능(`_load_env_file`) 추가 (프로세스당 1회 로드, 기설정 환경변수 우선 적용)
    - `GSHEET_WEBHOOK_URL` 및 `GSHEET_AUTH_TOKEN` 환경변수 연동을 통한 유연하고 안전한 인증 체계 확립
    - 웹훅 URL이 설정되었으나 인증 토큰이 누락된 경우 명확한 안내 경고 로그 출력
  - **엑셀/시트 로거 인스턴스 보안 표준화 (`utils/excel_logger.py`)**:
    - `SheetsLogger` 생성 시 하드코딩된 웹훅 URL 및 인증 토큰 제거, 중앙 환경변수 및 `gsheet.env` 자동 연동 체계로 전환
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile sheets_logger.py utils/excel_logger.py` 오류 0건 통과
  - EC2 실서버(`ec2:/var/autobot/bitget_v3_switch/`) SCP 파일 동기화 및 원격 가상환경 문법 검증 완료

## [2026-10-24 11:30] 업데이트 이력 (Commit ID: 0fb61c5)
- **수정 내용**:
  - **구글 시트 연동 체결 데이터 규격화 및 중복 방지 강화 (`sheets_logger.py`, `utils/excel_logger.py`)**:
    - `SheetsLogger.log_trade`: `trade_id`, `event`, `side`, `is_dummy`, `close_all` 파라미터 확장 및 서버 `duplicate` 응답 처리 지원
    - `SheetsLogger.log_bot_state`: 응답 본문의 `status == "success"` 검증을 통한 상태 동기화 신뢰성 개선
    - `utils/excel_logger.py`:
      - 이벤트별 시트 규격 매핑(`_map_sheet_event`) 도입 (`SELL_CLEAR_PARTIAL`은 `close_all=False`, `TRAIL_RATCHET`/`SYNC_*`는 `INFO`로 분리하여 손익 집계 오염 방지)
      - 전략별 포지션 방향 자동 식별(`_side_from_strategy`) 및 비고 내 수수료 추출(`_extract_fee`)
      - 결정론적 SHA1 해시 기반 고유 `trade_id` (`v3-...`) 생성으로 네트워크 재시도 시에도 중복 기록 원천 차단
  - **봇 내부 상태(state.json) 비동기 백그라운드 동기화 구현 (`manager/cycle_manager.py`)**:
    - `_StateSyncPusher` 백그라운드 스레드 워커 구현: `state.json` 저장 시 핵심 필드(`total_qty`, `avg_price`, `executed_units`, `dummy_count`, `trailing_mode` 등)를 구글 시트로 안전하게 비동기 전송
    - 최소 10초 스로틀링, 중복 바디 전송 방지, 데몬 스레드 및 `atexit` 플러시 적용으로 매매 루프 무중단 보장
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile sheets_logger.py utils/excel_logger.py manager/cycle_manager.py main.py` 오류 0건 통과
  - EC2 실서버(`ec2:/var/autobot/bitget_v3_switch/`) SCP 파일 동기화 및 원격 가상환경 문법 검증 완료

## [2026-10-24 13:38] 업데이트 이력 (Commit ID: 21375b9)
- **수정 내용**:
  - **구글 시트 로거 백그라운드 큐 및 로컬 Outbox 장애 격리/재전송 시스템 구축 (`sheets_logger.py`)**:
    - **완전 비동기 백그라운드 워커(`_worker`)**: `queue.Queue` 기반 데몬 스레드 워커를 도입하여 네트워크 지연 및 HTTP 호출이 메인 매매 루프를 절대 방해하지 않도록 개선
    - **로컬 Outbox 보관 및 자동 재시도 (`sheets_outbox_*.jsonl`)**: 전송 실패한 체결/스냅샷을 로컬 JSONL 파일에 자동 보관하고 60초(`OUTBOX_RETRY_SEC`) 주기로 백그라운드 재전송 수행
    - **중복 방지 및 데드 레터 큐 격리**: 서버 `duplicate` 응답 안전 처리 및 50회 연속 실패 시 영구 실패 항목을 `.dead.jsonl`로 안전하게 격리하여 outbox 파일 오염 방지
    - **네트워크 백오프(Backoff)**: 일시적 네트워크 단절 감지 시 30초(`NETWORK_DOWN_BACKOFF_SEC`) 동안 신규 전송을 즉시 outbox에 보관하여 불필요한 타임아웃 지연 원천 차단
    - **안전한 프로세스 종료(`atexit`)**: 봇 종료 시 대기 중인 큐 항목을 최대 5초(`EXIT_FLUSH_SEC`) 동안 플러시 처리하여 유실 방지
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile sheets_logger.py utils/excel_logger.py manager/cycle_manager.py main.py` 오류 0건 통과
  - EC2 실서버(`ec2:/var/autobot/bitget_v3_switch/`) SCP 파일 동기화 및 원격 가상환경 문법 검증 완료






## [2026-10-24 13:58] 업데이트 이력 (Commit ID: 31fff43)
- **수정 내용**:
  - **에이전트 규칙 동기화**: `AGENTS.md`에 규칙 7(`/apply`) 추가, `.agents/rules/rules.md`에 EC2 조건부 자동 배포 절차 반영 (두 파일 규칙 1~7 일치)
  - **매매 로직 검증 및 수정** (계획서: `docs/20261024_1355_trading_logic_review_implementation_plan.md`):
    - 일봉 평가 1일 1회 가드: `last_daily_eval_candle` 영속 기록, 동일 완성봉 재실행 시 매매 없이 종료 (`--run-once --force`로만 재평가). 평가 시간대 09:10~09:30 확대로 실패 시 재시도 가능
    - 2단계 트레일링 감시 중 잔고 조회 실패가 보존선 청산을 막지 않도록 예외 격리
    - `--loop` 모드 틱마다 `cycle_manager.reload()` 호출로 수동 복구 내용 반영
    - 부분 청산 발생 전략은 당일 진입 평가 제외 (`EXIT_PARTIAL`)
    - 일일 보고서 포지션 동기화 줄을 전 전략 `OK/SYNCED` 일 때만 "정상" 표시
    - 전량 청산 직후 잔고 재조회로 반대편 헤지 유닛 산정 정확도 개선
    - `UNIT_DIVISOR` 15 → 16 (13회차 소요 15.25 Unit 대비 0.75 Unit 여유), PRD 수치(16등분, 최대 13회차) 갱신
- **발생한 문제 및 해결**: 하루 2회 평가 시 더미/실전 매수 이중 집행 가능성, 잔고 API 장애 시 청산 불가, 보고서 불일치 오표시를 재현 후 수정
- **검증 결과**:
  - `python -m py_compile` 오류 0건
  - PAPER 모드 임시 state 시나리오 8건 PASS (1일 1회 가드·영속성, 잔고 실패 중 청산, 부분 청산 진입 차단, 청산 후 잔고 재조회, 설정값) — 실제 state.json/엑셀 미변경

## [2026-10-24 14:00] 업데이트 이력 (Commit ID: 12c1df7)
- **수정 내용**: 계획서 Step 8 반영 - 숏 전략(`strategy/strategy_b_short.py`)에 본전 가드 대칭 적용. `BREAKEVEN_GUARD_ENABLED=True`일 때 현재가가 평단×(1-0.2%)보다 높으면(수익 0.2% 미만) 완만한 반등 즉시 청산을 보류. 기본값 `False`라 현재 매매 동작은 변하지 않음
- **검증 결과**: `py_compile` 통과, 가드 OFF 즉시 청산 / ON 수익 0.1% 보류 / ON 수익 0.5% 청산 확인

## [2026-10-25 20:34] 업데이트 이력 (Commit ID: 5a6ac26)
- **수정 내용**:
  - **더미 매수 상태에서 목표가 도달 시 더미 초기화 및 싸이클 종료 구현 (`CLEAR_DUMMY`)**:
    - **전략 청산 신호 평가 로직 확장 (`strategy/strategy_a_long.py`, `strategy/strategy_b_short.py`)**:
      - 실물 포지션이 없고 더미만 진입된 상태(`total_qty <= 0 and executed_units <= 0 and dummy_count > 0`)에서도 시장 국면별 목표 가격(Target Price)을 정상 산출하여 판정하도록 개선
      - 목표가 도달 시 실물 포지션이 없으므로 4H 트레일링에 진입하지 않고 즉시 `action = "CLEAR_DUMMY"` 신호 반환
    - **가상 청산 및 싸이클 초기화 처리 (`manager/trader.py`)**:
      - `CLEAR_DUMMY` 수신 시 거래소 실주문 없이 엑셀 및 구글 시트에 `RESET_DUMMY` 이벤트 기록 (`dummy_status="0 / 2"`, `pnl=0.0`)
      - `reset_cycle()`을 호출하여 `dummy_count = 0`, `cycle_id += 1`로 신규 싸이클 개시 및 전고점/전저점 초기화
      - 텔레그램 `🎯 [Bitget V3 Switch 더미 싸이클 종료 보고]` 단독 알림 즉시 발송
      - 당일 청산 플래그(`cleared_today = True`) 설정으로 동일 봉에서 진입 신호 동시 발생 시 신규 싸이클의 1차 더미로 이관 연계
    - **싸이클 상태 추적 일관성 확보 (`manager/cycle_manager.py`)**:
      - `reset_cycle`에 `last_action` 파라미터 추가하여 `RESET_DUMMY` 상태 및 구글 시트 비동기 동기화 지원
- **검증 결과**:
  - Python 구문 컴파일 검증 완료: `python -m py_compile` 오류 0건 통과
  - 단위 및 통합 시나리오 테스트 100% 통과:
    - 롱/숏 전략 더미 상태에서 목표가 도달 시 `CLEAR_DUMMY` 액션 반환 및 싸이클 초기화 정상 확인
    - 목표가 미달 및 완전 미보유 시 청산 패스 정상 확인
    - 실전 매수 포지션(`executed_units >= 1`) 보유 시 기존 트레일링/즉시 청산 동작 보존 확인

## [2026-10-26 11:05] 업데이트 이력 (Commit ID: bec25d2)
- **수정 내용**:
  - **SOXL 주말 이평선 왜곡 및 더미 조기 청산 방지를 위한 Weekend Freeze(주말 일봉 평가 동결) 시스템 구축**:
    - **설정 옵션 신설 (`config.py`)**:
      - `WEEKEND_FREEZE_ENABLED = True`: 미국 본장 휴장일 주말 일봉 평가 동결 On/Off 플래그 추가
      - `WEEKEND_FREEZE_DAYS = (0, 6)`: 동결 요일(일요일 09:10 KST = 토요일치 캔들, 월요일 09:10 KST = 일요일치 캔들) 명시
    - **일봉 파이프라인 및 크론 틱 동결 가드 반영 (`main.py`)**:
      - `run_cron_tick()`: 일요일 및 월요일 아침 09:10~09:30 시간대 진입 시, 미국 본장 휴장으로 일봉 마감 평가를 동결(Freeze)하고 0.05초 만에 안전 종료
      - `run_pipeline(force=False)`: 일봉 마감 파이프라인 진입부에서 주말 동결 가드를 적용하여 주말 정체 캔들로 인한 이평선 왜곡 및 롱/숏 더미 동시 청산 원천 차단 (테스트 및 긴급 집행 시 `--run-once --force`로 우회 가능)
      - **4시간봉 2단계 트레일링 감시 보존**: 보유 중인 실전 포지션 방어를 위해 2단계 트레일링 감시는 주말에도 5분 주기로 정상 구동
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile config.py main.py` 오류 0건 통과
  - 요일별 시뮬레이션 단위 테스트 100% 통과:
    - 일요일(09:12 KST) 및 월요일(09:12 KST) 일봉 평가 자동 동결(Freeze) 확인
    - 토요일(09:12 KST, 금요일 본장 반영) 및 화요일(09:12 KST, 월요일 본장 반영) 정상 평가(Active) 확인
    - `run_pipeline(force=False)` 주말 자동 스킵 및 `WEEKEND_FREEZE_ENABLED=False` 하위 호환성 확인

## [2026-10-29 23:06] 업데이트 이력 (Commit ID: 996cd9e)
- **수정 내용**:
  - **대시보드 `STATE_SYNC`용 4시간봉 5MA 상승 추세 상태(`trend_riding`) 상시 동기화 구현 (`manager/cycle_manager.py`, `manager/trader.py`, `main.py`)**:
    - `manager/cycle_manager.py`:
      - `update_trend_riding(is_active, prev_close_4h, ma5_4h)` 메서드 신규 추가: 4시간봉 완성봉 종가(`prev_close_4h`) 및 5MA(`ma5_4h`) 기준 상승 추세 여부(`active`), 2단계 트레일링 활성 여부(`stage2_active`)를 `state.json`에 기록하고 변경 시 구글 시트 `STATE_SYNC`로 자동 푸시
      - `_extract_sync_snapshot()` 스냅샷 대상에 `trend_riding` 딕셔너리 포함
    - `manager/trader.py`:
      - 2단계 4시간봉 트레일링 감시(`process_stage2_monitoring`) 수행 시 산출된 4시간봉 완성봉 종가와 5MA를 `update_trend_riding()`으로 즉시 반영
    - `main.py`:
      - 일봉 마감 평가(`run_pipeline`) 직후 및 포지션 미보유/1단계 상태의 매시 첫 5분 크론 틱(`kst_now.minute < 8`)마다 4시간봉 데이터를 조회하여, 보유 수량이 0개일 때도 대시보드에 최신 4시간봉 추세 상태가 동기화되도록 개선
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile main.py manager/cycle_manager.py manager/trader.py` 오류 0건 통과

## [2026-10-31 10:25] 업데이트 이력 (Commit ID: 968f066)
- **수정 내용**:
  - **상태 동기화 워커(`_StateSyncPusher`) 플러시 즉시 처리 및 불필요한 초기 푸시 제거 (`manager/cycle_manager.py`)**:
    - `CycleManager.__init__()` 초기화 시점에 무조건 호출되던 `self._push_state_sync(self.state)` 제거: 5분 주기 크론(`--cron`) 프로세스 기동마다 상태 변경이 없음에도 매번 발생하던 중복 `STATE_SYNC` 웹훅 호출을 차단하고, 실제 상태 저장(`save_state`) 시에만 동기화되도록 최적화
    - `_StateSyncPusher._run()` 스로틀 대기(`_flush_evt.wait`) 중 프로세스 종료 플러시(`_flush_evt.is_set()`) 신호 수신 시 불필요한 루프 재진입 없이 즉시 대기 중인 스냅샷을 전송하도록 개선 및 `_pending is None` 안전 가드 보강
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile manager/cycle_manager.py` 오류 0건 통과
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch/manager/cycle_manager.py`) SCP 파일 전송 및 원격 가상환경 구문 검증 완료

## [2026-11-03 13:37] 업데이트 이력 (Commit ID: 8b58a17)
- **수정 내용**:
  - **4시간봉 대시보드 추세 상태 동기화(`trend_riding`) 인자 및 반환 키 매핑 버그 수정 (`main.py`, `strategy/indicator.py`, `manager/trader.py`)**:
    - `main.py`: `sync_4h_trend_state()` 헬퍼 함수를 신설하여 `bitget_client.fetch_ohlcv(symbol=SYMBOL, timeframe=TIMEFRAME_4H, limit=CANDLE_LIMIT_4H)`로 명시적 키워드 인자를 전달하도록 수정 (`bitget does not have market symbol 4h` 예외 해결) 및 `run_pipeline()`과 `run_cron_tick()`의 중복 동기화 코드를 통합
    - `strategy/indicator.py`: `IndicatorCalculator.calculate_4h()` 반환 딕셔너리에 `closed_close`/`closed_sma5_4h` 외에 하위 호환용 `eval_close`/`sma5` 별칭 키 추가
    - `manager/trader.py`: `process_stage2_monitoring()`에서 4시간봉 완성봉 종가(`closed_close`) 및 5MA(`closed_sma5_4h`)를 명시적으로 우선 참조하여 `update_trend_riding()` 호출
  - **09:18~09:28 KST 크론 틱 중복 일봉 파이프라인 진입 최적화 (`main.py`)**:
    - `run_cron_tick()`에서 일봉 마감 평가 시간대(`09:10~09:30 KST`) 진입 시 당일 평가 대상 완성봉(`expected_eval_candle`)의 평가 완료 여부(`cycle_manager.is_daily_evaluated()`)를 사전 확인
    - `09:13 KST`에 이미 일봉 평가가 정상 완료된 경우 `09:18`, `09:23`, `09:28 KST` 틱에서 `run_pipeline()` 중복 진입(불필요한 거래소 설정·일봉 수집·포지션 대조 API 호출)을 생략하고, 당일 2단계 트레일링 진입 시 지체 없이 즉시 `run_stage2_pipeline()` 감시로 이어지도록 개선 (`09:13 KST` 실패 시 `09:18 KST` 자동 재시도 기능은 그대로 유지)
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile strategy/indicator.py manager/trader.py main.py` 오류 0건 통과
  - 단위 시나리오 테스트(4시간봉 지표 키 매핑, `sync_4h_trend_state` 인자 전달, `09:18 KST` 중복 진입 생략 및 재시도 분기) 3건 전체 통과
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch/`) SCP 파일 전송 및 원격 가상환경 문법 검증 완료

## [2026-11-06 10:52] 업데이트 이력 (Commit ID: 6baa2bd)
- **수정 내용**:
  - **구글 시트 로거(`SheetsLogger`) 비동기 타임아웃 상향 및 GAS 락/일시 오류 재시도 분류 고도화 (`sheets_logger.py`)**:
    - `_send_now()` HTTP 타임아웃을 비동기 워커 모드(`async_mode=True`)에서 최소 `30초`(`max(self.timeout, 30 if self.async_mode else 10)`)로 상향하여 GAS 동시성 락 대기 구간에서도 응답 단절 없이 안정적으로 처리되도록 개선
    - GAS 응답 본문에 `retryable=True`, `code in ("LOCK_TIMEOUT", "INTERNAL_ERROR")` 또는 메시지에 `"서버 처리 중 오류"`, `"락"`, `"잠금"`이 포함된 경우 영구 거부(`reject`) 대신 `"retry"`를 반환하여 로컬 Outbox 큐에 안전하게 보관 후 백그라운드 재전송 수행
    - 웹훅 URL 프리픽스 검사 대소문자 호환(`raw_url.lower().startswith("http")`) 및 인증 토큰 로딩 로직 정리
  - **보안 정책 강화에 따른 원격 관리 웹훅 트리거 비활성화 (`sheets_logger.py`)**:
    - `trigger_monthly_archive()`, `trigger_yearly_sharding()`, `diagnose_capacity()`에서 외부 웹훅(`ARCHIVE_MONTHLY`, `SHARD_YEARLY`, `DIAGNOSE`) 호출을 중단하고 Apps Script 편집기 또는 GAS 시간 트리거에서 직접 실행하도록 안내 메시지 출력 후 `None` 반환으로 전환
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile sheets_logger.py` 오류 0건 통과
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch/sheets_logger.py`) SCP 파일 전송 및 원격 가상환경 구문 검증 완료

## [2026-11-09 21:50] 업데이트 이력 (Commit ID: e3cb085)
- **수정 내용**:
  - **더미 진입(`BUY_DUMMY`) 기록 시 현재가(`current_price`) 반영 (`manager/trader.py`)**:
    - 당일 청산 후 신규 싸이클 1차 더미 이관(`cleared_today`) 및 일반 1·2차 더미 방어 진입(`action_type == "DUMMY"`) 시 `self.excel.append_record()`의 `price` 인자에 `None` 대신 `indicators.get("current_price")`를 전달하도록 개선
    - 로컬 엑셀(`TradeHistory`) 원장 및 구글 시트(`SheetsLogger.log_trade`)의 `BUY_DUMMY` 이벤트에 더미 소진 시점의 기준 현재가가 정확히 기록되도록 보강
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile manager/trader.py` 오류 0건 통과
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch/manager/trader.py`) SCP 파일 전송 및 원격 가상환경 구문 검증 완료

## [2026-11-09 22:32] 업데이트 이력 (Commit ID: 7da9ccd)
- **수정 내용**:
  - **차수별 더미 소진 상세 이력(`dummy_history`) 영속화 및 구글 시트 `STATE_SYNC` 연동 (`manager/cycle_manager.py`, `manager/trader.py`)**:
    - `manager/cycle_manager.py`:
      - `_SYNC_FIELDS`에 `"dummy_history"`를 추가하여 `state.json` 저장 시 구글 시트 대시보드로 차수별 더미 진입 내역이 자동 동기화되도록 확장
      - 전략 기본 상태(`_default_strategy_state`) 및 기존 상태 로드 시 `dummy_history: []` 기본값 보정 추가
      - `consume_dummy(strategy_name, date_str, price=0.0, note="")`: 더미 소진 시 차수(`level`), 일시(`date`), 진입 기준가(`price`), 사유(`note`)를 `dummy_history` 배열에 누적/갱신하도록 개선
      - 반대 포지션 실매수 시 더미 초기화(`reset_dummy_if_no_position`) 및 싸이클 초기화(`reset_cycle`) 시 `dummy_history`도 함께 초기화하도록 반영
    - `manager/trader.py`:
      - 당일 청산 후 1차 더미 이관(`cleared_today`) 및 일반 더미 진입(`action_type == "DUMMY"`) 시 `consume_dummy()`에 `price=float(indicators.get("current_price") or 0.0)`와 진입 사유(`note`)를 함께 전달하도록 연동
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile manager/cycle_manager.py manager/trader.py` 오류 0건 통과
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch/manager/`) SCP 파일 전송 및 원격 가상환경 구문 검증 완료


## [2026-11-10 11:47] 업데이트 이력 (Commit ID: 6923b9f)
- **수정 내용**:
  - **1단계 매도 기준(`ENTER_STAGE2`) 통과 시 설정 비율(`STAGE1_PARTIAL_EXIT_PCT`, 기본 50%) 선(先)익절 및 잔여 물량 2단계 트레일링 전환 (`config.py`, `manager/trader.py`, `utils/excel_logger.py`)**:
    - `config.py`: `STAGE1_PARTIAL_EXIT_PCT = float(os.getenv("STAGE1_PARTIAL_EXIT_PCT", "50.0"))` 및 `STAGE1_PARTIAL_EXIT_RATIO` 상수 신설 (0% 설정 시 분할 없이 전량 2단계 감시, 100% 설정 시 1단계 전량 즉시 익절 지원)
    - `manager/trader.py`: `_execute_stage1_partial_and_enter_stage2()` 메서드를 구현하여 1단계 통과 시 보유 수량의 설정 비율(기본 50%)을 매도 판정 시점 현재가(`current_price`)로 즉시 시장가 청산하고, 실현손익 누적(`record_cycle_realized_pnl`) 및 보유 수량 차감(`reduce_position`) 수행
    - 잔여 물량(기본 50%)에 대해서는 **원래의 1차 수식 목표가(`target_price`)를 최저보존선(`trailing_base_price`)으로 설정**하여 2단계 감시 돌입 (일봉 재평가 래칫 갱신 시에도 신규 1차 목표가 기준으로 유리한 방향 갱신)
    - 소액 포지션 안전 가드: 분할 주문금액 또는 잔여 평가금액이 거래소 최소 주문금액(`MIN_ORDER_USD = $5.0`) 미만인 경우 주문 거절 방지를 위해 분할 없이 전량 2단계 감시로 전환
    - 엑셀 및 구글 시트 원장에 `SELL_CLEAR_PARTIAL`(`STAGE1_{N}PCT_CLEAR`, `close_all=False`) 기록, 손익차트 시트 즉시 갱신 연동 및 텔레그램 단독 알림·일봉 보고서 동적 `%` 표기 적용
  - **2단계 추세 감시 타임프레임 `4h` → `1h` (`1H 5MA`) 전환 및 `0.2%` 이격 버퍼(`STAGE2_MA_BUFFER_PCT`) 도입 (`config.py`, `strategy/indicator.py`, `strategy/strategy_a_long.py`, `strategy/strategy_b_short.py`, `manager/cycle_manager.py`, `docs/prd/bitget_v3_switch_prd.md`)**:
    - `config.py`: `TIMEFRAME_4H = os.getenv("TIMEFRAME_STAGE2", "1h")` 기본값 `"1h"` 적용 및 `STAGE2_MA_BUFFER_PCT = float(os.getenv("STAGE2_MA_BUFFER_PCT", "0.002"))` (`0.2%` 이격 버퍼) 신설
    - `strategy/indicator.py`: `_timeframe_to_ms()` 헬퍼 함수를 추가하여 `"1h"`(`3,600,000 ms`), `"4h"`(`14,400,000 ms`) 등 설정 타임프레임에 맞춰 완성봉 마감 여부를 정확히 산출하도록 개선
    - `strategy_a_long.py` / `strategy_b_short.py`: 2단계 추세 이탈 판정 시 1시간봉 완성봉 종가가 `완성봉 SMA5 × (1 ∓ 0.002)`를 이탈할 때 청산하도록 개선하여, 미국 본장 급변동 시 최대 1시간 내 고점 익절과 평일 낮·주말·미국 휴장일 수평 횡보 노이즈(1~2틱 흔들림) 방어를 동시에 달성
    - `manager/cycle_manager.py`: 대시보드 `STATE_SYNC`(`trend_riding`) 타임프레임 필드에 설정된 `TIMEFRAME_4H`(`"1h"`) 동적 기록
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile config.py strategy/indicator.py strategy/strategy_a_long.py strategy/strategy_b_short.py manager/cycle_manager.py manager/trader.py utils/excel_logger.py main.py` 오류 0건 통과
  - 단위 시나리오 검증(1단계 50% 선익절 및 최저보존선 설정, 1H 완성봉 산출, 수평 횡보 -0.1% 노이즈 홀딩 및 -0.33% 실제 추세 이탈 청산) 전 건 통과
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch/`) SCP 파일 동기화 및 원격 가상환경 문법 검증 완료


## [2026-11-12 10:10] 업데이트 이력 (Commit ID: 3812034)
- **수정 내용**:
  - **일봉 신호 소스 Bitget 1D 선물 → 미국 SOXL 현물 일봉(LS 공통모듈, `yf_auto`) 전환 (`docs/20261112_0950_ls_api_switch_implementation_plan.md` /apply)**:
    - `config.py`: `DAILY_SIGNAL_SOURCE`(`ls` 기본 / `bitget` 롤백), `US_SYMBOL`, `LS_OHLCV_LIMIT`, `LS_CHANGE_MODE`, `DAILY_EVAL_ET_HOUR/START_MIN/END_MIN`(15:54~15:59 ET) 추가
    - `api/ls_client.py`(신규): 미국 현물 일봉(3회 재시도·유효성 검사, `datetime`(ET 거래일)/`timestamp`(ms) 생성), LS 현재가, 미국장 개장 판정 어댑터. LS 모듈은 최초 사용 시 지연 로드(5분 틱마다 토큰 점검 방지)
    - `strategy/indicator.py`: `mode="us_intraday_close"`(장마감 직전 당일 봉 `iloc[-1]` 판정, 종가를 LS 현재가로 치환 후 SMA 계산) / `"bitget_closed"`(기존) 분기, `signal_price`·`exec_price`·`high40`/`low40`·`prev_eval_close` 반환
    - `manager/trader.py`: 판정·싸이클 고저점 갱신 = `signal_price`(현물), 주문 수량·기준가·최소 주문금액·체결가 대체값 = `exec_price`(Bitget 선물)로 가격 역할 분리
    - `api/bitget_client.py`: `fetch_last_price()` 신설 (실전 실패 시 `DataUnavailableError`, PAPER는 신호가 대체)
    - `manager/cycle_manager.py`: `state.json` 최상위 `daily_indicators` 스냅샷(`update_daily_indicators`) 및 `STATE_SYNC` 포함
    - `main.py`: ET 평가 시간대·미국 주말/휴장 가드, 당일 봉 날짜 가드(오늘 ET 아니면 평가 생략 + 텔레그램 경고 1회), ET 날짜 기준 중복 가드, 일봉 보고 기준 표기(`미국 SOXL 현물 · MM/DD ET 장마감 직전`)·현물/Bitget 현재가 병기, 평가손익 Bitget 가격 기준, 실전 LS 실패 시 Bitget 자동 대체 금지
    - LS 공통모듈(`LS_Common_new.py`, `LS_API_Helper_US_new.py`, `LS_API_Helper_KR_new.py`) 저장소 추가, `.gitignore`에 `myLS_StockInfo.yaml`·`ls_*_token.json` 제외
    - `requirements.txt`(`pyyaml`, `pytz`, `yfinance`), `.env.example`(`DAILY_SIGNAL_SOURCE`), README 크론(`3-59/5`)·데이터 흐름·LS 설정 링크 가이드 갱신
- **검증 결과**:
  - 로컬 구문 컴파일 검증 완료: `python -m py_compile main.py config.py api/ls_client.py api/bitget_client.py strategy/indicator.py manager/cycle_manager.py manager/trader.py` 오류 0건, 린트 0건
  - 합성 데이터 검증: 판정 봉 날짜(ET), SMA5 현재가 치환값, `daily_indicators` 스냅샷 JSON, `timestamp` ms 변환(초 단위 버그 발견·수정) 확인
  - EC2 사전 점검: LS 모듈 파일 존재, 원본 `/home/ec2-user/myLS_StockInfo.yaml` 존재 / **봇 루트 yaml 링크 없음, 크론 venv에 `pyyaml`·`yfinance` 미설치** → 실서버 배포 보류 (환경 준비 후 배포 예정)


## [2026-11-12 10:15] 업데이트 이력 (Commit ID: 2ff5f0a)
- **수정 내용**:
  - **EC2 실서버 LS 신호 경로 배포 및 오늘 봉 누락 버그 수정 (`api/ls_client.py`)**:
    - 서버 준비: 크론 venv에 `pyyaml`·`yfinance==0.2.43` 설치(기존 pandas/numpy/requests/ccxt 버전 변경 없음, pytz 기존 설치), `myLS_StockInfo.yaml` 심볼릭 링크 생성 및 원본 `chmod 600`, 교체 대상 파일·`state.json` 백업(`backups/pre_ls_switch_20261112_010910.tgz`)
    - 배포 검증 중 발견: 서버 yfinance 0.2.43이 야후 응답 변경으로 실패 → 공통모듈 야후 직접HTTP 폴백에서 오늘 봉의 `close=None` 행이 제거되어 마지막 봉이 전일로 남음 (15:5x ET 평가가 당일 봉 날짜 가드로 매일 생략될 위험)
    - `fetch_daily_ohlcv`: 마지막 봉이 오늘(ET) 이전이고 평일이면 야후 chart 원본에서 오늘 봉 시가/고가/저가와 `meta.regularMarketPrice` 종가로 보완 (휴장일은 오늘 행이 없어 보완하지 않음 → 날짜 가드가 평가 생략)
- **검증 결과**:
  - 로컬·원격 `py_compile` 통과, 업로드 파일 및 LS 공통모듈 MD5 로컬과 일치
  - EC2 실데이터: 2026-11-11 봉 보완(시가 $64.20), 기준봉 2026-11-11 판정, SMA5 $52.11 / SMA60 $112.72 산출
  - 임시 복사본(텔레그램·구글시트 비활성)에서 `PAPER_TRADING=true --run-once --force` 정상 종료(exit 0): 신호가(현물) $61.47 / 주문 기준가(Bitget) $61.56 분리, `daily_indicators.source == "LS"` 기록 확인
  - 실서버 `state.json` 변경 없음(백업과 MD5 일치), 크론 모드라 프로세스 재기동 불필요
  - 참고: 정규장 외 시간에는 LS 현재가가 시간외 체결가로 응답됨(정규장 종가 $66.03 대비 $61.45) → 15:5x ET 정규장 평가에는 영향 없음


## [2026-11-12 13:58] 업데이트 이력 (Commit ID: d1d9f4e)
- **수정 내용**:
  - **현물 신호 / Bitget 선물 감시 간 가격 단위(베이시스) 불일치 보정**:
    - 문제: 1차 목표가(미국 SOXL 현물 `SMA5 × 배수`)를 그대로 2단계 최저 보존선으로 저장한 뒤 Bitget 선물 현재가와 비교 → 현물·선물 가격 차이가 보존선 버퍼(0.2%)보다 크면 2단계 돌입 직후 즉시 청산되거나 보호선이 느슨해질 위험
    - `manager/trader.py`: `_to_exec_scale()` 신설, 평가 시점 비율(`exec_price / signal_price`)로 목표가를 Bitget 가격 단위로 환산해 `trailing_base_price`에 저장 (2단계 최초 돌입 `_execute_stage1_partial_and_enter_stage2`, 일봉 재평가 래칫 `_handle_trailing_ratchet` 공통). `trailing_target_price`·보고 문구의 1단계 목표가는 현물 기준 유지
    - `strategy/strategy_a_long.py`, `strategy/strategy_b_short.py`: `check_stage1_exit_signal(..., pnl_price)` 인자 추가 → 목표가 도달 판정은 현물, 하이브리드 수익률(`HYBRID_TRAILING_MIN_PNL_PCT` 비교)과 본전 가드(`guard_price`)는 Bitget 가격 대비 평단으로 계산 (미지정 시 기존처럼 판정가 사용)
    - `DAILY_SIGNAL_SOURCE=bitget` 롤백 시 두 가격이 같아 환산 비율 1 → 기존 동작과 동일
- **검증 결과**:
  - 로컬 `python -m py_compile manager/trader.py strategy/strategy_a_long.py strategy/strategy_b_short.py` 오류 0건
  - 시나리오: 롱 평단 100·현물 99.5(목표 도달)·Bitget 110 → `ENTER_STAGE2`(수익률 +10%), Bitget 미지정 시 기존대로 `IMMEDIATE_EXIT`, 숏 대칭 동작 확인, 환산 102 × (99/100) = 100.98 확인
  - EC2 배포: 기존 파일 백업(`backups/pre_basis_fix_20261112_045750.tgz`) 후 SCP 업로드, 원격 venv `py_compile` 통과, MD5 로컬과 일치
  - 실서버 `state.json` 두 전략 모두 `trailing_mode=false` → 기존 보존선 마이그레이션 불필요, 크론(`3-59/5`) 모드라 프로세스 재기동 불필요


## [2026-11-24 13:00] 업데이트 이력 (Commit ID: 8c2b645)
- **수정 내용**:
  - **일봉 롱·숏 동시 진입 방지(1안: 전일비 방향 필터) 구현 계획서 작성 (`docs/prd/20261124_1255_daily_change_direction_filter_plan.md`)**:
    - 2026-11-24 05:58 KST (`2026-11-23` ET, 전일 종가 `$30.88` → 시가 `$44.82` → 종가 `$43.37`, 캔들 `-3.24%` / 전일비 `+40.45%`)에서 롱 실전 5차와 숏 더미 1차가 동시 발생한 원인 분석 및 보완 설계 문서화
    - 1안(롱: `daily_change < 0`, 숏: `daily_change > 0` 방향 필터), `.env` 토글(`ENTRY_DAILY_DIRECTION_FILTER`), 텔레그램 보고서 전일비/캔들 병기, 7개 시나리오 검증 계획 정의
- **검증 결과**:
  - 계획서 문서 작성 완료 (소스 코드 미수정, `/apply` 전 단계)
  - 파이썬 런타임 코드 변경 없음 → AWS EC2 실서버 배포 생략


## [2026-11-24 13:08] 업데이트 이력 (Commit ID: 43a0174)
- **수정 내용**:
  - **일봉 롱·숏 동시 진입 방지 — 전일비(`daily_change`) 방향 필터 구현 및 EC2 실서버 배포 (`docs/prd/20261124_1255_daily_change_direction_filter_plan.md` /apply)**:
    - `config.py`: `ENTRY_DAILY_DIRECTION_FILTER` 환경변수 토글 추가 (기본값 `true`, `.env`에서 `false` 설정 시 기존 `OR` 동작으로 즉시 롤백 가능)
    - `strategy/strategy_a_long.py`: `ENTRY_DAILY_DIRECTION_FILTER` 활성 시 `daily_change >= 0.0`이면 음봉 여부와 무관하게 롱 진입 차단 및 차단 사유 반환 (`전일비 < 0%` 필수)
    - `strategy/strategy_b_short.py`: `ENTRY_DAILY_DIRECTION_FILTER` 활성 시 `daily_change <= 0.0`이면 양봉 여부와 무관하게 숏 진입 차단 및 차단 사유 반환 (`전일비 > 0%` 필수)
    - `main.py`: 텔레그램 일봉 보고서 `일봉 변동률`에 `전일비`와 `캔들` 등락률을 함께 표기하고 아이콘(`🔻`/`🔺`) 기준을 `daily_change`로 정렬
    - `docs/prd/bitget_v3_switch_prd.md`, `README.md`: 섹션 3 A/B 전략 진입 조건 설명 동기화
- **검증 결과**:
  - 로컬 정적 검증: `python -m py_compile config.py strategy/strategy_a_long.py strategy/strategy_b_short.py main.py` 오류 0건 통과
  - 단위 테스트: 7개 시나리오(2026-11-23 `+40.45% / -3.24%` 사례 포함) 일치, `daily_change × candle_change` 63개 조합 동시 진입 0건, `ENTRY_DAILY_DIRECTION_FILTER=false` 롤백 검증 통과
  - AWS EC2 실서버 배포: 기존 파일 백업(`backups/pre_dir_filter_20261124.tgz`), 4개 `.py` 파일 SCP 업로드, 원격 venv `py_compile` 및 시나리오 테스트 통과 (`3-59/5` 크론 모드라 별도 프로세스 재기동 불필요)


## [2026-11-27 11:05] 업데이트 이력 (Commit ID: 2d8ed98)
- **수정 내용**:
  - **미국 현물 일봉 시가(Open) 교차검증 및 진단 로그 추가 (선택지 3번: 현행 매매 로직 유지 + 데이터 검증)**:
    - 배경: 2026-11-25 ET 일봉 보고 `전일비 -2.21% / 캔들 +18.07%` (시가 $27.00, 전일 종가 $32.60, 갭 −17%)에서 롱(필터 통과·조건 미달)과 숏(방향 필터 차단)의 판정 사유가 달라 보여 기준 일관성 및 시가 데이터 오류 여부 점검
    - `config.py`: `OPEN_GAP_ALERT_PCT`(기본 8%), `OPEN_CROSSCHECK_TOL_PCT`(0.5%), `OPEN_SUSPECT_BLOCK_CANDLE`(기본 `false` = 경고·로그만), `BAR_AUDIT_FILE`(`logs/us_bar_audit.jsonl`) 추가
    - `api/ls_client.py`: 일봉 데이터 출처(`open_source`) 기록, `fetch_quote_open()`(LS g3101 시가), `audit_today_open()`(갭 임계 초과 시 야후 원본·LS 교차검증), `audit_bar_report()` 추가 (공통모듈 미수정)
    - `main.py`: 판정 직전 시가 검증 → 시가 의심 시 텔레그램 경고(1시간 쿨다운), `OPEN_SUSPECT_BLOCK_CANDLE=true`일 때만 캔들 조건 무효화, 일봉 평가마다 `logs/us_bar_audit.jsonl` 누적, 일봉 보고 [핵심 지표]에 `시가 검증` 줄 추가, `--audit-bar [YYYY-MM-DD]` 수동 점검 CLI
    - `backtest/entry_rule_backtest.py` 신규: 현행(방향필터 + 캔들/전일비) vs 전일비 단일(±1.5/2/3%) vs 캔들 단일(±1.5%) vs 필터 없음 비교 (실전 `check_stage1_exit_signal` 재사용, 2단계는 일봉 근사), 결과 `backtest/results_entry_rule.csv`
    - `.env.example`, `docs/prd/bitget_v3_switch_prd.md`: 신규 환경변수 및 "미국 현물 당일 시가 검증" 절 추가
- **검증 결과**:
  - 로컬 `python -m py_compile config.py main.py api/ls_client.py backtest/entry_rule_backtest.py` 오류 0건
  - `--audit-bar 2026-11-25`: yfinance·야후HTTP·LS g3204 모두 시가 $27.00 / 저가 $24.61 / 종가 $32.02 일치 → **데이터 오류 아닌 실제 갭(−17.18%)** 확인
  - 백테스트(SOXL 2015-01 ~ 2026-11, 전략별 $10,000): 현행 **+$10,889**(MDD −$5,417) / 전일비±1.5% +$10,336(−$4,846) / 전일비±3% +$7,759(−$3,733) / 캔들±1.5% +$9,173(**−$6,435, 최악**) / 필터 없음 +$13,173(공유 증거금 미반영으로 과대평가 가능) → 현행 진입 기준 유지
  - AWS EC2 실서버 배포: 기존 파일 백업(`backups/pre_open_audit_20261127.tgz`), `config.py`·`main.py`·`api/ls_client.py` SCP 업로드, 원격 venv `py_compile` 통과, MD5 로컬과 일치, 원격 `--audit-bar 2026-11-25` 야후HTTP·LS 시가 일치 (원격 yfinance 미사용 환경), `3-59/5` 크론 모드라 별도 프로세스 재기동 불필요 (11:03 KST 크론 틱 정상)


## [2026-11-27 11:34] 업데이트 이력 (Commit ID: 51bb848)
- **수정 내용**:
  - **`logs/us_bar_audit.jsonl` 최근 2년(730일) 자동 정리 설정 추가**:
    - `config.py`: `BAR_AUDIT_RETENTION_DAYS` 추가 (기본값 `730`일 = 최근 2년, `0` 이하 설정 시 무제한 보관)
    - `main.py`: `append_bar_audit()`에서 매 기록 시 `et_date`(또는 `logged_at_kst`) 기준 `BAR_AUDIT_RETENTION_DAYS`일 이내 레코드와 신규 레코드만 유지해 임시 파일(`us_bar_audit.jsonl.tmp`) 작성 후 `os.replace`로 원자적 교체 (`BAR_AUDIT_RETENTION_DAYS <= 0`일 때는 기존 단순 append 유지)
    - `.env.example`, `docs/prd/bitget_v3_switch_prd.md`: `BAR_AUDIT_RETENTION_DAYS=730` 예시 및 진단 로그 보관 기간·자동 정리 명세 추가
- **검증 결과**:
  - 로컬 정적 검증: `python -m py_compile config.py main.py` 오류 0건 통과
  - 단위 동작 검증: 임시 `.jsonl` 파일에 `2024-01-01`(2년 초과)과 `2026-01-15`(2년 이내) 기록 후 `append_bar_audit()` 호출 시 `2024-01-01` 제거 및 `['2026-01-15', '2026-11-27']` 2줄 유지 확인
  - AWS EC2 실서버 배포: 기존 파일 백업(`backups/pre_audit_retention_20261127.tgz`), `config.py`·`main.py` SCP 업로드, 원격 venv `py_compile` 통과, MD5 로컬과 일치(`e5696063db3f76147f301140b4d06483` / `b6768c5a762b45ab124571b68da4eec8`), `3-59/5` 크론 모드라 프로세스 재기동 불필요 (11:33:03 KST 크론 틱 정상 확인)


## [2026-11-28 11:06] 업데이트 이력 (Commit ID: 4208799)
- **수정 내용**:
  - **미국장 조기폐장(13:00 ET) 대응 일봉 평가 시간대 및 개장 판정 개선 (`api/ls_client.py`, `main.py`)**:
    - `api/ls_client.py`:
      - `US_EARLY_CLOSE_OVERRIDES`, `_US_CLOSE_MEM_CACHE`, 임시 JSON 파일 캐시(`us_market_close_cache.json`, 최대 30일치 유지) 추가
      - `_get_us_market_close_et_rule(target_date)`: 표준 라이브러리 기반 NYSE 정례 조기폐장(7월 3일 월~목, 11월 블랙프라이데이, 12월 24일 월~목 → `13:00 ET`, 주말 `None`, 정규장 `16:00 ET`) 폴백 규칙 구현
      - `get_us_market_close_et(target_date=None)`: 수동 오버라이드 → 메모리 캐시 → 파일 캐시 → `pandas_market_calendars`(설치 시 NYSE 스케줄 조회) → 정례 규칙 폴백 순의 하이브리드 마감 시각 조회 함수 구현
      - `is_us_market_open()`: LS `IsMarketOpen` 조회 실패 시 로컬 시계 폴백이 고정 `16:00 ET` 대신 `get_us_market_close_et(now.date())`를 참조하도록 개선
    - `main.py`:
      - `is_daily_evaluation_window()`: `USE_LS` 활성 시 `ls_client.get_us_market_close_et(et_now.date())`로 마감 시각을 조회하여 평가 시간(`target_hour = close_et[0] - 1`, 정규장 `15:54~15:59 ET` / 조기폐장 `12:54~12:59 ET`)을 동적으로 판정하고 주말·휴장일(`None`) 차단
      - `get_eval_window_label()` 추가 및 `run_cron_tick()` 로그에 `[조기폐장]` 동적 라벨 반영
  - `README.md`: 섹션 5.3 크론 실행 설명에 조기폐장일 `12:54 ~ 12:59 ET` 자동 대응 안내 추가
- **검증 결과**:
  - 로컬 정적·단위 검증: `python -m py_compile api/ls_client.py main.py` 오류 0건 통과, `pandas_market_calendars` 설치 확인(`True`), `get_us_market_close_et` 주요 날짜 검증 통과 (`2026-11-27` 블랙프라이데이 `(13, 0)`, `2026-11-28` 토요일 `None`, `2026-11-30` 정규장 `(16, 0)`, `2026-12-24` 크리스마스 이브 `(13, 0)`), `main.get_eval_window_label()` → `12:54~12:59 ET [조기폐장]` 확인
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch/`) 동기화 및 원격 검증: `api/ls_client.py`·`main.py` MD5 로컬과 일치(`55ba901c4ae6bfd6b16f24f366366861` / `e705ba216ce8f087771b60aedc952f97`), 원격 venv `py_compile` 통과, 원격 venv(`pandas_market_calendars` 미설치 환경)에서 정례 규칙 폴백으로 동일 4개 날짜 및 `12:54~12:59 ET [조기폐장]` 라벨 정상 반환 확인, `3-59/5` 크론 모드라 프로세스 재기동 불필요 및 최근 `cron.log`(`11:03:04 KST` 틱) 정상 확인


## [2026-12-01 08:42] 업데이트 이력 (Commit ID: 7d3b7e0)
- **수정 내용**:
  - **구글 시트 로거(`SheetsLogger`) 종료 플러시·Outbox·원격 명령 폴링 확장 (`sheets_logger.py`, `manager/cycle_manager.py`, `main.py`)**:
    - `sheets_logger.py`: `EXIT_FLUSH_SEC`를 `5.0s` → `15.0s`로 상향하고, `flush_outbox()` 및 전송 중 항목(`_in_flight`) 추적·복구(`_shutdown()`에서 미전송 및 전송 중 항목 outbox 보관·플러시), `_wake_evt` 즉시 기상 처리, 대시보드 원격 명령 큐 조회·적재·응답(`request_command_poll`, `pop_commands`, `ack_command`, `_ingest_pending_commands`, `_poll_commands_once`) 추가
    - `manager/cycle_manager.py`: `_StateSyncPusher`의 종료 플러시 및 `SheetsLogger` 타임아웃을 `5.0s` → `15.0s`(`async_mode=False`)로 상향하고, `flushing` 중 전송 실패 시 무한 재시도 루프 방지, `CycleManager.flush_state_sync()` 추가
    - `main.py`: `_flush_sheets_before_exit()` 추가 및 `--cron`, `--stage2`, `--run-once` 단발 실행 종료 직전에 시트 체결·outbox·상태 동기화(`STATE_SYNC`)를 안전하게 플러시하도록 연동
  - **계획서 폴더(`.plan/`) 이관 및 에이전트 규칙·스킬 경로 동기화 (`AGENTS.md`, `.agents/rules/rules.md`, `.agents/skills/ask/SKILL.md`, `.agents/skills/apply/SKILL.md`, `.plan/`)**:
    - 기존 `docs/` 및 `docs/prd/` 하위의 계획서·PRD 문서 11종을 `.plan/` 디렉터리로 이관하고, 에이전트 규칙 및 `/ask`·`/apply` 스킬의 계획서 저장/참조 경로를 `.plan/` 기준으로 동기화
- **검증 결과**:
  - 로컬 정적 검증: `python -m py_compile main.py manager/cycle_manager.py sheets_logger.py` 오류 0건 통과
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch/`) 배포 및 검증: 기존 파일 백업(`backups/pre_sheets_flush_20261201.tgz`), `main.py`·`manager/cycle_manager.py`·`sheets_logger.py` SCP 업로드, MD5 로컬과 일치(`6a668d1b5aeeb83bb8744268e331f3ab` / `7f6309ff8445210f5ab2da5f89503844` / `647976bf69533fab3a451af9a4b39a6b`), 원격 `py_compile` 통과, `3-59/5` 크론 모드라 별도 프로세스 재기동 불필요 및 최근 `cron.log`(`2026-12-01 08:38:03 KST` 틱) 정상 확인


## [2026-12-01 09:56] 업데이트 이력 (Commit ID: f60533b)
- **수정 내용**:
  - **2단계 청산 기준 개편 — `1H 5MA` → `ATR 고점(저점) 트레일링 + 최소 이익 보존선` (`.plan/2026-12-01_0900_atr_trailing_stage2_plan.md` /apply)**:
    - 배경: SOXL 2년치 실제 1시간봉(12,121개) 분석 결과 기존 `1H 5MA(-0.4%)` 방식은 2단계 진입 건의 `41.5%(27/65건)`가 2시간 이내(중앙 보유 `2.0h`) 일중 노이즈에 조기 청산되던 문제 확인 (`2026-12-01 06:03 KST` 5분 만의 잔량 조기 청산 사례 발생). 시간 지연 없이 순수 가격·변동성 구조만으로 노이즈를 견디도록 개편(2년 시뮬레이션 중앙 보유 `26.0h`, 2시간 내 조기청산 `9.4%`, 총손익 1위)
    - `config.py`, `.env.example`: `STAGE2_EXIT_MODE`(`atr_trailing` 기본 / `ma_cross` 기존 1H 5MA 롤백용), `STAGE2_ATR_PERIOD=14`, `STAGE2_ATR_MULTIPLIER=1.0`, 상·하한 클램프 `STAGE2_ATR_MIN_PCT=0.03`(`3%`) ~ `STAGE2_ATR_MAX_PCT=0.12`(`12%`, 급락 직후 달러 ATR 과대 왜곡 방지), 레거시 폴백 `STAGE2_FALLBACK_TRAIL_PCT=0.06`(`6%`) 추가
    - `strategy/indicator.py`: `IndicatorCalculator.calculate()`에 일봉 `atr`·`atr_pct` 산출 추가, `IndicatorCalculator.get_extremes_since()` 신설로 2단계 돌입 시각(`since_ts`) 이후 시작된 인트라데이 캔들의 최고가/최저가만 정확히 추출(돌입 이전 고가/저가 혼입 차단)
    - `manager/cycle_manager.py`, `state.example.json`: 전략 상태 및 구글 시트 `_SYNC_FIELDS`에 `trailing_extreme`·`trailing_atr` 추가, `set_trailing_mode()` 확장, 신고가/신저가 경신 시에만 저장·동기화하는 `update_trailing_extreme()` 및 일봉 변동성 갱신용 `update_trailing_atr()` 구현
    - `strategy/strategy_a_long.py`, `strategy/strategy_b_short.py`: 롱 `max(최소보존선, 최고가 - 유효ATR폭)` 이하 / 숏 `min(최소보존선, 최저가 + 유효ATR폭)` 이상 도달 시 청산하도록 개편하고 ATR 트레일링 청산과 보존선 방어 청산 사유를 명확히 분리 표기
    - `manager/trader.py`, `main.py`, `README.md`: 현물 일봉 ATR의 Bitget 선물 스케일 환산(`atr_exec`) 및 일봉 재평가 최신화, 5분 주기 극값 추적 연동, 텔레그램 알림/보고서 문구 및 대시보드 `daily_indicators`(`atr14`, `atr14_pct`, `stage2_exit_mode`) 동기화
- **검증 결과**:
  - 로컬 정적 검증: `python -m py_compile config.py strategy/indicator.py strategy/strategy_a_long.py strategy/strategy_b_short.py manager/cycle_manager.py manager/trader.py main.py` 오류 0건 통과
  - 단위 시나리오 5건 전체 통과: ① `2026-12-01` 실전 사례(`$39.23`) 조기청산 방지(`False`) 확인, ② 돌입 이전 봉 고가 무시 및 `$45.00` 고점 래칫 후 ATR 트레일링 익절(`True`) 확인, ③ 반등 실패 시 최소 보존선(`$37.90`) 방어 청산 확인, ④ 숏 대칭 저점 트레일링 확인, ⑤ `ma_cross` 롤백 및 레거시 `state.json` 폴백 동작 확인
  - AWS EC2 실서버(`/var/autobot/bitget_v3_switch/`) 배포 및 원격 검증: 기존 파일 백업(`backups/pre_atr_stage2_20261201.tgz`), 9개 파일 SCP 업로드 및 MD5 로컬과 100% 일치, 원격 venv `py_compile` 통과(`REMOTE_PY_COMPILE_OK`) 및 `atr_trailing` 판정 출력 확인, `3-59/5` 크론 모드 동작 중(`logs/cron.log` `2026-12-01 09:53:03 KST` 틱 정상, 현재 양 전략 `trailing_mode=false`)으로 별도 데몬 재기동 불필요 확인


## [2026-12-15 09:01] 업데이트 이력 (Commit ID: dec448a)
- **수정 내용**:
  - **LS 공통 앱키 봇별 실행 시각 분리 가이드 최신화 (`README.md`)**:
    - 섹션 6.3-1 `LS 설정 파일 링크` 내 토큰 동시 재발급 방지를 위한 봇별 실행 시각 안내를 `(떨사오팔 15:51 / 장기투자 15:52 / v3-switch 15:55 또는 15:58)` → `(장기투자 15:54 / 떨사오팔 15:56 / v3-switch 15:58)`로 갱신
- **검증 결과**:
  - `git diff` 변경 내용 및 마크다운 문법 확인 완료
  - 파이썬 런타임 코드 변경 없음 → AWS EC2 실서버 코드 배포·프로세스 재기동 생략
