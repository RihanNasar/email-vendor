import axios from "axios";
import type {
  Vendor,
  ShipmentSession,
  Email,
  DashboardStats,
  ShipmentSessionCreate,
  EmailConfig,
} from "../types";

const API_BASE_URL =
  "https://emailvendor-backend-ev.whitestone-5ed98667.eastus.azurecontainerapps.io/api/v1";

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

// ==========================================
// VENDORS API
// ==========================================
export const vendorsApi = {
  getAll: (vendorType?: string, active?: boolean) =>
    api.get<Vendor[]>("/vendors", {
      params: { vendor_type: vendorType, active },
    }),

  getById: (id: number) => api.get<Vendor>(`/vendors/${id}`),

  create: (vendor: Omit<Vendor, "id" | "created_at" | "updated_at">) =>
    api.post<Vendor>("/vendors", vendor),

  update: (id: number, vendor: Partial<Vendor>) =>
    api.put<Vendor>(`/vendors/${id}`, vendor),

  delete: (id: number) => api.delete(`/vendors/${id}`),

  search: (query: string, vendorType?: string) =>
    api.get<Vendor[]>("/vendors/search", {
      params: { query, vendor_type: vendorType },
    }),
};

// ==========================================
// SESSIONS API
// ==========================================
export const sessionsApi = {
  getAll: (
    status?: string,
    vendorId?: string,
    limit: number = 20,
    offset: number = 0
  ) =>
    api.get<ShipmentSession[]>("/sessions/", {
      params: { status, vendor_id: vendorId, limit, offset },
    }),

  getById: (id: number) => api.get<ShipmentSession>(`/sessions/${id}`),

  // Create a session manually (used in converting queries)
  create: (data: ShipmentSessionCreate) =>
    api.post<ShipmentSession>("/sessions/", data),

  assignVendor: (sessionId: number, vendorId: number) =>
    api.post(`/sessions/${sessionId}/assign`, { vendor_id: vendorId }),

  update: (sessionId: number, data: Partial<ShipmentSession>) =>
    api.put(`/sessions/${sessionId}`, data),

  updateStatus: (sessionId: number, status: string) =>
    api.put(`/sessions/${sessionId}/status`, { status }),
};

// ==========================================
// EMAILS API
// ==========================================
export const emailsApi = {
  // Updated to use 'category' parameter instead of 'is_shipping_request'
  getAll: (category?: string, limit: number = 20, offset: number = 0) =>
    api.get<Email[]>("/emails/", {
      params: { category, limit, offset },
    }),

  getById: (id: number) => api.get<Email>(`/emails/${id}`),

  reply: (emailId: number, content: string) =>
    api.post<{ success: boolean; messageId?: string; email?: Email }>(
      `/emails/${emailId}/reply`,
      { content }
    ),

  extractShipmentInfo: (emailId: number) =>
    api.post<{
      success: boolean;
      extracted_info: Record<string, any>;
      missing_fields: string[];
      suggestions: Record<string, string>;
      is_complete: boolean;
    }>(`/emails/${emailId}/extract-shipment-info`),

  generateReply: (emailId: number, threadContext: any[]) =>
    api.post<{ generated_reply: string }>(`/emails/${emailId}/generate-reply`, {
      thread_context: threadContext,
    }),

  process: () =>
    api.post<{ processed: number; emails: Email[] }>("/emails/process"),
};

// ==========================================
// DASHBOARD API
// ==========================================
export const dashboardApi = {
  getStats: () => api.get<DashboardStats>("/dashboard/stats"),
};

// ==========================================
// CONFIG API
// ==========================================
export const configApi = {
  // Get current email settings
  get: () => api.get<EmailConfig>("/config/email"),

  // Save new settings
  save: (config: EmailConfig) => api.post<EmailConfig>("/config/email", config),

  // Test connection before saving
  testConnection: (config: EmailConfig) =>
    api.post<{ success: boolean; message: string }>(
      "/config/email/test",
      config
    ),
};

export default api;
