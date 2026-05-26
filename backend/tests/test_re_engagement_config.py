"""
Tests for Re-engagement Configuration

This module tests the configuration settings for re-engagement campaigns.
"""

import pytest
import os

import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')


class TestReEngagementConfig:
    """Test re-engagement configuration settings."""

    def test_config_variables_exist(self):
        """Test that all required config variables exist."""
        from app.core.config import settings
        
        # Check all required variables exist
        assert hasattr(settings, 'RE_ENGAGEMENT_DELAY_DAYS')
        assert hasattr(settings, 'RE_ENGAGEMENT_DELAY_HOURS')
        assert hasattr(settings, 'RE_ENGAGEMENT_DELAY_MINUTES')
        assert hasattr(settings, 'RE_ENGAGEMENT_CHECK_INTERVAL_HOURS')
        assert hasattr(settings, 'RE_ENGAGEMENT_INACTIVITY_DAYS')
        assert hasattr(settings, 'RE_ENGAGEMENT_BATCH_SIZE')

    def test_config_default_values(self):
        """Test that default configuration values are correct."""
        from app.core.config import settings
        
        # Check default values
        assert settings.RE_ENGAGEMENT_DELAY_DAYS == 30
        assert settings.RE_ENGAGEMENT_DELAY_HOURS == 0
        assert settings.RE_ENGAGEMENT_DELAY_MINUTES == 0
        assert settings.RE_ENGAGEMENT_CHECK_INTERVAL_HOURS == 24
        assert settings.RE_ENGAGEMENT_INACTIVITY_DAYS == 30
        assert settings.RE_ENGAGEMENT_BATCH_SIZE == 100

    def test_config_types(self):
        """Test that configuration values have correct types."""
        from app.core.config import settings
        
        # All should be integers
        assert isinstance(settings.RE_ENGAGEMENT_DELAY_DAYS, int)
        assert isinstance(settings.RE_ENGAGEMENT_DELAY_HOURS, int)
        assert isinstance(settings.RE_ENGAGEMENT_DELAY_MINUTES, int)
        assert isinstance(settings.RE_ENGAGEMENT_CHECK_INTERVAL_HOURS, int)
        assert isinstance(settings.RE_ENGAGEMENT_INACTIVITY_DAYS, int)
        assert isinstance(settings.RE_ENGAGEMENT_BATCH_SIZE, int)

    def test_config_values_positive(self):
        """Test that configuration values are positive (or zero where allowed)."""
        from app.core.config import settings
        
        # Delay values can be zero
        assert settings.RE_ENGAGEMENT_DELAY_DAYS >= 0
        assert settings.RE_ENGAGEMENT_DELAY_HOURS >= 0
        assert settings.RE_ENGAGEMENT_DELAY_MINUTES >= 0
        
        # These should be positive
        assert settings.RE_ENGAGEMENT_CHECK_INTERVAL_HOURS > 0
        assert settings.RE_ENGAGEMENT_INACTIVITY_DAYS > 0
        assert settings.RE_ENGAGEMENT_BATCH_SIZE > 0

    def test_inactivity_threshold_reasonable(self):
        """Test that inactivity threshold is reasonable (not too short or too long)."""
        from app.core.config import settings
        
        # Should be between 7 and 365 days
        assert 7 <= settings.RE_ENGAGEMENT_INACTIVITY_DAYS <= 365

    def test_batch_size_reasonable(self):
        """Test that batch size is reasonable."""
        from app.core.config import settings
        
        # Should be between 1 and 1000
        assert 1 <= settings.RE_ENGAGEMENT_BATCH_SIZE <= 1000

    def test_check_interval_reasonable(self):
        """Test that check interval is reasonable."""
        from app.core.config import settings
        
        # Should be between 1 and 168 hours (1 week)
        assert 1 <= settings.RE_ENGAGEMENT_CHECK_INTERVAL_HOURS <= 168


class TestReEngagementEnvironmentVariables:
    """Test that environment variables are properly loaded."""

    def test_env_variables_loaded(self):
        """Test that environment variables from .env are loaded."""
        # These should be set in .env file
        env_vars = [
            'RE_ENGAGEMENT_DELAY_DAYS',
            'RE_ENGAGEMENT_DELAY_HOURS',
            'RE_ENGAGEMENT_DELAY_MINUTES',
            'RE_ENGAGEMENT_CHECK_INTERVAL_HOURS',
            'RE_ENGAGEMENT_INACTIVITY_DAYS',
            'RE_ENGAGEMENT_BATCH_SIZE'
        ]
        
        for var in env_vars:
            # Check that the variable exists in environment or has default
            value = os.getenv(var)
            # If not in environment, the config should have a default
            assert value is not None or self._has_config_default(var)

    def _has_config_default(self, var_name: str) -> bool:
        """Check if a config variable has a default value."""
        from app.core.config import settings
        return hasattr(settings, var_name)


class TestReEngagementServiceConfig:
    """Test ReEngagementTriggerService configuration integration."""

    def test_service_uses_config_values(self):
        """Test that ReEngagementTriggerService uses config values."""
        from app.services.re_engagement_trigger_service import ReEngagementTriggerService
        from app.core.config import settings
        
        service = ReEngagementTriggerService()
        
        # Service should use config values
        assert service.interval_hours == settings.RE_ENGAGEMENT_CHECK_INTERVAL_HOURS
        assert service.inactivity_days == settings.RE_ENGAGEMENT_INACTIVITY_DAYS
        assert service.batch_size == settings.RE_ENGAGEMENT_BATCH_SIZE

    def test_service_config_fallback(self):
        """Test that service has fallback values if config fails."""
        from app.services.re_engagement_trigger_service import ReEngagementTriggerService
        
        service = ReEngagementTriggerService()
        
        # Should have reasonable fallback values
        assert service.interval_hours > 0
        assert service.inactivity_days > 0
        assert service.batch_size > 0


class TestCampaignSchedulerConfig:
    """Test CampaignScheduler configuration integration."""

    def test_scheduler_delay_config(self):
        """Test that scheduler has correct delay config for re-engagement."""
        from app.services.campaign_scheduler import campaign_scheduler
        from app.core.config import settings
        
        # Check delay config exists
        assert 're_engagement' in campaign_scheduler.delay_config
        
        # Check values match config
        re_engagement_config = campaign_scheduler.delay_config['re_engagement']
        assert re_engagement_config['days'] == settings.RE_ENGAGEMENT_DELAY_DAYS
        assert re_engagement_config['hours'] == settings.RE_ENGAGEMENT_DELAY_HOURS
        assert re_engagement_config['minutes'] == settings.RE_ENGAGEMENT_DELAY_MINUTES


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
