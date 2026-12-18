import argparse
import sys
from pathlib import Path
from typing import Iterable

from .decorators import handle_errors
from .models import Transaction
from .repository import BudgetRepository
from .service import BudgetService, parse_tags


class HelpParser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"명령어 오류: {message}\n-help로 사용법을 확인하세요.\n")


def common_options(parser: argparse.ArgumentParser, root: bool = False) -> None:
    parser.add_argument("-help", "--help", "-h", action="help", help="사용 방법 출력")
    parser.add_argument("-data-dir", "--data-dir", type=Path,
                        default=Path("data") if root else argparse.SUPPRESS,
                        help="저장 폴더 (기본: ./data)")


def command(subparsers, name: str, description: str) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(name, help=description, description=description, add_help=False)
    common_options(parser)
    return parser


def option(parser, name, **kwargs):
    parser.add_argument("-" + name, "--" + name, **kwargs)


def date_options(parser):
    option(parser, "from", dest="start", help="시작 날짜 YYYY-MM-DD")
    option(parser, "to", dest="end", help="종료 날짜 YYYY-MM-DD")


def name_options(parser):
    parser.add_argument("name", nargs="?", help="카테고리 이름")
    option(parser, "name", dest="name_option", help="카테고리 이름")


def build_parser() -> argparse.ArgumentParser:
    parser = HelpParser(prog="python3 -m budget_app", description="나만의 용돈 기입장 프로그램", add_help=False)
    common_options(parser, root=True)
    commands = parser.add_subparsers(dest="command")
    command(commands, "add", "거래 추가")
    listing = command(commands, "list", "최신순 거래 목록")
    option(listing, "limit", type=int, default=20, help="조회 개수 (기본 20)")
    search = command(commands, "search", "조건별 거래 검색")
    date_options(search)
    option(search, "category", help="카테고리")
    option(search, "type", choices=("income", "expense"), help="거래 유형")
    option(search, "q", help="메모 키워드")
    option(search, "tag", help="태그")
    update = command(commands, "update", "거래 수정")
    option(update, "id", required=True, help="거래 ID")
    for name in ("date", "type", "category", "amount", "memo", "tags"):
        option(update, name, help=f"변경할 {name}")
    delete = command(commands, "delete", "거래 삭제")
    option(delete, "id", required=True, help="거래 ID")
    summary = command(commands, "summary", "월별 요약")
    option(summary, "month", required=True, help="YYYY-MM")
    option(summary, "top", type=int, default=5, help="상위 지출 카테고리 수")
    budget = command(commands, "budget", "예산 관리")
    budget_commands = budget.add_subparsers(dest="budget_action", required=True)
    setting = command(budget_commands, "set", "월 예산 설정")
    option(setting, "month", required=True, help="YYYY-MM")
    option(setting, "amount", required=True, help="예산 금액")
    getting = command(budget_commands, "get", "월 예산 조회")
    option(getting, "month", required=True, help="YYYY-MM")
    category = command(commands, "category", "카테고리 관리")
    category_commands = category.add_subparsers(dest="category_action", required=True)
    name_options(command(category_commands, "add", "카테고리 추가"))
    command(category_commands, "list", "카테고리 조회")
    name_options(command(category_commands, "remove", "카테고리 삭제"))
    importing = command(commands, "import", "CSV 가져오기")
    option(importing, "from", dest="source", type=Path, required=True, help="CSV 경로")
    exporting = command(commands, "export", "CSV 내보내기")
    option(exporting, "out", type=Path, required=True, help="CSV 경로")
    option(exporting, "month", help="YYYY-MM")
    date_options(exporting)
    return parser


