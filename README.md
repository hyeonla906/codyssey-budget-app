# 나만의 용돈 기입장 (Budget App)

Python 표준 라이브러리로 구현한 파일 기반 콘솔 가계부입니다. 거래의 추가·목록·검색·수정·삭제부터 월별 요약, 예산, 카테고리, CSV 가져오기/내보내기까지 제공합니다. 단순한 기능 구현을 넘어 데이터 영구 저장, 입력 검증, 스트리밍 처리와 안전한 파일 교체를 목표로 설계했습니다.

## 1. 실행 환경 및 방법

- Python 3.10 이상을 대상으로 작성했습니다.
- Linux(Ubuntu) 또는 WSL Ubuntu의 터미널 사용을 권장합니다.
- 외부 Python 패키지 설치는 필요하지 않습니다.

프로젝트 최상위 폴더(`README.md`와 `budget_app/`이 있는 위치)에서 실행합니다.

```bash
python3 --version
python3 -m budget_app -help
python3 -m budget_app
```

첫 실행 시 `./data`와 저장 파일 3개가 자동으로 생성됩니다. 생성 결과는 다음과 같이 확인할 수 있습니다.

```console
$ python3 -m budget_app
저장 파일 초기화 완료. -help로 명령어를 확인하세요.
$ ls data
budgets.jsonl  categories.jsonl  transactions.jsonl
```

모든 명령과 하위 명령은 `-help` 옵션을 지원합니다.

```bash
python3 -m budget_app search -help
python3 -m budget_app budget set -help
python3 -m budget_app category add -help
```

과제의 옵션 표기에 맞춰 아래 예시는 단일 하이픈(`-month`, `-limit` 등)을 사용합니다. 이중 하이픈(`--month`, `--limit` 등)도 호환됩니다.

## 2. 프로젝트 구조

```text
codyssey-budget-app/
├── budget_app/
│   ├── __init__.py       # 패키지 정의
│   ├── __main__.py       # python3 -m budget_app 실행 진입점
│   ├── models.py         # 거래 데이터 모델
│   ├── repository.py     # JSONL 파일 입출력, 스트리밍 정렬
│   ├── service.py        # 검증, CRUD, 검색, 요약, 예산, CSV
│   ├── decorators.py     # 공통 예외 처리 및 종료 코드
│   └── cli.py            # 명령어 파싱, 입력, 출력
├── data/                 # 최초 실행 시 자동 생성 (Git 제외)
│   ├── transactions.jsonl
│   ├── categories.jsonl
│   └── budgets.jsonl
├── sample.csv            # 가져오기 테스트용 예제 데이터
├── .gitignore
└── README.md
```

모듈 간 의존 방향은 한쪽으로만 흐릅니다. 저장소는 서비스와 CLI를 알지 못합니다.

```text
__main__.py → cli.py ──→ service.py ──→ repository.py ──→ JSONL 파일 3개
                │             │               │
                │             └───────┬───────┘
                │                     ↓
                │                 models.py (Transaction)
                └→ decorators.py (@handle_errors)
```

`delete -id 실제ID` 명령의 호출 순서 예시입니다.

```text
1. cli.main()                         명령어 해석
2. BudgetService.delete()             해당 ID만 제외하고 거래를 하나씩 전달
3. BudgetRepository.replace_transactions()
4. atomic_text()                      임시 파일에 기록 → 성공 시 원본과 교체
5. cli.main()                         "거래 삭제 성공!" 출력
※ 중간에 예외가 나면 @handle_errors가 안내 메시지와 종료 코드 1로 변환
```

## 3. 주요 기능 및 명령어

모든 예시는 프로젝트 최상위 폴더에서 실행합니다. 실제 거래를 관리할 때는 기본 저장 위치(`./data`)를 사용합니다. 별도 테스트 폴더에서 실행하려면 명령 앞에 `-data-dir` 옵션을 지정하세요.

