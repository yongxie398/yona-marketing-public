# Plan: Sync Local Database Structure to Supabase (Structure Only)

## Overview

Create a comprehensive Python script that:

1. Retrieves **all metadata** from both local PostgreSQL and Supabase PostgreSQL using system catalog tables
2. Performs **column-level comparison** across all database object types
3. Generates and executes **DDL statements** to sync the local database structure to Supabase (no data)

## Database Objects to Cover

| #  | Object Type              | PostgreSQL System Source                                           | Sync Actions                                       |
| -- | ------------------------ | ------------------------------------------------------------------ | -------------------------------------------------- |
| 1  | **Tables**               | `information_schema.tables`, `information_schema.columns`          | CREATE missing tables, ALTER to add/modify columns |
| 2  | **Columns**              | `information_schema.columns`                                       | ADD missing columns, ALTER type/nullable/default   |
| 3  | **Views**                | `information_schema.views`, `pg_views`                             | CREATE OR REPLACE                                  |
| 4  | **Materialized Views**   | `pg_matviews`                                                      | CREATE (with data refresh)                         |
| 5  | **Functions**            | `information_schema.routines`, `pg_proc`                           | CREATE OR REPLACE                                  |
| 6  | **Triggers**             | `information_schema.triggers`, `pg_trigger`                        | DROP + CREATE                                      |
| 7  | **Sequences**            | `information_schema.sequences`, `pg_sequences`                     | CREATE                                             |
| 8  | **Indexes**              | `pg_indexes`                                                       | CREATE (non-pk indexes)                            |
| 9  | **Constraints - PK**     | `information_schema.table_constraints` + `key_column_usage`        | ADD                                                |
| 10 | **Constraints - FK**     | `information_schema.table_constraints` + `referential_constraints` | ADD                                                |
| 11 | **Constraints - Unique** | `information_schema.table_constraints`                             | ADD                                                |
| 12 | **Constraints - Check**  | `information_schema.table_constraints` + `check_constraints`       | ADD                                                |
| 13 | **Enums**                | `pg_type` + `pg_enum`                                              | CREATE TYPE                                        |
| 14 | **Extensions**           | `pg_extension`                                                     | CREATE EXTENSION (if missing)                      |
| 15 | **RLS Policies**         | `pg_policy`                                                        | CREATE POLICY (Supabase-specific)                  |
| 16 | **Schemas**              | `information_schema.schemata`                                      | CREATE SCHEMA (if missing)                         |

## Implementation Steps

### Step 1: Create the metadata retrieval module

**File**: `backend/scripts/sync_structure_to_supabase.py`

Create a `MetadataRetriever` class that connects to a PostgreSQL database and extracts all metadata using system catalog queries:

```python
class MetadataRetriever:
    def __init__(self, engine):
        self.engine = engine

    def get_tables(self) -> dict           # table_name -> {columns, ...}
    def get_columns(self) -> dict          # table_name -> [{name, type, nullable, default, ...}]
    def get_views(self) -> dict            # view_name -> {definition}
    def get_materialized_views(self) -> dict # mv_name -> {definition, columns}
    def get_functions(self) -> dict        # func_name -> {return_type, args, definition}
    def get_triggers(self) -> dict         # trigger_name -> {table, events, definition}
    def get_sequences(self) -> dict        # seq_name -> {data_type, start, increment, min, max}
    def get_indexes(self) -> dict          # index_name -> {table, columns, unique, definition}
    def get_primary_keys(self) -> dict     # table_name -> {constraint_name, columns}
    def get_foreign_keys(self) -> dict     # constraint_name -> {table, columns, ref_table, ref_columns, on_delete}
    def get_unique_constraints(self) -> dict # constraint_name -> {table, columns}
    def get_check_constraints(self) -> dict  # constraint_name -> {table, definition}
    def get_enums(self) -> dict            # enum_name -> {values}
    def get_extensions(self) -> dict       # ext_name -> {version}
    def get_rls_policies(self) -> dict     # policy_name -> {table, cmd, qual, with_check}
```

Key system catalog queries:

* **Columns**: `information_schema.columns` + `pg_catalog.pg_type` for full type info (including array types, user-defined types)

* **Functions**: `pg_proc` joined with `pg_type` for return types, `pg_get_functiondef()` for source

* **Triggers**: `pg_trigger` + `pg_get_triggerdef()` for full definition

* **Indexes**: `pg_indexes` for definition, `pg_index` for details (unique, columns)

* **Constraints**: `information_schema.table_constraints` + `key_column_usage` + `referential_constraints` + `check_constraints`

* **Enums**: `pg_type` + `pg_enum` + `pg_namespace`

* **RLS Policies**: `pg_policy` + `pg_class` (Supabase-specific)

### Step 2: Create the comparison engine

A `SchemaComparator` class that takes two `MetadataRetriever` instances (local and supabase) and produces a structured diff:

```python
class SchemaComparator:
    def __init__(self, local_meta: MetadataRetriever, supabase_meta: MetadataRetriever):
        self.local = local_meta
        self.supabase = supabase_meta

    def compare_all(self) -> dict  # Returns comprehensive diff report
    def compare_tables(self) -> dict
    def compare_columns(self) -> dict  # Column-level comparison
    def compare_views(self) -> dict
    def compare_materialized_views(self) -> dict
    def compare_functions(self) -> dict
    def compare_triggers(self) -> dict
    def compare_sequences(self) -> dict
    def compare_indexes(self) -> dict
    def compare_constraints(self) -> dict
    def compare_enums(self) -> dict
    def compare_extensions(self) -> dict
    def compare_rls_policies(self) -> dict
```

For **column-level comparison**, each column will be compared on:

* `data_type` / `udt_name` (handles array types like `ARRAY`, user-defined types)