def add_command(service: BudgetService) -> None:
    transaction_date = input("날짜 (YYYY-MM-DD): ").strip()
    transaction_type = input("거래 유형 (income/expense): ").strip()
    print("등록된 카테고리:", ", ".join(service.list_categories()))
    category = input("카테고리: ").strip()
    amount = input("금액: ").strip()
    memo = input("메모 (선택): ").strip()
    tags = parse_tags(input("태그 (쉼표 구분, 선택): "))
    tx = service.add_transaction(transaction_date, transaction_type, category, amount, memo, tags)
    print("거래 저장 성공!")
    print(f"생성된 거래 ID: {tx.id}")


def print_transactions(rows: Iterable[Transaction]) -> None:
    count = 0
    for tx in rows:
        sign = "+" if tx.type == "income" else "-"
        print(f"{tx.date} | {tx.type} | {tx.category} | {sign}{tx.amount:,}원 | "
              f"ID: {tx.id} | 메모: {tx.memo} | 태그: {', '.join(tx.tags)}")
        count += 1
    print(f"총 {count}건" if count else "데이터 없음")


def print_summary(service: BudgetService, month: str, top: int) -> None:
    result = service.summary(month, top)
    print(f"[{month} 월별 요약]")
    if not result["count"]:
        print("데이터 없음")
    print(f"총수입: {result['income']:,}원")
    print(f"총지출: {result['expense']:,}원")
    print(f"잔액: {result['balance']:,}원")
    print(f"카테고리별 지출 TOP {top}")
    for name, amount in result["top"]:
        print(f"  {name}: {amount:,}원")
    if not result["top"]:
        print("  지출 데이터 없음")
    budget = result["budget"]
    if budget is not None:
        expense = result["expense"]
        # 정수 연산으로 소수 첫째 자리까지 반올림 (매우 큰 정수도 지원)
        tenths = (expense * 1000 * 2 + budget) // (2 * budget)
        print(f"예산: {budget:,}원")
        print(f"예산 사용률: {tenths // 10}.{tenths % 10}%")
        if expense > budget:
            print(f"경고: 예산 초과 ({expense - budget:,}원)")
        else:
            print(f"예산 잔액: {budget - expense:,}원")


def category_name(args) -> str:
    if args.name is not None and args.name_option is not None:
        raise ValueError("카테고리 이름은 한 번만 입력하세요.")
    name = args.name if args.name is not None else args.name_option
    if name is None:
        raise ValueError("카테고리 이름을 입력하세요.")
    return name.strip()


@handle_errors
def main() -> int:
    args = build_parser().parse_args()
    repository = BudgetRepository(args.data_dir)
    repository.initialize()
    service = BudgetService(repository)
    action = args.command
    if action == "add":
        add_command(service)
    elif action == "list":
        print_transactions(service.list_transactions(args.limit))
    elif action == "search":
        print_transactions(service.search(args.start, args.end, args.category, args.type, args.q, args.tag))
    elif action == "update":
        service.update(args.id, args.date, args.type, args.category, args.amount, args.memo, args.tags)
        print("거래 수정 성공!")
    elif action == "delete":
        service.delete(args.id)
        print("거래 삭제 성공!")
    elif action == "summary":
        print_summary(service, args.month, args.top)
    elif action == "budget":
        if args.budget_action == "set":
            service.set_budget(args.month, args.amount)
            print("예산 저장 성공!")
        else:
            amount = service.get_budget(args.month)
            print(f"{args.month} 예산: {amount:,}원" if amount is not None else "설정된 예산 없음")
    elif action == "category":
        if args.category_action == "list":
            for name in service.list_categories():
                print(name)
        elif args.category_action == "add":
            service.add_category(category_name(args))
            print("카테고리 추가 성공!")
        else:
            service.remove_category(category_name(args))
            print("카테고리 삭제 성공!")
    elif action == "import":
        print(f"CSV 가져오기 완료: {service.import_csv(args.source)}건")
    elif action == "export":
        print(f"CSV 내보내기 완료: {service.export_csv(args.out, args.month, args.start, args.end)}건")
    else:
        print("저장 파일 초기화 완료. -help로 명령어를 확인하세요.")
    return 0
