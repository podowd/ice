from __future__ import annotations

from typing import Optional

import typer
from rich.console import Console

from ice.catalog import load_table
from ice.display.tables import print_json
from ice.display.timeline_fmt import print_timeline_entry
from ice.errors import handle_errors

console = Console()


@handle_errors
def timeline(
    table_id: str,
    catalog: Optional[str] = None,
    limit: Optional[int] = None,
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)
    snapshots = table.inspect.snapshots()
    snapshot_rows = snapshots.to_pydict()

    ids = snapshot_rows["snapshot_id"]
    parents = snapshot_rows["parent_id"]
    timestamps = snapshot_rows["committed_at"]
    operations = snapshot_rows["operation"]
    summaries = snapshot_rows.get("summary", [None] * len(ids))

    schemas_by_snap = {}
    partitions_by_snap = {}
    for snap in table.metadata.snapshots:
        schemas_by_snap[snap.snapshot_id] = snap.schema_id
        spec_id = None
        if snap.summary and hasattr(snap.summary, "additional_properties"):
            spec_id = snap.summary.additional_properties.get("partition-spec-id")
        partitions_by_snap[snap.snapshot_id] = spec_id

    entries = list(zip(ids, parents, timestamps, operations, summaries))
    entries.sort(key=lambda x: x[2], reverse=True)

    if limit:
        entries = entries[:limit]

    if json_output:
        rows = []
        for snap_id, parent_id, ts, op, summary in entries:
            rows.append({
                "snapshot_id": snap_id,
                "parent_id": parent_id,
                "timestamp": str(ts),
                "operation": op,
                "summary": summary,
            })
        print_json(rows)
        return

    prev_schema_id = None
    prev_partition_spec_id = None
    for snap_id, parent_id, ts, op, summary in reversed(entries):
        schema_id = schemas_by_snap.get(snap_id)
        schema_changed = prev_schema_id is not None and schema_id != prev_schema_id
        prev_schema_id = schema_id

        partition_spec_id = partitions_by_snap.get(snap_id)
        partition_changed = prev_partition_spec_id is not None and partition_spec_id != prev_partition_spec_id
        prev_partition_spec_id = partition_spec_id

        summary_dict = {}
        if isinstance(summary, dict):
            summary_dict = summary
        elif isinstance(summary, list):
            summary_dict = {k: v for k, v in summary}
        elif isinstance(summary, str):
            try:
                import json
                summary_dict = json.loads(summary)
            except (ValueError, TypeError):
                pass

        print_timeline_entry(
            snapshot_id=snap_id,
            parent_id=parent_id,
            timestamp=ts,
            operation=op,
            summary=summary_dict,
            schema_changed=schema_changed,
            partition_changed=partition_changed,
        )
