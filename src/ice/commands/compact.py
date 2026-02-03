from __future__ import annotations

from dataclasses import asdict
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from ice.analysis.compaction_advisor import Engine, build_compaction_report
from ice.catalog import load_table
from ice.display.tables import format_bytes, print_json
from ice.errors import handle_errors

console = Console()

URGENCY_COLORS = {
    "critical": "bold red",
    "high": "yellow",
    "medium": "cyan",
    "ok": "green",
}


def _format_interval(seconds: float) -> str:
    if seconds <= 0:
        return "N/A"
    if seconds < 60:
        return f"{seconds:.0f}s"
    if seconds < 3600:
        return f"{seconds / 60:.1f}m"
    if seconds < 86400:
        return f"{seconds / 3600:.1f}h"
    return f"{seconds / 86400:.1f}d"


@handle_errors
def compact(
    table_id: str,
    catalog: Optional[str] = None,
    days: int = 30,
    top_partitions: int = 10,
    engine: Engine = "all",
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)

    with console.status("Analyzing table..."):
        snapshots = table.inspect.snapshots()
        data_files = table.inspect.data_files()

    if len(snapshots) == 0:
        if json_output:
            print_json({"error": "Table has no snapshots"})
        else:
            console.print("[yellow]Table has no snapshots — nothing to analyze.[/yellow]")
        return

    report = build_compaction_report(table_id, snapshots, data_files, engine=engine)

    if json_output:
        data = {
            "table": report.table_id,
            "write_pattern": asdict(report.write_pattern) if report.write_pattern else None,
            "file_projection": asdict(report.file_projection) if report.file_projection else None,
            "partition_breakdown": [asdict(p) for p in report.partition_breakdown[:top_partitions]],
            "recommendation": asdict(report.recommendation),
            "compaction_sql": report.compaction_sql,
        }
        print_json(data)
        return

    console.print(f"\n[bold]Compaction Advisor:[/bold] {table_id}\n")

    if report.write_pattern:
        wp = report.write_pattern
        pattern_table = Table(title="Write Pattern Summary", show_lines=False)
        pattern_table.add_column("Metric", style="cyan")
        pattern_table.add_column("Value", style="green", justify="right")
        pattern_table.add_row("Total Snapshots", str(wp.total_snapshots))
        pattern_table.add_row("Appends", str(wp.append_count))
        pattern_table.add_row("Replaces (compactions)", str(wp.replace_count))
        pattern_table.add_row("Overwrites", str(wp.overwrite_count))
        pattern_table.add_row("Deletes", str(wp.delete_count))
        pattern_table.add_row("Compaction Detected", "Yes" if wp.has_compaction else "No")
        if wp.avg_interval_seconds > 0:
            pattern_table.add_row("Avg Append Interval", _format_interval(wp.avg_interval_seconds))
            pattern_table.add_row("Median Append Interval", _format_interval(wp.median_interval_seconds))
            pattern_table.add_row("Min Append Interval", _format_interval(wp.min_interval_seconds))
            pattern_table.add_row("Max Append Interval", _format_interval(wp.max_interval_seconds))
        pattern_table.add_row("Avg Files/Append", f"{wp.avg_files_per_append:.1f}")
        pattern_table.add_row("Avg Size/Append", format_bytes(wp.avg_size_per_append))
        console.print(pattern_table)
        console.print()

    if report.file_projection is None and report.write_pattern and report.write_pattern.append_count > 0:
        from ice.analysis.compaction_advisor import MIN_APPENDS_FOR_PROJECTION
        console.print(
            f"[dim]File projection skipped: need at least {MIN_APPENDS_FOR_PROJECTION} appends "
            f"(have {report.write_pattern.append_count}) for reliable projections.[/dim]\n"
        )

    if report.file_projection:
        fp = report.file_projection
        proj_table = Table(title="File Accumulation Projection", show_lines=False)
        proj_table.add_column("Metric", style="cyan")
        proj_table.add_column("Value", style="green", justify="right")
        proj_table.add_row("Current Files", str(fp.current_files))
        proj_table.add_row("Current Size", format_bytes(fp.current_size))
        proj_table.add_row("Files/Day", f"{fp.files_per_day:.1f}")
        proj_table.add_row("Projected +1d", str(fp.projected_1d))
        proj_table.add_row("Projected +7d", str(fp.projected_7d))
        proj_table.add_row("Projected +30d", str(fp.projected_30d))
        proj_table.add_row("Projected +90d", str(fp.projected_90d))
        if fp.days_to_threshold is not None:
            proj_table.add_row("Days to 10K Files", f"{fp.days_to_threshold:.0f}")
        else:
            proj_table.add_row("Days to 10K Files", "Already exceeded" if fp.current_files >= fp.FILE_THRESHOLD else "N/A")
        console.print(proj_table)
        console.print()

    if report.partition_breakdown:
        shown = report.partition_breakdown[:top_partitions]
        part_table = Table(title=f"Top {len(shown)} Partitions by Urgency", show_lines=False)
        part_table.add_column("Partition", style="cyan", max_width=40)
        part_table.add_column("Files", justify="right")
        part_table.add_column("Size", justify="right")
        part_table.add_column("Avg File Size", justify="right")
        part_table.add_column("Small Files", justify="right")
        part_table.add_column("Small %", justify="right")
        part_table.add_column("After Compaction", justify="right")
        part_table.add_column("Urgency")

        for p in shown:
            color = URGENCY_COLORS.get(p.urgency, "white")
            part_table.add_row(
                p.partition_value,
                str(p.file_count),
                format_bytes(p.total_size),
                format_bytes(p.avg_file_size),
                str(p.small_file_count),
                f"{p.small_file_ratio:.0%}",
                str(p.estimated_files_after),
                f"[{color}]{p.urgency.upper()}[/{color}]",
            )
        console.print(part_table)
        console.print()

    rec = report.recommendation
    urgency_color = URGENCY_COLORS.get(rec.urgency, "white")
    urgency_label = "Status" if rec.urgency == "ok" else "Urgency"
    panel_text = (
        f"[bold]{urgency_label}:[/bold] [{urgency_color}]{rec.urgency.upper()}[/{urgency_color}]\n"
        f"[bold]Target File Size:[/bold] {rec.target_file_size_label}\n"
        f"[bold]Recommended Frequency:[/bold] {rec.frequency}\n"
        f"[bold]Reason:[/bold] {rec.reason}"
    )
    console.print(Panel(panel_text, title="Recommendation", border_style=urgency_color))
    console.print()

    if report.compaction_sql:
        console.print("[bold]Compaction Commands[/bold]\n")
        for sql in report.compaction_sql:
            console.print(Syntax(sql, "sql", theme="monokai", padding=1))
            console.print()
