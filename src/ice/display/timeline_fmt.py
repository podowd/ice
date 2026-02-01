from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from rich.console import Console
from rich.text import Text

console = Console()

OP_COLORS = {
    "append": "green",
    "overwrite": "yellow",
    "delete": "red",
    "replace": "magenta",
}


def format_timestamp(ts: Any) -> str:
    if hasattr(ts, "isoformat"):
        return ts.strftime("%Y-%m-%d %H:%M:%S")
    return str(ts)


def print_timeline_entry(
    snapshot_id: int,
    parent_id: int | None,
    timestamp: Any,
    operation: str,
    summary: dict[str, str] | None = None,
    schema_changed: bool = False,
    partition_changed: bool = False,
) -> None:
    color = OP_COLORS.get(operation, "white")
    ts_str = format_timestamp(timestamp)

    line = Text()
    line.append("* ", style="bold yellow")
    line.append(f"{snapshot_id} ", style="bold cyan")
    line.append(f"({ts_str}) ", style="dim")
    line.append(f"[{operation}]", style=f"bold {color}")

    if summary:
        parts = []
        added_records = summary.get("added-records", "")
        deleted_records = summary.get("deleted-records", "")
        added_files = summary.get("added-data-files", "")
        removed_files = summary.get("removed-data-files", "")

        record_parts = []
        if added_records:
            record_parts.append(f"+{added_records}")
        if deleted_records:
            record_parts.append(f"-{deleted_records}")
        if record_parts:
            parts.append(f"{' '.join(record_parts)} records")

        file_parts = []
        if added_files:
            file_parts.append(f"+{added_files}")
        if removed_files:
            file_parts.append(f"-{removed_files}")
        if file_parts:
            parts.append(f"{' '.join(file_parts)} files")

        if parts:
            line.append(f" {', '.join(parts)}", style="dim")

    if schema_changed:
        line.append(" [SCHEMA CHANGE]", style="bold magenta")
    if partition_changed:
        line.append(" [PARTITION CHANGE]", style="bold magenta")

    console.print(line)

    if parent_id:
        console.print(f"  parent: {parent_id}", style="dim")
