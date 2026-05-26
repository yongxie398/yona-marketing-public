"""
Deduplication Metrics Service

Tracks metrics for the simplified deduplication system.
Provides counters and histograms for monitoring campaign superseding behavior.
"""

import logging
from typing import Dict, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class DeduplicationMetrics:
    """
    Metrics collection for simplified deduplication.
    
    Tracks:
    - Campaigns scheduled (by type)
    - Campaigns superseded/cancelled (by event type and campaign type)
    - Campaigns executed (by type and status)
    - Event processing duration
    - Superseding latency
    """
    
    def __init__(self):
        # In-memory counters (reset on restart)
        # For production, these should be exported to Prometheus/CloudWatch
        self._counters = {
            "campaign_scheduled_total": {},
            "campaign_superseded_total": {},
            "campaign_executed_total": {},
            "events_processed_total": {},
        }
        self._histograms = {
            "event_processing_duration_seconds": [],
            "superseding_latency_seconds": [],
        }
    
    def increment_campaign_scheduled(self, campaign_type: str, store_id: Optional[str] = None):
        """Increment counter for scheduled campaigns"""
        key = f"{campaign_type}"
        self._counters["campaign_scheduled_total"][key] = \
            self._counters["campaign_scheduled_total"].get(key, 0) + 1
        
        logger.debug(f"Metric: campaign_scheduled_total{{type={campaign_type}}}")
    
    def increment_campaign_superseded(
        self,
        event_type: str,
        campaign_type: str,
        store_id: Optional[str] = None
    ):
        """Increment counter for superseded campaigns"""
        key = f"{event_type}:{campaign_type}"
        self._counters["campaign_superseded_total"][key] = \
            self._counters["campaign_superseded_total"].get(key, 0) + 1
        
        logger.info(
            f"Metric: campaign_superseded_total "
            f"{{event_type={event_type}, campaign_type={campaign_type}}}"
        )
    
    def increment_campaign_executed(
        self,
        campaign_type: str,
        status: str,
        store_id: Optional[str] = None
    ):
        """Increment counter for executed campaigns"""
        key = f"{campaign_type}:{status}"
        self._counters["campaign_executed_total"][key] = \
            self._counters["campaign_executed_total"].get(key, 0) + 1
        
        logger.debug(f"Metric: campaign_executed_total{{type={campaign_type}, status={status}}}")
    
    def increment_events_processed(self, event_type: str, store_id: Optional[str] = None):
        """Increment counter for processed events"""
        self._counters["events_processed_total"][event_type] = \
            self._counters["events_processed_total"].get(event_type, 0) + 1
    
    def record_event_processing_duration(self, duration_seconds: float, event_type: str):
        """Record event processing duration"""
        self._histograms["event_processing_duration_seconds"].append({
            "duration": duration_seconds,
            "event_type": event_type,
            "timestamp": datetime.utcnow().isoformat()
        })
    
    def record_superseding_latency(self, latency_seconds: float):
        """Record superseding operation latency"""
        self._histograms["superseding_latency_seconds"].append({
            "latency": latency_seconds,
            "timestamp": datetime.utcnow().isoformat()
        })
    
    def get_metrics_summary(self) -> Dict:
        """Get summary of all metrics"""
        total_scheduled = sum(self._counters["campaign_scheduled_total"].values())
        total_superseded = sum(self._counters["campaign_superseded_total"].values())
        total_executed = sum(self._counters["campaign_executed_total"].values())
        
        # Calculate cancellation rate
        cancellation_rate = 0.0
        if total_scheduled > 0:
            cancellation_rate = (total_superseded / total_scheduled) * 100
        
        # Calculate average processing duration
        durations = [d["duration"] for d in self._histograms["event_processing_duration_seconds"]]
        avg_duration = sum(durations) / len(durations) if durations else 0
        
        # Calculate average superseding latency
        latencies = [l["latency"] for l in self._histograms["superseding_latency_seconds"]]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0
        
        return {
            "campaigns": {
                "scheduled_total": total_scheduled,
                "superseded_total": total_superseded,
                "executed_total": total_executed,
                "cancellation_rate_percent": round(cancellation_rate, 2),
                "by_type": {
                    "scheduled": self._counters["campaign_scheduled_total"],
                    "superseded": self._counters["campaign_superseded_total"],
                    "executed": self._counters["campaign_executed_total"]
                }
            },
            "events": {
                "processed_total": sum(self._counters["events_processed_total"].values()),
                "by_type": self._counters["events_processed_total"]
            },
            "performance": {
                "avg_processing_duration_seconds": round(avg_duration, 3),
                "avg_superseding_latency_seconds": round(avg_latency, 3),
                "processing_samples": len(durations),
                "superseding_samples": len(latencies)
            },
            "timestamp": datetime.utcnow().isoformat()
        }
    
    def get_cancellation_rate_by_type(self) -> Dict[str, float]:
        """Get cancellation rate breakdown by campaign type"""
        rates = {}
        
        # Group superseded by campaign type
        superseded_by_type = {}
        for key, count in self._counters["campaign_superseded_total"].items():
            campaign_type = key.split(":")[1] if ":" in key else key
            superseded_by_type[campaign_type] = superseded_by_type.get(campaign_type, 0) + count
        
        # Group scheduled by campaign type
        scheduled_by_type = {}
        for key, count in self._counters["campaign_scheduled_total"].items():
            campaign_type = key
            scheduled_by_type[campaign_type] = scheduled_by_type.get(campaign_type, 0) + count
        
        # Calculate rates
        for campaign_type in set(list(scheduled_by_type.keys()) + list(superseded_by_type.keys())):
            scheduled = scheduled_by_type.get(campaign_type, 0)
            superseded = superseded_by_type.get(campaign_type, 0)
            
            if scheduled > 0:
                rates[campaign_type] = round((superseded / scheduled) * 100, 2)
            else:
                rates[campaign_type] = 0.0
        
        return rates
    
    def reset(self):
        """Reset all metrics (useful for testing)"""
        self._counters = {
            "campaign_scheduled_total": {},
            "campaign_superseded_total": {},
            "campaign_executed_total": {},
            "events_processed_total": {},
        }
        self._histograms = {
            "event_processing_duration_seconds": [],
            "superseding_latency_seconds": [],
        }
        logger.info("Deduplication metrics reset")


# Singleton instance
deduplication_metrics = DeduplicationMetrics()
