# Experiment Auto-Complete Service - Test Plan

## Overview

This test plan covers comprehensive testing of the experiment auto-complete service, which automatically marks experiments as 'completed' when their end\_date has been exceeded.

## Test Environment Setup

### Prerequisites

- Backend server running (localhost:8000 or configured BACKEND\_URL)
- Database connection established
- Test store ID available (or ability to create one)
- Environment variables configured:
  - `DATABASE_URL`: PostgreSQL connection string
  - `EXPERIMENT_AUTO_COMPLETE_ENABLED=true`
  - `EXPERIMENT_AUTO_COMPLETE_INTERVAL=300`

### Test Data Preparation

- Use isolated test store ID: `00000000-0000-0000-0000-000000000001`
- Clean up all test experiments after each test case
- Log all test activities for audit trail

***

## Test Cases

### TC-001: Basic Auto-Completion - Expired Experiment

**Objective**: Verify that an expired experiment (end\_date in the past) is automatically marked as 'completed'

**Preconditions**:

- Database is accessible
- No existing test experiments with conflicting names

**Test Steps**:

1. Create a new experiment with:
   - name: "TC-001 Expired Experiment"
   - status: "running"
   - start\_date: 7 days ago
   - end\_date: 1 hour ago (expired)
   - store\_id: test store ID
2. Record the experiment ID
3. Query database to verify initial status is 'running'
4. Call `experiment_auto_complete_service.check_and_complete_expired_experiments()`
5. Query database to retrieve updated experiment record
6. Verify the experiment status is now 'completed'
7. Verify end\_date has been updated to completion time
8. Verify updated\_at timestamp has changed

**Expected Results**:

- Initial database query: status = 'running', end\_date = \[original past date]
- Service returns: `{"checked_count": 1, "completed_count": 1, "completed_ids": ["<experiment_id>"]}`
- Final database query: status = 'completed', end\_date = \[current timestamp], updated\_at > original updated\_at
- Log entry: "Auto-completed experiment <id> (TC-001 Expired Experiment)"

**Database Verification SQL**:

```sql
SELECT id, name, status, end_date, updated_at 
FROM experiments 
WHERE id = '<experiment_id>';
```

***

### TC-002: Non-Expired Experiment - Should NOT Auto-Complete

**Objective**: Verify that experiments that haven't expired yet are NOT auto-completed

**Preconditions**:

- Database is accessible

**Test Steps**:

1. Create a new experiment with:
   - name: "TC-002 Active Experiment"
   - status: "running"
   - start\_date: 7 days ago
   - end\_date: 1 hour from now (not expired)
   - store\_id: test store ID
2. Record the experiment ID
3. Query database to verify initial status is 'running'
4. Call `experiment_auto_complete_service.check_and_complete_expired_experiments()`
5. Query database to retrieve experiment record
6. Verify the experiment status is still 'running'
7. Verify end\_date remains unchanged

**Expected Results**:

- Initial database query: status = 'running', end\_date = \[future date]
- Service returns: `{"checked_count": 0, "completed_count": 0, "completed_ids": []}`
- Final database query: status = 'running', end\_date = \[unchanged future date]
- No log entry about auto-completion for this experiment

**Database Verification SQL**:

```sql
SELECT id, name, status, end_date 
FROM experiments 
WHERE id = '<experiment_id>';
```

***

### TC-003: Already Completed Experiment - Should NOT Change

**Objective**: Verify that already completed experiments are not modified

**Preconditions**:

- Database is accessible

**Test Steps**:

1. Create a new experiment with:
   - name: "TC-003 Already Completed"
   - status: "completed" (manually set)
   - start\_date: 14 days ago
   - end\_date: 7 days ago
   - store\_id: test store ID
2. Record the experiment ID and original end\_date
3. Query database to verify initial status is 'completed'
4. Call `experiment_auto_complete_service.check_and_complete_expired_experiments()`
5. Query database to retrieve experiment record
6. Verify status remains 'completed'
7. Verify end\_date has NOT been modified

