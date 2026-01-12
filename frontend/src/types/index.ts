// ==========================================
// VENDOR TYPES
// ==========================================

export interface Vendor {
  id: number;
  name: string;
  email: string;
  phone?: string;
  company?: string;
  vendor_type: "shipping" | "logistics" | "freight" | "freight_forwarder" | "customs_broker" | "courier" | "warehouse";
  description?: string;
  address?: string;
  rating?: number;
  active: boolean;
  created_at: string;
  updated_at: string;
}

// ==========================================
// CLEARANCE JOB TYPES (Freight Forwarding & Customs)
// ==========================================

export interface ClearanceJob {
  id: number;
  email_id: number;
  vendor_id?: number;

  // Tracking Timestamps
  vendor_notified_at?: string;
  vendor_replied_at?: string;
  vendor_reply_message_id?: string;
  vendor_reply_content?: string;
  missing_info_updated_at?: string;

  // Status (New freight forwarding workflow)
  status:
    | "draft"
    | "documentation_pending"
    | "submitted"
    | "in_transit"
    | "customs_processing"
    | "customs_hold"
    | "cleared"
    | "released"
    | "delivered"
    | "cancelled"
    // Legacy status values for backward compatibility
    | "incomplete"
    | "pending_info"
    | "complete"
    | "pending"
    | "in_progress"
    | "completed";

  // Contact Info (Shipper/Consignee terminology)
  sender_name?: string;
  sender_address?: string;
  sender_city?: string;
  sender_state?: string;
  sender_zipcode?: string;
  sender_country?: string;
  sender_phone?: string;

  recipient_name?: string;
  recipient_address?: string;
  recipient_city?: string;
  recipient_state?: string;
  recipient_zipcode?: string;
  recipient_country?: string;
  recipient_phone?: string;

  // Cargo Info (Freight forwarding terminology)
  cargo_weight?: string;
  cargo_dimensions?: string;
  cargo_description?: string;
  cargo_value?: string;

  // Freight Forwarding Specific
  transport_mode?: "Air" | "Sea" | "Road" | "Rail" | string;
  incoterm?: "EXW" | "FOB" | "CIF" | "DDP" | "DDU" | "DAP" | string;
  service_type?: string;

  // Customs Clearance Specific
  customs_status?: string;
  duties_paid?: boolean;
  bond_required?: boolean;
  required_documents?: string[];

  // Shipping Reference Numbers
  hs_code?: string;
  tracking_number?: string;
  booking_number?: string;
  reference_number?: string;
  bill_of_lading?: string;

  // Dates
  shipment_date?: string; // Formerly pickup_date
  estimated_arrival_date?: string; // Formerly delivery_date

  // Metadata
  missing_fields?: string[];
  extracted_data?: Record<string, any>;
  created_at: string;
  updated_at: string;
  completed_at?: string;

  // Threading
  thread_id?: string;
  subject?: string;
}

// Legacy type alias for backward compatibility
export type ShipmentSession = ClearanceJob & {
  // Legacy field aliases
  package_weight?: string;
  package_dimensions?: string;
  package_description?: string;
  package_value?: string;
  pickup_date?: string;
  delivery_date?: string;
};

// Deprecated: Use ClearanceJob instead
export interface ShipmentSessionLegacy {
  id: number;
  email_id: number;
  vendor_id?: number;

  // Tracking Timestamps
  vendor_notified_at?: string;
  vendor_replied_at?: string;
  vendor_reply_message_id?: string;
  vendor_reply_content?: string;
  missing_info_updated_at?: string;

  // Status
  status:
    | "incomplete"
    | "pending_info"
    | "complete"
    | "created"
    | "pending"
    | "in_progress"
    | "completed"
    | "assigned"
    | "cancelled";

  // Contact Info
  sender_name?: string;
  sender_address?: string;
  sender_city?: string;
  sender_state?: string;
  sender_zipcode?: string;
  sender_country?: string;
  sender_phone?: string;

  recipient_name?: string;
  recipient_address?: string;
  recipient_city?: string;
  recipient_state?: string;
  recipient_zipcode?: string;
  recipient_country?: string;
  recipient_phone?: string;

