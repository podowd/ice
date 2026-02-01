from __future__ import annotations

from typing import Optional

from rich.console import Console
from rich.table import Table

from ice.catalog import load_table
from ice.display.tables import print_json
from ice.errors import handle_errors

console = Console()


@handle_errors
def schema(
    table_id: str,
    catalog: Optional[str] = None,
    version: Optional[int] = None,
    json_output: bool = False,
) -> None:
    table = load_table(table_id, catalog)
    schemas = table.metadata.schemas

    if json_output:
        if version is not None:
            target = next((s for s in schemas if s.schema_id == version), None)
            if not target:
                print_json({"error": f"Schema version {version} not found"})
                return
            print_json({
                "schema_id": target.schema_id,
                "fields": [
                    {"field_id": f.field_id, "name": f.name, "type": str(f.field_type), "required": f.required}
                    for f in target.fields
                ],
            })
        else:
            print_json([
                {
                    "schema_id": s.schema_id,
                    "field_count": len(s.fields),
                    "fields": [
                        {"field_id": f.field_id, "name": f.name, "type": str(f.field_type), "required": f.required}
                        for f in s.fields
                    ],
                }
                for s in schemas
            ])
        return

    if version is not None:
        target = next((s for s in schemas if s.schema_id == version), None)
        if not target:
            console.print(f"[red]Schema version {version} not found.[/red]")
            available = [s.schema_id for s in schemas]
            console.print(f"Available versions: {available}")
            return
        _print_schema_table(target, title=f"Schema v{target.schema_id}")
        return

    current = schemas[-1] if schemas else None
    if current:
        _print_schema_table(current, title=f"Current Schema (v{current.schema_id})")
        console.print()

    if len(schemas) > 1:
        console.print("[bold]Schema Evolution[/bold]")
        for i in range(1, len(schemas)):
            prev = schemas[i - 1]
            curr = schemas[i]
            diffs = _diff_schema_fields(prev, curr)
            if diffs:
                console.print(f"\n  [bold cyan]v{prev.schema_id} -> v{curr.schema_id}[/bold cyan]")
                for d in diffs:
                    if d.startswith("+"):
                        console.print(f"    [green]{d}[/green]")
                    elif d.startswith("-"):
                        console.print(f"    [red]{d}[/red]")
                    else:
                        console.print(f"    [yellow]{d}[/yellow]")
            else:
                console.print(f"\n  [bold cyan]v{prev.schema_id} -> v{curr.schema_id}[/bold cyan]: [dim]no changes[/dim]")


def _print_schema_table(schema, title: str) -> None:
    table = Table(title=title, show_lines=False)
    table.add_column("ID", style="dim", justify="right")
    table.add_column("Name", style="cyan")
    table.add_column("Type", style="green")
    table.add_column("Required", style="yellow")

    for f in schema.fields:
        table.add_row(
            str(f.field_id),
            f.name,
            str(f.field_type),
            "yes" if f.required else "no",
        )
    console.print(table)


def _diff_schema_fields(prev, curr) -> list[str]:
    prev_fields = {f.field_id: f for f in prev.fields}
    curr_fields = {f.field_id: f for f in curr.fields}

    diffs = []
    for fid in sorted(set(prev_fields) | set(curr_fields)):
        if fid in curr_fields and fid not in prev_fields:
            f = curr_fields[fid]
            diffs.append(f"+ {f.name} ({f.field_type}, id={fid})")
        elif fid in prev_fields and fid not in curr_fields:
            f = prev_fields[fid]
            diffs.append(f"- {f.name} ({f.field_type}, id={fid})")
        else:
            pf = prev_fields[fid]
            cf = curr_fields[fid]
            changes = []
            if pf.name != cf.name:
                changes.append(f"name: {pf.name} -> {cf.name}")
            if str(pf.field_type) != str(cf.field_type):
                changes.append(f"type: {pf.field_type} -> {cf.field_type}")
            if pf.required != cf.required:
                changes.append(f"required: {pf.required} -> {cf.required}")
            if changes:
                diffs.append(f"~ {cf.name} ({', '.join(changes)})")

    return diffs
