from __future__ import annotations

from typing import Optional

from rich.console import Console
from rich.table import Table
from rich.tree import Tree

from ice.catalog import load_table
from ice.display.tables import format_bytes, print_json
from ice.errors import handle_errors

console = Console()


@handle_errors
def snap(
    table_id: str,
    catalog: Optional[str] = None,
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)

    snapshots = table.inspect.snapshots()
    refs = table.inspect.refs()
    manifests = table.inspect.manifests()

    snap_dict = snapshots.to_pydict()
    ids = snap_dict["snapshot_id"]
    parents = snap_dict["parent_id"]
    timestamps = snap_dict["committed_at"]
    operations = snap_dict["operation"]
    summaries = snap_dict.get("summary", [None] * len(ids))

    ref_dict = refs.to_pydict()
    ref_names = ref_dict.get("name", [])
    ref_types = ref_dict.get("type", [])
    ref_snap_ids = ref_dict.get("snapshot_id", [])

    manifest_dict = manifests.to_pydict()
    manifest_snap_ids = manifest_dict.get("added_snapshot_id", [])
    manifest_lengths = manifest_dict.get("length", [])
    manifest_added_files = manifest_dict.get("added_data_files_count", [])
    manifest_existing_files = manifest_dict.get("existing_data_files_count", [])
    manifest_deleted_files = manifest_dict.get("deleted_data_files_count", [])

    manifests_by_snap: dict[int, list[dict]] = {}
    for i in range(len(manifest_snap_ids)):
        sid = manifest_snap_ids[i]
        if sid not in manifests_by_snap:
            manifests_by_snap[sid] = []
        manifests_by_snap[sid].append({
            "length": manifest_lengths[i],
            "added_files": manifest_added_files[i],
            "existing_files": manifest_existing_files[i],
            "deleted_files": manifest_deleted_files[i],
        })

    refs_by_snap: dict[int, list[tuple[str, str]]] = {}
    for i in range(len(ref_names)):
        sid = ref_snap_ids[i]
        if sid not in refs_by_snap:
            refs_by_snap[sid] = []
        refs_by_snap[sid].append((ref_names[i], ref_types[i]))

    if json_output:
        rows = []
        for i in range(len(ids)):
            sid = ids[i]
            mfsts = manifests_by_snap.get(sid, [])
            row = {
                "snapshot_id": sid,
                "parent_id": parents[i],
                "timestamp": str(timestamps[i]),
                "operation": operations[i],
                "manifest_count": len(mfsts),
                "refs": refs_by_snap.get(sid, []),
            }
            rows.append(row)
        print_json(rows)
        return

    if ref_names:
        console.print("\n[bold]Branches & Tags[/bold]")
        ref_table = Table()
        ref_table.add_column("Name", style="cyan")
        ref_table.add_column("Type", style="yellow")
        ref_table.add_column("Snapshot ID", style="green")
        for i in range(len(ref_names)):
            ref_table.add_row(ref_names[i], ref_types[i], str(ref_snap_ids[i]))
        console.print(ref_table)
        console.print()

    console.print("[bold]Snapshots[/bold]")
    snap_table = Table(show_lines=True)
    snap_table.add_column("Snapshot ID", style="bold cyan")
    snap_table.add_column("Parent", style="dim")
    snap_table.add_column("Timestamp")
    snap_table.add_column("Operation", style="yellow")
    snap_table.add_column("Manifests", justify="right")
    snap_table.add_column("Added/Existing/Deleted Files", justify="right")
    snap_table.add_column("Refs", style="magenta")

    entries = list(zip(ids, parents, timestamps, operations))
    entries.sort(key=lambda x: x[2], reverse=True)

    for sid, pid, ts, op in entries:
        mfsts = manifests_by_snap.get(sid, [])
        total_added = sum(m["added_files"] for m in mfsts)
        total_existing = sum(m["existing_files"] for m in mfsts)
        total_deleted = sum(m["deleted_files"] for m in mfsts)

        ref_labels = []
        for name, rtype in refs_by_snap.get(sid, []):
            ref_labels.append(f"{name} ({rtype})")

        snap_table.add_row(
            str(sid),
            str(pid) if pid else "-",
            str(ts),
            op,
            str(len(mfsts)),
            f"{total_added} / {total_existing} / {total_deleted}",
            ", ".join(ref_labels) if ref_labels else "-",
        )

    console.print(snap_table)
