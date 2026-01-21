"""
Service for processing email attachments using ChatGPT Vision API
"""
import base64
import mimetypes
import io
from typing import List, Dict, Any, Optional
from openai import OpenAI
from app.config import settings

# Document processing imports (with fallback if not installed)
try:
    import PyPDF2
    from PIL import Image
    import pdf2image
    PDF_SUPPORT = True
except ImportError:
    PDF_SUPPORT = False
    print("[ATTACHMENT SERVICE] PDF processing libraries not installed", flush=True)

try:
    import docx
    DOCX_SUPPORT = True
except ImportError:
    DOCX_SUPPORT = False
    print("[ATTACHMENT SERVICE] python-docx not installed", flush=True)

try:
    import openpyxl
    import pandas as pd
    EXCEL_SUPPORT = True
except ImportError:
    EXCEL_SUPPORT = False
    print("[ATTACHMENT SERVICE] Excel processing libraries not installed", flush=True)


class AttachmentService:
    """Service for processing email attachments using AI vision models"""
    
    def __init__(self):
        self.client = None
        if settings.openai_api_key:
            try:
                self.client = OpenAI(api_key=settings.openai_api_key)
            except Exception as e:
                print(f"[ATTACHMENT SERVICE] Failed to initialize OpenAI client: {e}", flush=True)
    
    def is_image_file(self, content_type: str, filename: str) -> bool:
        """Check if attachment is an image file"""
        image_types = ['image/jpeg', 'image/jpg', 'image/png', 'image/gif', 'image/webp']
        
        if content_type in image_types:
            return True
        
        # Check by file extension
        if filename:
            ext = filename.lower().split('.')[-1]
            if ext in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                return True
        
        return False
    
    def is_document_file(self, content_type: str, filename: str) -> bool:
        """Check if attachment is a document (PDF, Word, Excel, CSV)"""
        doc_types = [
            'application/pdf',
            'application/msword',  # .doc
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',  # .docx
            'application/vnd.ms-excel',  # .xls
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',  # .xlsx
            'text/csv',
            'application/csv',
            'image/tiff',
            'image/bmp'
        ]
        
        if content_type in doc_types:
            return True
        
        if filename:
            ext = filename.lower().split('.')[-1]
            if ext in ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'csv', 'tiff', 'tif', 'bmp']:
                return True
        
        return False
    
    def get_file_type(self, content_type: str, filename: str) -> str:
        """Determine the type of file for processing"""
        if self.is_image_file(content_type, filename):
            return 'image'
        
        if filename:
            ext = filename.lower().split('.')[-1]
            if ext == 'pdf':
                return 'pdf'
            elif ext in ['doc', 'docx']:
                return 'word'
            elif ext in ['xls', 'xlsx']:
                return 'excel'
            elif ext == 'csv':
                return 'csv'
        
        # Check by content type
        if 'pdf' in content_type:
            return 'pdf'
        elif 'word' in content_type or 'msword' in content_type:
            return 'word'
        elif 'excel' in content_type or 'spreadsheet' in content_type:
            return 'excel'
        elif 'csv' in content_type:
            return 'csv'
        
        return 'unknown'
    
    def process_image_attachment(
        self, 
        image_data: bytes, 
        filename: str,
        content_type: str,
        context: str = "freight forwarding request"
    ) -> Optional[Dict[str, Any]]:
        """
        Process an image attachment using ChatGPT Vision API
        
        Args:
            image_data: Raw binary data of the image
            filename: Name of the attachment file
            content_type: MIME type of the attachment
            context: Context for AI processing (e.g., "freight forwarding request", "invoice", "packing list")
        
        Returns:
            Dictionary with extracted information or None if processing fails
        """
        if not self.client:
            print("[ATTACHMENT SERVICE] OpenAI client not initialized", flush=True)
            return None
        
        try:
            # Encode image to base64
            image_base64 = base64.b64encode(image_data).decode('utf-8')
            
            # Determine image format from content type
            image_format = content_type.split('/')[-1] if '/' in content_type else 'jpeg'
            data_url = f"data:{content_type};base64,{image_base64}"
            
            print(f"[ATTACHMENT SERVICE] Processing image: {filename} ({content_type})", flush=True)
            
            # Create prompt based on context
            prompt = self._create_vision_prompt(context)
            
            # Call ChatGPT Vision API
            response = self.client.chat.completions.create(
                model="gpt-4o",  # or "gpt-4-vision-preview"
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": prompt
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": data_url,
                                    "detail": "high"  # Use "high" for detailed analysis
                                }
                            }
                        ]
                    }
                ],
                max_tokens=1000,
                temperature=0.0
            )
            
            # Extract the response
            extracted_text = response.choices[0].message.content
            
            print(f"[ATTACHMENT SERVICE] Extracted from {filename}: {extracted_text[:200]}...", flush=True)
            
            # Parse the response into structured data
            parsed_data = self._parse_vision_response(extracted_text, context)
            
            return {
                'filename': filename,
                'content_type': content_type,
                'extracted_text': extracted_text,
                'parsed_data': parsed_data,
                'success': True
            }
            
        except Exception as e:
            print(f"[ATTACHMENT SERVICE] Error processing image {filename}: {e}", flush=True)
            import traceback
            traceback.print_exc()
            return {
                'filename': filename,
                'content_type': content_type,
                'error': str(e),
                'success': False
            }
    
    def _create_vision_prompt(self, context: str) -> str:
        """Create appropriate prompt based on context"""
        
        if context in ["freight forwarding request", "shipment request"]:
            return """Analyze this image and extract ALL freight forwarding and customs clearance information you can find.
Look for and extract:

1. **Shipper/Sender Information:**
   - Shipper name, company name
   - Shipper address (full address, city, state, country, postal code)
   - Shipper contact details (phone, email)

2. **Consignee/Recipient Information:**
   - Consignee name, company name
   - Consignee address (full address, city, state, country, postal code)
   - Consignee contact details

3. **Cargo Details:**
   - Cargo description (commodity being shipped)
   - Quantity, weight (gross/net)
   - Dimensions (length, width, height)
   - Cargo value
   - HS Code (harmonized system code) or Tariff Code
   - Country of origin

4. **Freight Forwarding & Shipping Details:**
   - Transport mode (Air, Sea, Road, Rail)
   - Service type (FCL, LCL, Express, Standard)
   - Incoterms (FOB, CIF, EXW, DDP, etc.)
   - Port of loading (POL)
   - Port of discharge (POD)
   - Estimated departure/arrival dates
   - Tracking number
   - Booking number
   - Container number
   - Bill of Lading (B/L) or Airway Bill (AWB) number
   - Reference number

5. **Customs Clearance Information:**
   - Customs status
   - Duties and taxes
   - Required documents (commercial invoice, packing list, certificate of origin, etc.)
   - Customs broker details
   - Bonded warehouse information

6. **Additional Information:**
   - Invoice numbers
   - Any handwritten notes
   - Stamps or official markings
   - Special instructions or handling requirements

Please extract ALL visible information in a clear, structured format. If any field is not visible or not applicable, indicate that clearly.
Be thorough and extract even partially visible information."""
        
        elif context == "invoice":
            return """Analyze this invoice image and extract:
- Invoice number
- Date
- Seller/vendor information
- Items with quantities and prices
- Total amount
- Payment terms
- Any reference numbers"""
        
        elif context == "packing list":
            return """Analyze this packing list and extract:
- List of items with quantities
- Package dimensions and weights
- Reference numbers
- Shipper and consignee details"""
        
        else:
            return f"""Analyze this document image in the context of: {context}
Extract all relevant information including text, numbers, addresses, and any structured data."""
    
    def _parse_vision_response(self, response_text: str, context: str) -> Dict[str, Any]:
        """Parse the vision API response into structured data"""
        
        parsed = {}
        
        # Simple parsing - look for common patterns
        lines = response_text.split('\n')
        current_section = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Detect sections
            if 'sender' in line.lower() and ':' not in line:
                current_section = 'sender'
                continue
            elif 'recipient' in line.lower() and ':' not in line:
                current_section = 'recipient'
                continue
            elif 'package' in line.lower() or 'cargo' in line.lower():
                current_section = 'package'
                continue
            elif 'shipment' in line.lower():
                current_section = 'shipment'
                continue
            
            # Extract key-value pairs
            if ':' in line:
                key, value = line.split(':', 1)
                key = key.strip().lower().replace(' ', '_').replace('-', '_')
                value = value.strip()
                
                if value and value.lower() not in ['not visible', 'n/a', 'na', 'not applicable', 'none']:
                    # Store in appropriate section
                    if current_section:
                        if current_section not in parsed:
                            parsed[current_section] = {}
                        parsed[current_section][key] = value
                    else:
                        parsed[key] = value
        
        return parsed
    
    def process_document_attachment(self, file_data: bytes, filename: str, content_type: str, context: str = "customs document") -> Optional[Dict[str, Any]]:
        """
        Wrapper method for processing document attachments.
        This is called by workflow_service to extract data from documents.
        """
        return self.process_document(data=file_data, filename=filename, content_type=content_type, context=context)
    
    def process_document(self, data: bytes, filename: str, content_type: str, context: str = "freight forwarding request") -> Optional[Dict[str, Any]]:
        """Process document files (PDF, Word, Excel, CSV) with full text extraction and AI analysis"""
        try:
            file_type = self.get_file_type(content_type, filename)
            
            print(f"[ATTACHMENT SERVICE] Processing {file_type}: {filename}", flush=True)
            
            # Route to specific processor based on file type
            if file_type == 'pdf':
                return self._process_pdf(data, filename, content_type, context)
            elif file_type == 'word':
                return self._process_word(data, filename, content_type, context)
            elif file_type == 'excel':
                return self._process_excel(data, filename, content_type, context)
            elif file_type == 'csv':
                return self._process_csv(data, filename, content_type, context)
            else:
                return {
                    'filename': filename,
                    'content_type': content_type,
                    'file_type': file_type,
                    'size': len(data),
                    'success': True,
                    'note': f'Unsupported file type: {file_type}'
                }
        except Exception as e:
            print(f"[ATTACHMENT SERVICE] Error processing document {filename}: {e}", flush=True)
            import traceback
            traceback.print_exc()
            return {
                'filename': filename,
                'content_type': content_type,
                'error': str(e),
                'success': False
            }
    
    def _process_pdf(self, data: bytes, filename: str, content_type: str, context: str) -> Dict[str, Any]:
        """Process PDF with text extraction, falling back to Vision API for scanned/image PDFs"""
        if not PDF_SUPPORT:
            return {
                'filename': filename,
                'content_type': content_type,
                'success': False,
                'error': 'PDF processing libraries not installed. Run: pip install PyPDF2 Pillow pdf2image'
            }
        
        try:
            # Try text extraction first
            pdf_file = io.BytesIO(data)
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            
            extracted_text = ""
            for page_num in range(len(pdf_reader.pages)):
                page = pdf_reader.pages[page_num]
                text = page.extract_text()
                if text:
                    extracted_text += f"\n--- Page {page_num + 1} ---\n{text}"
            
            # Check if text extraction was successful (more than 50 characters)
            if len(extracted_text.strip()) > 50:
                print(f"[ATTACHMENT SERVICE] Extracted {len(extracted_text)} chars from {filename}", flush=True)
                
                # Analyze extracted text with GPT-4
                analysis = self._analyze_text_with_ai(extracted_text, filename, context)
                
                return {
                    'filename': filename,
                    'content_type': content_type,
                    'file_type': 'pdf',
                    'extracted_text': extracted_text,
                    'analysis': analysis,
                    'method': 'text_extraction',
                    'success': True
                }
            else:
                # Text extraction failed - try Vision API on PDF pages
                print(f"[ATTACHMENT SERVICE] Text extraction insufficient, using Vision API for {filename}", flush=True)
                return self._process_pdf_with_vision(data, filename, content_type, context)
                
        except Exception as e:
            print(f"[ATTACHMENT SERVICE] PDF text extraction failed: {e}, trying Vision API", flush=True)
            # Fall back to Vision API
            return self._process_pdf_with_vision(data, filename, content_type, context)
    
    def _process_pdf_with_vision(self, data: bytes, filename: str, content_type: str, context: str) -> Dict[str, Any]:
        """Process PDF by converting pages to images and using Vision API"""
        if not self.client:
            return {
                'filename': filename,
                'success': False,
                'error': 'OpenAI client not initialized'
            }
        
        try:
            # Convert PDF pages to images
            images = pdf2image.convert_from_bytes(data, dpi=200, fmt='png')
            
            all_results = []
            combined_text = ""
            
            # Process first 3 pages (to avoid token limits)
            for idx, image in enumerate(images[:3]):
                # Convert PIL Image to bytes
                img_byte_arr = io.BytesIO()
                image.save(img_byte_arr, format='PNG')
                img_bytes = img_byte_arr.getvalue()
                
                # Process with Vision API
                result = self.process_image_attachment(
                    image_data=img_bytes,
                    filename=f"{filename} - Page {idx + 1}",
                    content_type="image/png",
                    context=context
                )
                
                if result and result.get('success'):
                    all_results.append(result)
                    combined_text += f"\n--- Page {idx + 1} ---\n{result.get('extracted_text', '')}"
            
            return {
                'filename': filename,
                'content_type': content_type,
                'file_type': 'pdf',
                'extracted_text': combined_text,
                'pages_processed': len(all_results),
                'total_pages': len(images),
                'method': 'vision_api',
                'success': True
            }
            
        except Exception as e:
            print(f"[ATTACHMENT SERVICE] Vision API processing failed for PDF: {e}", flush=True)
            return {
                'filename': filename,
                'success': False,
                'error': f'PDF Vision processing failed: {str(e)}'
            }
    
    def _process_word(self, data: bytes, filename: str, content_type: str, context: str) -> Dict[str, Any]:
        """Process Word documents with text extraction"""
        if not DOCX_SUPPORT:
            return {
                'filename': filename,
                'content_type': content_type,
                'success': False,
                'error': 'Word processing library not installed. Run: pip install python-docx'
            }
        
        try:
            doc_file = io.BytesIO(data)
            doc = docx.Document(doc_file)
            
            # Extract all paragraphs
            extracted_text = "\n".join([para.text for para in doc.paragraphs if para.text.strip()])
            
            # Also extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join([cell.text for cell in row.cells])
                    extracted_text += f"\n{row_text}"
            
            print(f"[ATTACHMENT SERVICE] Extracted {len(extracted_text)} chars from Word doc {filename}", flush=True)
            
            # Analyze with GPT-4
            analysis = self._analyze_text_with_ai(extracted_text, filename, context)
            
            return {
                'filename': filename,
                'content_type': content_type,
                'file_type': 'word',
                'extracted_text': extracted_text,
                'analysis': analysis,
                'success': True
            }
            
        except Exception as e:
            print(f"[ATTACHMENT SERVICE] Word processing error: {e}", flush=True)
            return {
                'filename': filename,
                'success': False,
                'error': f'Word processing failed: {str(e)}'
            }
    
    def _process_excel(self, data: bytes, filename: str, content_type: str, context: str) -> Dict[str, Any]:
        """Process Excel files with data extraction"""
        if not EXCEL_SUPPORT:
            return {
                'filename': filename,
                'content_type': content_type,
                'success': False,
                'error': 'Excel processing libraries not installed. Run: pip install openpyxl pandas'
            }
        
        try:
            excel_file = io.BytesIO(data)
            
            # Read all sheets
            excel_data = pd.read_excel(excel_file, sheet_name=None)
            
            # Convert to text representation
            extracted_text = ""
            for sheet_name, df in excel_data.items():
                extracted_text += f"\n=== Sheet: {sheet_name} ===\n"
                extracted_text += df.to_string(index=False)
                extracted_text += "\n"
            
            print(f"[ATTACHMENT SERVICE] Extracted data from {len(excel_data)} sheets in {filename}", flush=True)
            
            # Analyze with GPT-4
            analysis = self._analyze_text_with_ai(extracted_text, filename, context)
            
            return {
                'filename': filename,
                'content_type': content_type,
                'file_type': 'excel',
                'extracted_text': extracted_text,
                'sheets': list(excel_data.keys()),
                'analysis': analysis,
                'success': True
            }
            
        except Exception as e:
            print(f"[ATTACHMENT SERVICE] Excel processing error: {e}", flush=True)
            return {
                'filename': filename,
                'success': False,
                'error': f'Excel processing failed: {str(e)}'
            }
    
    def _process_csv(self, data: bytes, filename: str, content_type: str, context: str) -> Dict[str, Any]:
        """Process CSV files with data extraction"""
        if not EXCEL_SUPPORT:  # pandas is used for CSV too
            return {
                'filename': filename,
                'content_type': content_type,
                'success': False,
                'error': 'CSV processing library not installed. Run: pip install pandas'
            }
        
        try:
            csv_file = io.BytesIO(data)
            
            # Try different encodings
            for encoding in ['utf-8', 'latin-1', 'cp1252']:
                try:
                    csv_file.seek(0)
                    df = pd.read_csv(csv_file, encoding=encoding)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                raise Exception("Could not decode CSV with any common encoding")
            
            # Convert to text
            extracted_text = df.to_string(index=False)
            
            print(f"[ATTACHMENT SERVICE] Extracted {len(df)} rows from CSV {filename}", flush=True)
            
            # Analyze with GPT-4
            analysis = self._analyze_text_with_ai(extracted_text, filename, context)
            
            return {
                'filename': filename,
                'content_type': content_type,
                'file_type': 'csv',
                'extracted_text': extracted_text,
                'row_count': len(df),
                'columns': list(df.columns),
                'analysis': analysis,
                'success': True
            }
            
        except Exception as e:
            print(f"[ATTACHMENT SERVICE] CSV processing error: {e}", flush=True)
            return {
                'filename': filename,
                'success': False,
                'error': f'CSV processing failed: {str(e)}'
            }
    
    def _analyze_text_with_ai(self, text: str, filename: str, context: str) -> Optional[Dict[str, Any]]:
        """Analyze extracted text using GPT-4 to understand context and identify document type"""
        if not self.client:
            return None
        
        try:
            # Limit text to avoid token limits (roughly 15000 chars = ~4000 tokens)
            if len(text) > 15000:
                text = text[:15000] + "\n\n[... text truncated for analysis ...]"
            
            prompt = f"""Analyze this document and identify its type and extract relevant information.

Document: {filename}
Context: {context}

Content:
{text}

**Step 1: IDENTIFY DOCUMENT TYPE**
First, determine what type of document this is. Choose ONE from:
- Commercial Invoice
- Packing List
- Bill of Lading
- Certificate of Origin
- Customs Declaration
- Airway Bill (AWB)
- Booking Confirmation
- Delivery Order
- Other (specify)

**Step 2: EXTRACT INFORMATION**
Then extract and summarize ALL relevant information including:
- Sender/shipper details (name, address, contact)
- Recipient/consignee details (name, address, contact)  
- Package/cargo details (description, quantity, weight, dimensions)
- Shipment details (dates, tracking numbers, reference numbers)
- Financial information (invoice numbers, amounts, payment terms)
- Special instructions or notes
- Any other important details

**Output Format (JSON):**
{{
  "document_type": "...",
  "confidence": 0.95,
  "summary": "Brief summary here",
  "extracted_data": {{
    "sender": {{}},
    "recipient": {{}},
    "cargo": {{}},
    "shipment": {{}},
    "financial": {{}}
  }}
}}"""

            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1500,
                temperature=0.0,
                response_format={"type": "json_object"}
            )
            
            analysis_text = response.choices[0].message.content
            
            # Parse JSON response
            import json
            try:
                analysis = json.loads(analysis_text)
                doc_type = analysis.get('document_type', 'Unknown')
                confidence = analysis.get('confidence', 0.0)
                
                print(f"[ATTACHMENT SERVICE] AI identified {filename} as: {doc_type} (confidence: {confidence})", flush=True)
                return analysis
            except json.JSONDecodeError:
                # Fallback to text response
                print(f"[ATTACHMENT SERVICE] AI analysis completed for {filename} (non-JSON response)", flush=True)
                return {
                    "document_type": "Unknown",
                    "confidence": 0.5,
                    "summary": analysis_text,
                    "extracted_data": {}
                }
            
        except Exception as e:
            print(f"[ATTACHMENT SERVICE] AI analysis error: {e}", flush=True)
            return None
    
    def should_process_attachment(self, attachment: Dict[str, Any]) -> bool:
        """
        Final validation before AI processing.
        Skip logos, signatures, QR codes, and branding images.
        
        This is a defensive check to catch any inline assets that might
        slip through the SMTP extraction layer. Think like an email client.
        
        Returns:
            True if attachment should be processed by AI, False to skip
        """
        filename = attachment.get('filename', '').lower()
        content_type = attachment.get('content_type', '')
        size = attachment.get('size', 0)
        is_inline = attachment.get('is_inline', False)
        content_id = attachment.get('content_id', '')
        
        # Skip if explicitly marked as inline or has Content-ID
        # CID-based parts are for HTML rendering, not AI processing
        if is_inline or content_id:
            print(f"[ATTACHMENT SERVICE] Skipping inline CID asset: {filename}", flush=True)
            return False
        
        # Skip small images (likely logos/signatures)
        # Threshold: 50KB - logos are typically <20KB, scans are >100KB
        MIN_IMAGE_SIZE = 50 * 1024  # 50KB
        if content_type.startswith('image/') and size < MIN_IMAGE_SIZE:
            print(f"[ATTACHMENT SERVICE] Skipping small image (likely logo): {filename} ({size} bytes)", flush=True)
            return False
        
        # Skip common branding/signature filenames
        branding_patterns = [
            'logo', 'signature', 'banner', 'footer', 'header', 
            'icon', 'brand', 'stamp', 'seal', 'watermark',
            'social', 'facebook', 'linkedin', 'twitter', 'instagram',
            'divider', 'spacer', 'bullet', 'arrow'
        ]
        if any(pattern in filename for pattern in branding_patterns):
            print(f"[ATTACHMENT SERVICE] Skipping branding asset: {filename}", flush=True)
            return False
        
        # Document types are always processed
        if self.is_document_file(content_type, filename):
            return True
        
        # Large images are likely document scans - process them
        if content_type.startswith('image/') and size > MIN_IMAGE_SIZE:
            return True
        
        return True
    
    def process_multiple_attachments(
        self, 
        attachments: List[Dict[str, Any]], 
        context: str = "shipment request"
    ) -> Dict[str, Any]:
        """
        Process multiple attachments and combine the results.
        
        IMPORTANT: This method filters out inline CID images (logos, signatures)
        and only processes proper attachments that contain business data.
        
        Args:
            attachments: List of attachment dictionaries with 'data', 'filename', 'content_type'
            context: Context for processing
        
        Returns:
            Combined results from all attachments
        """
        results = []
        combined_data = {}
        skipped_count = 0
        
        for attachment in attachments:
            # Defensive check: Skip inline assets that shouldn't be processed
            if not self.should_process_attachment(attachment):
                skipped_count += 1
                continue
            
            if self.is_image_file(attachment['content_type'], attachment['filename']):
                # Process images with GPT-4 Vision
                result = self.process_image_attachment(
                    image_data=attachment['data'],
                    filename=attachment['filename'],
                    content_type=attachment['content_type'],
                    context=context
                )
                if result and result.get('success'):
                    results.append(result)
                    # Merge parsed data
                    if 'parsed_data' in result:
                        for key, value in result['parsed_data'].items():
                            if key not in combined_data:
                                combined_data[key] = value
                            elif isinstance(value, dict):
                                if key not in combined_data:
                                    combined_data[key] = {}
                                combined_data[key].update(value)
            
            elif self.is_document_file(attachment['content_type'], attachment['filename']):
                # Process documents (PDF, Word, Excel, CSV)
                result = self.process_document(
                    data=attachment['data'],
                    filename=attachment['filename'],
                    content_type=attachment['content_type'],
                    context=context
                )
                if result and result.get('success'):
                    results.append(result)
        
        if skipped_count > 0:
            print(f"[ATTACHMENT SERVICE] Skipped {skipped_count} inline/branding assets, processed {len(results)}", flush=True)
        
        return {
            'individual_results': results,
            'combined_data': combined_data,
            'processed_count': len(results),
            'total_count': len(attachments),
            'skipped_count': skipped_count
        }



# Global instance
attachment_service = AttachmentService()