| 기능 | 명령어 | 동작 |
| --- | --- | --- |
| 거래 추가 | `add` | 대화형 입력 및 생성된 거래 ID 출력 |
| 거래 목록 | `list -limit 10` | 최신 거래 최대 10건 출력 |
| 거래 검색 | `search -category food -type expense` | 여러 조건에 맞는 거래 조회 |
| 월별 요약 | `summary -month 2026-12 -top 3` | 수입, 지출, 잔액, 카테고리별 지출 TOP 3 |
| 예산 설정/조회 | `budget set`, `budget get` | 월 예산 저장 및 조회 |
| 카테고리 관리 | `category add/list/remove` | 등록, 조회, 삭제 |
| 거래 수정 | `update -id 실제ID -amount 9000` | ID 기준으로 지정된 필드 수정 |
| 거래 삭제 | `delete -id 실제ID` | ID 기준으로 거래 삭제 |
| CSV 가져오기 | `import -from sample.csv` | CSV 거래 일괄 등록 |
| CSV 내보내기 | `export -out export.csv -month 2026-12` | 조건에 맞는 거래를 CSV로 저장 |

### 거래 추가 및 조회

```bash
python3 -m budget_app add
python3 -m budget_app list -limit 10
```

`add`는 대화형 방식으로 날짜, 거래 유형, 카테고리, 금액, 메모, 태그를 순서대로 입력받습니다. 다음은 입력 예시입니다.

| 입력 항목 | 예시 |
| --- | --- |
| 날짜 | 2026-12-17 |
| 거래 유형 | expense |
| 카테고리 | food |
| 금액 | 8000 |
| 메모 | 점심 (선택) |
| 태그 | 점심,외식 (선택) |

성공하면 저장 메시지와 고유 거래 ID(UUID)가 출력됩니다. 날짜 형식, 거래 유형, 양수 정수 금액, 등록된 카테고리를 검증합니다. 등록되지 않은 카테고리는 `category list`로 확인하거나 `category add 이름`으로 등록한 뒤 `add`를 다시 실행하세요.

목록의 기본 제한은 20건입니다. 날짜 내림차순으로 출력하며 날짜가 같으면 나중에 저장된 거래가 먼저 나옵니다.

```console
$ python3 -m budget_app list -limit 10
2026-12-17 | income | salary | +50,000원 | ID: 82d100edc4584fed9dd68eade7c65c16 | 메모: 용돈 | 태그: 용돈
2026-12-17 | expense | food | -8,000원 | ID: 9026f51687d74ea7a5d6ea7d8aee7181 | 메모: 점심 | 태그: 점심, 외식
총 2건
```

### 거래 검색

```bash
python3 -m budget_app search -from 2026-12-01 -to 2026-12-31
python3 -m budget_app search -category food -type expense
python3 -m budget_app search -q 점심 -tag 외식
python3 -m budget_app search -from 2026-12-01 -to 2026-12-31 -category food -type expense -q 점심 -tag 외식
```

기간의 시작일과 종료일을 포함합니다. 메모는 대소문자 구분 없이 부분 일치, 태그는 정확히 일치해야 하며 여러 조건은 AND로 결합됩니다. 결과는 최신순으로 출력됩니다.

### 월별 요약 및 예산

```bash
python3 -m budget_app budget set -month 2026-12 -amount 30000
python3 -m budget_app budget get -month 2026-12
python3 -m budget_app summary -month 2026-12 -top 3
```

총수입, 총지출, 잔액(총수입 - 총지출), 카테고리별 지출 TOP N을 출력합니다. 기본 TOP 개수는 5입니다. 예산 사용률은 총지출 / 예산 × 100이며, 예산을 초과하면 경고와 초과 금액이 출력됩니다. 거래가 없는 달은 `데이터 없음`을 표시합니다.

예산을 설정하지 않은 달은 `budget get`이 아래처럼 안내하고, `summary`는 예산 관련 줄을 출력하지 않습니다.

```console
$ python3 -m budget_app budget get -month 2026-12
설정된 예산 없음
$ python3 -m budget_app summary -month 2026-12 -top 3
[2026-12 월별 요약]
총수입: 50,000원
총지출: 8,000원
잔액: 42,000원
카테고리별 지출 TOP 3
  food: 8,000원
```

예산을 초과한 경우의 출력은 7장에 있습니다.

### 카테고리 관리

```bash
python3 -m budget_app category list
python3 -m budget_app category add hobby
python3 -m budget_app category remove hobby
```