**Expected Results**:

- Initial database query: status = 'completed', end\_date = \[7 days ago]
- Service returns: `{"checked_count": 0, "completed_count": 0, "completed_ids": []}` (not included because status != 'running')
- Final database query: status = 'completed', end\_date = \[unchanged - still 7 days ago]

**Database Verification SQL**:

```sql
SELECT id, name, status, end_date 
FROM experiments 
WHERE id = '<experiment_id>';
```

***

### TC-004: Multiple Expired Experiments - Batch Processing

**Objective**: Verify that multiple expired experiments are all auto-completed in a single run

**Preconditions**:

- Database is accessible
- Ability to create multiple experiments

**Test Steps**:

1. Create 3 experiments with:
   - All status: "running"
   - All end\_date: 2 hours ago (expired)
   - Names: "TC-004-1", "TC-004-2", "TC-004-3"
   - Same store\_id
2. Record all experiment IDs
3. Query database to count running experiments: `SELECT COUNT(*) FROM experiments WHERE status = 'running' AND name LIKE 'TC-004%'`
4. Call `experiment_auto_complete_service.check_and_complete_expired_experiments()`
5. Query database to count completed experiments: `SELECT COUNT(*) FROM experiments WHERE status = 'completed' AND name LIKE 'TC-004%'`
6. Verify all 3 experiments are now 'completed'

**Expected Results**:

- Initial count: 3 running experiments
- Service returns: `{"checked_count": 3, "completed_count": 3, "completed_ids": ["id1", "id2", "id3"]}`
- Final count: 3 completed experiments
- All 3 experiments have updated end\_date and updated\_at timestamps

**Database Verification SQL**:

```sql
SELECT id, name, status, end_date 
FROM experiments 
WHERE name LIKE 'TC-004%' 
ORDER BY name;
```

***

### TC-005: Mixed Scenarios - Expired and Non-Expired

**Objective**: Verify correct behavior with mix of expired and non-expired experiments

**Preconditions**:

- Database is accessible

**Test Steps**:

1. Create 4 experiments:
   - Exp-1: status='running', end\_date=2 hours ago (EXPIRED)
   - Exp-2: status='running', end\_date=1 hour ago (EXPIRED)
   - Exp-3: status='running', end\_date=2 hours from now (ACTIVE)
   - Exp-4: status='running', end\_date=1 day from now (ACTIVE)
2. Record all experiment IDs
3. Query database for initial statuses
4. Call `experiment_auto_complete_service.check_and_complete_expired_experiments()`
5. Query database for final statuses
6. Verify only Exp-1 and Exp-2 are completed
7. Verify Exp-3 and Exp-4 remain running

**Expected Results**:

- Service returns: `{"checked_count": 2, "completed_count": 2, "completed_ids": ["exp1_id", "exp2_id"]}`
- Exp-1: status='completed'
- Exp-2: status='completed'
- Exp-3: status='running'
- Exp-4: status='running'

**Database Verification SQL**:

```sql
SELECT name, status, end_date 
FROM experiments 
WHERE name IN ('Exp-1', 'Exp-2', 'Exp-3', 'Exp-4')
ORDER BY name;
```

***

### TC-006: Paused Experiment - Should NOT Auto-Complete

**Objective**: Verify that paused experiments are not auto-completed even if expired

**Preconditions**:

- Database is accessible

**Test Steps**:

1. Create a new experiment with:
   - name: "TC-006 Paused Expired"
   - status: "paused"
   - start\_date: 7 days ago
   - end\_date: 1 hour ago (expired but paused)
   - store\_id: test store ID
2. Record the experiment ID
3. Query database to verify status is 'paused'
4. Call `experiment_auto_complete_service.check_and_complete_expired_experiments()`
5. Query database to retrieve experiment record
6. Verify status remains 'paused'

**Expected Results**:

