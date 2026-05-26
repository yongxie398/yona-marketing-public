"""
Message Builders Package

This package contains modular components for building personalized message content.
It follows the Strategy Pattern to handle different campaign types.
"""

from .base import VariableBuilder, MessageBuilderContext
from .factory import VariableBuilderFactory
from .url_processor import URLProcessor
from .order_extractor import OrderDataExtractor
from .image_processor import ProductImageProcessor
from .ai_generator import AIContentGenerator
from .new_arrivals_builder import NewArrivalsBuilder
from .variable_builders import (
    CartAbandonmentVariableBuilder,
    CheckoutAbandonmentVariableBuilder,
    PostPurchaseVariableBuilder,
    BrowseAbandonmentVariableBuilder,
    ReEngagementVariableBuilder,
)

__all__ = [
    "VariableBuilder",
    "MessageBuilderContext",
    "VariableBuilderFactory",
    "URLProcessor",
    "OrderDataExtractor",
    "ProductImageProcessor",
    "AIContentGenerator",
    "NewArrivalsBuilder",
    "CartAbandonmentVariableBuilder",
    "CheckoutAbandonmentVariableBuilder",
    "PostPurchaseVariableBuilder",
    "BrowseAbandonmentVariableBuilder",
    "ReEngagementVariableBuilder",
]
