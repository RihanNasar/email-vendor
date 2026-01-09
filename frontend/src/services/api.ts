import axios from "axios";
import type {
  Vendor,
  ClearanceJob,
  ShipmentSession,
  Email,
  DashboardStats,
  ClearanceJobCreate,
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

// Add token to requests if available
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("auth_token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Handle 401 errors (unauthorized)
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Don't redirect if we're already on the login page or attempting to login
      const isLoginRequest = error.config?.url?.includes("/auth/login");
      const isOnLoginPage = window.location.pathname === "/login";

      if (!isLoginRequest && !isOnLoginPage) {
        // Clear token and redirect to login only for authenticated routes
        localStorage.removeItem("auth_token");
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

// ==========================================
// AUTHENTICATION API
// ==========================================
export const authApi = {
  login: (credentials: { username: string; password: string }) =>
    api.post<{
      access_token: string;
      token_type: string;
      expires_in: number;
      user: { username: string; role: string };
    }>("/auth/login", credentials),

  getCurrentUser: () => api.get<{ username: string; role: string }>("/auth/me"),

  changePassword: (data: { current_password: string; new_password: string }) =>
    api.post<{ message: string }>("/auth/change-password", data),

  logout: () => api.post<{ message: string }>("/auth/logout"),
};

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
// JOBS API (NEW - Freight Forwarding & Customs Clearance)
// ==========================================
export const jobsApi = {
  getAll: (
    status?: string,
    vendorId?: string,
    jobType?: string,
    limit: number = 20,
    offset: number = 0
  ) =>
    api.get<ClearanceJob[]>("/jobs/", {
      params: {
        status,
        vendor_id: vendorId,
        job_type: jobType,
        limit,
        offset,
      },
    }),

  getById: (id: number) => api.get<ClearanceJob>(`/jobs/${id}`),

  create: (data: ClearanceJobCreate) => api.post<ClearanceJob>("/jobs/", data),

  update: (jobId: number, data: Partial<ClearanceJob>) =>
    api.put<ClearanceJob>(`/jobs/${jobId}`, data),

  assignVendor: (jobId: number, vendorId: number) =>
    api.post<ClearanceJob>(`/jobs/${jobId}/assign`, { vendor_id: vendorId }),

  updateStatus: (jobId: number, status: string) =>
    api.put<ClearanceJob>(`/jobs/${jobId}/status`, { status }),

  getIncomplete: (limit: number = 50) =>
    api.get<ClearanceJob[]>("/jobs/incomplete/list", { params: { limit } }),

  getComplete: (limit: number = 50) =>
    api.get<ClearanceJob[]>("/jobs/complete/list", { params: { limit } }),
};

// ==========================================
// SESSIONS API (LEGACY - Backward Compatibility)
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

  reply: (emailId: number, content: string, cc?: string[], bcc?: string[]) =>
    api.post<{ success: boolean; messageId?: string; email?: Email }>(
      `/emails/${emailId}/reply`,
      { content, cc, bcc }
    ),

  replyWithAttachments: async (
    emailId: number,
    content: string,
    files: File[],
    cc?: string[],
    bcc?: string[]
  ) => {
    const formData = new FormData();
    formData.append("content", content);
    files.forEach((file) => {
      formData.append("files", file);
    });

    // Add cc and bcc as comma-separated strings
    if (cc && cc.length > 0) {
      formData.append("cc", cc.join(","));
    }
    if (bcc && bcc.length > 0) {
      formData.append("bcc", bcc.join(","));
    }

    return api.post<{
      success: boolean;
      messageId?: string;
      attachmentCount: number;
      email?: Email;
    }>(`/emails/${emailId}/reply-with-attachments`, formData, {
      headers: {
        "Content-Type": "multipart/form-data",
      },
    });
  },

  extractShipmentInfo: (emailId: number) =>
    api.post<{
      success: boolean;
      extracted_info: Record<string, any>;
      missing_fields: string[];
      suggestions: Record<string, string>;
      is_complete: boolean;
    }>(`/emails/${emailId}/extract-shipment-info`),

  // Alias for new endpoint name
  extractJobInfo: (emailId: number) =>
    api.post<{
      success: boolean;
      extracted_info: Record<string, any>;
      missing_fields: string[];
      suggestions: Record<string, string>;
      is_complete: boolean;
    }>(`/emails/${emailId}/extract-job-info`),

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
