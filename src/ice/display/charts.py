from __future__ import annotations

from rich.console import Console
from rich.table import Table

from ice.display.tables import format_bytes

console = Console()


def print_size_histogram(buckets: list[tuple[str, int]], title: str = "File Size Distribution") -> None:
    table = Table(title=title, show_lines=False)
    table.add_column("Size Range", style="cyan")
    table.add_column("Count", style="green", justify="right")
    table.add_column("Bar", style="green")

    max_count = max(c for _, c in buckets) if buckets else 1
    bar_width = 40

    for label, count in buckets:
        bar_len = int((count / max_count) * bar_width) if max_count > 0 else 0
        bar = "\u2588" * bar_len
        table.add_row(label, str(count), bar)

    console.print(table)


def compute_size_buckets(sizes: list[int]) -> list[tuple[str, int]]:
    boundaries = [
        (0, 1024, "0 - 1 KB"),
        (1024, 10 * 1024, "1 KB - 10 KB"),
        (10 * 1024, 100 * 1024, "10 KB - 100 KB"),
        (100 * 1024, 1024 * 1024, "100 KB - 1 MB"),
        (1024 * 1024, 10 * 1024 * 1024, "1 MB - 10 MB"),
        (10 * 1024 * 1024, 100 * 1024 * 1024, "10 MB - 100 MB"),
        (100 * 1024 * 1024, 1024 * 1024 * 1024, "100 MB - 1 GB"),
        (1024 * 1024 * 1024, float("inf"), "> 1 GB"),
    ]
    buckets = []
    for low, high, label in boundaries:
        count = sum(1 for s in sizes if low <= s < high)
        if count > 0:
            buckets.append((label, count))
    return buckets


def print_partition_chart(partitions: list[tuple[str, int]], title: str = "Files per Partition") -> None:
    table = Table(title=title, show_lines=False)
    table.add_column("Partition", style="cyan")
    table.add_column("Files", style="green", justify="right")
    table.add_column("Bar", style="green")

    max_count = max(c for _, c in partitions) if partitions else 1
    bar_width = 40

    for label, count in partitions:
        bar_len = int((count / max_count) * bar_width) if max_count > 0 else 0
        bar = "\u2588" * bar_len
        table.add_row(label, str(count), bar)

    console.print(table)
