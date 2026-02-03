from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ice.catalog import load_table
from ice.display.tables import format_bytes, print_json
from ice.errors import handle_errors

console = Console()


def _days_ago(ts: datetime) -> int:
    now = datetime.now(timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return (now - ts).days


def _analyze_expiration(
    table,
    snapshots_to_keep: list[dict],
    snapshots_to_expire: list[dict],
) -> dict:
    keep_ids = {s["snapshot_id"] for s in snapshots_to_keep}
    expire_ids = {s["snapshot_id"] for s in snapshots_to_expire}

    manifests = table.inspect.manifests()
    manifest_dict = manifests.to_pydict()
    manifest_snap_ids = manifest_dict.get("added_snapshot_id", [])
    manifest_lengths = manifest_dict.get("length", [])

    manifests_to_expire_size = 0
    manifests_to_expire_count = 0
    for snap_id, length in zip(manifest_snap_ids, manifest_lengths):
        if snap_id in expire_ids and snap_id not in keep_ids:
            manifests_to_expire_size += length
            manifests_to_expire_count += 1

    return {
        "manifests_to_expire_count": manifests_to_expire_count,
        "manifests_to_expire_size": manifests_to_expire_size,
    }


def _show_snapshot_summary(table_id: str, snapshots: list[dict], json_output: bool) -> None:
    if not snapshots:
        if json_output:
            print_json({"table": table_id, "total_snapshots": 0, "message": "No snapshots"})
        else:
            console.print(f"\n[bold cyan]Snapshot Summary:[/bold cyan] {table_id}")
            console.print("\n[dim]No snapshots found.[/dim]")
        return

    oldest = snapshots[-1]
    newest = snapshots[0]

    by_week: dict[str, int] = {}
    by_operation: dict[str, int] = {}
    for snap in snapshots:
        ts = snap["timestamp"]
        week_key = ts.strftime("%Y-W%W")
        by_week[week_key] = by_week.get(week_key, 0) + 1
        op = snap["operation"]
        by_operation[op] = by_operation.get(op, 0) + 1

    if json_output:
        print_json({
            "table": table_id,
            "total_snapshots": len(snapshots),
            "oldest": {
                "snapshot_id": oldest["snapshot_id"],
                "timestamp": str(oldest["timestamp"]),
                "days_ago": _days_ago(oldest["timestamp"]),
            },
            "newest": {
                "snapshot_id": newest["snapshot_id"],
                "timestamp": str(newest["timestamp"]),
                "days_ago": _days_ago(newest["timestamp"]),
            },
            "by_operation": by_operation,
            "by_week": by_week,
        })
        return

    console.print(f"\n[bold cyan]Snapshot Summary:[/bold cyan] {table_id}\n")

    summary = Table(show_lines=False, show_header=False, box=None, padding=(0, 2))
    summary.add_column(style="bold")
    summary.add_column(style="green")
    summary.add_row("Total Snapshots", str(len(snapshots)))
    summary.add_row("Oldest", f"{oldest['timestamp']} ({_days_ago(oldest['timestamp'])} days ago)")
    summary.add_row("Newest", f"{newest['timestamp']} ({_days_ago(newest['timestamp'])} days ago)")
    console.print(summary)
    console.print()

    if by_operation:
        op_table = Table(title="By Operation", show_lines=False)
        op_table.add_column("Operation", style="yellow")
        op_table.add_column("Count", justify="right")
        for op, count in sorted(by_operation.items(), key=lambda x: -x[1]):
            op_table.add_row(op, str(count))
        console.print(op_table)
        console.print()

    console.print(Panel(
        "Specify criteria to see expiration plan:\n\n"
        "  [cyan]--older-than N[/cyan]   Expire snapshots older than N days\n"
        "  [cyan]--retain-last N[/cyan]  Always keep last N snapshots\n\n"
        "Examples:\n"
        f"  ice expire {table_id} --older-than 30\n"
        f"  ice expire {table_id} --retain-last 10\n"
        f"  ice expire {table_id} --older-than 14 --retain-last 5",
        title="Next Steps",
        border_style="dim",
    ))


@handle_errors
def expire(
    table_id: str,
    catalog: Optional[str] = None,
    older_than_days: Optional[int] = None,
    retain_last: Optional[int] = None,
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)

    snapshots_table = table.inspect.snapshots()
    snap_dict = snapshots_table.to_pydict()

    ids = snap_dict["snapshot_id"]
    timestamps = snap_dict["committed_at"]
    operations = snap_dict["operation"]
    parents = snap_dict.get("parent_id", [None] * len(ids))

    snapshots = []
    for i in range(len(ids)):
        snapshots.append({
            "snapshot_id": ids[i],
            "timestamp": timestamps[i],
            "operation": operations[i],
            "parent_id": parents[i],
        })

    snapshots.sort(key=lambda x: x["timestamp"], reverse=True)

    if older_than_days is None and retain_last is None:
        _show_snapshot_summary(table_id, snapshots, json_output)
        return

    cutoff = None
    if older_than_days is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)

    snapshots_to_keep = []
    snapshots_to_expire = []

    for i, snap in enumerate(snapshots):
        keep = False

        if retain_last is not None and i < retain_last:
            keep = True

        ts = snap["timestamp"]
        if hasattr(ts, "tzinfo") and ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)

        if cutoff is not None and ts >= cutoff:
            keep = True

        if i == 0:
            keep = True

        if keep:
            snapshots_to_keep.append(snap)
        else:
            snapshots_to_expire.append(snap)

    analysis = _analyze_expiration(table, snapshots_to_keep, snapshots_to_expire)

    result = {
        "table": table_id,
        "total_snapshots": len(snapshots),
        "snapshots_to_keep": len(snapshots_to_keep),
        "snapshots_to_expire": len(snapshots_to_expire),
        "criteria": {
            "older_than_days": older_than_days,
            "retain_last": retain_last,
        },
        "expired_snapshots": [
            {
                "snapshot_id": s["snapshot_id"],
                "timestamp": str(s["timestamp"]),
                "operation": s["operation"],
            }
            for s in snapshots_to_expire
        ],
        "manifests_reclaimable": analysis["manifests_to_expire_count"],
        "manifest_size_reclaimable": analysis["manifests_to_expire_size"],
    }

    if json_output:
        print_json(result)
        return

    console.print(f"\n[bold cyan]Expire Analysis:[/bold cyan] {table_id}\n")

    criteria_parts = []
    if older_than_days is not None:
        criteria_parts.append(f"older than {older_than_days} days")
    if retain_last is not None:
        criteria_parts.append(f"retain last {retain_last}")
    console.print(f"[bold]Criteria:[/bold] {', '.join(criteria_parts)}")
    console.print()

    summary = Table(title="Expiration Summary", show_lines=False)
    summary.add_column("Metric", style="cyan")
    summary.add_column("Value", style="green", justify="right")
    summary.add_row("Total Snapshots", str(len(snapshots)))
    summary.add_row("Snapshots to Keep", str(len(snapshots_to_keep)))
    summary.add_row("Snapshots to Expire", str(len(snapshots_to_expire)))
    summary.add_row("Manifests Reclaimable", str(analysis["manifests_to_expire_count"]))
    summary.add_row("Manifest Size Reclaimable", format_bytes(analysis["manifests_to_expire_size"]))
    console.print(summary)
    console.print()

    if snapshots_to_expire:
        expire_table = Table(title="Snapshots to Expire", show_lines=False)
        expire_table.add_column("Snapshot ID", style="dim")
        expire_table.add_column("Timestamp")
        expire_table.add_column("Operation", style="yellow")

        for snap in snapshots_to_expire[:20]:
            expire_table.add_row(
                str(snap["snapshot_id"]),
                str(snap["timestamp"]),
                snap["operation"],
            )

        if len(snapshots_to_expire) > 20:
            expire_table.add_row("...", f"({len(snapshots_to_expire) - 20} more)", "")

        console.print(expire_table)
        console.print()

        if cutoff:
            ts_iso = cutoff.isoformat()
            ts_sql = cutoff.strftime('%Y-%m-%d %H:%M:%S')
        else:
            oldest_to_expire = snapshots_to_expire[-1] if snapshots_to_expire else None
            if oldest_to_expire:
                ts = oldest_to_expire["timestamp"]
                ts_iso = ts.isoformat()
                ts_sql = ts.strftime('%Y-%m-%d %H:%M:%S')
            else:
                ts_iso = None
                ts_sql = None

        if ts_iso:
            cmd_text = (
                "[bold]To execute expiration:[/bold]\n\n"
                f"[cyan]# PyIceberg[/cyan]\n"
                f"table.manage_snapshots().expire_snapshots_older_than('{ts_iso}').commit()\n\n"
                f"[cyan]# Spark[/cyan]\n"
                f"CALL catalog.system.expire_snapshots('{table_id}', TIMESTAMP '{ts_sql}')\n\n"
                f"[cyan]# Snowflake (managed tables only)[/cyan]\n"
                f"ALTER TABLE {table_id} SET DATA_RETENTION_TIME_IN_DAYS = {older_than_days or 7};\n"
                f"[dim]Note: Snowflake auto-expires based on retention policy, not on-demand.[/dim]\n"
                f"[dim]For external catalog tables, use PyIceberg or Spark.[/dim]"
            )
            if not cutoff:
                cmd_text += f"\n\n[dim]Note: timestamp derived from oldest snapshot to expire[/dim]"
        else:
            cmd_text = "[dim]No snapshots to expire[/dim]"

        console.print(Panel(cmd_text, title="Commands", border_style="dim"))
    else:
        console.print("[green]No snapshots to expire based on current criteria.[/green]")