* `character_maximum_length`

* `numeric_precision` / `numeric_scale`

* `is_nullable`

* `column_default`

* `is_identity` (for identity columns)

* `collation_name`

### Step 3: Create the DDL generator

A `DDLGenerator` class that takes the comparison results and generates SQL DDL statements to apply to Supabase:

```python
class DDLGenerator:
    def generate_all(self, diff: dict) -> list[str]  # Returns ordered DDL statements
    def generate_table_ddl(self, table_name, columns, constraints) -> str
    def generate_column_add_ddl(self, table, column) -> str
    def generate_column_alter_ddl(self, table, column, changes) -> str
    def generate_view_ddl(self, view_name, definition) -> str
    def generate_materialized_view_ddl(self, mv_name, definition) -> str
    def generate_function_ddl(self, func_name, definition) -> str
    def generate_trigger_ddl(self, trigger_name, definition) -> str
    def generate_sequence_ddl(self, seq_name, definition) -> str
    def generate_index_ddl(self, index_name, definition) -> str
    def generate_constraint_ddl(self, constraint) -> str
    def generate_enum_ddl(self, enum_name, values) -> str
    def generate_extension_ddl(self, ext_name) -> str
```

**DDL execution order** (dependency-aware):

1. Extensions
2. Enums (may be referenced by columns)
3. Sequences (may be referenced by column defaults)
4. Tables (CREATE TABLE for missing tables)
5. Columns (ADD missing columns, ALTER modified columns)
6. Primary Keys
7. Unique Constraints
8. Check Constraints
9. Foreign Keys (must come after all tables exist)
10. Indexes
11. Views
12. Materialized Views
13. Functions
14. Triggers (depend on functions)
15. RLS Policies

### Step 4: Create the sync executor

A `SyncExecutor` class that applies the generated DDL to Supabase:

```python
class SyncExecutor:
    def __init__(self, supabase_engine):
        self.engine = supabase_engine

    def execute(self, ddl_statements: list[str], dry_run: bool = True) -> dict
    def execute_single(self, ddl: str) -> bool
```

Features:

* **Dry-run mode** (default): Only prints what would be executed

* **Interactive mode**: Asks for confirmation before each statement

* **Auto mode**: Executes all statements automatically

* Error handling: Continue on error, collect all errors for reporting

* Transaction management: Each DDL in its own transaction to avoid cascading failures

### Step 5: Main orchestration

The main function will:

1. Connect to both databases using environment variables
2. Retrieve metadata from both
3. Compare and produce diff report
4. Generate DDL statements
5. Display summary of changes
6. Ask for confirmation
7. Execute DDL statements
8. Verify by re-comparing after sync

### Step 6: Exclusion list for Supabase system objects

Supabase creates many system objects that should NOT be synced or dropped:

* Tables: `auth.*`, `storage.*`, `_realtime.*`, `extensions.*`, `pgsodium*`, `pgsodium_masks.*`, `vault.*`, `supabase_functions.*`, `supabase_migrations.*`

* Views: `pg_catalog.*`, `information_schema.*`

* Functions: Supabase auth/storage/realtime functions

* Extensions: Supabase-managed extensions

The script will maintain an exclusion list and skip these objects.

## File Structure

```
backend/scripts/sync_structure_to_supabase.py   # Main script (single file)
```

## Key Design Decisions

1. **Single-file script**: Following the existing pattern in `scripts/` directory (compare\_columns.py, investigate\_db\_objects.py, etc.)
2. **Environment variables**: Use `SUPABASE_DB_*` and `DATABASE_URL` env vars (no hardcoded credentials)
3. **System catalog queries**: Use `information_schema` and `pg_catalog` for metadata (not pg\_dump)
4. **Column-level granularity**: Every column property is compared individually
5. **Safe sync direction**: Local → Supabase only (never Supabase → Local)
6. **No data sync**: Only DDL, no DML (INSERT/UPDATE/DELETE)
7. **Supabase-aware**: Skip Supabase system objects, handle RLS policies
8. **Dry-run by default**: User must explicitly confirm before any changes

## Execution Flow

```
┌─────────────────────────┐
│  Connect to both DBs    │
└───────────┬─────────────┘
            │
┌───────────▼─────────────┐
│  Retrieve Local Meta    │ ← information_schema + pg_catalog
│  Retrieve Supabase Meta │
└───────────┬─────────────┘
            │
┌───────────▼─────────────┐
│  Compare (column-level) │
│  Generate diff report   │
└───────────┬─────────────┘
            │
┌───────────▼─────────────┐
│  Generate DDL           │
│  (ordered by dependency)│
└───────────┬─────────────┘
            │
┌───────────▼─────────────┐
│  Display summary        │
│  Ask for confirmation   │
└───────────┬─────────────┘
            │
┌───────────▼─────────────┐
│  Execute DDL on Supabase│
│  (dry-run or live)      │
└───────────┬─────────────┘
            │
┌───────────▼─────────────┐
│  Verify by re-comparing │
│  Print final report     │
└─────────────────────────┘
```

## Command-line Interface

```bash
# Dry run (default) - show what would be changed
python scripts/sync_structure_to_supabase.py

# Show only the comparison report (no DDL generation)
python scripts/sync_structure_to_supabase.py --compare-only

# Generate DDL to a file without executing
python scripts/sync_structure_to_supabase.py --generate-sql output.sql

# Execute changes after confirmation
python scripts/sync_structure_to_supabase.py --execute

# Execute without confirmation prompts (CI/CD)
python scripts/sync_structure_to_supabase.py --execute --yes

# Sync only specific object types
python scripts/sync_structure_to_supabase.py --execute --objects tables,columns,indexes

# Skip specific object types
python scripts/sync_structure_to_supabase.py --execute --skip rls_policies,triggers
```