중복 등록, 존재하지 않는 카테고리 삭제, 사용 중인 카테고리 삭제를 제한합니다. 마지막 카테고리 역시 삭제하지 못하도록 처리합니다.

사용 중인 카테고리를 삭제하면 거래와 카테고리 모두 그대로 유지됩니다. 삭제하려면 `update`로 해당 거래의 카테고리를 먼저 바꾸어야 합니다.

```console
$ python3 -m budget_app category remove food
입력 또는 데이터 오류: 사용 중인 카테고리는 삭제할 수 없습니다.
입력값과 파일 형식을 확인하세요. -help로 사용법을 확인할 수 있습니다.
```

### 거래 수정 및 삭제

`update`는 대화형 방식이 아닌 **옵션 방식**으로 고정했습니다. 먼저 목록에서 실제 거래 ID를 확인하고 아래 예시의 `실제거래ID`를 교체하세요.

```bash
python3 -m budget_app list
python3 -m budget_app update -id 실제거래ID -amount 9000 -memo 수정
python3 -m budget_app update -id 실제거래ID -date 2026-12-18 -type expense -category food -tags 점심,외식
python3 -m budget_app delete -id 실제거래ID
```

변경할 필드는 `-date`, `-type`, `-category`, `-amount`, `-memo`, `-tags` 중 하나 이상 지정합니다. `-memo ''` 또는 `-tags ''`로 선택 필드를 비울 수 있으며 거래 ID는 유지됩니다. 없는 ID는 오류 처리하고 원본 데이터를 유지합니다.

### CSV 가져오기 및 내보내기

```bash
python3 -m budget_app import -from sample.csv
python3 -m budget_app export -out export.csv -month 2026-12
python3 -m budget_app export -out export.csv -from 2026-12-01 -to 2026-12-31
```

내보내기는 월 조건(`-month`) 또는 기간 조건(`-from`과 `-to` 모두) 중 한 가지 방식으로 지정합니다. 처리 건수를 출력하며 내보낸 CSV는 지정한 경로에 생성됩니다. 잘못된 CSV 행이 포함되면 전체 가져오기를 취소합니다(오류 예시는 5장 참고). 같은 CSV를 다시 가져오면 신규 ID의 별도 거래로 추가되므로 중복 가져오기에 주의합니다. 내보내기 결과가 내부 저장 파일을 덮어쓰지 못하도록 검증합니다.

## 4. 영구 저장 위치 및 데이터 형식

저장 포맷은 **UTF-8 JSONL**입니다. 한 줄에 JSON 객체 하나를 저장합니다.

| 저장 파일 | 용도 | 한 줄의 예시 |
| --- | --- | --- |
| `data/transactions.jsonl` | 거래 내역 | `{"id":"예시ID","type":"expense","date":"2026-12-17","amount":8000,"category":"food","memo":"점심","tags":["외식"]}` |
| `data/categories.jsonl` | 카테고리 목록 | `{"name":"food"}` |
| `data/budgets.jsonl` | 월별 예산 | `{"month":"2026-12","amount":30000}` |

기본 위치는 현재 작업 디렉터리 기준 `./data`입니다. 파일이 없으면 자동 생성하고 카테고리 파일이 없거나 비어 있으면 `food`, `transport`, `rent`, `salary`, `shopping`, `etc`를 기본 등록합니다(초기화 정책 A).

```bash
python3 -m budget_app -data-dir test_data list
```

프로그램이 종료되어도 데이터는 디스크에 남습니다. 새 컴퓨터에서는 기존 저장 파일을 복사하거나 CSV를 이용해 옮길 수 있습니다. 개인 거래가 공개되지 않도록 기본 `data/`와 `test_data/`는 Git 추적에서 제외했습니다. 별도의 저장 폴더 또는 내보낸 실제 거래 CSV도 공개 저장소에 커밋하지 않도록 주의하세요.

### JSONL을 선택한 이유 (CSV와 비교)

