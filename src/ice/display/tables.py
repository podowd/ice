from __future__ import annotations

import json
from typing import Any

from rich.console import Console
from rich.table import Table

console = Console()

SEVERITY_COLORS = {
    "critical": "bold red",
    "warn": "yellow",
    "info": "cyan",
}


def make_table(title: str, columns: list[tuple[str, str]], rows: list[list[Any]]) -> Table:
    table = Table(title=title, show_lines=False, pad_edge=True)
    for col_name, style in columns:
        table.add_column(col_name, style=style)
    for row in rows:
        table.add_row(*[str(v) for v in row])
    return table


def _json_serializer(obj: Any) -> Any:
    import numpy as np
    from datetime import datetime, date

    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, date):
        return obj.isoformat()
    return str(obj)


def print_json(data: Any) -> None:
    console.print_json(json.dumps(data, default=_json_serializer))


def format_bytes(n: int | float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def format_count(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)
