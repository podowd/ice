from __future__ import annotations

from typing import Optional

import typer

app = typer.Typer(
    name="ice",
    help="Iceberg Table Debugger & Health Analyzer",
    no_args_is_help=True,
)


@app.callback()
def main() -> None:
    pass


@app.command()
def ls(
    namespace: Optional[str] = typer.Argument(None, help="Namespace to list tables in (omit to list namespaces)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """List namespaces or tables in a namespace."""
    from ice.commands.ls import ls as _ls
    _ls(namespace=namespace, catalog=catalog, json_output=json)


@app.command()
def timeline(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    limit: Optional[int] = typer.Option(None, "--limit", "-n", help="Max snapshots to show"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Git-log style history of a table."""
    from ice.commands.timeline import timeline as _timeline
    _timeline(table, catalog=catalog, limit=limit, json_output=json)


@app.command()
def health(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Table health report with actionable recommendations."""
    from ice.commands.health import health as _health
    _health(table, catalog=catalog, json_output=json)


@app.command()
def files(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    snapshot: Optional[int] = typer.Option(None, "--snapshot", "-s", help="Snapshot ID for historical view"),
    top: int = typer.Option(10, "--top", "-t", help="Number of top files to show"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """File-level analysis with size distribution."""
    from ice.commands.files import files as _files
    _files(table, catalog=catalog, snapshot_id=snapshot, top_n=top, json_output=json)


@app.command(name="diff")
def diff_cmd(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    from_snap: int = typer.Option(..., "--from", help="Source snapshot ID"),
    to_snap: int = typer.Option(..., "--to", help="Target snapshot ID"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Diff between two snapshots."""
    from ice.commands.diff import diff as _diff
    _diff(table, from_snapshot=from_snap, to_snapshot=to_snap, catalog=catalog, json_output=json)


@app.command()
def snap(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Snapshot detail view with branches, tags, and manifest info."""
    from ice.commands.snap import snap as _snap
    _snap(table, catalog=catalog, json_output=json)


@app.command()
def orphans(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    clean: bool = typer.Option(False, "--clean", help="Delete orphan files (default is dry-run)"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Find orphan files not referenced by any snapshot."""
    from ice.commands.orphans import orphans as _orphans
    _orphans(table, catalog=catalog, clean=clean, json_output=json)


@app.command()
def schema(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    version: Optional[int] = typer.Option(None, "--version", "-v", help="Show specific schema version"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Schema evolution viewer."""
    from ice.commands.schema import schema as _schema
    _schema(table, catalog=catalog, version=version, json_output=json)


@app.command()
def compact(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    days: int = typer.Option(30, "--days", "-d", help="Projection window in days"),
    top: int = typer.Option(10, "--top", "-t", help="Number of partitions to show"),
    engine: str = typer.Option("all", "--engine", "-e", help="SQL dialect: spark, snowflake, or all"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Compaction advisor — analyze write patterns and recommend compaction strategy."""
    from ice.commands.compact import compact as _compact
    _compact(table, catalog=catalog, days=days, top_partitions=top, engine=engine, json_output=json)


@app.command()
def info(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Quick table overview: location, format version, partition spec, sort order, properties."""
    from ice.commands.info import info as _info
    _info(table, catalog=catalog, json_output=json)


@app.command()
def expire(
    table: str = typer.Argument(help="Table identifier (e.g. db.table_name)"),
    catalog: Optional[str] = typer.Option(None, "--catalog", "-c", help="Catalog name from ~/.icerc.yaml"),
    older_than: Optional[int] = typer.Option(None, "--older-than", "-o", help="Expire snapshots older than N days"),
    retain_last: Optional[int] = typer.Option(None, "--retain-last", "-r", help="Always retain last N snapshots"),
    json: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Snapshot expiration dry-run — show what would be cleaned up."""
    from ice.commands.expire import expire as _expire
    _expire(table, catalog=catalog, older_than_days=older_than, retain_last=retain_last, json_output=json)