| 기준 | JSONL | CSV |
| --- | --- | --- |
| 자료형 | 숫자·문자열·목록을 구분해 저장 | 모두 문자열이라 읽을 때 변환 필요 |
| 태그처럼 값이 여러 개인 필드 | `["점심","외식"]` 그대로 저장 | 쉼표로 합치고 다시 나누는 규칙 필요 |
| 필드 추가 | 줄마다 키 이름이 있어 기본값으로 처리하기 쉬움 | 헤더와 기존 행의 열 구성을 맞춰야 함 |
| 한 줄씩 읽기 | 한 줄이 항상 거래 하나 | 가능하지만 메모에 줄바꿈이 있으면 거래 하나가 여러 줄이 됨 |
| 파일 크기 | 키 이름이 반복되어 큼 | 작음 |
| 엑셀 등에서 열기 | 불편함 | 편리함 |

거래에 정수 금액과 태그 목록이 있고 한 줄씩 읽는 구조이므로, 파일이 커지는 단점을 감수하고 **내부 저장은 JSONL**을 선택했습니다. 엑셀 등 다른 프로그램과 주고받기에는 CSV가 편리하므로 **가져오기/내보내기는 CSV**를 사용합니다.

두 형식 모두 파일 중간의 한 건만 고치기는 어렵습니다. 이 한계는 6장의 대용량 처리에서 설명합니다.

### 거래 데이터 모델

`models.py`의 `Transaction`은 `@dataclass`로 정의됩니다.

| 필드 | 자료형 | 의미 |
| --- | --- | --- |
| id | str | 생성된 고유 거래 ID |
| type | str | income 또는 expense |
| date | str | YYYY-MM-DD |
| amount | int | 0보다 큰 정수 |
| category | str | 등록된 카테고리 |
| memo | str | 메모 (선택, 기본 빈 문자열) |
| tags | List[str] | 태그 목록 (선택, 기본 빈 목록) |

## 5. CSV 스키마 (import / export)

UTF-8, 헤더 포함, 쉼표 구분 형식입니다. 가져오기는 필수 열 4개와 선택 열 2개를 지원하고 내보내기는 항상 아래 6개 열을 출력합니다.

| 열 이름 | 필수 여부 | 설명 |
| --- | --- | --- |
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양수 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표 구분 문자열. 여러 태그는 CSV 인용부호 사용 |

`sample.csv` 예제:

```csv
date,type,category,amount,memo,tags
2026-12-17,expense,food,8000,점심,"점심,외식"
2026-12-17,income,salary,50000,용돈,용돈
```

### 열 순서와 헤더 검증 규칙

열은 위치가 아니라 **헤더 이름**으로 찾습니다.

| 상황 | 처리 |
| --- | --- |
| 열 순서가 다름 (`amount,category,type,date`) | 허용 |
| 선택 열(`memo`, `tags`)이 없음 | 허용 (빈 값으로 저장) |
| 필수 열이 없음 | 전체 취소 |
| 같은 열이 중복되거나 정의되지 않은 열이 있음 | 전체 취소 |
| 행의 열 개수가 맞지 않음 | 줄 번호를 알리고 전체 취소 |

내보내기의 열 순서는 항상 `date,type,category,amount,memo,tags`입니다.

### 가져오기 오류 예시

첫 번째 오류에서 중단하고 줄 번호를 알려줍니다. 앞의 행이 정상이어도 한 건도 저장하지 않습니다. 줄 번호는 헤더를 1줄로 셉니다.

```csv
date,type,category,amount,memo,tags
2026-12-17,expense,food,8000,점심,
2026-12-18,expense,food,abc,간식,
```

```text
입력 또는 데이터 오류: CSV 3줄: 금액은 정수로 입력하세요.
입력값과 파일 형식을 확인하세요. -help로 사용법을 확인할 수 있습니다.
```

날짜가 `2026-13-17`인 경우와 필수 열이 빠진 경우의 첫 줄은 다음과 같습니다.

```text
입력 또는 데이터 오류: CSV 2줄: 날짜는 올바른 YYYY-MM-DD 형식으로 입력하세요.
입력 또는 데이터 오류: CSV 헤더를 확인하세요: date,type,category,amount,memo,tags
```

## 6. 핵심 구현과 설계 이유

### 모델 / 저장소 / 서비스 / CLI 분리