- Initial database query: status = 'paused'
- Service returns: `{"checked_count": 0, "completed_count": 0, "completed_ids": []}` (not included because status != 'running')
- Final database query: status = 'paused', end\_date = \[unchanged]

**Database Verification SQL**:

```sql
SELECT id, name, status, end_date 
FROM experiments 
WHERE id = '<experiment_id>';
```

***

### TC-007: Null End Date - Should NOT Auto-Complete

**Objective**: Verify that experiments with null end\_date are not auto-completed

**Preconditions**:

- Database is accessible

**Test Steps**:

1. Create a new experiment with:
   - name: "TC-007 Null End Date"
   - status: "running"
   - start\_date: 7 days ago
   - end\_date: NULL
   - store\_id: test store ID
2. Record the experiment ID
3. Query database to verify end\_date is NULL
4. Call `experiment_auto_complete_service.check_and_complete_expired_experiments()`
5. Query database to retrieve experiment record
6. Verify status remains 'running'

**Expected Results**:

- Initial database query: status = 'running', end\_date = NULL
- Service returns: `{"checked_count": 0, "completed_count": 0, "completed_ids": []}` (not included because end\_date IS NULL)
- Final database query: status = 'running', end\_date = NULL

**Database Verification SQL**:

```sql
SELECT id, name, status, end_date 
FROM experiments 
WHERE id = '<experiment_id>';
```

***

### TC-008: Continuous Runner Loop Test

**Objective**: Verify the continuous runner loop works correctly with shutdown signal

**Preconditions**:

- Backend services initialized

**Test Steps**:

1. Create an asyncio.Event for shutdown
2. Start `experiment_auto_complete_service.run_continuous(shutdown_event)` in a task
3. Wait for 2 seconds (allow at least one check cycle)
4. Create an expired experiment
5. Wait for 2 seconds
6. Query database to verify experiment is auto-completed
7. Set shutdown\_event
8. Wait for task to complete
9. Verify task exits cleanly

**Expected Results**:

- Service starts without errors
- After creating expired experiment, within 2 seconds it should be auto-completed
- Service stops cleanly when shutdown\_event is set
- No exceptions raised during shutdown

**Database Verification SQL**:

```sql
SELECT id, name, status 
FROM experiments 
WHERE name = 'TC-008 Loop Test';
```

***

### TC-009: Service Disabled Configuration

**Objective**: Verify service does nothing when disabled via configuration

**Preconditions**:

- Set environment variable `EXPERIMENT_AUTO_COMPLETE_ENABLED=false`
- Restart service or create new instance

**Test Steps**:

1. Set `EXPERIMENT_AUTO_COMPLETE_ENABLED=false`
2. Create new service instance
3. Create expired experiment
4. Call `experiment_auto_complete_service.check_and_complete_expired_experiments()`
5. Query database to check experiment status
6. Verify experiment is still 'running'

**Expected Results**:

- Service logs: "Experiment auto-completion is disabled"
- Service returns: `{"checked_count": 0, "completed_count": 0, "completed_ids": []}`
- Experiment status remains 'running'

**Database Verification SQL**:

```sql
SELECT id, name, status 
FROM experiments 
WHERE name = 'TC-009 Disabled Test';
```

***

### TC-010: Concurrent Access - Race Condition

**Objective**: Verify service handles concurrent modifications safely

**Preconditions**:

- Database is accessible
- Multiple async tasks can run simultaneously

**Test Steps**:

1. Create an expired experiment
2. Start two concurrent tasks:
   - Task A: Call `check_and_complete_expired_experiments()`
   - Task B: Simultaneously update experiment status to 'paused'
3. Wait for both tasks to complete
4. Query database to check final status
5. Verify no database errors occurred
6. Verify experiment is in a valid state (either 'paused' or 'completed')

**Expected Results**:

- No database constraint violations
- No exceptions raised
- Experiment ends in valid state
- At most one update succeeds (database-level locking)

**Database Verification SQL**:

