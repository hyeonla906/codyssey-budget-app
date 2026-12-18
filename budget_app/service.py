import csv
from collections import defaultdict
from dataclasses import replace
from datetime import date
from itertools import islice
from pathlib import Path
from typing import Iterator, List, Optional
from uuid import uuid4

from .models import Transaction
from .repository import BudgetRepository, atomic_text


CSV_FIELDS = ("date", "type", "category", "amount", "memo", "tags")


def parse_date(value: str) -> str:
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError:
        raise ValueError("날짜는 올바른 YYYY-MM-DD 형식으로 입력하세요.") from None
    return value


def parse_month(value: str) -> str:
    try:
        parse_date(value + "-01")
    except ValueError:
        raise ValueError("월은 올바른 YYYY-MM 형식으로 입력하세요.") from None
    return value


def parse_amount(value: str) -> int:
    try:
        amount = int(value)
    except ValueError:
        raise ValueError("금액은 정수로 입력하세요.") from None
    if amount <= 0:
        raise ValueError("금액은 0보다 커야 합니다.")
    return amount


def parse_tags(value: str) -> List[str]:
    return [tag.strip() for tag in value.split(",") if tag.strip()]


class BudgetService:
    def __init__(self, repository: BudgetRepository):
        self.repository = repository

    def list_categories(self) -> List[str]:
        return self.repository.list_categories()

    def validate_transaction(self, transaction_date: str, transaction_type: str,
                             category: str, amount: str) -> int:
        parse_date(transaction_date)
        if transaction_type not in ("income", "expense"):
            raise ValueError("거래 유형은 income 또는 expense여야 합니다.")
        parsed_amount = parse_amount(amount)
        if category not in self.list_categories():
            raise ValueError("등록되지 않은 카테고리입니다. category list로 목록을 확인하거나 category add <이름>으로 등록한 뒤 실행한 명령어를 다시 시도하세요.")
        return parsed_amount

    def _new_transaction(self, transaction_date: str, transaction_type: str,
                         category: str, amount: str, memo: str,
                         tags: List[str]) -> Transaction:
        parsed_amount = self.validate_transaction(transaction_date, transaction_type, category, amount)
        return Transaction(uuid4().hex, transaction_type, transaction_date,
                           parsed_amount, category, memo, tags)

    def add_transaction(self, transaction_date: str, transaction_type: str,
                        category: str, amount: str, memo: str,
                        tags: List[str]) -> Transaction:
        tx = self._new_transaction(transaction_date, transaction_type, category, amount, memo, tags)
        self.repository.add_transaction(tx)
        return tx

    def list_transactions(self, limit: int) -> Iterator[Transaction]:
        if limit <= 0:
            raise ValueError("조회 개수는 1 이상이어야 합니다.")
        # islice로 필요한 개수만 반환하고, 정렬용 임시 파일은 닫는다.
        from contextlib import closing
        with closing(self.repository.iter_latest(self.repository.iter_transactions())) as rows:
            yield from islice(rows, limit)

    def _filtered(self, start: Optional[str] = None, end: Optional[str] = None,
                  category: Optional[str] = None, transaction_type: Optional[str] = None,
                  query: Optional[str] = None, tag: Optional[str] = None,
                  month: Optional[str] = None) -> Iterator[Transaction]:
        if start is not None:
            parse_date(start)
        if end is not None:
            parse_date(end)
        if start and end and start > end:
            raise ValueError("시작 날짜는 종료 날짜보다 늦을 수 없습니다.")
        if month is not None:
            parse_month(month)
        if category is not None and category not in self.list_categories():
            raise ValueError("등록되지 않은 카테고리입니다.")
        if transaction_type is not None and transaction_type not in ("income", "expense"):
            raise ValueError("거래 유형은 income 또는 expense여야 합니다.")
        for tx in self.repository.iter_transactions():
            if start and tx.date < start:
                continue
            if end and tx.date > end:
                continue
            if month and not tx.date.startswith(month + "-"):
                continue
            if category is not None and tx.category != category:
                continue
            if transaction_type is not None and tx.type != transaction_type:
                continue
            if query is not None and query.casefold() not in tx.memo.casefold():
                continue
            if tag is not None and tag not in tx.tags:
                continue
            yield tx

    def search(self, start: Optional[str] = None, end: Optional[str] = None,
               category: Optional[str] = None, transaction_type: Optional[str] = None,
               query: Optional[str] = None, tag: Optional[str] = None) -> Iterator[Transaction]:
        yield from self.repository.iter_latest(
            self._filtered(start, end, category, transaction_type, query, tag)
        )

    def update(self, transaction_id: str, transaction_date: Optional[str] = None,
               transaction_type: Optional[str] = None, category: Optional[str] = None,
               amount: Optional[str] = None, memo: Optional[str] = None,
               tags: Optional[str] = None) -> None:
        if all(value is None for value in (transaction_date, transaction_type, category, amount, memo, tags)):
            raise ValueError("수정할 옵션을 하나 이상 입력하세요.")
        def rows() -> Iterator[Transaction]:
            found = False
            for tx in self.repository.iter_transactions():
                if tx.id != transaction_id:
                    yield tx
                    continue
                if found:
                    raise ValueError("중복 거래 ID가 있습니다.")
                found = True
                updated = replace(tx,
                    date=tx.date if transaction_date is None else transaction_date,
                    type=tx.type if transaction_type is None else transaction_type,
                    category=tx.category if category is None else category,
                    memo=tx.memo if memo is None else memo,
                    tags=tx.tags if tags is None else parse_tags(tags))
                updated.amount = self.validate_transaction(updated.date, updated.type,
                    updated.category, str(tx.amount) if amount is None else amount)
                yield updated
            if not found:
                raise ValueError("없는 거래 ID입니다. list 또는 search로 확인하세요.")
        self.repository.replace_transactions(rows())

    def delete(self, transaction_id: str) -> None:
        def rows() -> Iterator[Transaction]:
            found = False
            for tx in self.repository.iter_transactions():
                if tx.id == transaction_id:
                    if found:
                        raise ValueError("중복 거래 ID가 있습니다.")
                    found = True
                else:
                    yield tx
            if not found:
                raise ValueError("없는 거래 ID입니다. list 또는 search로 확인하세요.")
        self.repository.replace_transactions(rows())

    def add_category(self, name: str) -> None:
        name = name.strip()
        if not name:
            raise ValueError("카테고리 이름을 입력하세요.")
        names = self.list_categories()
        if name in names:
            raise ValueError("이미 등록된 카테고리입니다.")
        self.repository.save_categories(names + [name])

    def remove_category(self, name: str) -> None:
        names = self.list_categories()
        if name not in names:
            raise ValueError("없는 카테고리입니다.")
        if any(tx.category == name for tx in self.repository.iter_transactions()):
            raise ValueError("사용 중인 카테고리는 삭제할 수 없습니다.")
        if len(names) == 1:
            raise ValueError("카테고리는 최소 하나를 유지해야 합니다.")
        self.repository.save_categories(item for item in names if item != name)

    def set_budget(self, month: str, amount: str) -> None:
        parse_month(month)
        budgets = self.repository.load_budgets()
        budgets[month] = parse_amount(amount)
        self.repository.save_budgets(budgets)

    def get_budget(self, month: str) -> Optional[int]:
        parse_month(month)
        return self.repository.load_budgets().get(month)

    def summary(self, month: str, top: int) -> dict:
        parse_month(month)
        if top <= 0:
            raise ValueError("TOP 개수는 1 이상이어야 합니다.")
        income = expense = count = 0
        by_category = defaultdict(int)
        for tx in self._filtered(month=month):
            count += 1
            if tx.type == "income":
                income += tx.amount
            else:
                expense += tx.amount
                by_category[tx.category] += tx.amount
        return {"count": count, "income": income, "expense": expense,
                "balance": income - expense,
                "top": sorted(by_category.items(), key=lambda item: (-item[1], item[0]))[:top],
                "budget": self.get_budget(month)}

    def import_csv(self, source: Path) -> int:
        count = 0
        def rows() -> Iterator[Transaction]:
            nonlocal count
            yield from self.repository.iter_transactions()
            with source.open(encoding="utf-8-sig", newline="") as file:
                reader = csv.DictReader(file, strict=True)
                headers = reader.fieldnames or []
                if (not set(CSV_FIELDS[:4]).issubset(headers)
                        or len(headers) != len(set(headers))
                        or not set(headers).issubset(CSV_FIELDS)):
                    raise ValueError("CSV 헤더를 확인하세요: date,type,category,amount,memo,tags")
                for row in reader:
                    try:
                        if None in row or any(row.get(key) is None for key in CSV_FIELDS[:4]):
                            raise ValueError("CSV 열 개수가 올바르지 않습니다.")
                        tx = self._new_transaction(row["date"].strip(), row["type"].strip(),
                            row["category"].strip(), row["amount"].strip(),
                            row.get("memo") or "", parse_tags(row.get("tags") or ""))
                    except ValueError as error:
                        raise ValueError(f"CSV {reader.line_num}줄: {error}") from None
                    count += 1
                    yield tx
        self.repository.replace_transactions(rows())
        return count

    def export_csv(self, output: Path, month: Optional[str],
                   start: Optional[str], end: Optional[str]) -> int:
        if month is not None:
            if start is not None or end is not None:
                raise ValueError("-month와 -from/-to는 함께 사용할 수 없습니다.")
            parse_month(month)
        elif start is None or end is None:
            raise ValueError("-month 또는 -from과 -to를 모두 지정하세요.")
        if output.resolve() in {path.resolve() for path in (self.repository.transactions_path,
                self.repository.categories_path, self.repository.budgets_path)}:
            raise ValueError("내부 저장 파일에는 CSV를 내보낼 수 없습니다.")
        count = 0
        with atomic_text(output) as file:
            writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
            writer.writeheader()
            for tx in self._filtered(start=start, end=end, month=month):
                writer.writerow({"date": tx.date, "type": tx.type, "category": tx.category,
                    "amount": tx.amount, "memo": tx.memo, "tags": ",".join(tx.tags)})
                count += 1
        return count
