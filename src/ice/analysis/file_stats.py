from __future__ import annotations

import statistics
from dataclasses import dataclass


@dataclass
class FileStats:
    total_files: int
    total_size: int
    avg_size: float
    median_size: float
    min_size: int
    max_size: int
    p10: float
    p90: float
    small_file_count: int
    oversized_file_count: int

    SMALL_THRESHOLD = 10 * 1024 * 1024
    OVERSIZED_THRESHOLD = 1024 * 1024 * 1024


def compute_file_stats(sizes: list[int]) -> FileStats:
    if not sizes:
        return FileStats(
            total_files=0, total_size=0, avg_size=0, median_size=0,
            min_size=0, max_size=0, p10=0, p90=0,
            small_file_count=0, oversized_file_count=0,
        )

    sorted_sizes = sorted(sizes)
    n = len(sorted_sizes)
    p10_idx = max(0, int(n * 0.10) - 1)
    p90_idx = min(n - 1, int(n * 0.90))

    return FileStats(
        total_files=n,
        total_size=sum(sorted_sizes),
        avg_size=statistics.mean(sorted_sizes),
        median_size=statistics.median(sorted_sizes),
        min_size=sorted_sizes[0],
        max_size=sorted_sizes[-1],
        p10=sorted_sizes[p10_idx],
        p90=sorted_sizes[p90_idx],
        small_file_count=sum(1 for s in sorted_sizes if s < FileStats.SMALL_THRESHOLD),
        oversized_file_count=sum(1 for s in sorted_sizes if s > FileStats.OVERSIZED_THRESHOLD),
    )
