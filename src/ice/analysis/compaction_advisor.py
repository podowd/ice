from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field
from typing import Literal

import pyarrow as pa

Urgency = Literal["critical", "high", "medium", "ok"]


@dataclass
class WritePattern:
    total_snapshots: int
    append_count: int
    replace_count: int
    overwrite_count: int
    delete_count: int
    has_compaction: bool
    avg_interval_seconds: float
    median_interval_seconds: float
    min_interval_seconds: float
    max_interval_seconds: float
    avg_files_per_append: float
    avg_size_per_append: float
    avg_records_per_append: float


@dataclass
class FileProjection:
    current_files: int
    current_size: int
    files_per_day: float
    projected_1d: int
    projected_7d: int
    projected_30d: int
    projected_90d: int
    days_to_threshold: float | None

    FILE_THRESHOLD = 10_000


@dataclass
class PartitionCompactionInfo:
    partition_value: str
    file_count: int
    total_size: int
    avg_file_size: float
    small_file_count: int
    small_file_ratio: float
    urgency: Urgency
    estimated_files_after: int


@dataclass
class CompactionRecommendation:
    target_file_size: int
    target_file_size_label: str
    frequency: str
    urgency: Urgency
    reason: str
    overall_small_file_ratio: float


@dataclass
class CompactionReport:
    table_id: str
    write_pattern: WritePattern | None
    file_projection: FileProjection | None
    partition_breakdown: list[PartitionCompactionInfo]
    recommendation: CompactionRecommendation
    compaction_sql: list[str]


SMALL_THRESHOLD = 10 * 1024 * 1024
MIN_APPENDS_FOR_PROJECTION = 5
DEFAULT_TARGET = 256 * 1024 * 1024


