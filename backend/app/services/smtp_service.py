import imaplib
import smtplib
import email
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from email.utils import parsedate_to_datetime, make_msgid
from email.header import decode_header
from typing import List, Dict, Optional, Set
from datetime import datetime, timezone
import re
import time
import html2text
from app.config import settings


class SMTPService:
    """Service for interacting with email via SMTP/IMAP"""
    
    def __init__(self):
        # We DO NOT store credentials here. 
        # We read them dynamically from 'settings' to support hot-reloading.
        self.imap_connection = None
        self.smtp_connection = None
    
    def connect_imap(self) -> bool:
        """Connect to IMAP server to read emails"""
        # --- Safety Check ---
        if not settings.email_address or not settings.email_password:
            print("[SMTP SERVICE] Connect failed: Missing email credentials in settings.", flush=True)
            return False
            
        try:
            if settings.email_use_ssl:
                self.imap_connection = imaplib.IMAP4_SSL(settings.imap_server, settings.imap_port)
            else:
                self.imap_connection = imaplib.IMAP4(settings.imap_server, settings.imap_port)
            
            self.imap_connection.login(settings.email_address, settings.email_password)
            return True
            
        except Exception as e:
            print(f"IMAP connection error: {str(e)}")
            return False
    
    def connect_smtp(self) -> bool:
        """Connect to SMTP server to send emails"""
        # --- Safety Check ---
        if not settings.email_address or not settings.email_password:
            print("[SMTP SERVICE] Connect failed: Missing email credentials in settings.", flush=True)
            return False

        try:
            if settings.smtp_port == 465:
                self.smtp_connection = smtplib.SMTP_SSL(settings.smtp_server, settings.smtp_port)
            else:
                self.smtp_connection = smtplib.SMTP(settings.smtp_server, settings.smtp_port)
                self.smtp_connection.starttls()
            
            self.smtp_connection.login(settings.email_address, settings.email_password)
            return True
            
        except Exception as e:
            print(f"SMTP connection error: {str(e)}")
            return False
    
    def disconnect_imap(self):
        """Disconnect from IMAP server"""
        if self.imap_connection:
            try:
                self.imap_connection.close()
                self.imap_connection.logout()
            except:
                pass
            self.imap_connection = None
    
    def disconnect_smtp(self):
        """Disconnect from SMTP server"""
        if self.smtp_connection:
            try:
                self.smtp_connection.quit()
            except:
                pass
            self.smtp_connection = None
    
    def _decode_mime_header(self, header_value: str) -> str:
        """Decode MIME encoded email headers (e.g., subjects with UTF-8 encoding)"""
        if not header_value:
            return ''
        
        decoded_parts = []
        for part, encoding in decode_header(header_value):
            if isinstance(part, bytes):
                # Decode bytes to string using the specified encoding or utf-8 as fallback
                decoded_parts.append(part.decode(encoding or 'utf-8', errors='ignore'))
            else:
                decoded_parts.append(part)
        
        return ''.join(decoded_parts)
    
    def get_unread_messages(self, max_results: int = 10, folder: str = "INBOX", db = None) -> List[Dict]:
        """
        Get unread messages from email account via IMAP
        
        Args:
            max_results: Maximum number of messages to retrieve
            folder: Email folder to check (default: INBOX)
            db: Optional database session for thread detection
            
        Returns:
            List of message dictionaries
        """
        if not self.imap_connection:
            if not self.connect_imap():
                return []
        
        try:
            self.imap_connection.select(folder)
            status, messages = self.imap_connection.search(None, 'UNSEEN')
            
            if status != 'OK':
                return []
            
            message_ids = messages[0].split()
            # Fetch oldest first or newest first? Usually newest is better for processing.
            # Here we take the last 'max_results'
            message_ids = message_ids[-max_results:] if len(message_ids) > max_results else message_ids
            
            result = []
            
            for msg_id in message_ids:
                status, msg_data = self.imap_connection.fetch(msg_id, '(RFC822)')
                
                if status != 'OK':
                    continue
                
                email_message = email.message_from_bytes(msg_data[0][1])
                # We decode msg_id for the parser, but keep raw bytes for IMAP operations if needed
                message_dict = self._parse_email_message(email_message, msg_id.decode(), db)
                result.append(message_dict)
            
            return result
            
        except Exception as e:
            print(f"Error fetching unread messages: {str(e)}")
            return []
        finally:
            self.disconnect_imap()
    
    def _extract_forwarded_message_ids(self, body: str) -> Set[str]:
        """
        Extract message IDs from forwarded email content.
        Looks for Message-ID patterns in the email body.
        """
        message_ids = set()
        
        # Pattern to match email Message-IDs in forwarded content
        # Message-IDs typically look like: <some-unique-id@domain.com>
        patterns = [
            r'<[a-zA-Z0-9\-_.]+@[a-zA-Z0-9\-_.]+>',  # Standard format
            r'Message-ID:\s*(<[^>]+>)',  # Explicit Message-ID header
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, body, re.IGNORECASE)
            for match in matches:
                # Clean up the match
                msg_id = match.strip('<>') if not match.startswith('<') else match
                if '@' in msg_id and len(msg_id) > 10:  # Basic validation
                    message_ids.add(msg_id if msg_id.startswith('<') else f'<{msg_id}>')
        
        return message_ids
    
    def _is_shipping_related(self, subject: str, body: str) -> bool:
        """
        Determine if email content is shipping/logistics related
        by analyzing keywords and patterns.
        """
        # Combine subject and body for analysis
        content = f"{subject} {body}".lower()
        
        # Freight forwarding and customs clearance keywords
        shipping_keywords = [
            'shipment', 'shipping', 'freight', 'cargo', 'delivery',
            'pickup', 'transport', 'logistics', 'container', 'package',
            'sender', 'recipient', 'tracking', 'courier', 'dispatch',
            'quotation', 'rate', 'customs clearance', 'customs', 'door to door',
            'reefer', 'temperature controlled', 'cntr', 'fcl', 'lcl',
            'air freight', 'sea freight', 'ocean freight', 'warehouse', 'forwarding',
            'bill of lading', 'awb', 'bol', 'airway bill', 'consignment', 'pallet',
            'shipper', 'consignee', 'incoterm', 'fob', 'cif', 'exw', 'ddp',
            'pol', 'pod', 'hs code', 'tariff', 'import', 'export',
            'bonded', 'duties', 'broker', 'clearance agent'
        ]
        
        # Check if content contains shipping keywords
        matches = sum(1 for keyword in shipping_keywords if keyword in content)
        
        # If 2 or more shipping keywords found, consider it shipping-related
        if matches >= 2:
            print(f"[SHIPPING DETECTION] Found {matches} shipping keywords in content", flush=True)
            return True
        
        return False
    
    def _extract_thread_id(self, email_message, body: str, db = None) -> str:
        """
        Extract thread ID from email headers and body content.
        For forwarded emails, also extracts original message IDs from body.
        
        Args:
            email_message: Email message object
            body: Plain text body of the email
            db: Optional database session for bot response lookup
        """
        message_id = email_message.get('Message-ID', '').strip()
        in_reply_to = email_message.get('In-Reply-To', '').strip()
        references = email_message.get('References', '').strip()
        subject = email_message.get('Subject', '').lower()
        
        # Check if this is a forwarded email
        is_forwarded = subject.startswith('fwd:') or subject.startswith('fw:')
        
        print(f"[THREAD DETECTION] Is Forwarded: {is_forwarded}", flush=True)
        
        # For forwarded emails, try to extract original message IDs from body
        if is_forwarded:
            forwarded_ids = self._extract_forwarded_message_ids(body)
            if forwarded_ids:
                # Use the first extracted ID as the thread root
                thread_id = list(forwarded_ids)[0]
                print(f"[THREAD DETECTION] Extracted forwarded thread_id from body: {thread_id}", flush=True)
                print(f"[THREAD DETECTION] All forwarded IDs found: {forwarded_ids}", flush=True)
                return thread_id
        
        # Check if this is a reply to one of our automated responses
        # If so, find the original thread from the EmailResponse table
        all_refs = []
        if in_reply_to:
            all_refs.append(in_reply_to.strip())
        if references:
            all_refs.extend([ref.strip() for ref in references.strip().split()])
        
        if all_refs and db:
            from app.models.models import EmailResponse as DbEmailResponse, Email
            
            # Check each referenced Message-ID to see if it's one of our bot replies
            for ref_msg_id in all_refs:
                # Query to find if this Message-ID is from our bot's response
                bot_response = db.query(DbEmailResponse).filter(
                    DbEmailResponse.response_message_id == ref_msg_id
                ).first()
                
                if bot_response:
                    # Found it! Get the original email's thread_id
                    original_email = db.query(Email).filter(
                        Email.id == bot_response.email_id
                    ).first()
                    
                    if original_email:
                        thread_id = original_email.thread_id
                        print(f"[THREAD DETECTION] Reply to bot message {ref_msg_id}, using original thread: {thread_id}", flush=True)
                        return thread_id
        
        # Standard threading logic
        if references:
            ref_list = references.strip().split()
            if ref_list:
                thread_id = ref_list[0].strip()
                print(f"[THREAD DETECTION] Using first Reference as thread_id: {thread_id}", flush=True)
                return thread_id
        
        if in_reply_to:
            thread_id = in_reply_to.strip()
            print(f"[THREAD DETECTION] Using In-Reply-To as thread_id: {thread_id}", flush=True)
            return thread_id
        
        # New thread
        thread_id = message_id
        print(f"[THREAD DETECTION] New thread, using Message-ID as thread_id: {thread_id}", flush=True)
        return thread_id
    
    def _parse_email_message(self, email_message, message_id: str, db = None) -> Dict:
        """Parse email message to standard format with enhanced thread detection"""
        
        # Get sender info
        sender = email_message.get('From', '')
        sender_name = ''
        sender_email = sender
        
        match = re.match(r'(.+?)\s*<(.+?)>', sender)
        if match:
            sender_name = self._decode_mime_header(match.group(1).strip('"'))
            sender_email = match.group(2)
        
        # Get date and convert to UTC to ensure consistent timestamps
        date_str = email_message.get('Date', '')
        try:
            received_at = parsedate_to_datetime(date_str)
            # Convert to UTC if timezone-aware, otherwise assume UTC
            if received_at.tzinfo is not None:
                received_at = received_at.astimezone(timezone.utc).replace(tzinfo=None)
            # If no timezone info, assume it's already local/UTC (naive datetime)
        except Exception as e:
            print(f"[SMTP SERVICE] Failed to parse date '{date_str}': {e}", flush=True)
            received_at = datetime.utcnow()
        
        # Get subject and decode MIME encoding
        subject = self._decode_mime_header(email_message.get('Subject', ''))
        
        # Get body (both plain and HTML)
        body_data = self._get_email_body(email_message)
        body_plain = body_data['plain']
        body_html = body_data['html']
        
        # Extract thread ID with body content analysis for forwarded emails
        thread_id = self._extract_thread_id(email_message, body_plain, db)
        
        # Extract all related message IDs for tracking
        related_message_ids = self._extract_forwarded_message_ids(body_plain)
        
        # Determine if this is shipping-related based on content
        is_shipping_related = self._is_shipping_related(subject, body_plain)
        
        print(f"[EMAIL PARSE] Subject: {subject}", flush=True)
        print(f"[EMAIL PARSE] Message-ID: {email_message.get('Message-ID', '')}", flush=True)
        print(f"[EMAIL PARSE] Thread-ID: {thread_id}", flush=True)
        print(f"[EMAIL PARSE] In-Reply-To: {email_message.get('In-Reply-To', '')}", flush=True)
        print(f"[EMAIL PARSE] References: {email_message.get('References', '')}", flush=True)
        print(f"[EMAIL PARSE] Related Message IDs: {related_message_ids}", flush=True)
        print(f"[EMAIL PARSE] Is Shipping Related: {is_shipping_related}", flush=True)
        
        # Log attachments and inline images separately
        if body_data.get('attachments'):
            print(f"[EMAIL PARSE] Proper attachments (for AI): {len(body_data['attachments'])} file(s)", flush=True)
        if body_data.get('inline_images'):
            print(f"[EMAIL PARSE] Inline CID images (for HTML only): {len(body_data['inline_images'])} file(s)", flush=True)
        
        return {
            'id': message_id,
            'thread_id': thread_id,
            'sender_email': sender_email,
            'sender_name': sender_name,
            'subject': subject,
            'body': body_plain,
            'body_html': body_html,
            'internal_date': received_at,
            'raw': None,
            'related_message_ids': list(related_message_ids),  # All message IDs found in content
            'is_shipping_related': is_shipping_related,  # Content-based shipping detection
            'is_forwarded': subject.lower().startswith(('fwd:', 'fw:')),
            'is_reply': subject.lower().startswith('re:'),
            'attachments': body_data.get('attachments', []),  # Only proper attachments for AI
            'inline_images': body_data.get('inline_images', [])  # CID images for HTML rendering
        }

    
    def _get_email_body(self, email_message) -> Dict[str, str]:
        """Extract email body from message - returns both plain text and HTML
        
        Properly distinguishes between:
        - Inline CID images (logos, signatures, embedded graphics) - for HTML rendering only
        - Proper attachments (documents, scans) - for OCR/AI processing
        """
        
        body_plain = ''
        body_html = ''
        attachments = []       # Only proper attachments for AI processing
        inline_images = []     # CID images for HTML rendering (not sent to AI)
        
        if email_message.is_multipart():
            # First pass: Extract HTML body to check for CID references
            for part in email_message.walk():
                content_type = part.get_content_type()
                if content_type == 'text/html' and not body_html:
                    try:
                        body_html = part.get_payload(decode=True).decode('utf-8', errors='ignore')
                    except:
                        pass
            
            # Second pass: Process all parts with proper classification
            for part in email_message.walk():
                content_type = part.get_content_type()
                content_disposition = str(part.get('Content-Disposition', ''))
                
                # Skip multipart containers
                if content_type.startswith('multipart/'):
                    continue
                
                # Extract plain text body
                if content_type == 'text/plain' and not body_plain:
                    try:
                        body_plain = part.get_payload(decode=True).decode('utf-8', errors='ignore')
                    except:
                        pass
                    continue
                
                # Skip HTML (already extracted in first pass)
                if content_type == 'text/html':
                    continue
                
                # Get filename and Content-ID for classification
                filename = part.get_filename()
                content_id = part.get('Content-ID', '')
                
                # Clean Content-ID by removing angle brackets
                if content_id:
                    content_id = content_id.strip('<>')
                
                # If no filename but it's an image, generate one
                if not filename and content_type.startswith('image/'):
                    ext = content_type.split('/')[-1]
                    filename = f"image.{ext}"
                
                if not filename:
                    continue
                
                # Get payload data
                try:
                    payload = part.get_payload(decode=True)
                    if not payload:
                        continue
                    size = len(payload)
                except Exception as e:
                    print(f"[SMTP] Error getting payload for {filename}: {e}", flush=True)
                    continue
                
                # ========================================
                # MIME PART CLASSIFICATION LOGIC
                # ========================================
                
                # Check if this is an inline CID image
                # (logos, signatures, embedded graphics that should NOT go to AI)
                is_inline_cid = self._is_inline_cid_image(part, body_html, content_id)
                
                if is_inline_cid:
                    # Store inline image for HTML rendering (cid: URL resolution)
                    # but do NOT send to AI/OCR processing
                    inline_images.append({
                        'filename': filename,
                        'content_type': content_type,
                        'data': payload,
                        'size': size,
                        'content_id': content_id,
                        'is_inline': True
                    })
                    print(f"[SMTP] Inline CID image (skipped for AI): {filename} (CID: {content_id}, {size} bytes)", flush=True)
                    continue
                
                # Check if this is a proper attachment for AI processing
                is_proper = self._is_proper_attachment(part, content_type, filename, size, content_id, content_disposition)
                
                if is_proper:
                    attachments.append({
                        'filename': filename,
                        'content_type': content_type,
                        'data': payload,
                        'size': size,
                        'content_id': '',  # Proper attachments shouldn't have CID
                        'is_inline': False
                    })
                    print(f"[SMTP] Proper attachment (for AI): {filename} ({content_type}, {size} bytes)", flush=True)
                else:
                    # Neither inline CID nor proper attachment - skip silently
                    # (e.g., small images without CID that don't meet document criteria)
                    print(f"[SMTP] Skipped ambiguous part: {filename} ({content_type}, {size} bytes)", flush=True)
        else:
            # Non-multipart message
            content = email_message.get_payload(decode=True).decode('utf-8', errors='ignore')
            if '<html' in content.lower() or '<body' in content.lower():
                body_html = content
            else:
                body_plain = content
        
        # If we only have HTML, convert it to plain text as fallback
        if body_html and not body_plain:
            h = html2text.HTML2Text()
            h.ignore_links = False
            h.ignore_images = False
            body_plain = h.handle(body_html)
        
        return {
            'plain': body_plain,
            'html': body_html,
            'attachments': attachments,         # Only proper attachments for AI/OCR
            'inline_images': inline_images      # CID images for HTML rendering
        }
    
    def _is_inline_cid_image(self, part, html_body: str, content_id: str) -> bool:
        """
        Determine if a MIME part is an inline CID image (logo, signature, etc.)
        that should NOT be sent to OCR/AI processing.
        
        An image is considered inline/CID if ANY of:
        1. Has Content-ID header (used for cid: references in HTML)
        2. Has Content-Disposition: inline
        3. Is referenced in HTML body via cid: URL
        
        These are typically:
        - Email signatures with logos
        - Company branding images
        - Decorative dividers
        - Social media icons
        - Microsoft Word/Outlook embedded images
        """
        content_type = part.get_content_type()
        disposition = str(part.get('Content-Disposition', '')).lower()
        
        # Only applies to images
        if not content_type.startswith('image/'):
            return False
        
        # Check 1: Has Content-ID (strong indicator of inline embedding)
        has_cid = bool(content_id)
        
        # Check 2: Content-Disposition is 'inline'
        is_inline_disposition = 'inline' in disposition
        
        # Check 3: Referenced in HTML via cid: URL
        cid_referenced = False
        if content_id and html_body:
            cid_referenced = f'cid:{content_id}' in html_body
        
        return has_cid or is_inline_disposition or cid_referenced
    
    def _is_proper_attachment(self, part, content_type: str, filename: str, 
                               size: int, content_id: str, disposition: str) -> bool:
        """
        Determine if a MIME part is a proper attachment for OCR/AI processing.
        
        A proper attachment must satisfy:
        1. Be a document type (PDF, Word, Excel, CSV, ZIP, RAR) - always included
        2. OR be an image that:
           - Has Content-Disposition: attachment (not inline)
           - Has NO Content-ID (not embedded in HTML)
           - Is large enough to be a document scan (>50KB threshold)
        
        This ensures we process:
        - PDF documents, spreadsheets, text files
        - Scanned documents (large images)
        - Real photo attachments
        
        But NOT:
        - Logos and signatures (small, inline)
        - Email template graphics
        - Social media icons
        """
        # Document types are ALWAYS proper attachments
        document_extensions = {'pdf', 'doc', 'docx', 'xls', 'xlsx', 'csv', 'zip', 'rar', 'txt', 'rtf'}
        document_mimetypes = {
            'application/pdf',
            'application/msword',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'application/vnd.ms-excel',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'text/csv',
            'application/zip',
            'application/x-zip-compressed',
            'application/x-rar-compressed',
            'application/vnd.rar',
            'text/plain',
            'application/rtf'
        }
        
        ext = filename.lower().split('.')[-1] if '.' in filename else ''
        is_document = ext in document_extensions or content_type in document_mimetypes
        
        if is_document:
            return True
        
        # For images: apply strict criteria
        if content_type.startswith('image/'):
            # Must have explicit attachment disposition
            is_attachment_disposition = 'attachment' in disposition.lower()
            
            # Must NOT have CID (that makes it inline)
            has_no_cid = not content_id
            
            # Size threshold: >50KB suggests document scan, not logo
            # Logos/signatures are typically <20KB
            MIN_SCAN_SIZE = 50 * 1024  # 50KB
            is_large_enough = size > MIN_SCAN_SIZE
            
            # All three conditions must be met for images
            if is_attachment_disposition and has_no_cid and is_large_enough:
                return True
            
            # Special case: Large images (>200KB) are likely scans even without explicit disposition
            LIKELY_SCAN_SIZE = 200 * 1024  # 200KB
            if has_no_cid and size > LIKELY_SCAN_SIZE:
                return True
        
        return False

    
    def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        html: bool = False,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None
    ) -> bool:
        """Send an email via SMTP and save to Sent folder"""
        if not self.smtp_connection:
            if not self.connect_smtp():
                return False
        
        try:
            message = MIMEMultipart('alternative')
            message['From'] = settings.email_address  # Use dynamic setting
            message['To'] = to_email
            message['Subject'] = subject
            message['Date'] = email.utils.formatdate(localtime=True)
            
            # Generate a unique Message-ID for tracking
            domain = settings.email_address.split('@')[1] if settings.email_address and '@' in settings.email_address else 'localhost'
            message_id = make_msgid(domain=domain)
            message['Message-ID'] = message_id
            
            if cc:
                message['Cc'] = ', '.join(cc)
            if bcc:
                message['Bcc'] = ', '.join(bcc)
            
            if html:
                part = MIMEText(body, 'html')
            else:
                part = MIMEText(body, 'plain')
            
            message.attach(part)
            
            recipients = [to_email]
            if cc:
                recipients.extend(cc)
            if bcc:
                recipients.extend(bcc)
            
            self.smtp_connection.sendmail(settings.email_address, recipients, message.as_string())
            print(f"[SMTP] Email sent to {to_email} with Message-ID: {message_id}", flush=True)
            
            # Save to Sent folder via IMAP
            self.save_to_sent_folder(message)
            
            return True
            
        except Exception as e:
            print(f"Error sending email: {str(e)}")
            return False
        finally:
            self.disconnect_smtp()
    
    def save_to_sent_folder(self, message: MIMEMultipart, folder: str = "Sent") -> bool:
        """Save a sent message to the Sent folder via IMAP"""
        try:
            # Detect if this is a Hostinger server
            is_hostinger = 'hostinger' in settings.imap_server.lower() if settings.imap_server else False
            
            # Try common Sent folder names (various email providers)
            # IMPORTANT: Order matters - most likely first
            sent_folder_names = [
                "INBOX.Sent",        # Hostinger and many cPanel/IMAP servers
                "[Gmail]/Sent Mail", # Gmail
                "Sent",              # Generic IMAP
                "Sent Items",        # Outlook
                "Sent Messages",     # Some providers
                "INBOX/Sent",        # Alternative format
            ]
            
            # Connect to IMAP if not already connected
            if not self.imap_connection:
                if not self.connect_imap():
                    print("[IMAP] Failed to connect for saving to Sent folder", flush=True)
                    return False
            
            # First, list all folders to find the exact Sent folder name
            detected_sent_folders = []
            try:
                status, folders = self.imap_connection.list()
                if status == 'OK':
                    print(f"[IMAP DEBUG] Listing all available folders to find Sent folder...", flush=True)
                    # Parse folder list and look for Sent folder
                    for folder_info in folders:
                        if isinstance(folder_info, bytes):
                            folder_info = folder_info.decode('utf-8', errors='ignore')
                        folder_str = str(folder_info)
                        print(f"[IMAP DEBUG] Found folder: {folder_str}", flush=True)
                        
                        # Check if this looks like a Sent folder
                        if 'sent' in folder_str.lower():
                            # Extract the folder name from the LIST response
                            # Format is usually: (\\Flags) "delimiter" "folder_name"
                            parts = folder_str.split('"')
                            if len(parts) >= 3:
                                potential_sent_folder = parts[-2].strip()  # Get the folder name
                                
                                # Skip invalid folder names like "." or ".."
                                if potential_sent_folder and potential_sent_folder not in ['.', '..']:
                                    # For Hostinger, ensure INBOX prefix
                                    if is_hostinger and not potential_sent_folder.startswith('INBOX'):
                                        potential_sent_folder = f"INBOX.{potential_sent_folder}"
                                    
                                    if potential_sent_folder not in sent_folder_names:
                                        detected_sent_folders.append(potential_sent_folder)
                                        print(f"[IMAP DEBUG] Detected Sent folder: {potential_sent_folder}", flush=True)
                    
                    # Add detected folders to the front of the list
                    sent_folder_names = detected_sent_folders + sent_folder_names
            except Exception as e:
                print(f"[IMAP DEBUG] Could not list folders: {e}", flush=True)
            
            # Try to append to each folder name until one works
            for folder_name in sent_folder_names:
                try:
                    print(f"[IMAP DEBUG] Attempting to save to folder: {folder_name}", flush=True)
                    
                    # Try without quotes first (most servers prefer this)
                    try:
                        status, response = self.imap_connection.append(
                            folder_name,
                            None,  # No flags
                            None,  # Let server set timestamp
                            message.as_bytes()
                        )
                        
                        if status == 'OK':
                            print(f"[IMAP] ✓ Successfully saved message to '{folder_name}'", flush=True)
                            return True
                        else:
                            print(f"[IMAP] Failed to append to '{folder_name}': {status} - {response}", flush=True)
                    except Exception as e:
                        # If unquoted failed, try with quotes (for folders with special chars)
                        if '[' in folder_name or ' ' in folder_name:
                            quoted_folder = f'"{folder_name}"'
                            print(f"[IMAP DEBUG] Retrying with quoted name: {quoted_folder}", flush=True)
                            
                            status, response = self.imap_connection.append(
                                quoted_folder,
                                None,
                                None,
                                message.as_bytes()
                            )
                            
                            if status == 'OK':
                                print(f"[IMAP] ✓ Successfully saved message to {quoted_folder}", flush=True)
                                return True
                            else:
                                print(f"[IMAP] Failed with quoted name: {status}", flush=True)
                        else:
                            raise e
                        
                except Exception as e:
                    # This folder doesn't work, try next one
                    print(f"[IMAP] Folder '{folder_name}' not accessible: {e}", flush=True)
                    continue
            
            # If we get here, none of the folders worked
            print(f"[IMAP] ✗ Could not save to any Sent folder. Tried: {sent_folder_names}", flush=True)
            print("[IMAP] Email was sent successfully but not saved to Sent folder.", flush=True)
            print("[IMAP] Check your email provider's IMAP settings and folder names.", flush=True)
            
            # List all available folders for debugging
            try:
                status, folders = self.imap_connection.list()
                if status == 'OK':
                    print(f"[IMAP] All available folders on server:", flush=True)
                    for folder in folders:
                        if isinstance(folder, bytes):
                            folder = folder.decode('utf-8', errors='ignore')
                        print(f"  - {folder}", flush=True)
            except:
                pass
            
            return False
                
        except Exception as e:
            print(f"[IMAP] Error saving to Sent folder: {str(e)}", flush=True)
            import traceback
            traceback.print_exc()
            return False
        finally:
            self.disconnect_imap()
    
    def send_reply(
        self,
        to_email: str,
        subject: str,
        body: str,
        html: bool = False,
        plain_text: Optional[str] = None,
        in_reply_to: Optional[str] = None,
        references: Optional[str] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None
    ) -> Optional[str]:
        """Send a reply email with proper threading and save to Sent folder
        
        Args:
            to_email: Recipient email address
            subject: Email subject
            body: Email body (HTML if html=True, otherwise plain text)
            html: If True, body is HTML and plain_text should be provided for fallback
            plain_text: Plain text version for email clients that don't support HTML
            in_reply_to: Message-ID this is replying to
            references: Thread references
        """
        if not self.smtp_connection:
            if not self.connect_smtp():
                return None
        
        try:
            if not subject.startswith('Re: '):
                subject = f'Re: {subject}'
            
            message = MIMEMultipart('alternative')
            message['From'] = settings.email_address # Use dynamic setting
            message['To'] = to_email
            message['Subject'] = subject
            
            # Add CC and BCC if provided
            if cc:
                message['Cc'] = ', '.join(cc)
            if bcc:
                message['Bcc'] = ', '.join(bcc)
            
            # Ensure domain exists for message ID
            domain = settings.email_address.split('@')[1] if settings.email_address and '@' in settings.email_address else 'localhost'
            message_id = make_msgid(domain=domain)
            message['Message-ID'] = message_id
            message['Date'] = email.utils.formatdate(localtime=True)
            
            # Set threading headers for proper email conversation threading
            if in_reply_to:
                message['In-Reply-To'] = in_reply_to
                # Build References header to maintain thread continuity
                if references:
                    # If references already contains multiple message IDs, append the in_reply_to
                    if in_reply_to not in references:
                        message['References'] = f"{references} {in_reply_to}"
                    else:
                        message['References'] = references
                else:
                    # If no references, start with in_reply_to
                    message['References'] = in_reply_to
            
            # For multipart/alternative, add plain text first, then HTML
            # Email clients will display HTML if supported, fallback to plain text otherwise
            if html and plain_text:
                # Add plain text version first (fallback)
                part_plain = MIMEText(plain_text, 'plain', 'utf-8')
                message.attach(part_plain)
                
                # Add HTML version second (preferred)
                part_html = MIMEText(body, 'html', 'utf-8')
                message.attach(part_html)
                
                print(f"[SMTP] Sending multipart email (HTML + plain text fallback)", flush=True)
            elif html:
                # HTML only
                part = MIMEText(body, 'html', 'utf-8')
                message.attach(part)
                print(f"[SMTP] Sending HTML email", flush=True)
            else:
                # Plain text only
                part = MIMEText(body, 'plain', 'utf-8')
                message.attach(part)
                print(f"[SMTP] Sending plain text email", flush=True)
            
            # Send via SMTP
            recipients = [to_email]
            if cc:
                recipients.extend(cc)
            if bcc:
                recipients.extend(bcc)
            self.smtp_connection.sendmail(settings.email_address, recipients, message.as_string())
            print(f"[SMTP] Reply sent to {to_email} (CC: {cc}, BCC: {bcc}) with Message-ID: {message_id}", flush=True)
            
            # Save to Sent folder via IMAP
            self.save_to_sent_folder(message)
            
            return message_id
            
        except Exception as e:
            print(f"Error sending reply: {str(e)}")
            return None
        finally:
            self.disconnect_smtp()
    
    def send_reply_with_attachments(
        self,
        to_email: str,
        subject: str,
        body: str,
        attachments: Optional[List[Dict[str, any]]] = None,
        html: bool = False,
        plain_text: Optional[str] = None,
        in_reply_to: Optional[str] = None,
        references: Optional[str] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None
    ) -> Optional[str]:
        """Send a reply email with attachments and proper threading
        
        Args:
            to_email: Recipient email address
            subject: Email subject
            body: Email body (HTML if html=True, otherwise plain text)
            attachments: List of dicts with 'filename', 'data' (bytes), and 'content_type'
            html: If True, body is HTML and plain_text should be provided for fallback
            plain_text: Plain text version for email clients that don't support HTML
            in_reply_to: Message-ID this is replying to
            references: Thread references
            
        Returns:
            Message-ID of sent email or None if failed
        """
        if not self.smtp_connection:
            if not self.connect_smtp():
                return None
        
        try:
            if not subject.startswith('Re: '):
                subject = f'Re: {subject}'
            
            # Create multipart message with mixed for attachments
            message = MIMEMultipart('mixed')
            message['From'] = settings.email_address
            message['To'] = to_email
            message['Subject'] = subject
            
            # Add CC and BCC if provided
            if cc:
                message['Cc'] = ', '.join(cc)
            if bcc:
                message['Bcc'] = ', '.join(bcc)
            
            # Ensure domain exists for message ID
            domain = settings.email_address.split('@')[1] if settings.email_address and '@' in settings.email_address else 'localhost'
            message_id = make_msgid(domain=domain)
            message['Message-ID'] = message_id
            message['Date'] = email.utils.formatdate(localtime=True)
            
            # Set threading headers
            if in_reply_to:
                message['In-Reply-To'] = in_reply_to
                if references:
                    if in_reply_to not in references:
                        message['References'] = f"{references} {in_reply_to}"
                    else:
                        message['References'] = references
                else:
                    message['References'] = in_reply_to
            
            # Create alternative part for text/HTML content
            msg_alternative = MIMEMultipart('alternative')
            message.attach(msg_alternative)
            
            # Add text and HTML parts
            if html and plain_text:
                part_plain = MIMEText(plain_text, 'plain', 'utf-8')
                msg_alternative.attach(part_plain)
                part_html = MIMEText(body, 'html', 'utf-8')
                msg_alternative.attach(part_html)
                print(f"[SMTP] Sending multipart email with attachments (HTML + plain text)", flush=True)
            elif html:
                part = MIMEText(body, 'html', 'utf-8')
                msg_alternative.attach(part)
                print(f"[SMTP] Sending HTML email with attachments", flush=True)
            else:
                part = MIMEText(body, 'plain', 'utf-8')
                msg_alternative.attach(part)
                print(f"[SMTP] Sending plain text email with attachments", flush=True)
            
            # Add attachments
            if attachments:
                for attachment in attachments:
                    part = MIMEBase('application', 'octet-stream')
                    part.set_payload(attachment['data'])
                    encoders.encode_base64(part)
                    part.add_header(
                        'Content-Disposition',
                        f'attachment; filename= {attachment["filename"]}'
                    )
                    if 'content_type' in attachment:
                        part.replace_header('Content-Type', attachment['content_type'])
                    message.attach(part)
                    print(f"[SMTP] Added attachment: {attachment['filename']}", flush=True)
            
            # Send via SMTP
            recipients = [to_email]
            if cc:
                recipients.extend(cc)
            if bcc:
                recipients.extend(bcc)
            self.smtp_connection.sendmail(settings.email_address, recipients, message.as_string())
            print(f"[SMTP] Reply with {len(attachments or [])} attachment(s) sent to {to_email} (CC: {cc}, BCC: {bcc}) with Message-ID: {message_id}", flush=True)
            
            # Save to Sent folder
            self.save_to_sent_folder(message)
            
            return message_id
            
        except Exception as e:
            print(f"Error sending reply with attachments: {str(e)}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            self.disconnect_smtp()
    
    def mark_as_read(self, message_id: str, folder: str = "INBOX") -> bool:
        """Mark a message as read"""
        if not self.imap_connection:
            if not self.connect_imap():
                return False
        
        try:
            self.imap_connection.select(folder)
            self.imap_connection.store(message_id.encode(), '+FLAGS', '\\Seen')
            return True
            
        except Exception as e:
            print(f"Error marking message as read: {str(e)}")
            return False
        finally:
            self.disconnect_imap()
    
    def authenticate(self) -> bool:
        """Authenticate with email server"""
        return self.connect_imap() and self.connect_smtp()


# Create singleton instance
smtp_service = SMTPService()