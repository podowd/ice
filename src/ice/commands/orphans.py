from __future__ import annotations

import os
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from ice.catalog import load_table
from ice.display.tables import format_bytes, print_json
from ice.errors import handle_errors

console = Console()


def _list_local_files(base_path: str) -> set[str]:
    found = set()
    for root, _dirs, files in os.walk(base_path):
        for f in files:
            found.add(os.path.join(root, f))
    return found


def _list_gcs_files(uri: str) -> set[str]:
    import gcsfs
    fs = gcsfs.GCSFileSystem()
    bucket_path = uri.replace("gs://", "")
    all_files = set()
    for f in fs.find(bucket_path):
        all_files.add(f"gs://{f}")
    return all_files


def _list_s3_files(uri: str) -> set[str]:
    import s3fs
    fs = s3fs.S3FileSystem()
    bucket_path = uri.replace("s3://", "")
    all_files = set()
    for f in fs.find(bucket_path):
        all_files.add(f"s3://{f}")
    return all_files


def _list_storage_files(data_location: str) -> set[str]:
    if data_location.startswith("gs://"):
        return _list_gcs_files(data_location)
    if data_location.startswith("s3://"):
        return _list_s3_files(data_location)
    return _list_local_files(data_location)


def _is_metadata_artifact(path: str) -> bool:
    return "/metadata/" in path or path.endswith(".avro") or path.endswith(".metadata.json")


@handle_errors
def orphans(
    table_id: str,
    catalog: Optional[str] = None,
    clean: bool = False,
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)

    referenced: set[str] = set()
    snapshots = table.inspect.snapshots()
    snap_ids = snapshots.column("snapshot_id").to_pylist()
    total = len(snap_ids)

    for i, sid in enumerate(snap_ids, 1):
        console.print(f"  Scanning snapshot {i}/{total} ({sid})...", end="\r", style="dim")
        try:
            data_files = table.inspect.data_files(snapshot_id=sid)
            paths = data_files.column("file_path").to_pylist()
            referenced.update(paths)
        except Exception as e:
            print(f"Warning: could not load files for snapshot {sid}: {e}", file=sys.stderr)

    console.print()

    data_location = table.metadata.location

    with console.status(f"Listing files in {data_location}..."):
        try:
            actual_files = _list_storage_files(data_location)
        except Exception as e:
            console.print(f"[red]Failed to list files in {data_location}: {e}[/red]")
            return

    actual_data_files = {f for f in actual_files if not _is_metadata_artifact(f)}
    orphan_files = actual_data_files - referenced

    if json_output:
        print_json({
            "data_location": data_location,
            "referenced_files": len(referenced),
            "actual_files": len(actual_data_files),
            "orphan_files": sorted(orphan_files),
            "orphan_count": len(orphan_files),
        })
        return

    console.print(f"\n[bold]Table:[/bold] {table_id}")
    console.print(f"[bold]Data location:[/bold] {data_location}")
    console.print(f"[bold]Referenced files:[/bold] {len(referenced)}")
    console.print(f"[bold]Files on storage:[/bold] {len(actual_data_files)}")
    console.print(f"[bold]Orphan files:[/bold] {len(orphan_files)}")

    if not orphan_files:
        console.print("\n[green]No orphan files found.[/green]")
        return

    orphan_table = Table(title=f"Orphan Files ({len(orphan_files)})")
    orphan_table.add_column("File", style="red", max_width=100)
    for f in sorted(orphan_files)[:50]:
        orphan_table.add_row(f)
    if len(orphan_files) > 50:
        orphan_table.add_row(f"... and {len(orphan_files) - 50} more")
    console.print(orphan_table)

    if clean:
        if not typer.confirm(f"\nDelete {len(orphan_files)} orphan files?"):
            console.print("[yellow]Aborted.[/yellow]")
            return

        fs = None
        first = next(iter(orphan_files))
        if first.startswith("gs://"):
            import gcsfs
            fs = gcsfs.GCSFileSystem()
        elif first.startswith("s3://"):
            import s3fs
            fs = s3fs.S3FileSystem()

        deleted = 0
        for f in orphan_files:
            try:
                if fs:
                    fs.rm(f)
                else:
                    os.remove(f)
                deleted += 1
            except Exception as e:
                console.print(f"[red]Failed to delete {f}: {e}[/red]")
        console.print(f"\n[green]Deleted {deleted}/{len(orphan_files)} orphan files.[/green]")
    else:
        console.print("\n[dim]Run with --clean to delete orphan files.[/dim]")
