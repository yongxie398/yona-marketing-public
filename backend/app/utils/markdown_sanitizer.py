"""
Markdown Sanitizer Utility

This module provides functions to strip markdown formatting from text,
useful for converting markdown-formatted content to plain text for emails.
"""

import re


def strip_markdown(text: str) -> str:
    """
    Remove markdown formatting from text, keeping only the plain text content.
    
    Handles:
    - Bold: **text**, __text__
    - Italic: *text*, _text_
    - Headers: # Header, ## Header, etc.
    - Bullet points: - item, * item
    - Numbered lists: 1. item, 2. item
    - Tables: | col1 | col2 |
    - Code blocks: `code`, ```code```
    - Links: [text](url) -> text
    - Horizontal rules: ---, ***, ___
    
    This function is idempotent - running it twice produces the same result.
    
    Args:
        text: The markdown-formatted text to strip
        
    Returns:
        Plain text with markdown formatting removed
    """
    if not text:
        return ""
    
    result = text
    
    # Code blocks (triple backticks) - process first to preserve content
    # Remove language specifier and backticks, keep content
    result = re.sub(
        r'```[\w]*\n?(.*?)```',
        lambda m: m.group(1).rstrip() if m.group(1) else '',
        result,
        flags=re.DOTALL
    )
    
    # Inline code (single backticks) - keep content
    result = re.sub(r'`([^`]+)`', r'\1', result)
    
    # Headers: # Header, ## Header, etc. - remove # and keep text
    # Handle headers with optional leading whitespace
    result = re.sub(r'^[\s]*#{1,6}\s*', '', result, flags=re.MULTILINE)
    
    # Bold and italic: **text**, __text__, *text*, _text_
    # Process bold first (double markers) then italic (single markers)
    # **text** or __text__ -> text
    result = re.sub(r'\*\*([^*]+)\*\*', r'\1', result)
    result = re.sub(r'__([^_]+)__', r'\1', result)
    
    # *text* or _text_ -> text (but not inside words)
    # Use word boundaries to avoid breaking email addresses or URLs
    result = re.sub(r'(?<![\w*])\*([^*]+)\*(?![\w*])', r'\1', result)
    result = re.sub(r'(?<!\w)_([^_]+)_(?!\w)', r'\1', result)
    
    # Links: [text](url) -> text
    result = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', result)
    
    # Image links: ![alt](url) -> alt text
    result = re.sub(r'!\[([^\]]*)\]\([^)]+\)', r'\1', result)
    
    # Handle empty links: [](url) -> empty string
    result = re.sub(r'\[\]\([^)]+\)', '', result)
    
    # Tables: | col1 | col2 | -> convert to simple text
    # First, handle table rows - convert to space-separated values
    result = re.sub(r'\|([^|\n]+)\|', lambda m: m.group(1).strip() + ' ', result)
    # Remove remaining table structure lines (--- separators)
    result = re.sub(r'^[\s|:-]+$', '', result, flags=re.MULTILINE)
    
    # Bullet points: - item, * item, + item -> item
    result = re.sub(r'^[\s]*[-*+][\s]+', '', result, flags=re.MULTILINE)
    
    # Numbered lists: 1. item, 2. item -> item
    result = re.sub(r'^[\s]*\d+\.[\s]+', '', result, flags=re.MULTILINE)
    
    # Horizontal rules: ---, ***, ___
    result = re.sub(r'^[\s]*[-*_]{3,}[\s]*$', '', result, flags=re.MULTILINE)
    
    # Blockquotes: > text -> text
    result = re.sub(r'^[\s]*>[\s]*', '', result, flags=re.MULTILINE)
    
    # Strikethrough: ~~text~~ -> text
    result = re.sub(r'~~([^~]+)~~', r'\1', result)
    
    # Clean up excessive whitespace
    result = re.sub(r'\n{3,}', '\n\n', result)
    result = re.sub(r'[ \t]+', ' ', result)
    
    return result.strip()


def sanitize_email_content(content: str) -> str:
    """
    Sanitize email content by removing markdown and cleaning up email-specific artifacts.
    
    This function:
    - Strips markdown formatting using strip_markdown()
    - Removes "Subject:" lines (both plain and bold)
    - Removes "**Subject:**" lines
    - Strips excessive whitespace
    - Returns clean content
    
    Args:
        content: The email content to sanitize
        
    Returns:
        Clean, sanitized email content
    """
    if not content:
        return ""
    
    # First strip markdown
    result = strip_markdown(content)
    
    # Remove Subject: lines (case insensitive, with optional markdown bold)
    # Matches: "Subject: something", "**Subject:** something", "Subject:** something"
    result = re.sub(r'^[\s]*\*?\*?Subject:\*?\*?\s*.*?$', '', result, flags=re.MULTILINE | re.IGNORECASE)
    
    # Clean up excessive whitespace again after removing lines
    result = re.sub(r'\n{3,}', '\n\n', result)
    result = re.sub(r'[ \t]+', ' ', result)
    
    return result.strip()
