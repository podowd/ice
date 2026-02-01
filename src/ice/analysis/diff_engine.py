from __future__ import annotations

from dataclasses import dataclass, field

import pyarrow as pa
from pyiceberg.table import Table


@dataclass
class SnapshotDiff:
    from_snapshot: int
    to_snapshot: int
    added_files: list[str] = field(default_factory=list)
    removed_files: list[str] = field(default_factory=list)
    added_rows: int = 0
    removed_rows: int = 0
    added_size: int = 0
    removed_size: int = 0
    schema_changed: bool = False
    schema_diff: list[str] = field(default_factory=list)
    partition_changed: bool = False
    partition_diff: list[str] = field(default_factory=list)


def _data_files_to_map(data_files: pa.Table) -> dict[str, dict]:
    paths = data_files.column("file_path").to_pylist()
    records = data_files.column("record_count").to_pylist()
    sizes = data_files.column("file_size_in_bytes").to_pylist()
    return {
        p: {"record_count": r, "file_size": s}
        for p, r, s in zip(paths, records, sizes)
    }


def _diff_schemas(table: Table, from_snap_id: int, to_snap_id: int) -> tuple[bool, list[str]]:
    snapshots_by_id = {s.snapshot_id: s for s in table.metadata.snapshots}
    from_snap = snapshots_by_id.get(from_snap_id)
    to_snap = snapshots_by_id.get(to_snap_id)
    if not from_snap or not to_snap:
        return False, []

    from_schema_id = from_snap.schema_id or 0
    to_schema_id = to_snap.schema_id or 0

    if from_schema_id == to_schema_id:
        return False, []

    schemas_by_id = {s.schema_id: s for s in table.metadata.schemas}
    from_schema = schemas_by_id.get(from_schema_id)
    to_schema = schemas_by_id.get(to_schema_id)
    if not from_schema or not to_schema:
        return True, ["Schema IDs differ but schemas not found in metadata"]

    from_fields = {f.field_id: f for f in from_schema.fields}
    to_fields = {f.field_id: f for f in to_schema.fields}

    diffs = []
    for fid in sorted(set(from_fields) | set(to_fields)):
        if fid in to_fields and fid not in from_fields:
            f = to_fields[fid]
            diffs.append(f"+ {f.name} ({f.field_type}, id={fid})")
        elif fid in from_fields and fid not in to_fields:
            f = from_fields[fid]
            diffs.append(f"- {f.name} ({f.field_type}, id={fid})")
        else:
            ff = from_fields[fid]
            tf = to_fields[fid]
            changes = []
            if ff.name != tf.name:
                changes.append(f"name: {ff.name} -> {tf.name}")
            if str(ff.field_type) != str(tf.field_type):
                changes.append(f"type: {ff.field_type} -> {tf.field_type}")
            if ff.required != tf.required:
                changes.append(f"required: {ff.required} -> {tf.required}")
            if changes:
                diffs.append(f"~ {tf.name} ({', '.join(changes)})")

    return True, diffs


def _diff_partitions(table: Table, from_snap_id: int, to_snap_id: int) -> tuple[bool, list[str]]:
    snapshots_by_id = {s.snapshot_id: s for s in table.metadata.snapshots}
    from_snap = snapshots_by_id.get(from_snap_id)
    to_snap = snapshots_by_id.get(to_snap_id)
    if not from_snap or not to_snap:
        return False, []

    from_spec_id = from_snap.summary.additional_properties.get("partition-spec-id") if from_snap.summary else None
    to_spec_id = to_snap.summary.additional_properties.get("partition-spec-id") if to_snap.summary else None

    if from_spec_id == to_spec_id:
        return False, []

    return True, [f"Partition spec changed from {from_spec_id} to {to_spec_id}"]


def compute_diff(table: Table, from_snapshot: int, to_snapshot: int) -> SnapshotDiff:
    from_files = table.inspect.data_files(snapshot_id=from_snapshot)
    to_files = table.inspect.data_files(snapshot_id=to_snapshot)

    from_map = _data_files_to_map(from_files)
    to_map = _data_files_to_map(to_files)

    from_paths = set(from_map.keys())
    to_paths = set(to_map.keys())

    added = to_paths - from_paths
    removed = from_paths - to_paths

    schema_changed, schema_diff = _diff_schemas(table, from_snapshot, to_snapshot)
    partition_changed, partition_diff = _diff_partitions(table, from_snapshot, to_snapshot)

    return SnapshotDiff(
        from_snapshot=from_snapshot,
        to_snapshot=to_snapshot,
        added_files=sorted(added),
        removed_files=sorted(removed),
        added_rows=sum(to_map[p]["record_count"] for p in added),
        removed_rows=sum(from_map[p]["record_count"] for p in removed),
        added_size=sum(to_map[p]["file_size"] for p in added),
        removed_size=sum(from_map[p]["file_size"] for p in removed),
        schema_changed=schema_changed,
        schema_diff=schema_diff,
        partition_changed=partition_changed,
        partition_diff=partition_diff,
    )
