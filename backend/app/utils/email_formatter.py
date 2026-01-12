"""
Email formatting utilities for converting plain text to clean, professional HTML emails.
"""

import re
from typing import Optional


def text_to_html(text: str, company_name: Optional[str] = None) -> str:
    """
    Convert plain text email to clean, properly formatted HTML with markdown-style rendering.
    
    Args:
        text: Plain text email content with markdown-like syntax
        company_name: Optional company name for branding
    
    Returns:
        HTML formatted email content with clean, professional styling
    """
    
    # Collapse multiple consecutive empty lines into single empty line
    text = re.sub(r'\n\s*\n\s*\n+', '\n\n', text)
    
    # Escape HTML entities in the text
    text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    
    # Split into lines for processing
    lines = text.split('\n')
    html_lines = []
    in_list = False
    list_type = None
    in_quote = False  # Track if we're inside a quoted message block
    paragraph_lines = []  # Buffer for accumulating regular text lines
    
    def flush_paragraph():
        """Helper to flush accumulated paragraph lines"""
        if paragraph_lines:
            content = ' '.join(paragraph_lines)
            content = format_inline_markdown(content)
            html_lines.append(f'<p style="margin: 10px 0; line-height: 1.6; color: #374151;">{content}</p>')
            paragraph_lines.clear()
    
    for line in lines:
        stripped = line.strip()
        
        # Empty lines create paragraph breaks
        if not stripped:
            if in_list:
                html_lines.append(f'</{list_type}>')
                in_list = False
                list_type = None
            flush_paragraph()
            # Only add single line break for paragraph separation
            if html_lines and not html_lines[-1].startswith('<p'):
                html_lines.append('<br>')
            continue
        
        # Headers (# Header, ## Subheader, etc.)
        header_match = re.match(r'^(#{1,6})\s+(.+)$', stripped)
        if header_match:
            if in_list:
                html_lines.append(f'</{list_type}>')
                in_list = False
                list_type = None
            flush_paragraph()
            level = len(header_match.group(1))
            content = header_match.group(2)
            font_size = 24 - (level * 2)  # Decreasing sizes for h1-h6
            html_lines.append(f'<h{level} style="margin: 20px 0 10px 0; color: #1f2937; font-size: {font_size}px; font-weight: 600;">{content}</h{level}>')
            continue
        
        # Bullet points (-, *, •)
        if re.match(r'^[-*•]\s+', stripped):
            flush_paragraph()
            content = re.sub(r'^[-*•]\s+', '', stripped)
            # Handle inline formatting
            content = format_inline_markdown(content)
            if not in_list or list_type != 'ul':
                if in_list:
                    html_lines.append(f'</{list_type}>')
                html_lines.append('<ul style="margin: 10px 0; padding-left: 24px; color: #374151;">')
                in_list = True
                list_type = 'ul'
            html_lines.append(f'  <li style="margin: 6px 0; line-height: 1.6;">{content}</li>')
            continue
        
        # Numbered lists (1., 2., etc.)
        if re.match(r'^\d+\.\s+', stripped):
            flush_paragraph()
            content = re.sub(r'^\d+\.\s+', '', stripped)
            # Handle inline formatting
            content = format_inline_markdown(content)
            if not in_list or list_type != 'ol':
                if in_list:
                    html_lines.append(f'</{list_type}>')
                html_lines.append('<ol style="margin: 10px 0; padding-left: 24px; color: #374151;">')
                in_list = True
                list_type = 'ol'
            html_lines.append(f'  <li style="margin: 6px 0; line-height: 1.6;">{content}</li>')
            continue
        
        # Close list if we were in one
        if in_list:
            html_lines.append(f'</{list_type}>')
            in_list = False
            list_type = None
        
        # Section headers (lines ending with :)
        if stripped.endswith(':') and len(stripped) < 100:
            flush_paragraph()
            html_lines.append(f'<p style="margin: 16px 0 8px 0; font-weight: 600; color: #1f2937; font-size: 15px;">{stripped}</p>')
            continue
        
        # Blockquotes (> text) - handle email quotes properly
        if stripped.startswith('>'):
            
            # Start quote block if not already in one
            if not in_quote:
                if in_list:
                    html_lines.append(f'</{list_type}>')
                    in_list = False
                    list_type = None
                html_lines.append('<div class="quoted-message" style="margin: 16px 0; padding: 16px; border-left: 4px solid #94a3b8; background-color: #f8fafc; border-radius: 4px;">')
                in_quote = True
            
            # Extract content after '>'
            content = stripped[1:].strip()
            if content:
                content = format_inline_markdown(content)
                html_lines.append(f'<p style="margin: 6px 0; color: #64748b; line-height: 1.6;">{content}</p>')
            continue
        elif in_quote:
            # Close quote block when we hit non-quoted content
            html_lines.append('</div>')
            in_quote = False
        
        # Code blocks (```language ... ```)
        if stripped.startswith('```'):
            flush_paragraph()
            content = format_inline_markdown(stripped)
            html_lines.append(f'<p style="margin: 10px 0; line-height: 1.6; color: #374151;">{content}</p>')
            continue
        
        # Regular text line - accumulate into paragraph buffer
        paragraph_lines.append(stripped)
    
    # Flush any remaining paragraph
    flush_paragraph()
    
    # Close any open lists
    if in_list:
        html_lines.append(f'</{list_type}>')
    
    # Close any open quoted message block
    if in_quote:
        html_lines.append('</div>')
    
    # Combine body content
    body_html = '\n'.join(html_lines)
    
    # Build clean, professional HTML email without automated indicators
    html_template = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; background-color: #ffffff; color: #1f2937;">
    <div style="max-width: 650px; margin: 0 auto; padding: 20px;">
        {body_html}
    </div>
</body>
</html>"""
    
    return html_template


def format_inline_markdown(text: str) -> str:
    """
    Apply inline markdown formatting (bold, italic, code, links).
    
    Args:
        text: Text with markdown syntax
    
    Returns:
        HTML formatted text
    """
    # Bold: **text** or __text__
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong style="font-weight: 600; color: #111827;">\1</strong>', text)
    text = re.sub(r'__(.+?)__', r'<strong style="font-weight: 600; color: #111827;">\1</strong>', text)
    
    # Italic: *text* or _text_
    text = re.sub(r'(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)', r'<em style="font-style: italic;">\1</em>', text)
    text = re.sub(r'(?<!_)_(?!_)(.+?)(?<!_)_(?!_)', r'<em style="font-style: italic;">\1</em>', text)
    
    # Inline code: `code`
    text = re.sub(r'`([^`]+)`', r'<code style="background-color: #f3f4f6; padding: 2px 6px; border-radius: 3px; font-family: monospace; font-size: 0.9em; color: #ef4444;">\1</code>', text)
    
    # Links: [text](url)
    text = re.sub(r'\[([^\]]+)\]\(([^\)]+)\)', r'<a href="\2" style="color: #3b82f6; text-decoration: none;">\1</a>', text)
    
    return text


def create_plain_text_fallback(html: str) -> str:
    """
    Create a plain text version of an HTML email as fallback.
    
    Args:
        html: HTML email content
    
    Returns:
        Plain text version
    """
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', html)
    
    # Decode HTML entities
    text = text.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')
    text = text.replace('&nbsp;', ' ')
    
    # Clean up extra whitespace
    text = re.sub(r'\n\s*\n\s*\n', '\n\n', text)
    text = text.strip()
    
    return text
