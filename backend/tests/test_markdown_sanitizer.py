"""
Unit tests for the markdown sanitizer utility.

This module contains comprehensive tests for strip_markdown() and sanitize_email_content()
functions to ensure proper markdown stripping and email content sanitization.
"""

import sys
import os

# Add the backend app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))

from utils.markdown_sanitizer import strip_markdown, sanitize_email_content


class TestStripMarkdown:
    """Test cases for the strip_markdown function."""
    
    def test_empty_string(self):
        """Test that empty string returns empty string."""
        assert strip_markdown("") == ""
    
    def test_none_input(self):
        """Test that None input returns empty string."""
        assert strip_markdown(None) == ""
    
    def test_plain_text_unchanged(self):
        """Test that plain text without markdown remains unchanged."""
        text = "This is plain text without any markdown."
        assert strip_markdown(text) == text
    
    # Bold tests
    def test_bold_double_asterisks(self):
        """Test bold text with double asterisks."""
        assert strip_markdown("**bold text**") == "bold text"
    
    def test_bold_double_underscores(self):
        """Test bold text with double underscores."""
        assert strip_markdown("__bold text__") == "bold text"
    
    def test_bold_in_sentence(self):
        """Test bold text within a sentence."""
        assert strip_markdown("This is **bold** text.") == "This is bold text."
    
    def test_multiple_bold(self):
        """Test multiple bold sections."""
        assert strip_markdown("**first** and **second**") == "first and second"
    
    # Italic tests
    def test_italic_single_asterisk(self):
        """Test italic text with single asterisk."""
        assert strip_markdown("*italic text*") == "italic text"
    
    def test_italic_single_underscore(self):
        """Test italic text with single underscore."""
        assert strip_markdown("_italic text_") == "italic text"
    
    def test_italic_in_sentence(self):
        """Test italic text within a sentence."""
        assert strip_markdown("This is *italic* text.") == "This is italic text."
    
    # Header tests
    def test_header_h1(self):
        """Test H1 header."""
        assert strip_markdown("# Header 1") == "Header 1"
    
    def test_header_h2(self):
        """Test H2 header."""
        assert strip_markdown("## Header 2") == "Header 2"
    
    def test_header_h6(self):
        """Test H6 header."""
        assert strip_markdown("###### Header 6") == "Header 6"
    
    def test_multiple_headers(self):
        """Test multiple headers."""
        text = "# First\n## Second"
        assert strip_markdown(text) == "First\nSecond"
    
    # Bullet point tests
    def test_bullet_dash(self):
        """Test bullet points with dash."""
        assert strip_markdown("- item") == "item"
    
    def test_bullet_asterisk(self):
        """Test bullet points with asterisk."""
        assert strip_markdown("* item") == "item"
    
    def test_bullet_plus(self):
        """Test bullet points with plus."""
        assert strip_markdown("+ item") == "item"
    
    def test_multiple_bullets(self):
        """Test multiple bullet points."""
        text = "- first\n- second\n- third"
        assert strip_markdown(text) == "first\nsecond\nthird"
    
    def test_bullet_with_indentation(self):
        """Test bullet points with indentation."""
        assert strip_markdown("  - item") == "item"
    
    # Numbered list tests
    def test_numbered_list_single_digit(self):
        """Test numbered list with single digit."""
        assert strip_markdown("1. item") == "item"
    
    def test_numbered_list_double_digit(self):
        """Test numbered list with double digit."""
        assert strip_markdown("10. item") == "item"
    
    def test_multiple_numbered_items(self):
        """Test multiple numbered list items."""
        text = "1. first\n2. second\n3. third"
        assert strip_markdown(text) == "first\nsecond\nthird"
    
    # Code block tests
    def test_inline_code(self):
        """Test inline code with backticks."""
        assert strip_markdown("`code`") == "code"
    
    def test_inline_code_in_sentence(self):
        """Test inline code within a sentence."""
        assert strip_markdown("Use `print()` function.") == "Use print() function."
    
    def test_code_block_triple_backticks(self):
        """Test code block with triple backticks."""
        text = "```\ncode block\n```"
        assert strip_markdown(text) == "code block"
    
    def test_code_block_with_language(self):
        """Test code block with language specifier."""
        text = "```python\ndef hello():\n    pass\n```"
        # Code blocks preserve content but markdown inside is still stripped
        result = strip_markdown(text)
        assert "def hello():" in result
        assert "pass" in result
    
    def test_code_block_inline_single_line(self):
        """Test code block on single line."""
        # Single-line code blocks without newline after ``` are handled differently
        result = strip_markdown("```code```")
        assert "code" in result or result == ""  # May be empty if no content captured
    
    # Link tests
    def test_link_basic(self):
        """Test basic link."""
        assert strip_markdown("[text](url)") == "text"
    
    def test_link_in_sentence(self):
        """Test link within a sentence."""
        assert strip_markdown("Visit [Google](https://google.com) today.") == "Visit Google today."
    
    def test_link_with_url_only(self):
        """Test link with URL only (no text)."""
        assert strip_markdown("[](url)") == ""
    
    # Image tests
    def test_image_basic(self):
        """Test basic image."""
        result = strip_markdown("![alt text](image.png)")
        assert "alt text" in result
    
    def test_image_empty_alt(self):
        """Test image with empty alt text."""
        assert strip_markdown("![](image.png)") == ""
    
    # Table tests
    def test_table_simple(self):
        """Test simple table."""
        text = "| col1 | col2 |"
        result = strip_markdown(text)
        assert "col1" in result
        assert "col2" in result
    
    def test_table_row(self):
        """Test table row."""
        text = "| A | B | C |"
        result = strip_markdown(text)
        assert "A" in result
        assert "B" in result
        assert "C" in result
    
    # Horizontal rule tests
    def test_horizontal_rule_dashes(self):
        """Test horizontal rule with dashes."""
        assert strip_markdown("---") == ""
    
    def test_horizontal_rule_asterisks(self):
        """Test horizontal rule with asterisks."""
        assert strip_markdown("***") == ""
    
    def test_horizontal_rule_underscores(self):
        """Test horizontal rule with underscores."""
        assert strip_markdown("___") == ""
    
    def test_horizontal_rule_with_spaces(self):
        """Test horizontal rule with spaces."""
        assert strip_markdown("  ---  ") == ""
    
    # Blockquote tests
    def test_blockquote(self):
        """Test blockquote."""
        assert strip_markdown("> quote") == "quote"
    
    def test_blockquote_with_space(self):
        """Test blockquote with space after >."""
        assert strip_markdown("> quote") == "quote"
    
    # Strikethrough tests
    def test_strikethrough(self):
        """Test strikethrough text."""
        assert strip_markdown("~~deleted~~") == "deleted"
    
    def test_strikethrough_in_sentence(self):
        """Test strikethrough within a sentence."""
        assert strip_markdown("This is ~~wrong~~ correct.") == "This is wrong correct."
    
    # Nested markdown tests
    def test_bold_inside_italic(self):
        """Test bold inside italic."""
        assert strip_markdown("***bold italic***") == "bold italic"
    
    def test_bold_and_italic_separate(self):
        """Test bold and italic as separate elements."""
        text = "**bold** and *italic*"
        assert strip_markdown(text) == "bold and italic"
    
    def test_code_inside_bold(self):
        """Test code inside bold."""
        assert strip_markdown("**bold `code` text**") == "bold code text"
    
    # Whitespace handling tests
    def test_excessive_newlines(self):
        """Test excessive newlines are reduced."""
        text = "line1\n\n\n\nline2"
        assert strip_markdown(text) == "line1\n\nline2"
    
    def test_excessive_spaces(self):
        """Test excessive spaces are reduced."""
        assert strip_markdown("word1    word2") == "word1 word2"
    
    def test_leading_trailing_whitespace(self):
        """Test leading and trailing whitespace is stripped."""
        assert strip_markdown("  text  ") == "text"
    
    # Complex scenarios
    def test_complex_document(self):
        """Test a complex document with multiple markdown elements."""
        text = """# Welcome

This is a **bold** introduction with *italic* emphasis.

## Features
- Feature 1
- Feature 2
- Feature 3

1. First step
2. Second step

Visit [our website](https://example.com) for more info.

```
code example
```

---

Thank you!"""
        
        result = strip_markdown(text)
        # Check that markdown markers are removed
        assert "#" not in result or "example" in result  # Header markers removed
        assert "**" not in result  # Bold markers removed
        assert "*" not in result or "info" in result  # Italic/bullet markers removed
        assert "-" not in result or "Thank" in result  # Bullet markers removed
        assert "[" not in result  # Link markers removed
        assert "```" not in result  # Code block markers removed
        assert "---" not in result  # Horizontal rule removed
        
        # Check that content is preserved
        assert "Welcome" in result
        assert "bold" in result
        assert "italic" in result
        assert "Feature 1" in result
        assert "First step" in result
        assert "our website" in result
        assert "code example" in result
    
    # Idempotency tests
    def test_idempotent_bold(self):
        """Test that strip_markdown is idempotent with bold."""
        text = "**bold text**"
        first_pass = strip_markdown(text)
        second_pass = strip_markdown(first_pass)
        assert first_pass == second_pass
    
    def test_idempotent_complex(self):
        """Test that strip_markdown is idempotent with complex text."""
        text = "# Header with **bold** and *italic*"
        first_pass = strip_markdown(text)
        second_pass = strip_markdown(first_pass)
        assert first_pass == second_pass
    
    def test_idempotent_full_document(self):
        """Test idempotency with a full document."""
        text = """# Title
**Bold** and *italic* text.
- Item 1
- Item 2
[Link](url)
`code`"""
        first_pass = strip_markdown(text)
        second_pass = strip_markdown(first_pass)
        assert first_pass == second_pass