| 구성 | 책임 |
| --- | --- |
| `Transaction` (models.py) | 거래의 데이터 구조 정의 |
| `BudgetRepository` (repository.py) | 파일 생성, 읽기, 쓰기, 안전한 교체, 스트리밍 정렬 |
| `BudgetService` (service.py) | 입력 검증 및 업무 규칙(CRUD, 예산, 검색, 통계) |
| `cli.py` | argparse 명령 해석, 대화형 입력과 결과 출력 |
| `decorators.py` | 공통 예외 처리 및 종료 코드 분리 |

각 계층의 책임을 나누어 저장 방법이나 사용자 인터페이스를 변경할 때 다른 계층에 미치는 영향을 줄였습니다.

### 제너레이터 스트리밍

`read_rows()`는 JSONL 파일을 한 줄씩 읽어 딕셔너리를 `yield row`로 전달합니다. `iter_transactions()`는 각 행을 검증하고 `Transaction` 객체를 `yield tx`로 반환합니다. 전체 거래를 하나의 리스트로 읽지 않습니다.

최신순 정렬은 `iter_latest()`에서 최대 1,000건 단위로 정렬한 임시 파일을 만든 뒤 최대 16개씩 병합합니다. `list_transactions()`는 정렬된 흐름에서 `islice`를 이용해 필요한 개수만 반환합니다. `search()`도 필터링과 정렬에 제너레이터를 사용합니다.

다음은 거래 약 10만 건(16.6MB)에서 측정한 최대 메모리입니다.

| 방식 | 최대 메모리 | 시간 |
| --- | --- | --- |
| 전체를 리스트로 읽어 정렬 (비교용) | 80.6MB | 약 0.5초 |
| 현재 방식: `list_transactions(10)` | 18.9MB | 약 1.8초 |

메모리는 약 1/4로 줄지만 시간은 더 걸립니다. 정렬용 임시 파일을 쓰고 다시 읽는 비용 때문입니다. 10만 건은 1,000건짜리 임시 파일 100개가 되고, 16개씩 병합해 7개로 줄인 뒤 마지막으로 한 번 더 병합합니다. 병합하는 동안 임시 디스크 공간도 필요합니다.

### 대용량(10만 건) 처리와 병목

거래 건수별 명령 실행 시간입니다(3회 중 중앙값, `import`는 1회 측정).

| 명령 | 1천 건 | 1만 건 | 10만 건 | 10만 건에서 시간이 걸리는 이유 |
| --- | --- | --- | --- | --- |
| `summary` | 0.05초 | 0.08초 | 0.43초 | 전체 거래를 한 번 읽음 |
| `add` | 0.06초 | 0.14초 | 1.00초 | 1건을 추가해도 전체 파일을 다시 씀 |
| `list -limit 10` | 0.06초 | 0.14초 | 1.82초 | 10건만 출력해도 전체를 정렬함 |
| `import` | 0.07초 | 0.31초 | 2.57초 | 행마다 카테고리 파일을 다시 읽음 |

측정 환경은 Linux, CPU 2코어, Python 3.13이며 컴퓨터에 따라 값이 달라집니다. `import`는 빈 저장소에 해당 건수를 가져온 시간입니다.

| 병목 | 원인이 되는 구조 | 개선 방향 |
| --- | --- | --- |
| 추가·수정·삭제 | JSONL은 중간의 한 줄만 안전하게 고치기 어려워 전체를 다시 씀 | SQLite처럼 한 건만 수정할 수 있는 저장소로 교체 |
| 목록·검색 | 색인이 없어 항상 전체를 읽고 정렬함 | 날짜 색인 사용, 또는 `list`에서 상위 N건만 유지 |
| 가져오기 | 10만 행 기준 카테고리 파일 읽기만 약 1.1초 | 카테고리를 시작할 때 한 번만 읽어 재사용 |

메모리는 거의 늘지 않지만 **실행 시간은 거래 건수에 비례해 늘어나는 것**이 이 구조의 한계입니다. 개인 용돈 기입장 규모에는 충분하다고 보고 단순한 파일 구조를 유지했습니다. 개선 방향은 아직 구현하지 않았으며, 저장 방식을 바꾸더라도 수정은 주로 `repository.py`에 모입니다.

### 데코레이터

`decorators.py`에서 정의한 `handle_errors()`를 CLI 진입점에 적용했습니다.

```python
@handle_errors
def main() -> int:
```

