import heapq
import json
import os
from contextlib import ExitStack, closing, contextmanager
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Iterable, Iterator, List, Tuple

from .models import Transaction


@contextmanager
def atomic_text(path: Path) -> Iterator:
    """성공했을 때만 임시 파일을 원본 파일로 교체한다."""
    temp_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent,
            delete=False
        ) as file:
            temp_path = Path(file.name)
            yield file
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def read_rows(path: Path) -> Iterator[dict]:
    with path.open("r", encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("JSON 객체가 아닙니다.")
            except ValueError as error:
                raise ValueError(f"{path.name} {number}줄: {error}") from None
            yield row


def write_rows(path: Path, rows: Iterable[dict]) -> None:
    with atomic_text(path) as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


class BudgetRepository:
    DEFAULT_CATEGORIES = ("food", "transport", "rent", "salary", "shopping", "etc")
    SORT_CHUNK = 1000
    MERGE_FAN_IN = 16

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.transactions_path = data_dir / "transactions.jsonl"
        self.categories_path = data_dir / "categories.jsonl"
        self.budgets_path = data_dir / "budgets.jsonl"

    def initialize(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        for path in (self.transactions_path, self.budgets_path):
            if not path.exists():
                path.touch()
        if not self.categories_path.exists():
            self.save_categories(self.DEFAULT_CATEGORIES)
        else:
            with self.categories_path.open(encoding="utf-8") as file:
                empty = not any(line.strip() for line in file)
            if empty:
                self.save_categories(self.DEFAULT_CATEGORIES)

    def list_categories(self) -> List[str]:
        names = []
        for row in read_rows(self.categories_path):
            name = row.get("name")
            if not isinstance(name, str) or not name.strip() or name in names:
                raise ValueError("카테고리 파일에 잘못되거나 중복된 이름이 있습니다.")
            names.append(name)
        return names

    def save_categories(self, names: Iterable[str]) -> None:
        write_rows(self.categories_path, ({"name": name} for name in names))

    def load_budgets(self) -> dict:
        budgets = {}
        for row in read_rows(self.budgets_path):
            month, amount = row.get("month"), row.get("amount")
            if not isinstance(month, str) or type(amount) is not int or amount <= 0:
                raise ValueError("예산 파일 형식이 잘못되었습니다.")
            if month in budgets:
                raise ValueError("예산 파일에 중복된 월이 있습니다.")
            budgets[month] = amount
        return budgets

    def save_budgets(self, budgets: dict) -> None:
        write_rows(self.budgets_path, (
            {"month": month, "amount": amount}
            for month, amount in sorted(budgets.items())
        ))

    def iter_transactions(self) -> Iterator[Transaction]:
        """거래 파일을 한 줄씩 읽고 객체를 하나씩 반환한다."""
        from datetime import date

        for row in read_rows(self.transactions_path):
            try:
                tx = Transaction(**row)
                if (not all(isinstance(value, str) for value in
                        (tx.id, tx.type, tx.date, tx.category, tx.memo))
                        or not tx.id or not tx.category
                        or tx.type not in ("income", "expense")
                        or date.fromisoformat(tx.date).isoformat() != tx.date
                        or type(tx.amount) is not int or tx.amount <= 0
                        or not isinstance(tx.tags, list)
                        or not all(isinstance(tag, str) for tag in tx.tags)):
                    raise ValueError("거래 필드가 올바르지 않습니다.")
            except (TypeError, ValueError) as error:
                raise ValueError(f"거래 파일 형식 오류: {error}") from None
            yield tx

    def replace_transactions(self, transactions: Iterable[Transaction]) -> None:
        write_rows(self.transactions_path, (asdict(tx) for tx in transactions))

    def add_transaction(self, transaction: Transaction) -> None:
        # 단일 거래도 원자적 교체를 이용해 기존 데이터 보호
        def rows() -> Iterator[Transaction]:
            yield from self.iter_transactions()
            yield transaction
        self.replace_transactions(rows())

    @staticmethod
    def _sort_key(item: Tuple[int, Transaction]) -> tuple:
        index, tx = item
        return tx.date, index

    @staticmethod
    def _write_run(path: Path, items: Iterable[Tuple[int, Transaction]]) -> None:
        with path.open("w", encoding="utf-8") as file:
            for index, tx in items:
                file.write(json.dumps([index, asdict(tx)], ensure_ascii=False) + "\n")

    @staticmethod
    def _read_run(path: Path) -> Iterator[Tuple[int, Transaction]]:
        with path.open(encoding="utf-8") as file:
            for line in file:
                index, row = json.loads(line)
                yield index, Transaction(**row)

    def _merge_runs(self, paths: List[Path]) -> Iterator[Tuple[int, Transaction]]:
        with ExitStack() as stack:
            streams = [stack.enter_context(closing(self._read_run(path))) for path in paths]
            yield from heapq.merge(*streams, key=self._sort_key, reverse=True)

    def iter_latest(self, transactions: Iterable[Transaction]) -> Iterator[Transaction]:
        """최신 날짜 우선, 같은 날짜는 파일에서 뒤에 있는 거래 우선.

        일정 크기만 메모리에서 정렬하고 임시 파일로 병합한다.
        """
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            runs = []
            chunk = []
            serial = 0
            for index, tx in enumerate(transactions):
                chunk.append((index, tx))
                if len(chunk) >= self.SORT_CHUNK:
                    path = directory / f"run-{serial}.jsonl"
                    serial += 1
                    chunk.sort(key=self._sort_key, reverse=True)
                    self._write_run(path, chunk)
                    runs.append(path)
                    chunk.clear()
            chunk.sort(key=self._sort_key, reverse=True)
            if not runs:
                for _, tx in chunk:
                    yield tx
                return
            if chunk:
                path = directory / f"run-{serial}.jsonl"
                serial += 1
                self._write_run(path, chunk)
                runs.append(path)
            while len(runs) > self.MERGE_FAN_IN:
                next_runs = []
                for start in range(0, len(runs), self.MERGE_FAN_IN):
                    group = runs[start:start + self.MERGE_FAN_IN]
                    path = directory / f"run-{serial}.jsonl"
                    serial += 1
                    with closing(self._merge_runs(group)) as merged:
                        self._write_run(path, merged)
                    next_runs.append(path)
                    for old in group:
                        old.unlink()
                runs = next_runs
            with closing(self._merge_runs(runs)) as merged:
                for _, tx in merged:
                    yield tx
