import React, { useMemo } from "react";
import DOMPurify from "dompurify";
import "./EmailBodyRenderer.css";

interface EmailBodyRendererProps {
  body: string;
  bodyHtml?: string;
  className?: string;
  emailId?: number;  // Email ID for resolving cid: inline image references
}

/**
 * Replace cid: references with API URLs for inline images
 */
function replaceCidWithApiUrls(html: string, emailId: number): string {
  // Pattern matches src="cid:content_id" or src='cid:content_id'
  return html.replace(
    /src=["']cid:([^"']+)["']/gi,
    `src="/api/v1/emails/${emailId}/inline/$1"`
  );
}

/**
 * Clean up Gmail-style quote wrapping where lines have > markers mid-line or at the end
 * Example: "> text > more text >" should be treated as a single quoted paragraph
 */
function cleanupGmailQuoteWrapping(text: string): string {
  const lines = text.split('\n');
  const cleaned: string[] = [];
  
  for (let i = 0; i < lines.length; i++) {
    let line = lines[i];
    const trimmed = line.trim();
    
    // Check if line starts with > (quoted line)
    if (trimmed.startsWith('>')) {
      // This is a quoted line, but it might have > scattered throughout due to Gmail wrapping
      // Remove the leading > first
      let quotedContent = trimmed.substring(1).trim();
      
      // Now remove all standalone > characters that are Gmail's wrap markers
      // These appear as " > " in the middle of text or " >" at the end
      // Use a more aggressive approach: replace any > that's surrounded by spaces or at end
      quotedContent = quotedContent.replace(/\s*>\s*/g, ' '); // " > " or " >" becomes single space
      quotedContent = quotedContent.trim();
      
      // Add back as properly formatted quote line
      cleaned.push('> ' + quotedContent);
    } else {
      // Not a quoted line, keep as-is
      cleaned.push(line);
    }
  }
  
  return cleaned.join('\n');
}

/**
 * Process markdown-style text into HTML
 */
