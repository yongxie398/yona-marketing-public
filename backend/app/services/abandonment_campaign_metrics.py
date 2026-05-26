"""
Abandonment Campaign Metrics Service

This service collects and tracks metrics for browse/cart abandonment campaigns.
Provides counters for various campaign-related events and operations.

Metrics tracked:
- Events deduplicated (counter)
- Campaigns superseded (counter)
- Browse abandonment sessions started (counter)
- Browse abandonment campaigns triggered (counter)
- Cart abandonment campaigns triggered (counter)
- Cart inactivity periods detected (counter)
"""

import threading
from typing import Dict, Any
from datetime import datetime, timezone


class AbandonmentCampaignMetrics:
    """
    Metrics collection service for abandonment campaigns.

    Thread-safe singleton that maintains counters for various campaign metrics.
    All metrics are stored in memory and can be retrieved via get_metrics().
    """

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        """Initialize all metrics counters."""
        self._metrics = {
            "events_deduplicated": 0,
            "campaigns_superseded": 0,
            "browse_abandonment_sessions_started": 0,
            "browse_abandonment_campaigns_triggered": 0,
            "cart_abandonment_campaigns_triggered": 0,
            "cart_inactivity_periods_detected": 0,
        }
        self._started_at = datetime.now(timezone.utc)
        self._metrics_lock = threading.Lock()

    def _increment(self, metric_name: str):
        """Thread-safe increment of a metric counter."""
        with self._metrics_lock:
            if metric_name in self._metrics:
                self._metrics[metric_name] += 1

    def increment_events_deduplicated(self):
        """Increment counter for events that were deduplicated."""
        self._increment("events_deduplicated")

    def increment_campaigns_superseded(self):
        """Increment counter for campaigns that were superseded."""
        self._increment("campaigns_superseded")

    def increment_browse_abandonment_sessions_started(self):
        """Increment counter for browse abandonment sessions started."""
        self._increment("browse_abandonment_sessions_started")

    def increment_browse_abandonment_campaigns_triggered(self):
        """Increment counter for browse abandonment campaigns triggered."""
        self._increment("browse_abandonment_campaigns_triggered")

    def increment_cart_abandonment_campaigns_triggered(self):
        """Increment counter for cart abandonment campaigns triggered."""
        self._increment("cart_abandonment_campaigns_triggered")

    def increment_cart_inactivity_periods_detected(self):
        """Increment counter for cart inactivity periods detected."""
        self._increment("cart_inactivity_periods_detected")

    def get_metrics(self) -> Dict[str, Any]:
        """
        Retrieve all current metrics.

        Returns:
            Dictionary containing all metric counters and metadata.
        """
        with self._metrics_lock:
            metrics_copy = self._metrics.copy()

        return {
            "counters": metrics_copy,
            "metadata": {
                "started_at": self._started_at.isoformat(),
                "uptime_seconds": (datetime.now(timezone.utc) - self._started_at).total_seconds(),
            }
        }

    def reset_metrics(self):
        """Reset all metrics counters to zero."""
        with self._metrics_lock:
            for key in self._metrics:
                self._metrics[key] = 0
        self._started_at = datetime.now(timezone.utc)


# Singleton instance for easy import
abandonment_campaign_metrics = AbandonmentCampaignMetrics()
