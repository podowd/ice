from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pyarrow as pa

from ice.analysis.compaction_advisor import infer_target_file_size
from ice.analysis.file_stats import FileStats, compute_file_stats
from ice.display.tables import format_bytes


Severity = Literal["info", "warn", "critical"]


@dataclass
class HealthResult:
    name: str
    severity: Severity
    message: str
    recommendation: str


def check_small_files(data_files: pa.Table) -> HealthResult:
    sizes = data_files.column("file_size_in_bytes").to_pylist()
    stats = compute_file_stats(sizes)
    ratio = stats.small_file_count / stats.total_files if stats.total_files else 0

    if ratio > 0.5:
        return HealthResult(
            name="Small Files",
            severity="critical",
            message=f"{stats.small_file_count}/{stats.total_files} files ({ratio:.0%}) are under 10 MB",
            recommendation="Run compaction to merge small files. Target 100-500 MB per file.",
        )
    if ratio > 0.2:
        return HealthResult(
            name="Small Files",
            severity="warn",
            message=f"{stats.small_file_count}/{stats.total_files} files ({ratio:.0%}) are under 10 MB",
            recommendation="Consider compacting small files to improve read performance.",
        )
    return HealthResult(
        name="Small Files",
        severity="info",
        message=f"{stats.small_file_count}/{stats.total_files} files under 10 MB",
        recommendation="File sizes look healthy.",
    )


WELL_SIZED_FLOOR = 64 * 1024 * 1024


