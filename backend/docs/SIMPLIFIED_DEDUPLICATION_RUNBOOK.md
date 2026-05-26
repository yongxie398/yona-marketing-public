# Simplified Deduplication Runbook

## Overview

This runbook covers the operation and troubleshooting of the simplified deduplication system for campaign management.

## Architecture

### Core Principle
> "Fresh event wins - always send the most current context"

### Event Groups

| Group | Events | Campaign Type |
|-------|--------|---------------|
| cart | add_to_cart, cart_updated, cart_created | cart_abandonment |
| checkout | checkout_started, checkout_updated, checkout_created | checkout_abandonment |
| browse | product_view, product_viewed | browse_abandonment |
| purchase | purchase_completed, order_created | post_purchase |

### Superseding Rules

```
Same Group: New event cancels previous campaign
Higher Priority: Higher intent cancels lower intent
Purchase: Cancels ALL abandonment campaigns
Post-Purchase: Independent (never superseded)
```

## Deployment

### Pre-Deployment Checklist

- [ ] Run migration script to cancel pending campaigns
- [ ] Verify feature flag is set correctly
- [ ] Check metrics baseline
- [ ] Notify team of deployment

### Deployment Steps

1. **Cancel Pending Campaigns**
   ```bash
   cd yona-marketing/backend
   python migrations/cancel_pending_campaigns_before_migration.py
   ```

2. **Deploy Code**
   ```bash
   # Deploy backend with simplified deduplication
   git pull origin main
   # Restart services
   ```

3. **Verify Deployment**
   ```bash
   # Check logs for superseding activity
   tail -f logs/event_processor.log | grep "superseding"
   ```

### Rollback Procedure

If issues are detected:

> **Note:** Legacy deduplication services have been removed. Rollback requires code reversion.

1. **Revert Code Changes**
   ```bash
   # Revert to previous version
   git revert <commit-hash>
   # Or checkout previous tag
   git checkout <previous-tag>
   ```

2. **Restart Services**
   ```bash
   # Restart backend to pick up changes
   systemctl restart yona-backend
   ```

3. **Verify Rollback**
   - Check that event processing is working
   - Verify campaign superseding is functioning

## Monitoring

### Key Metrics

| Metric | Healthy Range | Alert Threshold |
|--------|---------------|-----------------|
| Cancellation Rate | 60-75% | <50% or >80% |
| Campaign Send Rate | Stable | Drop >20% |
| Event Processing Lag | <5s | >30s |
| Superseding Errors | <1% | >5% |

### Checking Metrics

```python
from app.services.deduplication_metrics import deduplication_metrics

# Get summary
summary = deduplication_metrics.get_metrics_summary()
print(f"Cancellation Rate: {summary['campaigns']['cancellation_rate_percent']}%")

# Get breakdown by type
rates = deduplication_metrics.get_cancellation_rate_by_type()
for campaign_type, rate in rates.items():
    print(f"{campaign_type}: {rate}%")
```

### Log Analysis

**Check for superseding activity:**
```bash
grep "campaign_superseded_total" logs/event_processor.log
```

**Check for errors:**
```bash
grep "ERROR.*superseding" logs/event_processor.log
```

## Troubleshooting

### Issue: High Cancellation Rate (>80%)

**Symptoms:**
- Most campaigns are being cancelled
- Low send volume

**Investigation:**
1. Check event volume - are we getting too many events?
2. Check for event loops - is something triggering duplicate events?
3. Verify superseding logic - are we cancelling the right campaigns?

**Resolution:**
```python
# Check event frequency by customer
query = """
SELECT customer_id, COUNT(*) as event_count
FROM events
WHERE occurred_at > NOW() - INTERVAL '1 hour'
GROUP BY customer_id
HAVING COUNT(*) > 10
ORDER BY event_count DESC
"""
```

### Issue: Low Cancellation Rate (<50%)

**Symptoms:**
- Superseding not working
- Duplicate campaigns being sent

**Investigation:**
1. Check if superseding service is running
2. Verify event types are mapped correctly
3. Check for database connection issues

**Resolution:**
```bash
# Restart event processor
systemctl restart yona-event-processor

# Verify superseding configuration
python -c "from app.services.campaign_supersede_service import campaign_supersede_service; print(campaign_supersede_service.SUPERSEDE_MAP)"
```

### Issue: Campaigns Not Sending

**Symptoms:**
- No campaigns being sent
- Events are being processed but no emails

**Investigation:**
1. Check campaign scheduler status
2. Verify delay configuration
3. Check for business rule failures

**Resolution:**
```bash
# Check scheduler status
curl http://localhost:8000/api/v1/scheduler/status

# Check pending campaigns
query = """
SELECT campaign_type, COUNT(*) as count
FROM campaign_execution
WHERE status = 'pending'
GROUP BY campaign_type
"""
```

### Issue: Stale Context in Emails

**Symptoms:**
- Emails show old cart contents
- Customer already purchased but got abandonment email

**Investigation:**
1. Check if cart_updated events are being sent from storefront
2. Verify superseding is working for cart events
3. Check event processing latency

**Resolution:**
- Ensure storefront is sending cart_updated events
- Verify event group mapping includes cart_updated
- Check that cart_updated cancels cart_abandonment campaigns

## Event Group Reference

### Adding New Event Types

To add a new event type to an existing group:

1. Update `EVENT_GROUPS` in `campaign_supersede_service.py`:
```python
EVENT_GROUPS = {
    "cart": {"add_to_cart", "cart_updated", "cart_created", "your_new_event"},
    # ...
}
```

2. Update `EVENT_TO_CAMPAIGN` mapping:
```python
EVENT_TO_CAMPAIGN = {
    # ...
    "your_new_event": "cart_abandonment",
}
```

3. Update `SUPERSEDE_MAP`:
```python
SUPERSEDE_MAP = {
    # ...
    "your_new_event": {"cart_abandonment"},
}
```

### Creating New Event Groups

1. Define the group in `EVENT_GROUPS`
2. Add campaign type to `CAMPAIGN_TO_GROUP`
3. Set priority in `CAMPAIGN_PRIORITY`
4. Define superseding rules in `SUPERSEDE_MAP`

## Best Practices

### For Developers

1. **Always use event groups** - Don't hardcode event type checks
2. **Test superseding logic** - Add tests for new event types
3. **Monitor metrics** - Check cancellation rates after changes
4. **Document changes** - Update this runbook

### For Operations

1. **Check metrics daily** - Watch for unusual cancellation rates
2. **Review logs weekly** - Look for superseding errors
3. **Test rollback** - Verify rollback procedure monthly
4. **Keep baseline** - Document normal metric ranges

## Support

### Escalation Path

1. **Level 1:** Check this runbook and common issues
2. **Level 2:** Review metrics and logs
3. **Level 3:** Engage development team

### Useful Commands

```bash
# Get metrics
python -c "from app.services.deduplication_metrics import deduplication_metrics; print(deduplication_metrics.get_metrics_summary())"

# Test superseding logic
python -c "from app.services.campaign_supersede_service import campaign_supersede_service; print(campaign_supersede_service.should_supersede('add_to_cart', 'cart_abandonment'))"

# Check campaign execution status
python -c "from app.services.campaign_scheduler import campaign_scheduler; print(campaign_scheduler.delay_config)"
```

## Changelog

### v1.0 - Initial Release
- Implemented simplified deduplication
- Removed cart_activity table dependency
- Removed cooldown-based deduplication
- Added group-based superseding

---

**Last Updated:** 2026-04-05
**Owner:** Backend Team
**Review Schedule:** Monthly