```sql
SELECT id, name, status, updated_at 
FROM experiments 
WHERE name = 'TC-010 Concurrent Test';
```

***

## Integration Test with Scheduler Runner

### TC-INT-001: Scheduler Runner Integration

**Objective**: Verify experiment auto-complete service runs alongside campaign scheduler

**Preconditions**:

- scheduler\_runner.py is configured correctly
- Both services can start

**Test Steps**:

1. Start scheduler\_runner.py
2. Verify log output shows both services starting:
   - "Campaign check interval: 60s"
   - "Experiment auto-complete interval: 300s"
   - "Experiment auto-complete enabled: True"
3. Create an expired experiment
4. Wait up to 5 minutes (or modify interval to 10s for testing)
5. Query database to verify experiment is auto-completed
6. Send SIGINT (Ctrl+C) to scheduler
7. Verify graceful shutdown message appears

**Expected Results**:

- Both services start successfully
- Log shows: "All scheduler tasks started successfully"
- Expired experiment is auto-completed within interval period
- Graceful shutdown completes without errors
- Log shows: "Standalone Campaign Scheduler Shutdown Complete"

**Database Verification SQL**:

```sql
SELECT id, name, status 
FROM experiments 
WHERE name = 'TC-INT-001 Scheduler Test';
```

***

## Performance Tests

### TC-PERF-001: Large Batch Processing (100+ Experiments)

**Objective**: Verify service handles large numbers of expired experiments efficiently

**Preconditions**:

- Database is accessible
- Can create many test experiments

**Test Steps**:

1. Create 100 expired experiments (batch insert)
2. Record start time
3. Call `experiment_auto_complete_service.check_and_complete_expired_experiments()`
4. Record end time
5. Calculate processing time
6. Query database to verify all 100 are completed

**Expected Results**:

- All 100 experiments processed successfully
- Processing time < 30 seconds
- No memory issues
- Service returns: `{"checked_count": 100, "completed_count": 100, ...}`

**Database Verification SQL**:

```sql
SELECT COUNT(*) as completed_count 
FROM experiments 
WHERE name LIKE 'TC-PERF-001-%' 
AND status = 'completed';
```

***

## Cleanup Requirements

After each test case:

```sql
-- Delete test experiments
DELETE FROM experiments 
WHERE name LIKE 'TC-%' 
   OR name LIKE 'Exp-%'
   OR name LIKE 'TC-PERF-%';

-- Verify cleanup
SELECT COUNT(*) as remaining_count 
FROM experiments 
WHERE name LIKE 'TC-%' 
   OR name LIKE 'Exp-%'
   OR name LIKE 'TC-PERF-%';
```

Expected: `remaining_count = 0`

***

## Test Execution Log Template

| Test Case   | Date/Time | Result | Notes  | DB Verified |
| ----------- | --------- | ------ | ------ | ----------- |
| TC-001      | <br />    | <br /> | <br /> | <br />      |
| TC-002      | <br />    | <br /> | <br /> | <br />      |
| TC-003      | <br />    | <br /> | <br /> | <br />      |
| TC-004      | <br />    | <br /> | <br /> | <br />      |
| TC-005      | <br />    | <br /> | <br /> | <br />      |
| TC-006      | <br />    | <br /> | <br /> | <br />      |
| TC-007      | <br />    | <br /> | <br /> | <br />      |
| TC-008      | <br />    | <br /> | <br /> | <br />      |
| TC-009      | <br />    | <br /> | <br /> | <br />      |
| TC-010      | <br />    | <br /> | <br /> | <br />      |
| TC-INT-001  | <br />    | <br /> | <br /> | <br />      |
| TC-PERF-001 | <br />    | <br /> | <br /> | <br />      |

***

## Success Criteria

- All functional test cases (TC-001 to TC-010) pass
- Integration test (TC-INT-001) passes
- Performance test (TC-PERF-001) completes within time limit
- No database integrity issues
- All test data cleaned up successfully
- Logs show expected messages without errors

