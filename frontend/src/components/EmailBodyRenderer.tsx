import React, { useMemo } from "react";
import DOMPurify from "dompurify";
import "./EmailBodyRenderer.css";

interface EmailBodyRendererProps {
  body: string;
  bodyHtml?: string;
  className?: string;
}

/**
 * Safely renders email body content, supporting both plain text and HTML formats.
 * Uses DOMPurify to sanitize HTML and prevent XSS attacks.
 */
const EmailBodyRenderer: React.FC<EmailBodyRendererProps> = ({
  body,
  bodyHtml,
  className = "",
}) => {
  // Sanitize HTML content
  const sanitizedHtml = useMemo(() => {
    if (!bodyHtml) return null;

    return DOMPurify.sanitize(bodyHtml, {
      ALLOWED_TAGS: [
        "p",
        "br",
        "strong",
        "b",
        "em",
        "i",
        "u",
        "a",
        "ul",
        "ol",
        "li",
        "blockquote",
        "table",
        "thead",
        "tbody",
        "tr",
        "td",
        "th",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "span",
        "div",
        "img",
        "hr",
        "pre",
        "code",
      ],
      ALLOWED_ATTR: [
        "href",
        "src",
        "alt",
        "title",
        "style",
        "class",
        "target",
        "rel",
        "colspan",
        "rowspan",
        "width",
        "height",
      ],
      ALLOWED_URI_REGEXP:
        /^(?:(?:(?:f|ht)tps?|mailto|tel|callto|cid|xmpp|data):|[^a-z]|[a-z+.\-]+(?:[^a-z+.\-:]|$))/i,
    });
  }, [bodyHtml]);

  // If no HTML content, render plain text only
  if (!bodyHtml) {
    return (
      <div
        className={`text-sm text-slate-700 whitespace-pre-wrap leading-relaxed font-sans ${className}`}
      >
        {body}
      </div>
    );
  }

  return (
    <div>
      {/* Email Content - Always show HTML if available */}
      {sanitizedHtml ? (
        <div
          className={`email-html-content ${className}`}
          dangerouslySetInnerHTML={{ __html: sanitizedHtml }}
        />
      ) : (
        <div
          className={`text-sm text-slate-700 whitespace-pre-wrap leading-relaxed font-sans ${className}`}
        >
          {body}
        </div>
      )}
    </div>
  );
};

export default EmailBodyRenderer;
