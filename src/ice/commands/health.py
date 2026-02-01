from __future__ import annotations

from typing import Optional

from rich.console import Console
from rich.table import Table

from ice.analysis.health_checks import run_all_checks
from ice.catalog import load_table
from ice.display.tables import SEVERITY_COLORS, format_bytes, format_count, print_json
from ice.errors import handle_errors

console = Console()


@handle_errors
def health(
    table_id: str,
    catalog: Optional[str] = None,
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)

    with console.status("Inspecting table..."):
        data_files = table.inspect.data_files()
        try:
            delete_files = table.inspect.delete_files()
        except Exception as e:
            import pyarrow as pa
            delete_files = pa.table({"file_path": [], "file_size_in_bytes": [], "record_count": []})
            console.print(f"[yellow]Warning: could not load delete files: {e}[/yellow]", stderr=True)
        snapshots = table.inspect.snapshots()
        manifests = table.inspect.manifests()
        partitions = table.inspect.partitions()

    results = run_all_checks(data_files, delete_files, snapshots, manifests, partitions)

    if json_output:
        print_json([
            {"name": r.name, "severity": r.severity, "message": r.message, "recommendation": r.recommendation}
            for r in results
        ])
        return

    sizes = data_files.column("file_size_in_bytes").to_pylist()
    total_size = sum(sizes) if sizes else 0

    console.print(f"\n[bold]Table:[/bold] {table_id}")
    console.print(f"[bold]Files:[/bold] {format_count(len(data_files))}  [bold]Total Size:[/bold] {format_bytes(total_size)}  [bold]Snapshots:[/bold] {len(snapshots)}  [bold]Manifests:[/bold] {len(manifests)}")
    console.print()

    report = Table(title="Health Report", show_lines=True)
    report.add_column("Check", style="bold")
    report.add_column("Severity")
    report.add_column("Finding")
    report.add_column("Recommendation", style="dim")

    for r in results:
        color = SEVERITY_COLORS.get(r.severity, "white")
        report.add_row(
            r.name,
            f"[{color}]{r.severity.upper()}[/{color}]",
            r.message,
            r.recommendation,
        )

    console.print(report)
