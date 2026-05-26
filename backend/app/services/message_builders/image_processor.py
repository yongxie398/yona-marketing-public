"""
Product image processing for email content.
"""

import json
import logging
from typing import Dict, Any, List, Optional, TYPE_CHECKING

from .base import build_store_url

if TYPE_CHECKING:
    from app.services.enhanced_ai_agent import EnhancedAIAgentService

from app.services.payload_normalizer import PayloadNormalizer

logger = logging.getLogger(__name__)


class ProductImageProcessor:
    
    @staticmethod
    def _format_price(price_value) -> str:
        try:
            price_float = float(price_value) if price_value else 0.0
            return f"{price_float:.2f}"
        except (ValueError, TypeError):
            return "0.00"
    
    @staticmethod
    async def fetch_product_images(
        line_items: List[Dict[str, Any]],
        store: Dict[str, Any],
        service: "EnhancedAIAgentService",
        max_images: int = 10
    ) -> List[Dict[str, str]]:
        """
        Fetch product images from line items or Shopify API.
        
        Args:
            line_items: List of line items from cart or order
            store: Store configuration with access credentials
            service: Service instance for logging
            max_images: Maximum number of images to fetch
            
        Returns:
            List of image dictionaries with url, title, and price
        """
        product_images = []
        
        if not line_items:
            return product_images
        
        for idx, item in enumerate(line_items[:max_images]):
            image_url = item.get("image", "") or item.get("featured_image", "") or item.get("product_image", "")
            
            # If no image in line_item, try to get variant image
            if not image_url:
                variant = item.get("variant", {})
                if variant:
                    image_url = variant.get("image", "") or variant.get("featured_image", "")
            
            # If still no image, try to fetch from Shopify API
            if not image_url and store.get("access_token") and store.get("domain"):
                try:
                    from app.services.shopify_graphql_service import ShopifyGraphQLService
                    shopify_service = ShopifyGraphQLService(
                        store["domain"],
                        store_id=store.get("id")
                    )
                    product_id = item.get("product_id")
                    variant_id = item.get("variant_id")
                    if product_id:
                        image_url = await shopify_service.get_product_image(product_id, variant_id)
                        service.logger.debug(f"Fetched product image from Shopify API for item {idx}: {image_url}")
                except Exception as e:
                    service.logger.warning(f"Failed to fetch product image from Shopify for item {idx}: {e}")
            
            if image_url:
                product_images.append({
                    "url": image_url,
                    "title": item.get("title", "Product"),
                    "price": item.get("price", "")
                })
        
        return product_images
    
    @staticmethod
    def generate_product_rows_html(line_items: List[Dict[str, Any]]) -> str:
        """
        Generate HTML table rows for cart items.
        
        One table contains multiple <tr> rows, one per product.
        This matches the template structure where {product_rows} is a single table.
        
        Args:
            line_items: List of line items
            
        Returns:
            HTML string for product rows (single table with multiple tr)
        """
        if not line_items:
            return ""
        
        rows_html = []
        
        for item in line_items:
            image_url = item.get("image", "") or item.get("featured_image", "") or item.get("product_image", "")
            if not image_url:
                variant = item.get("variant", {})
                if variant:
                    image_url = variant.get("image", "") or variant.get("featured_image", "")
            
            product_name = item.get("title", "Product")
            quantity = item.get("quantity", 1)
            price = item.get("price", "")
            formatted_price = ProductImageProcessor._format_price(price)
            
            row_html = f'''    <tr>
    <td width="64" style="vertical-align: top;">
        <img src="{image_url}" alt="{product_name}" width="64" height="64" style="border-radius: 8px; border: 1px solid #e2e8f0; display: block; object-fit: cover;">
    </td>
    <td style="padding-left: 16px; vertical-align: middle;">
        <div style="font-size: 14px; font-weight: 600; color: #1e293b; line-height: 1.4;">{product_name}</div>
        <div style="font-size: 12px; color: #64748b; margin-top: 2px;">Qty: {quantity}</div>
    </td>
    <td style="text-align: right; vertical-align: middle; font-size: 14px; font-weight: 600; color: #1e293b;">
        ${formatted_price}
    </td>
</tr>'''
            rows_html.append(row_html)
        
        # Wrap all rows in a single table
        all_rows = "\n".join(rows_html)
        return f'''<table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 16px;">
{all_rows}
</table>'''
    
    @staticmethod
    def generate_checkout_items_grid(line_items: List[Dict[str, Any]]) -> str:
        """
        Generate simplified checkout items grid for Gilded Pen v2 template.
        
        This is a cleaner, more compact version for the checkout abandonment email
        that focuses on the order summary aesthetic.
        
        Args:
            line_items: List of line items
            
        Returns:
            HTML string for checkout items grid
        """
        if not line_items:
            return ""
        
        items_html = []
        
        for item in line_items:
            image_url = item.get("image", "") or item.get("featured_image", "") or item.get("product_image", "")
            if not image_url:
                variant = item.get("variant", {})
                if variant:
                    image_url = variant.get("image", "") or variant.get("featured_image", "")
            
            product_name = item.get("title", "Product")
            quantity = item.get("quantity", 1)
            price = item.get("price", "")
            formatted_price = ProductImageProcessor._format_price(price)
            
            item_html = f'''<table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 12px;">
    <tr>
        <td width="48" style="vertical-align: middle;">
            <img src="{image_url}" alt="{product_name}" width="48" height="48" style="border-radius: 6px; border: 1px solid #e2e8f0; display: block; object-fit: cover;">
        </td>
        <td style="padding-left: 12px; vertical-align: middle;">
            <div style="font-size: 13px; font-weight: 600; color: #1e293b; line-height: 1.3;">{product_name}</div>
            <div style="font-size: 11px; color: #64748b; margin-top: 1px;">Qty: {quantity}</div>
        </td>
        <td style="text-align: right; vertical-align: middle; font-size: 13px; font-weight: 600; color: #1e293b;">
            ${formatted_price}
        </td>
    </tr>
</table>'''
            items_html.append(item_html)
        
        return "\n".join(items_html)
    
    @staticmethod
    def generate_order_items_html(line_items: List[Dict[str, Any]]) -> str:
        """
        Generate HTML for order items in post-purchase emails.
        
        Table-based layout for purchased items with:
        - 50x50 product thumbnail
        - Product name and quantity
        - Price aligned right
        
        Args:
            line_items: List of line items from order
            
        Returns:
            HTML string for order items
        """
        if not line_items:
            return ""
        
        items_html = []
        
        for item in line_items:
            image_url = item.get("image", "") or item.get("featured_image", "") or item.get("product_image", "")
            if not image_url:
                variant = item.get("variant", {})
                if variant:
                    image_url = variant.get("image", "") or variant.get("featured_image", "")
            
            product_name = item.get("title", "Product")
            quantity = item.get("quantity", 1)
            price = item.get("price", "")
            formatted_price = ProductImageProcessor._format_price(price)
            
            item_html = f'''<table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 12px;">
    <tr>
        <td width="55">
            <img src="{image_url}" width="50" height="50" style="border-radius: 6px; border: 1px solid #eee;">
        </td>
        <td style="padding-left: 12px; font-size: 14px;">
            <strong>{product_name}</strong><br>
            <span style="color:#888;">Qty: {quantity}</span>
        </td>
        <td align="right" style="font-size: 14px; font-weight: 600;">${formatted_price}</td>
    </tr>
</table>'''
            items_html.append(item_html)
        
        return "\n".join(items_html)
    
    @staticmethod
    def generate_recommendations_html(recommendations: List[Dict[str, Any]], store_url: str = "") -> str:
        """
        Generate HTML for product recommendations in 2-column grid.
        
        White product tiles inside the grey card:
        - 2-column layout
        - Product image, title, and price
        - Clickable to product page
        
        Args:
            recommendations: List of recommended products (max 2)
            store_url: Store URL for linking fallback buttons
            
        Returns:
            HTML string for recommendations section
        """
        # Build collection and new arrivals URLs
        collection_url = f"{store_url}/collections" if store_url else "#"
        new_arrivals_url = f"{store_url}/collections/all" if store_url else "#"
        
        if not recommendations or len(recommendations) < 2:
            # Return fallback if not enough recommendations - with clickable links
            return f'''<table width="100%" border="0" cellspacing="0" cellpadding="8">
    <tr>
        <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 12px;">
            <p style="font-size: 12px; margin: 0; color: #1a1a1a;"><strong>Explore More</strong></p>
            <p style="font-size: 12px; margin: 4px 0 0 0;"><a href="{collection_url}" style="color: #007bff; font-weight: bold; text-decoration: none;">View Collection</a></p>
        </td>
        <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 12px;">
            <p style="font-size: 12px; margin: 0; color: #1a1a1a;"><strong>New Arrivals</strong></p>
            <p style="font-size: 12px; margin: 4px 0 0 0;"><a href="{new_arrivals_url}" style="color: #007bff; font-weight: bold; text-decoration: none;">Shop Now</a></p>
        </td>
    </tr>
</table>'''
        
        rec1 = recommendations[0]
        rec2 = recommendations[1]
        
        # Build product URLs
        rec1_url = f"{store_url}/products/{rec1.get('handle', '')}" if store_url and rec1.get('handle') else "#"
        rec2_url = f"{store_url}/products/{rec2.get('handle', '')}" if store_url and rec2.get('handle') else "#"
        
        return f'''<table width="100%" border="0" cellspacing="0" cellpadding="8">
    <tr>
        <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 12px;">
            <a href="{rec1_url}" style="text-decoration: none; color: inherit;">
                <img src="{rec1.get('image', '')}" width="100%" style="border-radius: 4px; max-width: 100px; margin-bottom: 8px;">
                <p style="font-size: 12px; margin: 0; color: #1a1a1a;"><strong>{rec1.get('title', 'Product')}</strong></p>
                <p style="font-size: 12px; color: #007bff; margin: 4px 0 0 0; font-weight: bold;">${rec1.get('price', '0.00')}</p>
            </a>
        </td>
        <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 12px;">
            <a href="{rec2_url}" style="text-decoration: none; color: inherit;">
                <img src="{rec2.get('image', '')}" width="100%" style="border-radius: 4px; max-width: 100px; margin-bottom: 8px;">
                <p style="font-size: 12px; margin: 0; color: #1a1a1a;"><strong>{rec2.get('title', 'Product')}</strong></p>
                <p style="font-size: 12px; color: #007bff; margin: 4px 0 0 0; font-weight: bold;">${rec2.get('price', '0.00')}</p>
            </a>
        </td>
    </tr>
</table>'''
    
    @staticmethod
    def generate_product_images_section_html(line_items: List[Dict[str, Any]]) -> str:
        """
        Generate HTML for product images section using table-based layout.
        
        This is the V2 design for cart abandonment emails with "Gilded Pen" style:
        - Table-based layout for Outlook compatibility
        - White product thumbnail box inside light-grey card
        - 8px border-radius for unified aesthetic
        
        Args:
            line_items: List of line items
            
        Returns:
            HTML string for product images section
        """
        if not line_items:
            return ""
        
        items_html = []
        
        for item in line_items:
            image_url = item.get("image", "") or item.get("featured_image", "") or item.get("product_image", "")
            if not image_url:
                variant = item.get("variant", {})
                if variant:
                    image_url = variant.get("image", "") or variant.get("featured_image", "")
            
            product_name = item.get("title", "Product")
            price = item.get("price", "")
            quantity = item.get("quantity", 1)
            variant_title = item.get("variant_title", "")
            
            line_total = ProductImageProcessor._format_price(float(price) * quantity if price else 0.0)
            formatted_price = ProductImageProcessor._format_price(price)
            
            quantity_html = f'''
      <p style="margin: 2px 0 0 0; font-size: 12px; color: #6c757d;">
        Qty: {quantity}
      </p>'''
            
            variant_html = f'''
      <p style="margin: 2px 0 0 0; font-size: 12px; color: #6c757d;">
        {variant_title}
      </p>''' if variant_title else ""
            
            display_price = line_total if quantity > 1 else formatted_price
            
            item_html = f'''<!-- Single Abandoned Item Row -->
<table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 15px;">
  <tr>
    <!-- Product Thumbnail -->
    <td width="64" valign="top">
      <div style="border: 1px solid #e9ecef; border-radius: 8px; overflow: hidden; background-color: #ffffff;">
        <img src="{image_url}" width="64" height="64" style="display: block; object-fit: cover;" alt="{product_name}">
      </div>
    </td>
    
    <!-- Product Details -->
    <td style="padding-left: 15px;" valign="middle">
      <p style="margin: 0; font-size: 14px; font-weight: 600; color: #1a1a1a; line-height: 1.4;">
        {product_name}
      </p>{quantity_html}{variant_html}
    </td>
    
    <!-- Product Price -->
    <td align="right" valign="middle" style="white-space: nowrap;">
      <p style="margin: 0; font-size: 14px; font-weight: 600; color: #1a1a1a;">
        ${display_price}
      </p>
    </td>
  </tr>
</table>'''
            items_html.append(item_html)
        
        return "\n".join(items_html)
    
    @staticmethod
    def generate_products_in_cart_list(line_items: List[Dict[str, Any]]) -> str:
        """
        Generate a comma-separated list of product names for AI prompts.
        
        Args:
            line_items: List of line items
            
        Returns:
            Comma-separated string of product names (e.g., "Yoga Mat, Water Bottle, and Resistance Bands")
        """
        if not line_items:
            return "your items"
        
        product_names = [item.get("title", "Product") for item in line_items]
        
        if len(product_names) == 1:
            return product_names[0]
        elif len(product_names) == 2:
            return f"{product_names[0]} and {product_names[1]}"
        else:
            # Oxford comma for 3+ items
            return ", ".join(product_names[:-1]) + ", and " + product_names[-1]
    
    @staticmethod
    def generate_cart_items_list(line_items: List[Dict[str, Any]]) -> str:
        """
        Generate text list of cart items.
        
        Args:
            line_items: List of line items
            
        Returns:
            Text string with cart items
        """
        if not line_items:
            return ""
        
        cart_items_list = []
        for item in line_items:
            item_name = item.get("title", "Product")
            item_price = item.get("price", "")
            item_qty = item.get("quantity", 1)
            formatted_price = ProductImageProcessor._format_price(item_price)
            if item_price:
                cart_items_list.append(f"• {item_name} x{item_qty} (${formatted_price})")
            else:
                cart_items_list.append(f"• {item_name} x{item_qty}")
        
        return "\n".join(cart_items_list)
    
    @staticmethod
    def generate_order_items_list(line_items: List[Dict[str, Any]]) -> str:
        """
        Generate text list of order items with quantities.
        
        Args:
            line_items: List of line items
            
        Returns:
            Text string with order items
        """
        if not line_items:
            return ""
        
        order_items_list = []
        for item in line_items:
            item_name = item.get("title", "Product")
            item_price = item.get("price", "")
            item_qty = item.get("quantity", 1)
            formatted_price = ProductImageProcessor._format_price(item_price)
            if item_price:
                order_items_list.append(f"• {item_name} x{item_qty} (${formatted_price})")
            else:
                order_items_list.append(f"• {item_name} x{item_qty}")
        
        return "\n".join(order_items_list)
    
    @staticmethod
    def calculate_subtotal(line_items: List[Dict[str, Any]]) -> float:
        """
        Calculate subtotal from line items.
        
        Args:
            line_items: List of line items with price and quantity
            
        Returns:
            Subtotal as float
        """
        subtotal = 0.0
        
        for item in line_items:
            price_str = item.get("price", "0")
            quantity = item.get("quantity", 1)
            try:
                price = float(price_str) if price_str else 0.0
                subtotal += price * quantity
            except (ValueError, TypeError):
                pass
        
        return subtotal
    
    @staticmethod
    def generate_images_section_html(
        product_images: List[Dict[str, str]],
        link_url: str = "",
        campaign_type: str = "cart_abandonment"
    ) -> str:
        """
        Generate HTML section for product images.
        
        Args:
            product_images: List of image dictionaries
            link_url: URL to link images to (optional)
            campaign_type: Type of campaign for styling decisions
            
        Returns:
            HTML string for images section
        """
        if not product_images:
            return ""
        
        num_images = len(product_images)
        clickable = bool(link_url)
        
        if num_images == 1:
            img = product_images[0]
            if clickable:
                return f'<div style="text-align:center;margin:20px 0;"><a href="{link_url}"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:250px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a></div>\n\n'
            else:
                return f'<div style="text-align:center;margin:20px 0;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:250px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></div>\n\n'
        
        elif num_images == 2:
            images_html = '<div style="text-align:center;margin:20px 0;">'
            for img in product_images:
                if clickable:
                    images_html += f'<a href="{link_url}" style="display:inline-block;margin:0 10px;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:200px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a>'
                else:
                    images_html += f'<img src="{img["url"]}" alt="{img["title"]}" style="max-width:200px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);margin:0 10px;display:inline-block;"/>'
            images_html += '</div>\n\n'
            return images_html
        
        else:  # 3 or more images
            images_html = '<div style="text-align:center;margin:20px 0;">'
            for img in product_images:
                if clickable:
                    images_html += f'<a href="{link_url}" style="display:inline-block;margin:5px;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:180px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a>'
                else:
                    images_html += f'<img src="{img["url"]}" alt="{img["title"]}" style="max-width:180px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);margin:5px;display:inline-block;"/>'
            images_html += '</div>\n\n'
            return images_html
    
    @classmethod
    async def build_cart_variables(
        cls,
        context: Dict[str, Any],
        store: Dict[str, Any],
        service: "EnhancedAIAgentService"
    ) -> Dict[str, str]:
        """
        Build all cart-related image and item variables.
        
        Args:
            context: Full context dictionary
            store: Store configuration
            service: Service instance
            
        Returns:
            Dictionary with cart image variables
        """
        # Try to get line_items from cart first, then from event_payload (for checkout abandonment)
        cart = context.get("cart", {})
        line_items = cart.get("line_items", []) if cart else []
        
        # Fallback: check event_payload for checkout_started events
        if not line_items:
            event_payload = context.get("event_payload", {})
            if event_payload:
                # Use PayloadNormalizer to handle both webhook and storefront formats
                line_items = PayloadNormalizer.get_line_items(event_payload)
        
        # Fallback: check trigger_event.payload for checkout abandonment
        if not line_items:
            trigger_event = context.get("trigger_event", {})
            if trigger_event:
                trigger_payload = trigger_event.get("payload", {})
                if trigger_payload:
                    # Use PayloadNormalizer to handle both webhook and storefront formats
                    line_items = PayloadNormalizer.get_line_items(trigger_payload)
        
        if not line_items:
            # Fallback to product if no cart items
            product = context.get("product", {})
            product_name = product.get('title', 'Product')
            product_price = product.get('price', '0.00')
            return {
                "product_images": "[]",
                "product_image": "",
                "cart_items": f"• {product_name} (${product_price})",
                "product_rows": "",
                "product_images_section": "",  # V2: Table-based layout
                "products_in_cart": product_name,  # V2: For AI prompts
                "cart_count": "1",
                "subtotal": f"${product_price}",
                "subtotal_value": f"${product_price}",
                "cart_value": f"${product_price}",  # For template compatibility
                "shipping": "Calculated at checkout"
            }
        
        # Fetch product images
        product_images = await cls.fetch_product_images(line_items, store, service)
        
        # Enrich line_items with fetched image URLs for product_rows HTML generation
        enriched_line_items = []
        for idx, item in enumerate(line_items):
            enriched_item = item.copy()
            # If we have a fetched image for this item, add it to the item
            if idx < len(product_images) and product_images[idx].get("url"):
                enriched_item["image"] = product_images[idx]["url"]
            enriched_line_items.append(enriched_item)
        
        # Calculate subtotal
        subtotal = cls.calculate_subtotal(line_items)
        subtotal_formatted = f"${subtotal:.2f}" if subtotal > 0 else "$0.00"
        
        # Generate V2 product images section for cart abandonment templates
        product_images_section = cls.generate_product_images_section_html(enriched_line_items)
        
        # Generate products list for AI prompts
        products_in_cart = cls.generate_products_in_cart_list(line_items)
        
        # Generate checkout items grid (simplified product rows for Gilded Pen v2)
        checkout_items_grid = cls.generate_checkout_items_grid(enriched_line_items)
        
        variables = {
            "product_images": json.dumps(product_images),
            "product_image": product_images[0]["url"] if product_images else "",
            "cart_items": cls.generate_cart_items_list(line_items),
            "product_rows": cls.generate_product_rows_html(enriched_line_items),
            "product_images_section": product_images_section,
            "products_in_cart": products_in_cart,
            "cart_count": str(len(line_items)),
            "subtotal": subtotal_formatted,
            "subtotal_value": subtotal_formatted,
            "cart_value": subtotal_formatted,
            "checkout_total": subtotal_formatted,
            "shipping": "Calculated at checkout",
            "checkout_items_grid": checkout_items_grid,
        }
        
        return variables
    
    @classmethod
    async def build_order_variables(
        cls,
        order_data: Dict[str, Any],
        store: Dict[str, Any],
        service: "EnhancedAIAgentService",
        order_url: str = ""
    ) -> Dict[str, str]:
        """
        Build all order-related image and item variables for Gilded Pen template.
        
        Args:
            order_data: Order data with line_items
            store: Store configuration
            service: Service instance
            order_url: URL for order page (for image linking)
            
        Returns:
            Dictionary with order image variables
        """
        line_items = order_data.get("line_items", [])
        
        if not line_items:
            return {
                "product_images": "[]",
                "product_image": "",
                "order_items": "",
                "item_count": "0",
                "product_images_section": "",
                "order_items_html": "",
                "recommendations_section_html": "",
                "product_name": "",
                "products_in_cart": ""
            }
        
        # Fetch product images
        product_images = await cls.fetch_product_images(line_items, store, service)
        
        # Enrich line_items with fetched image URLs
        enriched_line_items = []
        for idx, item in enumerate(line_items):
            enriched_item = item.copy()
            if idx < len(product_images) and product_images[idx].get("url"):
                enriched_item["image"] = product_images[idx]["url"]
            enriched_line_items.append(enriched_item)
        
        # Generate images section (legacy)
        images_section = cls.generate_images_section_html(
            product_images,
            link_url=order_url,
            campaign_type="post_purchase"
        )
        
        # Generate Gilded Pen template variables
        order_items_html = cls.generate_order_items_html(enriched_line_items)
        
        # Get store URL for recommendations
        store_domain = store.get("domain", "")
        store_url = build_store_url(store_domain)
        access_token = store.get("access_token", "")
        
        # Get recommendations from recommendation service
        recommendations = []
        if store_domain and access_token and line_items:
            try:
                from app.services.recommendation_service import recommendation_service
                
                # Get purchased product IDs from line items
                purchased_product_ids = [
                    item.get("product_id") for item in line_items 
                    if item.get("product_id")
                ]
                
                if purchased_product_ids:
                    # Use the first product to get recommendations from the same collection
                    first_product_id = purchased_product_ids[0]
                    
                    recs = await recommendation_service.get_recommendations(
                        store_domain=store_domain,
                        access_token=access_token,
                        product_id=first_product_id,
                        purchased_product_ids=purchased_product_ids
                    )
                    
                    # Convert Recommendation objects to dict format
                    recommendations = [
                        {
                            "title": rec.title,
                            "price": rec.price,
                            "image": rec.image_url or "",
                            "handle": rec.handle,
                            "id": rec.id
                        }
                        for rec in recs
                    ]
                    
                    logger.info(f"Generated {len(recommendations)} recommendations for order email")
            except Exception as e:
                logger.warning(f"Failed to get recommendations: {e}")
        
        recommendations_section_html = cls.generate_recommendations_html(recommendations, store_url)
        
        # Extract first product name for AI prompt
        first_product_name = line_items[0].get("title", "your item") if line_items else "your item"
        products_in_cart = cls.generate_products_in_cart_list(line_items)
        
        variables = {
            "product_images": json.dumps(product_images),
            "product_image": product_images[0]["url"] if product_images else "",
            "order_items": cls.generate_order_items_list(line_items),
            "item_count": str(len(line_items)),
            "product_images_section": images_section,
            # Gilded Pen template variables
            "order_items_html": order_items_html,
            "recommendations_section_html": recommendations_section_html,
            "product_name": first_product_name,
            "products_in_cart": products_in_cart
        }
        
        return variables