function markdownToHtml(text: string): string {
  let html = text;
  
  // Pre-process Gmail-style quote wrapping where > appears mid-line or at line ends
  // Pattern: "> text > more text >" becomes proper quote lines
  html = cleanupGmailQuoteWrapping(html);
  
  // Escape HTML - but we need to preserve our quote markers temporarily
  // Replace > at start of lines (our quote markers) with a placeholder first
  const quotePlaceholder = '###QUOTE###';
  const lines = html.split('\n');
  const escapedLines = lines.map(line => {
    const trimmed = line.trim();
    if (trimmed.startsWith('> ')) {
      // This is our quote line, preserve the >
      return line.replace(/^(\s*)>\s/, `$1${quotePlaceholder} `);
    }
    return line;
  });
  html = escapedLines.join('\n');
  
  // Now escape HTML
  html = html.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  
  // Restore quote markers
  html = html.replace(new RegExp(quotePlaceholder, 'g'), '&gt;');
  
  // Headers (### Header, ## Header, # Header)
  html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>');
  html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>');
  html = html.replace(/^# (.+)$/gm, '<h1>$1</h1>');
  
  // Bold (**text** or __text__)
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/__(.+?)__/g, '<strong>$1</strong>');
  
  // Italic (*text* or _text_) - avoid matching ** or __
  html = html.replace(/(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)/g, '<em>$1</em>');
  html = html.replace(/(?<!_)_(?!_)(.+?)(?<!_)_(?!_)/g, '<em>$1</em>');
  
  // Inline code (`code`)
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  
  // Links [text](url)
  html = html.replace(/\[([^\]]+)\]\(([^\)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  
  // Bullet lists (- item, * item, • item)
  const htmlLines = html.split('\n');
  const processed: string[] = [];
  let inList = false;
  let listType = '';
  let inBlockquote = false;
  let blockquoteLines: string[] = [];
  
  for (const line of htmlLines) {
    const trimmed = line.trim();
    const rawLine = line; // Keep original for checking leading spaces
    
    // Handle blockquote blocks (multiple > lines) with nesting support
    // Also handle lines that start with > even if they have leading spaces
    const hasQuoteMarker = trimmed.startsWith('&gt;') || trimmed.startsWith('>') || 
                          rawLine.match(/^\s*>/);
    
    if (hasQuoteMarker) {
      // Count quote levels (>, >>, >>>, etc.)
      const quoteMatch = trimmed.match(/^(&gt;|>)+/);
      const quoteLevel = quoteMatch ? 
        (quoteMatch[0].length / (trimmed.startsWith('&gt;') ? 4 : 1)) : 1;
      
      // Remove quote markers from content
      let content = trimmed.replace(/^(&gt;|>)+\s*/, '');
      // Also remove trailing > if it exists (from line breaks in quoted text)
      content = content.replace(/\s*>$/, '');
      
      if (!inBlockquote) {
        if (inList) {
          processed.push(`</${listType}>`);
          inList = false;
        }
        inBlockquote = true;
      }
      
      // Even if content is empty, preserve the line break in the quote
      const nestedClass = quoteLevel > 1 ? ' nested-quote' : '';
      blockquoteLines.push(`<div class="quote-line${nestedClass}" data-level="${quoteLevel}">${content || '&nbsp;'}</div>`);
      
      continue;
    } else if (inBlockquote) {
      if (blockquoteLines.length > 0) {
        processed.push('<blockquote class="email-quote">');
        processed.push(blockquoteLines.join(''));
        processed.push('</blockquote>');
        blockquoteLines = [];
      }
      inBlockquote = false;
    }
    
    if (trimmed.match(/^[-*•]\s+/)) {
      const content = trimmed.replace(/^[-*•]\s+/, '');
      if (!inList || listType !== 'ul') {
        if (inList) processed.push(`</${listType}>`);
        processed.push('<ul>');
        inList = true;
        listType = 'ul';
      }
      processed.push(`<li>${content}</li>`);
    } else if (trimmed.match(/^\d+\.\s+/)) {
      const content = trimmed.replace(/^\d+\.\s+/, '');
      if (!inList || listType !== 'ol') {
        if (inList) processed.push(`</${listType}>`);
        processed.push('<ol>');
        inList = true;
        listType = 'ol';
      }
      processed.push(`<li>${content}</li>`);
    } else {
      if (inList) {
        processed.push(`</${listType}>`);
        inList = false;
        listType = '';
      }
      
      if (trimmed) {
        // Don't wrap if it's already HTML
        if (trimmed.startsWith('<')) {
          processed.push(trimmed);
        }
        // Detect reply indicators
        else if (trimmed.match(/^(wrote|wrote on|написал|escreveu|schrieb)/i)) {
          processed.push(`<div class="quote-header">💬 ${trimmed}</div>`);
        }
        // Check for section headers (lines ending with :)
        else if (trimmed.endsWith(':') && trimmed.length < 100 && !trimmed.includes('http')) {
          processed.push(`<p class="section-header">${trimmed}</p>`);
        } else {
          processed.push(`<p>${trimmed}</p>`);
        }
      } else {
        processed.push('<br>');
      }
    }
  }
  
  if (inList) {
    processed.push(`</${listType}>`);
  }
  if (inBlockquote && blockquoteLines.length > 0) {
    processed.push('<blockquote class="email-quote">');
    processed.push(blockquoteLines.join('<br>'));
    processed.push('</blockquote>');
  }
  
  return processed.join('\n');
}

/**
 * Detect and format forwarded messages with multiple pattern support
 */
function formatForwardedMessage(text: string): string {
  // Pattern 1: Standard forwarded message format
  const forwardedPattern1 = /---------- Forwarded message ---------\s*From:([^\n]+)\s*Date:([^\n]+)\s*Subject:([^\n]+)\s*To:([^\n]+)/gi;
  
  text = text.replace(forwardedPattern1, (_match, from, date, subject, to) => {
    return `<div class="forwarded-message">
      <div class="forwarded-header">📧 Forwarded Message</div>
      <div class="forwarded-meta">
        <div><strong>From:</strong> ${from.trim()}</div>
        <div><strong>Date:</strong> ${date.trim()}</div>
        <div><strong>Subject:</strong> ${subject.trim()}</div>
        <div><strong>To:</strong> ${to.trim()}</div>
      </div>
      <div class="forwarded-content">`;
  });
  
  // Pattern 2: "Begin forwarded message:" style
  text = text.replace(/Begin forwarded message:\s*$/gim, '<div class="forwarded-message"><div class="forwarded-header">📧 Forwarded Message</div><div class="forwarded-content">');
  
  // Pattern 3: "Forwarded message" with dashes
  text = text.replace(/----+\s*Forwarded message\s*----+/gi, '<div class="forwarded-message"><div class="forwarded-header">📧 Forwarded Message</div><div class="forwarded-content">');
  
  // Pattern 4: Gmail/Outlook style "From:" headers after forwarding
  text = text.replace(/^From:\s*(.+?)$/gim, (match, email) => {
    if (text.indexOf('Forwarded') > -1 || text.indexOf('forwarded') > -1) {
      return `<div class="forwarded-meta"><div><strong>From:</strong> ${email.trim()}</div>`;
    }
    return match;
  });
  
  return text;
}

/**
 * Format Gmail/Outlook email artifacts into beautiful, readable components
 * Instead of stripping them, we preserve context and style them properly
 */
function formatEmailArtifacts(text: string): string {
  // Mark forwarded messages for special formatting
  text = formatForwardedMessage(text);
  
  // FIRST: Clean up Gmail quote wrapping BEFORE any other processing
  text = cleanupGmailQuoteWrapping(text);
  
  // Pattern 1: "On ... wrote:" - Standard reply header
  // Also wrap any following > quoted lines into a blockquote
  text = text.replace(/On (.+?) wrote:\s*((?:^>.*$\n?)+)/gim, (_match, datePart, quotedLines) => {
    // Convert the quoted lines to blockquote
    const cleanedQuotes = quotedLines
      .split('\n')
      .filter((line: string) => line.trim())
      .map((line: string) => line.replace(/^>\s*/, '').trim())
      .join('<br>');
    
    return `<div class="quote-header">💬 On ${datePart} wrote:</div>\n<blockquote class="email-quote">${cleanedQuotes}</blockquote>`;
  });
  
  // Fallback: If "On ... wrote:" exists but no quoted lines immediately follow, just format the header
  text = text.replace(/On (.+?) wrote:/gi, '<div class="quote-header">💬 On $1 wrote:</div>');
  
  // Pattern 2: "From: ... Sent: ... To: ... Subject:" - Outlook style reply
  text = text.replace(/From:\s*([^\n]+)\s*Sent:\s*([^\n]+)\s*To:\s*([^\n]+)\s*Subject:\s*([^\n]+)/gi, 
    (_match, from, sent, to, subject) => {
      return `<div class="quote-header">💬 Reply Context</div>
        <div class="forwarded-meta">
          <div><strong>From:</strong> ${from.trim()}</div>
          <div><strong>Sent:</strong> ${sent.trim()}</div>
          <div><strong>To:</strong> ${to.trim()}</div>
          <div><strong>Subject:</strong> ${subject.trim()}</div>
        </div>`;
    });
  
  // Pattern 3: "--- On ... wrote:" with dashes
  text = text.replace(/---+\s*On (.+?) wrote:/gi, '<div class="quote-header">💬 On $1 wrote:</div>');
  
  // Pattern 4: "In reply to" markers
  text = text.replace(/In reply to:?\s*(.+?)$/gim, '<div class="quote-header">↩️ In reply to: $1</div>');
  
  // Format Gmail quote containers - keep them as styled blockquotes
  text = text.replace(/<div([^>]*)class="([^"]*\s)?gmail_quote(\s[^"]*)?"([^>]*)>/gi, 
    '<blockquote class="email-quote">');
  
  // Format Gmail attribution (who wrote what) - keep and style it
  text = text.replace(/<div([^>]*)class="([^"]*\s)?gmail_attr(\s[^"]*)?"([^>]*)>(.*?)<\/div>/gis, 
    '<div class="quote-header">$5</div>');
  
  // Format Gmail extra content - keep but simplify class
  text = text.replace(/<div([^>]*)class="([^"]*\s)?gmail_extra(\s[^"]*)?"([^>]*)>/gi, 
    '<div class="email-extra">');
  
  // Format Gmail signatures - keep and style them nicely
  text = text.replace(/<div([^>]*)class="([^"]*\s)?gmail_signature(\s[^"]*)?"([^>]*)>(.*?)<\/div>/gis, 
    '<div class="email-signature">$5</div>');
  
  // Format Gmail default styling
  text = text.replace(/<div([^>]*)class="([^"]*\s)?gmail_default(\s[^"]*)?"([^>]*)>/gi, 
    '<div>');
  
  // Format Mozilla/Thunderbird cite prefix
  text = text.replace(/<div([^>]*)class="([^"]*\s)?moz-cite-prefix(\s[^"]*)?"([^>]*)>(.*?)<\/div>/gis, 
    '<div class="quote-header">$5</div>');
  
  // Format Outlook reply/forward divs - preserve with styling
  text = text.replace(/<div([^>]*)id="divRplyFwdMsg"([^>]*)>/gi, 
    '<div class="reply-forward-block">');
  
  // Format Outlook reply split - convert to styled separator
  text = text.replace(/<hr([^>]*)id="replySplit"([^>]*)>/gi, 
    '<hr class="reply-separator">');
  
  // Format email signatures
  text = text.replace(/<div([^>]*)id="Signature"([^>]*)>(.*?)<\/div>/gis, 
    '<div class="email-signature">$3</div>');
  
  // Only remove truly empty spacer divs (no content)
  text = text.replace(/<div[^>]*class="[^"]*spacer[^"]*"[^>]*>\s*<\/div>/gis, '');
  text = text.replace(/<div[^>]*class="[^"]*reply[^"]*anchor[^"]*"[^>]*>\s*<\/div>/gis, '');
  text = text.replace(/<div[^>]*class="[^"]*message[^"]*spacer[^"]*"[^>]*>\s*<\/div>/gis, '');
  
  // Remove style tags that can cause formatting issues
  text = text.replace(/<style[^>]*>.*?<\/style>/gis, '');
  
  // Only remove overflow styles that cause scrollbars - preserve other inline styles
  text = text.replace(/overflow:\s*[^;"]+;?/gi, '');
  text = text.replace(/overflow-x:\s*[^;"]+;?/gi, '');
  text = text.replace(/overflow-y:\s*[^;"]+;?/gi, '');
  
  // Remove only excessively large fixed widths (>1000px) that break layouts
  text = text.replace(/width:\s*(\d{4,})px/gi, (match, num) => {
    return parseInt(num) > 1000 ? 'width: 100%' : match;
  });
  
  // Format common reply markers
  text = text.replace(/^\s*----*\s*Original Message\s*----*\s*$/gim, 
    '<div class="quote-header">📬 Original Message</div>');
  text = text.replace(/^\s*Replied to:\s*$/gim, '');
  text = text.replace(/^\s*In reply to:\s*$/gim, '');
  
  // Format signature separators beautifully
  text = text.replace(/^\s*--\s*$/gm, '<hr class="signature-separator">');
  text = text.replace(/_{20,}/g, '<hr class="signature-separator">');
  text = text.replace(/={20,}/g, '<hr>');
  
  // Format device signatures with icon
  text = text.replace(/Sent from my (iPhone|iPad|Android|Samsung|BlackBerry|Mobile Device)([^\n]*)/gi, 
    '<div class="device-signature">📱 Sent from $1</div>');
  
  text = text.replace(/Get Outlook for (iOS|Android|Mobile)([^\n]*)/gi, 
    '<div class="device-signature">📧 Get Outlook for $1</div>');
  
  // Clean up truly empty elements
  text = text.replace(/<div>\s*<\/div>/gi, '');
  text = text.replace(/<p>\s*<\/p>/gi, '');
  text = text.replace(/\n\s*\n\s*\n+/g, '\n\n');
  text = text.replace(/[ \t]+$/gm, '');
  
  return text.trim();
}

/**
 * Safely renders email body content, supporting both plain text and HTML formats.
 * Uses DOMPurify to sanitize HTML and prevent XSS attacks.
 * Converts markdown-style formatting to HTML for better display.
 */
const EmailBodyRenderer: React.FC<EmailBodyRendererProps> = ({
  body,
  bodyHtml,
  className = "",
  emailId,
}) => {
  // Process and sanitize content
  const processedHtml = useMemo(() => {
    // Configure DOMPurify to only remove problematic overflow styles
    DOMPurify.addHook('afterSanitizeAttributes', function (node) {
      // Only remove overflow properties that cause scrollbars
      if (node.hasAttribute('style')) {
        let style = node.getAttribute('style') || '';
        // Remove only overflow properties
        style = style.replace(/overflow[^:]*:[^;]+;?/gi, '');
        
        // Convert very large fixed widths to max-width for responsiveness
        style = style.replace(/width:\s*(\d{4,})px/gi, (match, num) => {
          return parseInt(num) > 1000 ? 'max-width: 100%' : match;
        });
        
        if (style.trim()) {
          node.setAttribute('style', style.trim());
        } else {
          node.removeAttribute('style');
        }
      }
    });
    
    // Priority 1: Use bodyHtml if available
    if (bodyHtml && bodyHtml.trim()) {
      // Format Gmail/Outlook artifacts into beautiful components
      const formatted = formatEmailArtifacts(bodyHtml);
      
      const result = DOMPurify.sanitize(formatted, {
        ALLOWED_TAGS: [
          "p", "br", "strong", "b", "em", "i", "u", "a", "ul", "ol", "li",
          "blockquote", "table", "thead", "tbody", "tr", "td", "th",
          "h1", "h2", "h3", "h4", "h5", "h6", "span", "div", "img", "hr",
          "pre", "code",
        ],
        ALLOWED_ATTR: [
          "href", "src", "alt", "title", "style", "class", "target", "rel",
          "colspan", "rowspan", "width", "height", "id", "align", "valign",
          "bgcolor", "cellpadding", "cellspacing", "border",
        ],
        ALLOWED_URI_REGEXP:
          /^(?:(?:(?:f|ht)tps?|mailto|tel|callto|cid|xmpp|data):|[^a-z]|[a-z+.-]+(?:[^a-z+.:-]|$))/i,
      });
      
      DOMPurify.removeHook('afterSanitizeAttributes');
      
      // Replace cid: references with API URLs if emailId is provided
      if (emailId) {
        return replaceCidWithApiUrls(result, emailId);
      }
      return result;
    }
    
    // Priority 2: Check if body contains HTML tags
    if (body && body.includes('<')) {
      // Format Gmail/Outlook artifacts into beautiful components
      const formatted = formatEmailArtifacts(body);
      
      const result = DOMPurify.sanitize(formatted, {
        ALLOWED_TAGS: [
          "p", "br", "strong", "b", "em", "i", "u", "a", "ul", "ol", "li",
          "blockquote", "table", "thead", "tbody", "tr", "td", "th",
          "h1", "h2", "h3", "h4", "h5", "h6", "span", "div", "img", "hr",
          "pre", "code",
        ],
        ALLOWED_ATTR: [
          "href", "src", "alt", "title", "style", "class", "target", "rel",
          "colspan", "rowspan", "width", "height", "id", "align", "valign",
          "bgcolor", "cellpadding", "cellspacing", "border",
        ],
        ALLOWED_URI_REGEXP:
          /^(?:(?:(?:f|ht)tps?|mailto|tel|callto|cid|xmpp|data):|[^a-z]|[a-z+.-]+(?:[^a-z+.:-]|$))/i,
      });
      
      DOMPurify.removeHook('afterSanitizeAttributes');
      
      // Replace cid: references with API URLs if emailId is provided
      if (emailId) {
        return replaceCidWithApiUrls(result, emailId);
      }
      return result;
    }
    
    // Priority 3: Plain text with markdown - process it
    if (body) {
      // Format email artifacts first
      const formatted = formatEmailArtifacts(body);
      
      // Convert markdown to HTML
      const htmlContent = markdownToHtml(formatted);
      
      // Sanitize the result
      const result = DOMPurify.sanitize(htmlContent, {
        ALLOWED_TAGS: [
          "p", "br", "strong", "b", "em", "i", "u", "a", "ul", "ol", "li",
          "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "code", "pre",
          "div", "span", "hr",
        ],
        ALLOWED_ATTR: ["href", "target", "rel", "class", "id"],
      });
      
      DOMPurify.removeHook('afterSanitizeAttributes');
      return result;
    }
    
    return null;
  }, [bodyHtml, body, emailId]);

  if (!processedHtml) {
    return <div>{body}</div>;
  }

  return (
    <div
      className={`email-html-content ${className}`}
      dangerouslySetInnerHTML={{ __html: processedHtml }}
    />
  );
};

export default EmailBodyRenderer;
