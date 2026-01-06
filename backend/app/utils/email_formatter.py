"""
Email formatting utilities for converting plain text to HTML emails.
"""

import re
from typing import Optional


def text_to_html(text: str, company_name: Optional[str] = None) -> str:
    """
    Convert plain text email to properly formatted HTML with professional styling.
    
    Args:
        text: Plain text email content
        company_name: Optional company name for branding
    
    Returns:
        HTML formatted email content
    """
    
    # Escape HTML entities in the text
    text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    
    # Split into lines for processing
    lines = text.split('\n')
    html_lines = []
    in_list = False
    
    for line in lines:
        stripped = line.strip()
        
        # Empty lines become breaks
        if not stripped:
            if in_list:
                html_lines.append('</ul>')
                in_list = False
            html_lines.append('<br>')
            continue
        
        # Detect bullet points or numbered lists
        if re.match(r'^[-*•]\s+', stripped):
            # Bullet point
            content = re.sub(r'^[-*•]\s+', '', stripped)
            if not in_list:
                html_lines.append('<ul style="margin: 10px 0; padding-left: 20px;">')
                in_list = True
            html_lines.append(f'  <li style="margin: 5px 0;">{content}</li>')
            continue
        
        elif re.match(r'^\d+\.\s+', stripped):
            # Numbered list
            content = re.sub(r'^\d+\.\s+', '', stripped)
            if not in_list:
                html_lines.append('<ol style="margin: 10px 0; padding-left: 20px;">')
                in_list = 'ol'
            html_lines.append(f'  <li style="margin: 5px 0;">{content}</li>')
            continue
        
        # Close list if we were in one
        if in_list:
            tag = 'ol' if in_list == 'ol' else 'ul'
            html_lines.append(f'</{tag}>')
            in_list = False
        
        # Detect headers (lines ending with :)
        if stripped.endswith(':') and len(stripped) < 100:
            html_lines.append(f'<p style="margin: 15px 0 5px 0; font-weight: 600; color: #2563eb;">{stripped}</p>')
            continue
        
        # Bold text handling (**text** or __text__)
        if '**' in stripped or '__' in stripped:
            stripped = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', stripped)
            stripped = re.sub(r'__(.*?)__', r'<strong>\1</strong>', stripped)
        
        # Regular paragraph
        html_lines.append(f'<p style="margin: 8px 0;">{stripped}</p>')
    
    # Close any open lists
    if in_list:
        tag = 'ol' if in_list == 'ol' else 'ul'
        html_lines.append(f'</{tag}>')
    
    # Combine body content
    body_html = '\n'.join(html_lines)
    
    # Build complete HTML email with professional styling
    company_display = company_name if company_name else "Logistics Team"
    
    html_template = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Email Response</title>
</head>
<body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; background-color: #f3f4f6;">
    <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: #f3f4f6; padding: 20px 0;">
        <tr>
            <td align="center">
                <table width="600" cellpadding="0" cellspacing="0" border="0" style="background-color: #ffffff; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); overflow: hidden;">
                    <!-- Header -->
                    <tr>
                        <td style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 30px; text-align: center;">
                            <h1 style="margin: 0; color: #ffffff; font-size: 24px; font-weight: 600;">{company_display}</h1>
                        </td>
                    </tr>
                    
                    <!-- Body -->
                    <tr>
                        <td style="padding: 40px 30px; color: #1f2937; font-size: 15px; line-height: 1.6;">
                            {body_html}
                        </td>
                    </tr>
                    
                    <!-- Footer -->
                    <tr>
                        <td style="background-color: #f9fafb; padding: 20px 30px; text-align: center; border-top: 1px solid #e5e7eb;">
                            <p style="margin: 0; color: #6b7280; font-size: 13px;">
                                This is an automated response from our shipment tracking system.<br>
                                Please reply to this email if you have any questions.
                            </p>
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>"""
    
    return html_template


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