공통 예외 처리 코드를 한곳에 모아 CLI의 명령 분기에서 반복하지 않도록 했습니다. 입력, 파일, 인코딩, CSV 오류 등을 사용자가 이해하기 쉬운 메시지와 해결 힌트로 출력합니다. 로그 및 실행 시간 측정이 아니라 예외 처리라는 공통 관심사를 선택했습니다.

Traceback은 개발자에게는 유용하지만 사용자가 다음에 할 일을 알려주지 않으므로, 대신 원인과 해결 힌트를 출력합니다. 처리하는 예외는 입력·데이터 오류(`ValueError`, `csv.Error`), 파일 오류(`OSError`), 인코딩 오류(`UnicodeError`), 입력 중단(`EOFError`, `KeyboardInterrupt`)입니다.

#### 예외 처리와 로그를 섞지 않은 이유

| 구분 | 예외 처리 | 로그 |
| --- | --- | --- |
| 읽는 사람 | 사용자 | 개발자 |
| 목적 | 무엇을 고쳐야 하는지 안내, 종료 코드 결정 | 언제 무엇이 실패했는지 기록 |
| 출력 위치 | 화면(stderr) | 로그 파일 |

둘은 바뀌는 이유가 다르므로 `handle_errors`는 예외 처리만 담당합니다. 과제의 공통 관심사(예외 처리·로그·시간 측정) 중 예외 처리를 선택했으므로 현재 버전에는 로그 기능이 없습니다. 로그를 추가한다면 `handle_errors`를 고치지 않고 별도 데코레이터로 만들어, 로그가 예외를 기록한 뒤 다시 전달하고 바깥의 `handle_errors`가 안내하도록 구성할 수 있습니다.

### 타입 힌트

실제 `service.py`의 함수 선언 예시:

```python
def list_transactions(self, limit: int) -> Iterator[Transaction]:
def get_budget(self, month: str) -> Optional[int]:
```

- `list_transactions`: 조회 개수는 정수이고, 거래 객체를 하나씩 반환합니다.
- `get_budget`: 예산이 있으면 정수, 설정하지 않았으면 `None`을 반환합니다. 호출하는 쪽에서 `None`을 처리해야 한다는 사실이 선언만으로 드러납니다.

타입 힌트는 함수의 입출력 계약을 명확히 하지만 자체적으로 값을 검증하지는 않으므로 실제 입력 검증도 별도로 수행합니다.

### 데이터 안전성: 교체, 되돌리기, 백업

#### 1) 안전한 교체

추가·수정·삭제·가져오기는 원본을 직접 고치지 않습니다.

```text
원본 읽기 → 같은 폴더의 임시 파일에 기록 → os.fsync() → os.replace()로 교체
```

#### 2) 실패 시 되돌리기 기준

기준은 `os.replace()`의 성공 여부입니다.

| 실패 시점 | 원본 파일 | 임시 파일 |
| --- | --- | --- |
| 교체 전 (검증 오류, 쓰기 오류, Ctrl+C) | 변경되지 않음 | 자동 삭제 |
| 교체 후 | 새 내용이 저장됨 | 남지 않음 |

교체에 성공한 뒤에는 자동으로 이전 상태로 돌아가지 않습니다. 잘못 삭제한 거래를 되살리려면 아래의 백업이 필요합니다.

#### 3) 백업

자동 백업 기능은 없으므로 직접 복사해 보관합니다. 대량 가져오기나 삭제 전에 실행하는 것을 권장합니다. 거래와 카테고리가 서로 맞아야 하므로 **파일 3개가 든 폴더 전체**를 복사하고, 개인 거래가 Git에 올라가지 않도록 프로젝트 밖에 보관합니다.

```bash
mkdir -p ~/budget_backup
cp -r data ~/budget_backup/$(date +%Y%m%d-%H%M%S)
ls ~/budget_backup
```

#### 4) 복구

현재 데이터를 지우지 않고 옮겨 둔 뒤 백업을 복사합니다. `백업폴더이름`은 위의 `ls` 결과로 바꾸세요.

```bash
mv data ~/budget_backup/before-restore-$(date +%Y%m%d-%H%M%S)
cp -r ~/budget_backup/백업폴더이름 data
python3 -m budget_app list
```