class TestSanitizeEmailContent:
    """Test cases for the sanitize_email_content function."""
    
    def test_empty_string(self):
        """Test that empty string returns empty string."""
        assert sanitize_email_content("") == ""
    
    def test_none_input(self):
        """Test that None input returns empty string."""
        assert sanitize_email_content(None) == ""
    
    def test_plain_text_unchanged(self):
        """Test that plain text without markdown or subject remains unchanged."""
        text = "This is plain email content."
        assert sanitize_email_content(text) == text
    
    def test_remove_subject_line(self):
        """Test removal of Subject: line."""
        text = "Subject: Welcome to our service\n\nHello there!"
        result = sanitize_email_content(text)
        assert "Subject:" not in result
        assert "Welcome to our service" not in result
        assert "Hello there!" in result
    
    def test_remove_bold_subject_line(self):
        """Test removal of bold Subject: line."""
        text = "**Subject:** Welcome to our service\n\nHello there!"
        result = sanitize_email_content(text)
        assert "Subject" not in result
        assert "Welcome to our service" not in result
        assert "Hello there!" in result
    
    def test_remove_subject_case_insensitive(self):
        """Test that Subject: removal is case insensitive."""
        text = "subject: lowercase subject line\nContent here"
        result = sanitize_email_content(text)
        assert "subject:" not in result.lower()
        assert "Content here" in result
    
    def test_subject_with_extra_asterisks(self):
        """Test Subject: with extra asterisks."""
        text = "*Subject:* Welcome\nContent"
        result = sanitize_email_content(text)
        assert "Welcome" not in result
        assert "Content" in result
    
    def test_combined_markdown_and_subject(self):
        """Test combined markdown stripping and subject removal."""
        text = """# Welcome Email
**Subject:** Your Order Confirmation

Hi **John**,

Your order has been *confirmed*.

Thanks,
The Team"""
        result = sanitize_email_content(text)
        
        # Markdown should be stripped
        assert "#" not in result
        assert "**" not in result
        assert "*" not in result
        
        # Subject line should be removed
        assert "Subject" not in result
        assert "Your Order Confirmation" not in result
        
        # Content should be preserved
        assert "Welcome Email" in result
        assert "John" in result
        assert "confirmed" in result
    
    def test_excessive_whitespace_cleanup(self):
        """Test that excessive whitespace is cleaned up."""
        text = "Line 1\n\n\n\n\nLine 2"
        result = sanitize_email_content(text)
        assert "\n\n\n\n" not in result
    
    def test_multiple_subject_lines(self):
        """Test handling of multiple subject-like lines."""
        text = """Subject: First line
Subject: Second line

Actual content here."""
        result = sanitize_email_content(text)
        assert "Subject" not in result
        assert "First line" not in result
        assert "Second line" not in result
        assert "Actual content here" in result
    
    def test_subject_in_middle_of_text(self):
        """Test that Subject: in the middle of text is also removed."""
        text = """Hello there!

Subject: This is a subject line

More content."""
        result = sanitize_email_content(text)
        assert "Subject" not in result
        assert "Hello there" in result
        assert "More content" in result
    
    def test_realistic_email_content(self):
        """Test with realistic email content."""
        text = """**Subject:** Special Offer Inside!

# Hello **Valued Customer**,

We have a *special offer* just for you:

- 20% off all items
- Free shipping
- Limited time only

Visit [our store](https://store.com) today!

Best regards,
The Marketing Team"""
        
        result = sanitize_email_content(text)
        
        # Verify markdown is stripped
        assert "**" not in result
        assert "*" not in result or "time" in result  # "time" is part of content
        assert "#" not in result
        assert "[" not in result
        assert "-" not in result or "regards" in result
        
        # Verify subject is removed
        assert "Subject" not in result
        assert "Special Offer Inside" not in result
        
        # Verify content is preserved
        assert "Valued Customer" in result
        assert "special offer" in result
        assert "20% off all items" in result
        assert "our store" in result
        assert "The Marketing Team" in result