def check_file_count(data_files: pa.Table) -> HealthResult:
    total = len(data_files)
    if total == 0:
        return HealthResult(
            name="File Count",
            severity="info",
            message="No data files",
            recommendation="Table appears empty.",
        )

    sizes = data_files.column("file_size_in_bytes").to_pylist()
    total_size = sum(sizes)
    stats = compute_file_stats(sizes)
    small_ratio = stats.small_file_count / stats.total_files if stats.total_files else 0
    avg_size = total_size / total if total else 0

    if small_ratio < 0.15 and avg_size >= WELL_SIZED_FLOOR:
        return HealthResult(
            name="File Count",
            severity="info",
            message=f"{total} data files (avg {format_bytes(avg_size)}, {small_ratio:.0%} small)",
            recommendation="Files are well-sized. File count is appropriate for table size.",
        )

    target_size, target_label = infer_target_file_size(sizes)
    ideal_files = max(1, total_size // target_size)
    ratio = total / ideal_files

    if ratio > 10:
        return HealthResult(
            name="File Count",
            severity="critical",
            message=f"{total} data files ({ratio:.1f}x the ideal {ideal_files} at {target_label})",
            recommendation="Run compaction to reduce file count. Too many files degrades read performance.",
        )
    if ratio > 7:
        return HealthResult(
            name="File Count",
            severity="warn",
            message=f"{total} data files ({ratio:.1f}x the ideal {ideal_files} at {target_label})",
            recommendation="Consider compaction to keep file count manageable.",
        )
    return HealthResult(
        name="File Count",
        severity="info",
        message=f"{total} data files ({ratio:.1f}x the ideal {ideal_files} at {target_label})",
        recommendation="File count is healthy.",
    )


def check_oversized_files(data_files: pa.Table) -> HealthResult:
    sizes = data_files.column("file_size_in_bytes").to_pylist()
    stats = compute_file_stats(sizes)
    if stats.oversized_file_count > 0:
        return HealthResult(
            name="Oversized Files",
            severity="warn",
            message=f"{stats.oversized_file_count} files exceed 1 GB",
            recommendation="Consider splitting large files. Target 100-500 MB per file.",
        )
    return HealthResult(
        name="Oversized Files",
        severity="info",
        message="No files exceed 1 GB",
        recommendation="File sizes look healthy.",
    )


def check_snapshot_bloat(snapshots: pa.Table) -> HealthResult:
    count = len(snapshots)
    if count > 500:
        return HealthResult(
            name="Snapshot Bloat",
            severity="critical",
            message=f"{count} snapshots retained",
            recommendation="Expire old snapshots. Run: table.manage_snapshots().expire_snapshots_older_than(...).",
        )
    if count > 100:
        return HealthResult(
            name="Snapshot Bloat",
            severity="warn",
            message=f"{count} snapshots retained",
            recommendation="Consider expiring old snapshots to reduce metadata size.",
        )
    return HealthResult(
        name="Snapshot Bloat",
        severity="info",
        message=f"{count} snapshots",
        recommendation="Snapshot count is healthy.",
    )


def check_delete_file_ratio(data_files: pa.Table, delete_files: pa.Table) -> HealthResult:
    data_count = len(data_files)
    delete_count = len(delete_files)
    if data_count == 0:
        return HealthResult(
            name="Delete Files",
            severity="info",
            message="No data files",
            recommendation="Table appears empty.",
        )
    ratio = delete_count / data_count
    if ratio > 0.5:
        return HealthResult(
            name="Delete Files",
            severity="critical",
            message=f"{delete_count} delete files vs {data_count} data files (ratio: {ratio:.2f})",
            recommendation="High merge-on-read overhead. Run compaction to rewrite data files and remove deletes.",
        )
    if ratio > 0.1:
        return HealthResult(
            name="Delete Files",
            severity="warn",
            message=f"{delete_count} delete files vs {data_count} data files (ratio: {ratio:.2f})",
            recommendation="Consider compaction to merge delete files into data files.",
        )
    return HealthResult(
        name="Delete Files",
        severity="info",
        message=f"{delete_count} delete files vs {data_count} data files",
        recommendation="Delete file ratio is healthy.",
    )


def check_manifest_fragmentation(manifests: pa.Table) -> HealthResult:
    count = len(manifests)
    if count == 0:
        return HealthResult(
            name="Manifest Fragmentation",
            severity="info",
            message="No manifests found",
            recommendation="Table may be empty.",
        )

    added = manifests.column("added_data_files_count").to_pylist()
    existing = manifests.column("existing_data_files_count").to_pylist()
    total_files_per_manifest = [a + e for a, e in zip(added, existing)]
    avg_files = sum(total_files_per_manifest) / len(total_files_per_manifest) if total_files_per_manifest else 0

    if count > 100 and avg_files < 10:
        return HealthResult(
            name="Manifest Fragmentation",
            severity="critical",
            message=f"{count} manifests with avg {avg_files:.0f} files each",
            recommendation="Rewrite manifests to consolidate. Many small manifests slow down planning.",
        )
    if count > 50 and avg_files < 20:
        return HealthResult(
            name="Manifest Fragmentation",
            severity="warn",
            message=f"{count} manifests with avg {avg_files:.0f} files each",
            recommendation="Consider rewriting manifests to improve scan planning.",
        )
    return HealthResult(
        name="Manifest Fragmentation",
        severity="info",
        message=f"{count} manifests with avg {avg_files:.0f} files each",
        recommendation="Manifest structure looks healthy.",
    )


def check_partition_skew(partitions: pa.Table) -> HealthResult:
    if len(partitions) == 0:
        return HealthResult(
            name="Partition Skew",
            severity="info",
            message="No partitions (unpartitioned table)",
            recommendation="N/A",
        )

    file_counts = partitions.column("file_count").to_pylist()
    if not file_counts:
        return HealthResult(
            name="Partition Skew",
            severity="info",
            message="No partition data available",
            recommendation="N/A",
        )

    avg = sum(file_counts) / len(file_counts)
    max_count = max(file_counts)

    if avg > 0 and max_count > avg * 10:
        max_idx = file_counts.index(max_count)
        partition_col = partitions.column("partition").to_pylist() if "partition" in partitions.column_names else None
        skewed = str(partition_col[max_idx]) if partition_col else f"index {max_idx}"
        return HealthResult(
            name="Partition Skew",
            severity="warn",
            message=f"Partition {skewed} has {max_count} files vs avg {avg:.0f}",
            recommendation="Some partitions are significantly larger. Review partition strategy.",
        )
    return HealthResult(
        name="Partition Skew",
        severity="info",
        message=f"Partitions look balanced (max: {max_count}, avg: {avg:.0f})",
        recommendation="Partition distribution is healthy.",
    )


def run_all_checks(
    data_files: pa.Table,
    delete_files: pa.Table,
    snapshots: pa.Table,
    manifests: pa.Table,
    partitions: pa.Table,
) -> list[HealthResult]:
    return [
        check_file_count(data_files),
        check_small_files(data_files),
        check_oversized_files(data_files),
        check_snapshot_bloat(snapshots),
        check_delete_file_ratio(data_files, delete_files),
        check_manifest_fragmentation(manifests),
        check_partition_skew(partitions),
    ]
