"""
Factory for creating variable builders based on campaign type.
"""

import logging
from typing import Dict, Type

from .base import VariableBuilder
from .variable_builders import (
    CartAbandonmentVariableBuilder,
    CheckoutAbandonmentVariableBuilder,
    PostPurchaseVariableBuilder,
    BrowseAbandonmentVariableBuilder,
    ReEngagementVariableBuilder,
)

logger = logging.getLogger(__name__)


class VariableBuilderFactory:
    """
    Factory class for creating the appropriate VariableBuilder
    based on campaign type.
    """
    
    # Registry mapping campaign types to builder classes
    _builders: Dict[str, Type[VariableBuilder]] = {
        "cart_abandonment": CartAbandonmentVariableBuilder,
        "checkout_abandonment": CheckoutAbandonmentVariableBuilder,
        "post_purchase": PostPurchaseVariableBuilder,
        "browse_abandonment": BrowseAbandonmentVariableBuilder,
        "re_engagement": ReEngagementVariableBuilder,
    }
    
    @classmethod
    def get_builder(cls, campaign_type: str) -> VariableBuilder:
        """
        Get the appropriate builder for the campaign type.
        
        Args:
            campaign_type: The type of campaign (e.g., 'cart_abandonment')
            
        Returns:
            Instance of the appropriate VariableBuilder
            
        Raises:
            ValueError: If campaign type is not registered
        """
        builder_class = cls._builders.get(campaign_type)
        
        if not builder_class:
            logger.warning(f"Unknown campaign type '{campaign_type}', using cart_abandonment as default")
            builder_class = CartAbandonmentVariableBuilder
        
        logger.info(f"[DEBUG FACTORY] Selected builder for campaign_type='{campaign_type}': {builder_class.__name__}")
        return builder_class()
    
    @classmethod
    def register_builder(cls, campaign_type: str, builder_class: Type[VariableBuilder]) -> None:
        """
        Register a new builder for a campaign type.
        
        Args:
            campaign_type: The campaign type to register
            builder_class: The builder class to use
        """
        cls._builders[campaign_type] = builder_class
        logger.info(f"Registered builder {builder_class.__name__} for campaign type '{campaign_type}'")
    
    @classmethod
    def get_supported_campaign_types(cls) -> list:
        """
        Get list of supported campaign types.
        
        Returns:
            List of campaign type strings
        """
        return list(cls._builders.keys())
