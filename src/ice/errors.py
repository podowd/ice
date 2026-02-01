from __future__ import annotations

import sys
import functools


def handle_errors(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            _print_clean_error(exc)
            raise SystemExit(1)
    return wrapper


def _print_clean_error(exc: Exception) -> None:
    from pyiceberg.exceptions import NoSuchTableError, NoSuchNamespaceError

    if isinstance(exc, NoSuchTableError):
        print(f"Table not found: {exc}", file=sys.stderr)
    elif isinstance(exc, NoSuchNamespaceError):
        print(f"Namespace not found: {exc}", file=sys.stderr)
    elif isinstance(exc, ConnectionError):
        print(f"Cannot connect to catalog: {exc}", file=sys.stderr)
    else:
        print(f"Error: {exc}", file=sys.stderr)