파일이 손상되면 프로그램이 `transactions.jsonl 2줄: ...`처럼 파일과 줄 번호를 알려주고 중단하므로, 이때 백업으로 복구할 수 있습니다.

설계 범위는 단일 프로세스 사용입니다. 동시 실행 잠금과 전원 장애에 대한 완전한 복구는 제공하지 않습니다.

### 종료 코드

| 코드 | 의미 |
| --- | --- |
| 0 | 정상 종료 |
| 1 | 입력값·데이터·파일 처리 오류 |
| 2 | 명령어 또는 인자 오류 |
| 130 | 입력 중단(EOF 또는 Ctrl+C) |

| 상황 | 예시 | 코드 |
| --- | --- | --- |
| 잘못된 값 | `list -limit 0` | 1 |
| 없는 거래 ID | `delete -id not-found` | 1 |
| 사용 중인 카테고리 삭제 | `category remove food` | 1 |
| 없는 파일 | `import -from nofile.csv` | 1 |
| UTF-8이 아닌 파일 | `import -from 다른인코딩.csv` | 1 |
| 숫자가 아닌 옵션 값 | `list -limit x` | 2 |
| 필수 옵션 누락 | `delete` | 2 |
| 입력 중 Ctrl+C | `add` 실행 중 중단 | 130 |

Linux 터미널에서 명령 실행 직후 `echo $?`로 종료 코드를 확인할 수 있습니다.

## 7. 재현 가능한 실행 확인 예제

실제 개인 거래와 섞이지 않도록 새 임시 폴더를 사용합니다. 다음 코드를 프로젝트 최상위 폴더의 Bash 터미널에서 한 번에 실행합니다. `DEMO_DIR`는 실행할 때마다 새로운 임시 디렉터리입니다.

```bash
DEMO_DIR="$(mktemp -d)"
python3 -m budget_app -data-dir "$DEMO_DIR" import -from sample.csv
python3 -m budget_app -data-dir "$DEMO_DIR" list -limit 10
python3 -m budget_app -data-dir "$DEMO_DIR" search -category food -tag 외식
python3 -m budget_app -data-dir "$DEMO_DIR" budget set -month 2026-12 -amount 5000
python3 -m budget_app -data-dir "$DEMO_DIR" summary -month 2026-12 -top 3
python3 -m budget_app -data-dir "$DEMO_DIR" export -out "$DEMO_DIR/export.csv" -month 2026-12
ls -l "$DEMO_DIR"
cat "$DEMO_DIR/export.csv"
```

샘플 파일을 한 번 가져온 직후의 예상 요약 출력:

```text
[2026-12 월별 요약]
총수입: 50,000원
총지출: 8,000원
잔액: 42,000원
카테고리별 지출 TOP 3
  food: 8,000원
예산: 5,000원
예산 사용률: 160.0%
경고: 예산 초과 (3,000원)
```

정상적으로 완료되면 거래, 카테고리, 예산 JSONL 파일 3개와 CSV 파일이 생성됩니다. 가져오기 및 내보내기는 각각 2건, 검색은 1건을 출력합니다. 거래 ID는 실행마다 달라집니다.

오류 처리도 확인할 수 있습니다.

```bash
python3 -m budget_app -data-dir "$DEMO_DIR" delete -id not-found
echo $?
python3 -m budget_app -data-dir "$DEMO_DIR" list
```

존재하지 않는 거래 ID에 대해 오류 메시지와 종료 코드 1이 출력되며 기존 두 거래는 유지됩니다.

## 8. 제출 전 확인사항

- [ ] `python3 -m budget_app -help` 실행 확인
- [ ] add, list, search, summary, budget, category, update, delete, import, export 실행 확인
- [ ] 저장 파일 3개 생성 및 프로그램 재실행 후 데이터 유지 확인
- [ ] 잘못된 입력, 없는 ID, 사용 중인 카테고리 삭제 오류 확인
- [ ] 백업 후 거래를 삭제하고 복구되는지 확인
- [ ] CSV 6개 열과 샘플 데이터 확인
- [ ] 개인 거래 파일이나 실사용 CSV가 Git에 포함되지 않았는지 확인