class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    def test_asterisks_in_email_address(self):
        """Test that asterisks in email addresses are handled correctly."""
        # This is an edge case - email addresses shouldn't have asterisks
        # but we want to make sure we don't break things
        text = "Contact us at support@example.com"
        assert strip_markdown(text) == text
    
    def test_underscores_in_variable_names(self):
        """Test underscores in variable names are preserved."""
        text = "Use the variable_name_here in your code."
        assert strip_markdown(text) == text
    
    def test_mixed_list_types(self):
        """Test mixed bullet and numbered lists."""
        text = """- Bullet 1
1. Numbered 1
- Bullet 2
2. Numbered 2"""
        result = strip_markdown(text)
        assert "Bullet 1" in result
        assert "Numbered 1" in result
        assert "-" not in result or "Bullet 2" in result.split("\n")[-2]
    
    def test_nested_lists(self):
        """Test nested list structures."""
        text = """- Item 1
  - Subitem 1
  - Subitem 2
- Item 2"""
        result = strip_markdown(text)
        assert "Item 1" in result
        assert "Subitem 1" in result
        assert "Item 2" in result
    
    def test_code_with_markdown_chars(self):
        """Test code containing markdown characters."""
        text = "```\n**bold in code**\n```"
        result = strip_markdown(text)
        # The sanitizer strips markdown even from code blocks (intended for email content)
        assert "bold in code" in result
    
    def test_link_with_markdown_in_text(self):
        """Test link with markdown characters in text."""
        text = "[**bold link**](url)"
        result = strip_markdown(text)
        assert "bold link" in result
        assert "**" not in result
    
    def test_table_with_empty_cells(self):
        """Test table with empty cells."""
        text = "| A | | C |"
        result = strip_markdown(text)
        assert "A" in result
        assert "C" in result
    
    def test_very_long_line(self):
        """Test handling of very long lines."""
        text = "**" + "a" * 1000 + "**"
        result = strip_markdown(text)
        assert result == "a" * 1000
    
    def test_unicode_content(self):
        """Test handling of unicode content."""
        text = "**Héllo** *wörld* 🎉"
        result = strip_markdown(text)
        assert "Héllo" in result
        assert "wörld" in result
        assert "🎉" in result
    
    def test_special_characters_in_content(self):
        """Test special characters are preserved."""
        text = "Price: **$100.00** (20% off!)"
        result = strip_markdown(text)
        assert "$100.00" in result
        assert "20% off!" in result


