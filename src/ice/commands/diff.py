from __future__ import annotations

from typing import Optional

from rich.console import Console
from rich.table import Table

from ice.analysis.diff_engine import compute_diff
from ice.catalog import load_table
from ice.display.tables import format_bytes, print_json
from ice.errors import handle_errors

console = Console()


@handle_errors
def diff(
    table_id: str,
    from_snapshot: int,
    to_snapshot: int,
    catalog: Optional[str] = None,
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)

    with console.status("Computing diff..."):
        result = compute_diff(table, from_snapshot, to_snapshot)

    if json_output:
        print_json({
            "from_snapshot": result.from_snapshot,
            "to_snapshot": result.to_snapshot,
            "added_files": len(result.added_files),
            "removed_files": len(result.removed_files),
            "added_rows": result.added_rows,
            "removed_rows": result.removed_rows,
            "added_size": result.added_size,
            "removed_size": result.removed_size,
            "schema_changed": result.schema_changed,
            "schema_diff": result.schema_diff,
            "partition_changed": result.partition_changed,
            "partition_diff": result.partition_diff,
        })
        return

    console.print(f"\n[bold]Diff:[/bold] {result.from_snapshot} -> {result.to_snapshot}")
    console.print()

    summary = Table(title="Summary")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Value", style="green", justify="right")
    summary.add_row("Files Added", str(len(result.added_files)))
    summary.add_row("Files Removed", str(len(result.removed_files)))
    summary.add_row("Rows Added", f"+{result.added_rows:,}")
    summary.add_row("Rows Removed", f"-{result.removed_rows:,}")
    summary.add_row("Size Added", f"+{format_bytes(result.added_size)}")
    summary.add_row("Size Removed", f"-{format_bytes(result.removed_size)}")
    console.print(summary)

    if result.schema_changed:
        console.print("\n[bold magenta]Schema Changes:[/bold magenta]")
        for line in result.schema_diff:
            if line.startswith("+"):
                console.print(f"  [green]{line}[/green]")
            elif line.startswith("-"):
                console.print(f"  [red]{line}[/red]")
            else:
                console.print(f"  [yellow]{line}[/yellow]")

    if result.partition_changed:
        console.print("\n[bold magenta]Partition Changes:[/bold magenta]")
        for line in result.partition_diff:
            console.print(f"  {line}")

    if result.added_files:
        console.print(f"\n[bold green]Added Files ({len(result.added_files)}):[/bold green]")
        for f in result.added_files[:20]:
            console.print(f"  + {f}", style="green")
        if len(result.added_files) > 20:
            console.print(f"  ... and {len(result.added_files) - 20} more", style="dim")

    if result.removed_files:
        console.print(f"\n[bold red]Removed Files ({len(result.removed_files)}):[/bold red]")
        for f in result.removed_files[:20]:
            console.print(f"  - {f}", style="red")
        if len(result.removed_files) > 20:
            console.print(f"  ... and {len(result.removed_files) - 20} more", style="dim")
