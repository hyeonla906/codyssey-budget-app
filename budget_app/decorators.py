import csv
import sys
from functools import wraps
from typing import Callable


def handle_errors(function: Callable[..., int]) -> Callable[..., int]:
    """공통 예외를 사용자 메시지와 종료 코드로 변환한다."""
    @wraps(function)
    def wrapper(*args, **kwargs) -> int:
        try:
            return function(*args, **kwargs)
        except (EOFError, KeyboardInterrupt):
            print("\n작업이 중단되었습니다.", file=sys.stderr)
            return 130
        except UnicodeError as error:
            print(f"인코딩 오류: {error}\n파일을 UTF-8로 저장하세요.", file=sys.stderr)
        except OSError as error:
            print(f"파일 처리 오류: {error}\n경로와 권한을 확인하세요.", file=sys.stderr)
        except (ValueError, csv.Error) as error:
            print(f"입력 또는 데이터 오류: {error}\n입력값과 파일 형식을 확인하세요. -help로 사용법을 확인할 수 있습니다.", file=sys.stderr)
        return 1
    return wrapper
