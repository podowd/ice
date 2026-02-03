from __future__ import annotations

from typing import Optional

from rich.console import Console
from rich.table import Table

from ice.catalog import load_table
from ice.display.tables import format_bytes, print_json
from ice.errors import handle_errors

console = Console()


def _format_partition_spec(spec) -> str:
    if not spec or not spec.fields:
        return "(unpartitioned)"
    parts = []
    for field in spec.fields:
        transform = str(field.transform)
        if transform == "identity":
            parts.append(field.name)
        else:
            parts.append(f"{transform}({field.name})")
    return ", ".join(parts)


def _format_sort_order(sort_order, schema) -> str:
    if not sort_order or not sort_order.fields:
        return "(unsorted)"

    field_names = {f.field_id: f.name for f in schema.fields}

    parts = []
    for field in sort_order.fields:
        name = field_names.get(field.source_id, f"field_{field.source_id}")
        direction = str(field.direction)
        null_order = str(field.null_order)
        transform = str(field.transform)
        if transform == "identity":
            parts.append(f"{name} {direction} {null_order}")
        else:
            parts.append(f"{transform}({name}) {direction} {null_order}")
    return ", ".join(parts)


@handle_errors
def info(
    table_id: str,
    catalog: Optional[str] = None,
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)
    metadata = table.metadata

    location = metadata.location
    format_version = metadata.format_version
    current_schema = metadata.schema()
    partition_spec = metadata.spec()
    sort_order = metadata.sort_order_by_id(metadata.default_sort_order_id)
    current_snapshot = metadata.current_snapshot()
    properties = dict(metadata.properties)

    sort_order_str = _format_sort_order(sort_order, current_schema)

    data = {
        "table": table_id,
        "location": location,
        "format_version": format_version,
        "schema": {
            "id": current_schema.schema_id,
            "field_count": len(current_schema.fields),
        },
        "partition_spec": {
            "id": partition_spec.spec_id if partition_spec else None,
            "fields": _format_partition_spec(partition_spec),
        },
        "sort_order": {
            "id": sort_order.order_id if sort_order else None,
            "fields": sort_order_str,
        },
        "current_snapshot_id": current_snapshot.snapshot_id if current_snapshot else None,
        "properties": properties,
    }

    if json_output:
        print_json(data)
        return

    console.print(f"\n[bold cyan]Table:[/bold cyan] {table_id}")
    console.print(f"[bold]Location:[/bold] {location}")
    console.print(f"[bold]Format Version:[/bold] {format_version}")
    console.print()

    partition_spec_str = _format_partition_spec(partition_spec)
    console.print(f"[bold]Current Schema:[/bold] v{current_schema.schema_id} ({len(current_schema.fields)} fields)")
    console.print(f"[bold]Partition Spec:[/bold] \\[{partition_spec_str}]")
    console.print(f"[bold]Sort Order:[/bold] \\[{sort_order_str}]")
    console.print(f"[bold]Current Snapshot:[/bold] {current_snapshot.snapshot_id if current_snapshot else 'None'}")
    console.print()

    if properties:
        prop_table = Table(title="Table Properties", show_lines=False)
        prop_table.add_column("Property", style="cyan")
        prop_table.add_column("Value", style="green")

        for key in sorted(properties.keys()):
            prop_table.add_row(key, properties[key])

        console.print(prop_table)
    else:
        console.print("[dim]No table properties set.[/dim]")
