# Database Migrations with Alembic

## Overview

This directory contains database migration scripts managed by Alembic.

## Setup

1. Alembic is already initialized and configured
2. Database URL is set in `alembic.ini`
3. Models are imported in `alembic/env.py` for autogenerate support

## Commands

### Run all migrations (upgrade to latest)
```bash
alembic upgrade head
```

### Run specific migration
```bash
alembic upgrade 001
```

### Downgrade one revision
```bash
alembic downgrade -1
```

### Create new migration (auto-generated from models)
```bash
alembic revision --autogenerate -m "Description of changes"
```

### Create new migration (manual)
```bash
alembic revision -m "Description of changes"
```

### View current version
```bash
alembic current
```

### View migration history
```bash
alembic history
```

## Migration Files

- `001_initial_migration.py` - Initial schema creation
  - Creates all core tables: stores, customers, products, orders, events, plans, subscriptions, billing_events, messages, ai_decisions
  - Creates indexes for performance

## Best Practices

1. Always test migrations on a copy of production data first
2. Keep migrations atomic (use transactions)
3. Never modify existing migration files after they've been applied
4. Create new migrations for schema changes
5. Include both `upgrade()` and `downgrade()` functions

## Troubleshooting

### Migration fails
```bash
# Check current version
alembic current

# If stuck, stamp to specific version
alembic stamp 001
```

### Database out of sync
```bash
# Force stamp to specific version without running migrations
alembic stamp 001
```