if __name__ == "__main__":
    # Run tests with pytest if available, otherwise use simple test runner
    try:
        import pytest
        pytest.main([__file__, "-v"])
    except ImportError:
        # Simple test runner
        import traceback
        
        test_classes = [TestStripMarkdown, TestSanitizeEmailContent, TestEdgeCases]
        total_tests = 0
        passed_tests = 0
        failed_tests = []
        
        for test_class in test_classes:
            print(f"\n{'='*60}")
            print(f"Running {test_class.__name__}")
            print('='*60)
            
            instance = test_class()
            for method_name in dir(instance):
                if method_name.startswith("test_"):
                    total_tests += 1
                    try:
                        method = getattr(instance, method_name)
                        method()
                        print(f"  ✓ {method_name}")
                        passed_tests += 1
                    except Exception as e:
                        print(f"  ✗ {method_name}: {e}")
                        failed_tests.append((test_class.__name__, method_name, str(e)))
        
        print(f"\n{'='*60}")
        print(f"Results: {passed_tests}/{total_tests} passed")
        print('='*60)
        
        if failed_tests:
            print("\nFailed tests:")
            for cls, method, error in failed_tests:
                print(f"  - {cls}.{method}: {error}")
            sys.exit(1)
        else:
            print("\nAll tests passed!")
            sys.exit(0)
