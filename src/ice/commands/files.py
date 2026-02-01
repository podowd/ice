from __future__ import annotations

from typing import Optional

from rich.console import Console
from rich.table import Table

from ice.analysis.file_stats import compute_file_stats
from ice.catalog import load_table
from ice.display.charts import compute_size_buckets, print_size_histogram
from ice.display.tables import format_bytes, print_json
from ice.errors import handle_errors

console = Console()


@handle_errors
def files(
    table_id: str,
    catalog: Optional[str] = None,
    snapshot_id: Optional[int] = None,
    top_n: int = 10,
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)

    if snapshot_id is not None:
        data_files = table.inspect.data_files(snapshot_id=snapshot_id)
    else:
        data_files = table.inspect.data_files()

    sizes = data_files.column("file_size_in_bytes").to_pylist()
    records = data_files.column("record_count").to_pylist()
    paths = data_files.column("file_path").to_pylist()
    formats = data_files.column("file_format").to_pylist()

    stats = compute_file_stats(sizes)

    if json_output:
        print_json({
            "total_files": stats.total_files,
            "total_size": stats.total_size,
            "avg_size": stats.avg_size,
            "median_size": stats.median_size,
            "min_size": stats.min_size,
            "max_size": stats.max_size,
            "p10": stats.p10,
            "p90": stats.p90,
            "small_files": stats.small_file_count,
            "oversized_files": stats.oversized_file_count,
        })
        return

    summary = Table(title="File Statistics")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Value", style="green", justify="right")
    summary.add_row("Total Files", str(stats.total_files))
    summary.add_row("Total Size", format_bytes(stats.total_size))
    summary.add_row("Avg Size", format_bytes(stats.avg_size))
    summary.add_row("Median Size", format_bytes(stats.median_size))
    summary.add_row("Min Size", format_bytes(stats.min_size))
    summary.add_row("Max Size", format_bytes(stats.max_size))
    summary.add_row("P10", format_bytes(stats.p10))
    summary.add_row("P90", format_bytes(stats.p90))
    summary.add_row("Small Files (<10MB)", str(stats.small_file_count))
    summary.add_row("Oversized Files (>1GB)", str(stats.oversized_file_count))
    console.print(summary)
    console.print()

    buckets = compute_size_buckets(sizes)
    if buckets:
        print_size_histogram(buckets)
        console.print()

    format_counts: dict[str, int] = {}
    for f in formats:
        label = str(f)
        format_counts[label] = format_counts.get(label, 0) + 1
    if format_counts:
        fmt_table = Table(title="File Formats")
        fmt_table.add_column("Format", style="cyan")
        fmt_table.add_column("Count", style="green", justify="right")
        for fmt, count in sorted(format_counts.items(), key=lambda x: -x[1]):
            fmt_table.add_row(fmt, str(count))
        console.print(fmt_table)
        console.print()

    if sizes:
        indexed = sorted(enumerate(sizes), key=lambda x: -x[1])
        console.print(f"[bold]Top {min(top_n, len(indexed))} Largest Files[/bold]")
        large_table = Table()
        large_table.add_column("File", style="cyan", max_width=80)
        large_table.add_column("Size", style="green", justify="right")
        large_table.add_column("Records", justify="right")
        for i, (idx, size) in enumerate(indexed[:top_n]):
            large_table.add_row(paths[idx], format_bytes(size), str(records[idx]))
        console.print(large_table)
        console.print()

        indexed_small = sorted(enumerate(sizes), key=lambda x: x[1])
        console.print(f"[bold]Top {min(top_n, len(indexed_small))} Smallest Files[/bold]")
        small_table = Table()
        small_table.add_column("File", style="cyan", max_width=80)
        small_table.add_column("Size", style="green", justify="right")
        small_table.add_column("Records", justify="right")
        for i, (idx, size) in enumerate(indexed_small[:top_n]):
            small_table.add_row(paths[idx], format_bytes(size), str(records[idx]))
        console.print(small_table)