def infer_target_file_size(sizes: list[int]) -> tuple[int, str]:
    well_sized = [s for s in sizes if s >= SMALL_THRESHOLD]
    if not well_sized:
        return DEFAULT_TARGET, "256 MB (default)"
    well_sized.sort()
    median = well_sized[len(well_sized) // 2]
    label = _format_size(median)
    return median, f"{label} (observed median)"


def _format_size(size: int) -> str:
    if size >= 1024 * 1024 * 1024:
        return f"{size / (1024 ** 3):.1f} GB"
    return f"{size / (1024 ** 2):.0f} MB"


def _parse_summary(summary) -> dict[str, str]:
    if isinstance(summary, dict):
        return summary
    if isinstance(summary, list):
        return {k: v for k, v in summary}
    if isinstance(summary, str):
        try:
            return json.loads(summary)
        except (ValueError, TypeError):
            return {}
    return {}


def analyze_write_pattern(snapshots: pa.Table) -> WritePattern | None:
    if len(snapshots) == 0:
        return None

    rows = snapshots.to_pydict()
    ids = rows["snapshot_id"]
    timestamps = rows["committed_at"]
    operations = rows["operation"]
    summaries = rows.get("summary", [None] * len(ids))

    entries = sorted(zip(ids, timestamps, operations, summaries), key=lambda x: x[1])

    op_counts: dict[str, int] = {}
    for _, _, op, _ in entries:
        op_counts[op] = op_counts.get(op, 0) + 1

    append_count = op_counts.get("append", 0)
    replace_count = op_counts.get("replace", 0)
    overwrite_count = op_counts.get("overwrite", 0)
    delete_count = op_counts.get("delete", 0)
    has_compaction = replace_count > 0

    appends = [(ts, summary) for _, ts, op, summary in entries if op == "append"]

    if len(appends) < 2:
        return WritePattern(
            total_snapshots=len(entries),
            append_count=append_count,
            replace_count=replace_count,
            overwrite_count=overwrite_count,
            delete_count=delete_count,
            has_compaction=has_compaction,
            avg_interval_seconds=0,
            median_interval_seconds=0,
            min_interval_seconds=0,
            max_interval_seconds=0,
            avg_files_per_append=0,
            avg_size_per_append=0,
            avg_records_per_append=0,
        )

    intervals = []
    for i in range(1, len(appends)):
        prev_ts = appends[i - 1][0]
        curr_ts = appends[i][0]
        diff = (curr_ts - prev_ts).total_seconds()
        if diff > 0:
            intervals.append(diff)

    if not intervals:
        intervals = [0]

    files_per_append = []
    size_per_append = []
    records_per_append = []
    for _, summary in appends:
        s = _parse_summary(summary)
        files_per_append.append(int(s.get("added-data-files", "0")))
        size_per_append.append(int(s.get("added-files-size", "0")))
        records_per_append.append(int(s.get("added-records", "0")))

    return WritePattern(
        total_snapshots=len(entries),
        append_count=append_count,
        replace_count=replace_count,
        overwrite_count=overwrite_count,
        delete_count=delete_count,
        has_compaction=has_compaction,
        avg_interval_seconds=statistics.mean(intervals),
        median_interval_seconds=statistics.median(intervals),
        min_interval_seconds=min(intervals),
        max_interval_seconds=max(intervals),
        avg_files_per_append=statistics.mean(files_per_append) if files_per_append else 0,
        avg_size_per_append=statistics.mean(size_per_append) if size_per_append else 0,
        avg_records_per_append=statistics.mean(records_per_append) if records_per_append else 0,
    )


def project_file_accumulation(
    write_pattern: WritePattern,
    current_files: int,
    current_size: int,
) -> FileProjection | None:
    if write_pattern is None or write_pattern.avg_interval_seconds <= 0:
        return None

    if write_pattern.append_count < MIN_APPENDS_FOR_PROJECTION:
        return None

    files_per_day = (86400 / write_pattern.avg_interval_seconds) * write_pattern.avg_files_per_append

    projected_1d = current_files + int(files_per_day * 1)
    projected_7d = current_files + int(files_per_day * 7)
    projected_30d = current_files + int(files_per_day * 30)
    projected_90d = current_files + int(files_per_day * 90)

    threshold = FileProjection.FILE_THRESHOLD
    days_to_threshold = None
    if files_per_day > 0 and current_files < threshold:
        days_to_threshold = (threshold - current_files) / files_per_day

    return FileProjection(
        current_files=current_files,
        current_size=current_size,
        files_per_day=files_per_day,
        projected_1d=projected_1d,
        projected_7d=projected_7d,
        projected_30d=projected_30d,
        projected_90d=projected_90d,
        days_to_threshold=days_to_threshold,
    )


def analyze_partitions(
    data_files: pa.Table,
    target_file_size: int,
) -> list[PartitionCompactionInfo]:
    if len(data_files) == 0:
        return []

    col_names = data_files.column_names
    has_partition = "partition" in col_names

    sizes = data_files.column("file_size_in_bytes").to_pylist()

    if not has_partition:
        total_size = sum(sizes)
        small_count = sum(1 for s in sizes if s < SMALL_THRESHOLD)
        ratio = small_count / len(sizes) if sizes else 0
        avg_size = total_size / len(sizes) if sizes else 0
        estimated_after = max(1, math.ceil(total_size / target_file_size)) if total_size > 0 else 0
        urgency = _compute_urgency(ratio, len(sizes), total_size, target_file_size)
        return [PartitionCompactionInfo(
            partition_value="(unpartitioned)",
            file_count=len(sizes),
            total_size=total_size,
            avg_file_size=avg_size,
            small_file_count=small_count,
            small_file_ratio=ratio,
            urgency=urgency,
            estimated_files_after=estimated_after,
        )]

    partitions = data_files.column("partition").to_pylist()
    groups: dict[str, list[int]] = {}
    for part, size in zip(partitions, sizes):
        raw = str(part)
        key = "(unpartitioned)" if raw in ("{}", "") else raw
        if key not in groups:
            groups[key] = []
        groups[key].append(size)

    results = []
    for part_val, part_sizes in groups.items():
        total_size = sum(part_sizes)
        file_count = len(part_sizes)
        small_count = sum(1 for s in part_sizes if s < SMALL_THRESHOLD)
        ratio = small_count / file_count if file_count else 0
        avg_size = total_size / file_count if file_count else 0
        estimated_after = max(1, math.ceil(total_size / target_file_size)) if total_size > 0 else 0
        urgency = _compute_urgency(ratio, file_count, total_size, target_file_size)
        results.append(PartitionCompactionInfo(
            partition_value=part_val,
            file_count=file_count,
            total_size=total_size,
            avg_file_size=avg_size,
            small_file_count=small_count,
            small_file_ratio=ratio,
            urgency=urgency,
            estimated_files_after=estimated_after,
        ))

    urgency_order = {"critical": 0, "high": 1, "medium": 2, "ok": 3}
    results.sort(key=lambda x: (urgency_order[x.urgency], -x.small_file_count))
    return results


WELL_SIZED_FLOOR = 64 * 1024 * 1024


def _compute_urgency(small_file_ratio: float, file_count: int, total_size: int = 0, target_file_size: int = 512 * 1024 * 1024) -> Urgency:
    avg_file_size = total_size / file_count if file_count > 0 and total_size > 0 else 0
    well_sized = small_file_ratio < 0.15 and avg_file_size >= WELL_SIZED_FLOOR

    if well_sized:
        return "ok"

    ideal_files = max(1, total_size // target_file_size) if total_size > 0 else 1
    file_ratio = file_count / ideal_files

    if small_file_ratio > 0.7 or file_ratio > 10:
        return "critical"
    if small_file_ratio > 0.5 or file_ratio > 7:
        return "high"
    if small_file_ratio > 0.3 or file_ratio > 4:
        return "medium"
    return "ok"


def generate_recommendation(
    write_pattern: WritePattern | None,
    file_projection: FileProjection | None,
    partition_breakdown: list[PartitionCompactionInfo],
    target: int = DEFAULT_TARGET,
    target_label: str = "256 MB (default)",
) -> CompactionRecommendation:
    files_per_day = file_projection.files_per_day if file_projection else 0
    current_files = (
        file_projection.current_files if file_projection
        else sum(p.file_count for p in partition_breakdown)
    )

    if files_per_day > 500:
        frequency = "every 2 hours"
    elif files_per_day > 100:
        frequency = "every 6 hours"
    elif files_per_day > 50:
        frequency = "every 12 hours"
    elif files_per_day > 10:
        frequency = "daily"
    elif files_per_day > 1:
        frequency = "weekly"
    else:
        frequency = "as needed"

    total_files = sum(p.file_count for p in partition_breakdown)
    total_small = sum(p.small_file_count for p in partition_breakdown)
    overall_ratio = total_small / total_files if total_files else 0

    urgency_order = {"critical": 0, "high": 1, "medium": 2, "ok": 3}
    partition_urgencies = [p.urgency for p in partition_breakdown]
    worst_partition = min(partition_urgencies, key=lambda u: urgency_order[u]) if partition_urgencies else "ok"

    if overall_ratio > 0.5 or worst_partition == "critical":
        urgency: Urgency = "critical"
    elif overall_ratio > 0.3 or worst_partition == "high":
        urgency = "high"
    elif overall_ratio > 0.15 or worst_partition == "medium":
        urgency = "medium"
    else:
        urgency = "ok"

    reasons = []
    if urgency == "ok":
        reasons.append("table appears healthy")
    else:
        if overall_ratio > 0.15:
            reasons.append(f"{overall_ratio:.0%} of files are under 10 MB")
        if files_per_day > 10:
            reasons.append(f"{files_per_day:.1f} new files/day")
        if current_files > 1000 and worst_partition != "ok":
            reasons.append(f"{current_files} total files")
        if write_pattern and write_pattern.has_compaction:
            reasons.append("compaction already detected in history")
        if not reasons:
            reasons.append("minor file size drift detected")

    return CompactionRecommendation(
        target_file_size=target,
        target_file_size_label=target_label,
        frequency=frequency,
        urgency=urgency,
        reason="; ".join(reasons),
        overall_small_file_ratio=overall_ratio,
    )


Engine = Literal["spark", "snowflake", "all"]


def generate_compaction_sql(
    table_id: str,
    recommendation: CompactionRecommendation,
    partition_breakdown: list[PartitionCompactionInfo],
    engine: Engine = "all",
) -> list[str]:
    target_bytes = recommendation.target_file_size
    statements = []

    if engine in ("spark", "all"):
        statements.append(
            f"-- Full table compaction (Spark)\n"
            f"CALL catalog.system.rewrite_data_files(\n"
            f"  table => '{table_id}',\n"
            f"  options => map(\n"
            f"    'target-file-size-bytes', '{target_bytes}',\n"
            f"    'min-file-size-bytes', '{target_bytes // 2}',\n"
            f"    'max-file-size-bytes', '{target_bytes * 2}'\n"
            f"  )\n"
            f")"
        )

        urgent = [p for p in partition_breakdown if p.urgency in ("critical", "high")][:3]
        for p in urgent:
            if p.partition_value == "(unpartitioned)":
                continue
            statements.append(
                f"-- Partition compaction: {p.partition_value} ({p.urgency})\n"
                f"CALL catalog.system.rewrite_data_files(\n"
                f"  table => '{table_id}',\n"
                f"  where => '{p.partition_value}',\n"
                f"  options => map(\n"
                f"    'target-file-size-bytes', '{target_bytes}'\n"
                f"  )\n"
                f")"
            )

    if engine in ("snowflake", "all"):
        statements.append(
            f"-- Snowflake compaction\n"
            f"ALTER ICEBERG TABLE {table_id} COMPACT;"
        )

    return statements


def build_compaction_report(
    table_id: str,
    snapshots: pa.Table,
    data_files: pa.Table,
    engine: Engine = "all",
) -> CompactionReport:
    write_pattern = analyze_write_pattern(snapshots)

    sizes = data_files.column("file_size_in_bytes").to_pylist() if len(data_files) > 0 else []
    current_files = len(sizes)
    current_size = sum(sizes)

    file_projection = project_file_accumulation(write_pattern, current_files, current_size)

    target_for_analysis, target_label = infer_target_file_size(sizes)

    partition_breakdown = analyze_partitions(data_files, target_for_analysis)
    recommendation = generate_recommendation(write_pattern, file_projection, partition_breakdown, target_for_analysis, target_label)
    compaction_sql = generate_compaction_sql(table_id, recommendation, partition_breakdown, engine)

    return CompactionReport(
        table_id=table_id,
        write_pattern=write_pattern,
        file_projection=file_projection,
        partition_breakdown=partition_breakdown,
        recommendation=recommendation,
        compaction_sql=compaction_sql,
    )