  // Package Info
  package_weight?: string;
  package_dimensions?: string;
  package_description?: string;
  package_value?: string;

  // Service Info
  service_type?: string;
  pickup_date?: string;
  delivery_date?: string;

  // Metadata
  missing_fields?: string[];
  extracted_data?: Record<string, any>;
  created_at: string;
  updated_at: string;
  completed_at?: string;

  // Threading (New)
  thread_id?: string;
  subject?: string;
}

// Interface for creating a clearance job manually (used in the Modal)
export interface ClearanceJobCreate {
  email_id: number;
  sender_name?: string;
  sender_address?: string;
  sender_city?: string;
  sender_country?: string;
  recipient_name?: string;
  recipient_address?: string;
  recipient_city?: string;
  recipient_country?: string;
  // Cargo fields
  cargo_description?: string;
  cargo_weight?: string;
  cargo_dimensions?: string;
  cargo_value?: string;
  // Freight forwarding fields
  transport_mode?: string;
  incoterm?: string;
  service_type?: string;
  // Customs fields
  customs_status?: string;
  hs_code?: string;
  tracking_number?: string;
  booking_number?: string;
  reference_number?: string;
  bill_of_lading?: string;
  [key: string]: any; // Allow dynamic fields if needed
}

// Legacy type alias
export type ShipmentSessionCreate = ClearanceJobCreate & {
  package_description?: string;
  package_weight?: string;
};

// ==========================================
// EMAIL TYPES
// ==========================================

// Represents a nested reply inside an email thread (fetched from backend)
export interface EmailReply {
  id: string; // IDs are serialized as strings in JSON
  body: string;
  sent_at: string;
  response_type?: string; // e.g., 'manual_reply', 'missing_info', 'confirmation', etc.
  attachment_count?: number;
  attachment_info?: {
    files: Array<{
      filename: string;
      size: number;
      content_type?: string;
    }>;
  };
}

export interface Email {
  id: number;
  message_id: string;
  thread_id?: string;

  sender_email: string;
  sender_name?: string;
  subject?: string;
  body?: string;
  body_html?: string;

  // Classification
  category:
    | "freight_quote"
    | "customs_inquiry"
    | "clearance_request"
    | "documentation"
    | "shipping_request" // Legacy
    | "logistics_inquiry"
    | "query"
    | "spam"
    | "other";

  custom_category?: string; // User-defined custom category
  is_freight_request?: boolean; // New field
  is_shipping_request: boolean; // Legacy field for backward compatibility

  // Processing Status
  status: "unprocessed" | "processing" | "completed" | "failed" | "ignored";

  processed_at?: string;
  error_message?: string;

  // Threading Metadata
  is_forwarded?: boolean;
  is_reply?: boolean; // Used for UI styling (Blue bubble vs Gray bubble)

  // Attachments
  attachment_count?: number;
  attachment_info?: {
    files: Array<{
      filename: string;
      size: number;
      content_type?: string;
    }>;
  };

  // Nested Replies (Critical for Chat History persistence)
  responses?: EmailReply[];

  received_at: string;
  created_at: string;
  updated_at: string;
}

// Email Response (for logs/API calls)
export interface EmailResponse {
  id: string;
  emailId: string;
  responseContent: string;
  sentAt: string;
  status: "sent" | "failed";
}

// ==========================================
// CONFIG TYPES
// ==========================================

export interface EmailConfig {
  smtp_server: string;
  smtp_port: number;
  imap_server: string;
  imap_port: number;
  email_address: string;
  email_password: string;
  user_name?: string;
  user_position?: string;
  company_name?: string;
}

// ==========================================
// DASHBOARD & UI TYPES
// ==========================================

export interface DashboardStats {
  total_emails: number;
  shipping_requests: number; // Legacy
  freight_requests?: number; // New
  queries: number;
  total_shipments: number; // Legacy
  total_jobs?: number; // New
  complete_shipments: number; // Legacy
  complete_jobs?: number; // New
  incomplete_shipments: number; // Legacy
  incomplete_jobs?: number; // New
  vendor_replied_sessions: number;
}

// Helper interface for Frontend Thread Grouping
export interface EmailThread {
  threadId: string;
  emails: Email[];
  latestEmail: Email;
  firstEmail: Email;
}
