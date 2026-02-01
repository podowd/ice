from __future__ import annotations

from typing import Optional

from rich.console import Console
from rich.table import Table

from ice.catalog import get_catalog
from ice.display.tables import print_json
from ice.errors import handle_errors

console = Console()


@handle_errors
def ls(
    namespace: Optional[str] = None,
    catalog: Optional[str] = None,
    json_output: bool = False,
) -> None:
    cat = get_catalog(catalog)

    if namespace:
        tables = cat.list_tables(namespace)
        items = [f"{ns}.{name}" for ns, name in tables]

        if json_output:
            print_json({"namespace": namespace, "tables": items})
            return

        if not items:
            console.print(f"No tables in namespace [bold]{namespace}[/bold]")
            return

        tbl = Table(title=f"Tables in {namespace}")
        tbl.add_column("Table", style="cyan")
        for t in sorted(items):
            tbl.add_row(t)
        console.print(tbl)
    else:
        namespaces = cat.list_namespaces()
        ns_names = [".".join(ns) for ns in namespaces]

        if json_output:
            print_json({"namespaces": ns_names})
            return

        if not ns_names:
            console.print("No namespaces found")
            return

        tbl = Table(title="Namespaces")
        tbl.add_column("Namespace", style="cyan")
        tbl.add_column("Tables", style="green", justify="right")
        for ns in sorted(ns_names):
            try:
                count = len(cat.list_tables(ns))
            except Exception:
                count = "?"
            tbl.add_row(ns, str(count))
        console.print(tbl)
