import React, { useEffect, useState, useMemo, useRef, useCallback } from "react";
import {
  Mail,
  ChevronDown,
  ChevronUp,
  User,
  Search,
  CheckCircle2,
  Package,
  Send,
  Truck,
  MessageSquare,
  X,
  CornerDownRight,
  MoreHorizontal,
  FileText,
  AlertCircle,
  Tag,
} from "lucide-react";
import { emailsApi, sessionsApi } from "../services/api";
import api from "../services/api";
import type { Email, EmailThread, ShipmentSessionCreate } from "../types";
import EmailBodyRenderer from "../components/EmailBodyRenderer";
import EmailsMobile from "./EmailsMobile"; // Make sure EmailsMobile.tsx is in the same folder

export interface CustomCategory {
  id: number;
  name: string;
  description: string;
  keywords: string[];
  color: string;
  active: boolean;
}

const Emails: React.FC = () => {
  // ==========================================
  // 1. STATE MANAGEMENT
  // ==========================================
  const [emails, setEmails] = useState<Email[]>([]);
  const [loading, setLoading] = useState(true);
  const [customCategories, setCustomCategories] = useState<CustomCategory[]>(
    []
  );

  // Filters
  const [filter, setFilter] = useState<string>("all");
  const [isCategoryDropdownOpen, setIsCategoryDropdownOpen] = useState(false);
  const categoryDropdownRef = useRef<HTMLDivElement>(null);

  // UI State
  const [expandedThreadId, setExpandedThreadId] = useState<string | null>(null);
  const replyBoxRef = useRef<HTMLTextAreaElement>(null);

  // Reply State
  const [replyText, setReplyText] = useState("");
  const [sendingReply, setSendingReply] = useState(false);

  // Session Management State (Create/Update)
  const [showSessionModal, setShowSessionModal] = useState(false);
  const [sessionModalMode, setSessionModalMode] = useState<"create" | "update">(
    "create"
  );
  const [selectedEmailForSession, setSelectedEmailForSession] =
    useState<Email | null>(null);
  const [sessionForm, setSessionForm] = useState<
    Partial<ShipmentSessionCreate>
  >({});
  const [isSavingSession, setIsSavingSession] = useState(false);
  const [isExtractingInfo, setIsExtractingInfo] = useState(false);
  const [extractionSuggestions, setExtractionSuggestions] = useState<
    Record<string, string>
  >({});

  // Pagination
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);

  // ==========================================
  // 2. EFFECTS
  // ==========================================

  // ==========================================
  // 3. API ACTIONS
  // ==========================================

  const loadCustomCategories = async () => {
    try {
      const response = await api.get("/categories?active_only=true");
      setCustomCategories(response.data);
    } catch (error) {
      console.error("Failed to load custom categories:", error);
    }
  };

  const loadEmails = useCallback(async () => {
    try {
      setLoading(true);
      const offset = (page - 1) * pageSize;

      // Pass filter to API - backend will handle filtering
      const categoryParam = filter !== "all" ? filter : undefined;
      console.log("[Emails] Loading with filter:", categoryParam, "page:", page);
      const response = await emailsApi.getAll(categoryParam, pageSize, offset);

      if (Array.isArray(response)) {
        setEmails(response);
        console.log("[Emails] Loaded", response.length, "emails");
      } else if ((response as any).data) {
        setEmails((response as any).data);
        console.log("[Emails] Loaded", (response as any).data.length, "emails");
      }
    } catch (error) {
      console.error("Failed to load emails:", error);
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, filter]);

  // Load custom categories
  useEffect(() => {
    loadCustomCategories();
  }, []);

  // Initial Load & Polling
  useEffect(() => {
    loadEmails();
    const interval = setInterval(loadEmails, 15000); // Poll every 15s
    return () => clearInterval(interval);
  }, [loadEmails]); // Depend on memoized function

  // Reset to page 1 when filter changes
  useEffect(() => {
    setPage(1);
  }, [filter]);

  // Auto-focus reply box when expanding a query thread (Desktop Only)
  useEffect(() => {
    if (expandedThreadId && replyBoxRef.current) {
      setTimeout(() => {
        replyBoxRef.current?.focus();
      }, 100);
    }
  }, [expandedThreadId]);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        categoryDropdownRef.current &&
        !categoryDropdownRef.current.contains(event.target as Node)
      ) {
        setIsCategoryDropdownOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleSendReply = async (latestEmail: Email) => {
    if (!replyText.trim()) return;

    const replyContent = replyText.trim();
    setReplyText(""); // Clear immediately for better UX

    try {
      setSendingReply(true);

      // Find the root email ID to send the reply to
      const rootEmailId =
        (latestEmail as any).__originalEmailId || latestEmail.id;

      const response = await emailsApi.reply(rootEmailId, replyContent);
      const updatedEmail = response.data.email;

      // Check if backend returned the updated email
      if (updatedEmail) {
        // Update the email in state with the real data from backend
        setEmails((prev) => {
          return prev.map((email) => {
            if (email.id === rootEmailId) {
              return updatedEmail;
            }
            return email;
          });
        });
      } else {
        // Fallback: Reload from server if payload is missing
        await loadEmails();
      }
    } catch (error) {
      console.error("Failed to send reply:", error);
      alert("Failed to send reply. Please try again.");
      setReplyText(replyContent);
    } finally {
      setSendingReply(false);
    }
  };

  const handleSaveSession = async () => {
    if (!selectedEmailForSession) return;

    // Validation
    if (!sessionForm.sender_name || !sessionForm.package_description) {
      alert("Sender Name and Package Description are required.");
      return;
    }

    try {
      setIsSavingSession(true);

      // Construct payload
      const payload: ShipmentSessionCreate = {
        email_id: selectedEmailForSession.id,
        sender_name: sessionForm.sender_name,
        package_description: sessionForm.package_description,
        recipient_name: sessionForm.recipient_name || "",
        sender_city: sessionForm.sender_city || "",
        recipient_city: sessionForm.recipient_city || "",
        sender_address: sessionForm.sender_city || "", // Fallback
        recipient_address: sessionForm.recipient_city || "", // Fallback
        sender_country: "",
        recipient_country: "",
        package_weight: "",
        service_type: "Standard",
      };

      // The 'create' endpoint in backend handles "Update if exists" logic automatically
      await sessionsApi.create(payload);

      setShowSessionModal(false);
      setSessionForm({});
      loadEmails();

      const actionWord =
        sessionModalMode === "create" ? "created" : "updated";
      alert(`Session ${actionWord} successfully!`);
    } catch (error) {
      console.error("Failed to save session", error);
      alert("Failed to save session. Please check the console.");
    } finally {
      setIsSavingSession(false);
    }
  };

  // ==========================================
  // 4. HELPERS & THREAD LOGIC
  // ==========================================

  const toggleThread = (threadId: string) => {
    setExpandedThreadId(expandedThreadId === threadId ? null : threadId);
    setReplyText("");
  };

  const openSessionModal = async (email: Email) => {
    // If this is a synthetic reply, get the original email ID
    const actualEmailId = (email as any).__originalEmailId || email.id;

    // If we need to fetch the actual email for session checking
    let actualEmail = email;
    if ((email as any).__originalEmailId) {
      // This is a reply, find the root email from the emails list
      const rootEmail = emails.find((e) => e.id === actualEmailId);
      if (rootEmail) {
        actualEmail = rootEmail;
      }
    }

    setSelectedEmailForSession(actualEmail);
    setExtractionSuggestions({});

    // Check if session exists via the 'session_id' property
    const hasSession = (actualEmail as any).session_id;

    if (hasSession) {
      setSessionModalMode("update");
      try {
        // Pre-fill existing session data for editing
        const res = await sessionsApi.getById(hasSession);
        setSessionForm({
          sender_name: res.data.sender_name,
          recipient_name: res.data.recipient_name,
          sender_city: res.data.sender_city,
          recipient_city: res.data.recipient_city,
          package_description: res.data.package_description,
        });
      } catch (e) {
        console.error("Failed to fetch existing session", e);
        // Fallback if fetch fails
        setSessionForm({
          sender_name: actualEmail.sender_name || "",
          package_description: "",
        });
      }
    } else {
      // NEW SESSION - Use AI to extract info from thread
      setSessionModalMode("create");
      setShowSessionModal(true);
      setIsExtractingInfo(true);

      try {
        const response = await emailsApi.extractShipmentInfo(actualEmailId);

        if (response.data.success) {
          const extractedInfo = response.data.extracted_info;

          // Auto-populate form with extracted data
          setSessionForm({
            sender_name:
              extractedInfo.sender_name || actualEmail.sender_name || "",
            recipient_name: extractedInfo.recipient_name || "",
            sender_city: extractedInfo.sender_city || "",
            recipient_city: extractedInfo.recipient_city || "",
            package_description: extractedInfo.package_description || "",
            sender_address:
              extractedInfo.sender_address || extractedInfo.sender_city || "",
            recipient_address:
              extractedInfo.recipient_address ||
              extractedInfo.recipient_city ||
              "",
          });

          // Set suggestions for missing fields
          if (
            response.data.suggestions &&
            Object.keys(response.data.suggestions).length > 0
          ) {
            setExtractionSuggestions(response.data.suggestions);
          }
        }
      } catch (error) {
        console.error("Failed to extract shipment info:", error);
        // Fallback to basic info
        setSessionForm({
          sender_name: actualEmail.sender_name || "",
          package_description: "",
          sender_city: "",
          recipient_city: "",
        });
      } finally {
        setIsExtractingInfo(false);
      }
    }
  };

  const getCleanPreview = (body: string | undefined) => {
    if (!body) return "No content";
    const clean = body
      .replace(/---------- Forwarded message ---------/g, "")
      .replace(/From:.*?>/g, "")
      .replace(/Date:.*?>/g, "")
      .replace(/Subject:.*?>/g, "")
      .replace(/To:.*?>/g, "")
      .replace(/\n/g, " ")
      .trim();
    return clean.substring(0, 120);
  };

  const getCategoryDisplay = (categoryName: string) => {
    const categoryMap: { [key: string]: { label: string; color: string } } = {
      shipping_request: { label: "Shipping", color: "#3b82f6" },
      logistics_inquiry: { label: "Inquiry", color: "#8b5cf6" },
      query: { label: "Query", color: "#8b5cf6" },
      spam: { label: "Spam", color: "#6b7280" },
      other: { label: "Other", color: "#6b7280" },
    };

    const normalize = (str: string) =>
      str.toLowerCase().replace(/[\s_-]+/g, "");
    const normalizedInput = normalize(categoryName);

    const customCat = customCategories.find(
      (c) => normalize(c.name) === normalizedInput
    );

    if (customCat) {
      return { label: customCat.name, color: customCat.color };
    }

    return (
      categoryMap[categoryName.toLowerCase()] || {
        label: categoryName,
        color: "#6b7280",
      }
    );
  };

  const getStatusColor = (status: string, category: string) => {
    // Check both category AND status
    if (category === "spam" || status === "ignored")
      return "bg-slate-100 text-slate-500 border-slate-200";

    switch (status) {
      case "completed":
        return "bg-emerald-100 text-emerald-700 border-emerald-200";
      case "processing":
        return "bg-blue-100 text-blue-700 border-blue-200";
      case "failed":
        return "bg-red-100 text-red-700 border-red-200";
      case "unprocessed":
        return "bg-amber-100 text-amber-700 border-amber-200";
      default:
        return "bg-slate-100 text-slate-700 border-slate-200";
    }
  };

  const formatDate = (dateString: string) => {
    // Backend sends UTC timestamps without 'Z' suffix
    // Append 'Z' to treat as UTC if not already present
    const isoString = dateString.endsWith('Z') ? dateString : dateString + 'Z';
    const date = new Date(isoString);
    return new Intl.DateTimeFormat("en-US", {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
  };

  // --- THREAD CONSTRUCTION ---
  const threads = useMemo(() => {
    const threadMap: { [key: string]: Email[] } = {};

    // NO client-side filtering - backend already filtered by category
    const filteredList = emails;

    filteredList.forEach((email) => {
      const key =
        email.thread_id && email.thread_id.trim() !== ""
          ? email.thread_id
          : `single_${email.message_id}`;
      if (!threadMap[key]) threadMap[key] = [];

      // Add Main Email
      threadMap[key].push(email);

      // Add Nested Replies (Flatten them into the list so they appear in the UI)
      if (email.responses && email.responses.length > 0) {
        email.responses.forEach((response, idx) => {
          // Use a unique ID that won't collide with real email IDs
          const uniqueReplyId = `reply_${email.id}_${response.id}_${idx}`;

          const replyAsEmail: Email = {
            id: uniqueReplyId as any,
            message_id: `reply_${response.id}`,
            thread_id: email.thread_id,
            sender_email: "support@yourcompany.com",
            sender_name: "You",
            subject: email.subject,
            body: response.body,
            category: email.category,
            is_shipping_request: false,
            status: "completed",
            received_at: response.sent_at,
            created_at: response.sent_at,
            updated_at: response.sent_at,
            is_reply: true,
            is_forwarded: false,
            responses: [],
            __originalEmailId: email.id,
          } as Email & { __originalEmailId?: number };

          threadMap[key].push(replyAsEmail);
        });
      }
    });

    const result: EmailThread[] = Object.entries(threadMap).map(
      ([threadId, threadEmails]) => {
        // Sort DESCENDING (Newest First)
        const sortedMessages = threadEmails.sort(
          (a, b) =>
            new Date(b.received_at).getTime() -
            new Date(a.received_at).getTime()
        );

        const latestInteraction = sortedMessages[0];
        const firstEmail = sortedMessages[sortedMessages.length - 1];

        return {
          threadId,
          emails: sortedMessages,
          latestEmail: latestInteraction,
          firstEmail: firstEmail,
        };
      }
    );

    // Sort threads by newest activity
    return result.sort(
      (a, b) =>
        new Date(b.latestEmail.received_at).getTime() -
        new Date(a.latestEmail.received_at).getTime()
    );
  }, [emails]);

  // Shared props object to pass to Mobile Component
  const sharedProps = {
    emails,
    loading,
    customCategories,
    filter,
    setFilter,
    threads,
    expandedThreadId,
    toggleThread,
    replyText,
    setReplyText,
    sendingReply,
    handleSendReply,
    openSessionModal,
    page,
    setPage,
    pageSize,
    showSessionModal,
    setShowSessionModal,
    sessionModalMode,
    sessionForm,
    setSessionForm,
    isSavingSession,
    handleSaveSession,
    isExtractingInfo,
    extractionSuggestions,
  };

  // ==========================================
  // 5. RENDER
  // ==========================================
  return (
    <div className="font-poppins w-full bg-slate-50 min-h-screen">
      {/* --- MOBILE VIEW (Visible on Small Screens) --- */}
      <div className="md:hidden">
        <EmailsMobile {...sharedProps} />
      </div>

      {/* --- DESKTOP VIEW (Visible on Medium+ Screens) --- */}
      <div className="hidden md:block max-w-6xl mx-auto p-4 sm:p-6 space-y-4 sm:space-y-6 text-slate-900">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 sm:gap-4">
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-slate-900 flex items-center gap-2">
              <div className="p-2 bg-slate-900 text-white rounded-lg">
                <Mail size={24} />
              </div>
              Inbox
            </h1>
            <p className="text-slate-500 text-sm mt-1">
              Manage incoming shipping requests and logistics inquiries
            </p>
          </div>

          <div className="flex items-center gap-1 bg-white p-1 rounded-lg border border-slate-200 shadow-sm">
            {["all", "shipping", "query", "spam"].map((f) => (
              <button
                key={f}
                onClick={() => {
                  setFilter(f);
                  setIsCategoryDropdownOpen(false);
                }}
                className={`px-4 py-2 rounded-md text-sm font-medium transition-all capitalize whitespace-nowrap ${
                  filter === f
                    ? "bg-slate-900 text-white shadow-md"
                    : "text-slate-500 hover:text-slate-900 hover:bg-slate-50"
                }`}
              >
                {f === "query" ? "Queries" : f}
              </button>
            ))}

            <div className="w-px h-5 bg-slate-200 mx-1"></div>

            <div className="relative" ref={categoryDropdownRef}>
              <button
                onClick={() =>
                  setIsCategoryDropdownOpen(!isCategoryDropdownOpen)
                }
                className={`px-4 py-2 rounded-md text-sm font-medium transition-all whitespace-nowrap flex items-center gap-2 ${
                  !["all", "shipping", "query", "spam"].includes(filter)
                    ? "bg-slate-900 text-white shadow-md"
                    : "text-slate-500 hover:text-slate-900 hover:bg-slate-50"
                }`}
              >
                <Tag size={14} />
                <span>
                  {!["all", "shipping", "query", "spam"].includes(filter)
                    ? customCategories.find(
                        (c) =>
                          c.name.toLowerCase().replace(/\s+/g, "_") === filter
                      )?.name || "Categories"
                    : "Categories"}
                </span>
                <ChevronDown
                  size={14}
                  className={`transition-transform ${
                    isCategoryDropdownOpen ? "rotate-180" : ""
                  }`}
                />
              </button>

              {isCategoryDropdownOpen && (
                <div className="absolute top-full right-0 mt-2 w-64 bg-white rounded-xl shadow-xl border border-slate-100 z-50 p-2 animate-in fade-in zoom-in-95 duration-100">
                  <div className="text-xs font-bold text-slate-400 px-3 py-2 uppercase tracking-wider">
                    Custom Categories
                  </div>
                  <div className="max-h-64 overflow-y-auto space-y-1">
                    {customCategories.length === 0 ? (
                      <div className="px-3 py-4 text-center text-sm text-slate-400 italic">
                        No custom categories found
                      </div>
                    ) : (
                      customCategories.map((cat) => {
                        const filterValue = cat.name
                          .toLowerCase()
                          .replace(/\s+/g, "_");
                        const isActive = filter === filterValue;
                        return (
                          <button
                            key={cat.id}
                            onClick={() => {
                              setFilter(filterValue);
                              setIsCategoryDropdownOpen(false);
                            }}
                            className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium transition-all flex items-center gap-3 ${
                              isActive
                                ? "bg-slate-50 text-slate-900"
                                : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                            }`}
                          >
                            <div
                              className={`w-2.5 h-2.5 rounded-full ring-2 ring-offset-1 ${
                                isActive
                                  ? "ring-slate-200"
                                  : "ring-transparent"
                              }`}
                              style={{ backgroundColor: cat.color }}
                            />
                            <span className="flex-1 truncate">{cat.name}</span>
                            {isActive && (
                              <CheckCircle2
                                size={14}
                                className="text-slate-900"
                              />
                            )}
                          </button>
                        );
                      })
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Main List */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden min-h-[600px] flex flex-col">
          {/* Table Header */}
          <div className="grid grid-cols-12 gap-6 px-8 py-4 bg-slate-50 border-b border-slate-200 text-xs font-bold text-slate-400 uppercase tracking-wider">
            <div className="col-span-3">Sender Details</div>
            <div className="col-span-6">Message Preview</div>
            <div className="col-span-3 text-right">Status & Date</div>
          </div>

          {loading && emails.length === 0 ? (
            <div className="flex flex-col items-center justify-center flex-grow py-32 gap-4">
              <div className="w-8 h-8 border-4 border-slate-200 border-t-blue-600 rounded-full animate-spin"></div>
              <p className="text-slate-400 text-sm font-medium">
                Syncing mailbox...
              </p>
            </div>
          ) : threads.length === 0 ? (
            <div className="flex flex-col items-center justify-center flex-grow py-32 px-4 text-center">
              <div className="bg-slate-50 p-4 rounded-full mb-4 border border-slate-100">
                <Search className="w-8 h-8 text-slate-300" strokeWidth={1.5} />
              </div>
              <h3 className="text-lg font-semibold text-slate-900">
                No emails found
              </h3>
              <p className="text-slate-500 mt-2">
                Your inbox is empty for this category.
              </p>
            </div>
          ) : (
            <div className="divide-y divide-slate-100 flex-grow">
              {threads.map((thread) => {
                const isExpanded = expandedThreadId === thread.threadId;
                const { latestEmail } = thread;
                const hasSession = (latestEmail as any).session_id;

                return (
                  <div
                    key={thread.threadId}
                    className={`group transition-all duration-300 ${
                      isExpanded
                        ? "bg-slate-50/80 shadow-inner"
                        : "hover:bg-slate-50"
                    }`}
                  >
                    {/* --- Thread Summary Row (Desktop) --- */}
                    <div
                      onClick={() => toggleThread(thread.threadId)}
                      className="p-6 cursor-pointer grid grid-cols-12 gap-6 items-center relative"
                    >
                      {/* Active Indicator */}
                      {isExpanded && (
                        <div className="absolute left-0 top-0 bottom-0 w-1 bg-blue-600 rounded-r-md"></div>
                      )}

                      {/* Sender */}
                      <div className="col-span-12 md:col-span-3 flex items-center gap-4 overflow-hidden">
                        <div
                          className={`w-10 h-10 rounded-full flex items-center justify-center flex-shrink-0 shadow-sm border border-white ${
                            latestEmail.category === "spam"
                              ? "bg-slate-200 text-slate-500"
                              : "bg-blue-100 text-blue-600"
                          }`}
                        >
                          {latestEmail.category === "spam" ? (
                            <AlertCircle size={18} strokeWidth={2} />
                          ) : (
                            <Package size={18} strokeWidth={2} />
                          )}
                        </div>

                        <div className="min-w-0">
                          <p
                            className={`text-sm font-bold truncate text-slate-900`}
                          >
                            {latestEmail.sender_name ||
                              latestEmail.sender_email}
                          </p>
                          <div className="flex items-center gap-2 mt-1">
                            {/* Display BOTH custom category and request type */}
                            {latestEmail.custom_category && (
                              <span
                                className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full font-semibold whitespace-nowrap"
                                style={{
                                  backgroundColor: `${
                                    getCategoryDisplay(
                                      latestEmail.custom_category
                                    ).color
                                  }15`,
                                  color: getCategoryDisplay(
                                    latestEmail.custom_category
                                  ).color,
                                }}
                              >
                                <Tag size={8} />
                                {
                                  getCategoryDisplay(
                                    latestEmail.custom_category
                                  ).label
                                }
                              </span>
                            )}
                          </div>
                        </div>
                      </div>

                      {/* Preview */}
                      <div className="col-span-12 md:col-span-6 min-w-0">
                        <div className="flex items-center gap-2.5 mb-1.5">
                          {thread.emails.length > 1 && (
                            <span className="text-[10px] bg-slate-200 text-slate-700 px-1.5 rounded-md font-bold border border-slate-300">
                              {thread.emails.length}
                            </span>
                          )}
                          <span
                            className={`text-sm truncate ${
                              latestEmail.status === "unprocessed"
                                ? "font-bold text-slate-900"
                                : "text-slate-700"
                            }`}
                          >
                            {latestEmail.subject || "(No Subject)"}
                          </span>
                          {hasSession && (
                            <span className="text-[10px] bg-emerald-100 text-emerald-700 px-1.5 rounded-md font-bold border border-emerald-200 flex items-center gap-1">
                              <CheckCircle2 size={10} /> #{hasSession}
                            </span>
                          )}
                        </div>
                        <p className="text-sm text-slate-400 truncate pr-8 font-normal">
                          {getCleanPreview(latestEmail.body)}
                        </p>
                      </div>

                      {/* Status & Time */}
                      <div className="col-span-12 md:col-span-3 flex items-center justify-between md:justify-end gap-6">
                        <span
                          className={`px-3 py-1 rounded-full text-xs font-bold border ${getStatusColor(
                            latestEmail.status,
                            latestEmail.category as string
                          )} uppercase tracking-wide`}
                        >
                          {latestEmail.category === "spam"
                            ? "Spam"
                            : latestEmail.status.replace("_", " ")}
                        </span>
                        <div className="flex items-center gap-4 text-slate-400">
                          <span className="text-xs font-medium">
                            {formatDate(latestEmail.received_at)}
                          </span>
                          {isExpanded ? (
                            <ChevronUp size={18} className="text-blue-600" />
                          ) : (
                            <ChevronDown
                              size={18}
                              className="group-hover:text-slate-600"
                            />
                          )}
                        </div>
                      </div>
                    </div>

                    {/* --- Expanded Thread View (Desktop) --- */}
                    {isExpanded && (
                      <div className="border-t border-slate-200 animate-in slide-in-from-top-2 duration-300 bg-slate-50/50">
                        {/* 1. Action Header */}
                        <div className="sticky top-0 z-20 bg-white/95 backdrop-blur-md px-8 py-4 border-b border-slate-200 flex justify-between items-center shadow-sm">
                          <div className="flex items-center gap-3 text-sm">
                            <div className="p-2 bg-slate-100 text-slate-600 rounded-lg">
                              <MessageSquare size={18} />
                            </div>
                            <div>
                              <span className="block text-xs font-bold text-slate-400 uppercase tracking-wider">
                                Thread Type
                              </span>
                              <span className="font-bold text-slate-800">
                                General Inquiry
                              </span>
                            </div>
                          </div>

                          <button
                            onClick={() => openSessionModal(latestEmail)}
                            className={`
                                  flex items-center gap-2 px-4 py-2 text-xs font-bold rounded-lg border transition-all shadow-sm
                                  ${
                                    hasSession
                                      ? "bg-white text-emerald-700 border-emerald-200 hover:bg-emerald-50 hover:border-emerald-300"
                                      : "bg-slate-900 text-white border-transparent hover:bg-slate-800 hover:shadow-md"
                                  }
                                `}
                          >
                            {hasSession ? (
                              <>
                                <Truck size={14} /> Shipment #{hasSession}
                              </>
                            ) : (
                              <>
                                <Truck size={14} /> Convert to Shipment
                              </>
                            )}
                          </button>
                        </div>

                        {/* 2. Desktop Reply Box */}
                        <div className="p-6 bg-slate-50/50">
                          <div className="group relative rounded-2xl bg-white shadow-sm transition-all duration-300 focus-within:shadow-md focus-within:-translate-y-0.5">
                            {/* Header */}
                            <div className="px-6 pt-5 flex justify-between items-center">
                              <span className="text-xs font-bold text-blue-900/70 flex items-center gap-2 bg-blue-50 px-3 py-1.5 rounded-full">
                                <CornerDownRight
                                  size={13}
                                  className="text-blue-600"
                                />
                                Reply to{" "}
                                <span className="text-blue-700">
                                  {latestEmail.sender_name || "Customer"}
                                </span>
                              </span>
                              <button className="text-slate-300 hover:text-slate-500 transition-colors">
                                <MoreHorizontal size={18} />
                              </button>
                            </div>

                            {/* Textarea */}
                            <textarea
                              ref={replyBoxRef}
                              value={replyText}
                              onChange={(e) => setReplyText(e.target.value)}
                              placeholder="Type your response..."
                              rows={4}
                              className="w-full text-sm text-slate-700 placeholder-slate-400 px-6 py-4 bg-transparent border-none outline-none focus:ring-0 resize-none leading-relaxed"
                              autoComplete="off"
                              spellCheck="false"
                            />

                            {/* Footer / Toolbar */}
                            <div className="px-6 pb-5 flex justify-between items-center">
                              {/* Left side: Quick Actions */}
                              <div className="flex gap-2 text-slate-400"></div>

                              {/* Right side: Send Button */}
                              <button
                                onClick={() => handleSendReply(latestEmail)}
                                disabled={!replyText.trim() || sendingReply}
                                className={`
            flex items-center gap-2 px-6 py-2.5 text-sm font-semibold rounded-xl transition-all duration-200
            ${
              !replyText.trim() || sendingReply
                ? "bg-slate-100 text-slate-400 cursor-not-allowed"
                : "bg-blue-600 text-white shadow-lg shadow-blue-600/20 hover:bg-blue-700 hover:shadow-blue-600/40 hover:-translate-y-0.5 active:translate-y-0"
            }
          `}
                              >
                                {sendingReply ? (
                                  <>
                                    <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                                    <span>Sending...</span>
                                  </>
                                ) : (
                                  <>
                                    <span>Send Reply</span>
                                    <Send
                                      size={14}
                                      strokeWidth={2.5}
                                      className={
                                        replyText.trim()
                                          ? "translate-x-0.5 transition-transform"
                                          : ""
                                      }
                                    />
                                  </>
                                )}
                              </button>
                            </div>
                          </div>
                        </div>

                        {/* 3. Message List (Stacked) */}
                        <div className="p-8 space-y-8 relative">
                          {/* Timeline Spine */}
                          <div className="absolute left-[47px] top-8 bottom-8 w-0.5 bg-slate-200 z-0"></div>

                          {thread.emails.map((msg) => {
                            const isMe = msg.is_reply;
                            const messageKey =
                              msg.message_id || `email_${msg.id}`;

                            return (
                              <div
                                key={messageKey}
                                className="relative pl-10 z-10 group/msg"
                              >
                                {/* Avatar */}
                                <div
                                  className={`absolute left-0 top-0 w-10 h-10 rounded-full flex items-center justify-center border-2 transition-colors ${
                                    isMe
                                      ? "bg-blue-600 border-white text-white shadow-sm"
                                      : "bg-white border-slate-200 text-slate-500"
                                  }`}
                                >
                                  <User size={16} strokeWidth={2.5} />
                                </div>

                                <div
                                  className={`rounded-2xl border p-6 transition-all duration-200 ${
                                    isMe
                                      ? "bg-blue-50/40 border-blue-100"
                                      : "bg-white border-slate-200 shadow-sm"
                                  }`}
                                >
                                  {/* Email Header */}
                                  <div className="flex items-start justify-between mb-4 pb-4 border-b border-slate-100/80">
                                    <div>
                                      <div className="flex items-center gap-2.5">
                                        <span className="text-sm font-bold text-slate-900">
                                          {isMe
                                            ? "You (Support Team)"
                                            : msg.sender_name ||
                                              msg.sender_email}
                                        </span>
                                        {isMe && (
                                          <span className="text-[10px] bg-blue-100 text-blue-700 px-2 py-0.5 rounded-md font-bold tracking-wide uppercase border border-blue-200">
                                            Staff Reply
                                          </span>
                                        )}
                                      </div>
                                      <div className="text-xs text-slate-400 font-medium mt-1">
                                        {formatDate(msg.received_at)}
                                      </div>
                                    </div>
                                  </div>

                                  {/* Email Body */}
                                  <div className="pl-14">
                                    <EmailBodyRenderer
                                      body={msg.body || ""}
                                      bodyHtml={msg.body_html}
                                    />
                                  </div>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* Pagination */}
          <div className="px-8 py-5 border-t border-slate-200 bg-slate-50 flex justify-between items-center mt-auto">
            <span className="text-sm font-medium text-slate-500">
              Page {page}
            </span>
            <div className="flex gap-3">
              <button
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page === 1}
                className="px-4 py-2 bg-white border border-slate-300 rounded-lg text-sm font-bold text-slate-600 disabled:opacity-50 hover:bg-slate-100 transition-colors shadow-sm"
              >
                Previous
              </button>
              <button
                onClick={() => setPage((p) => p + 1)}
                disabled={emails.length < pageSize}
                className="px-4 py-2 bg-white border border-slate-300 rounded-lg text-sm font-bold text-slate-600 disabled:opacity-50 hover:bg-slate-100 transition-colors shadow-sm"
              >
                Next
              </button>
            </div>
          </div>
        </div>

        {/* Manual Session Modal (Desktop Version) */}
        {showSessionModal && (
          <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-50 p-4 animate-in fade-in duration-200">
            <div className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl max-h-[90vh] overflow-y-auto transform transition-all scale-100 border border-slate-200">
              <div className="px-8 py-6 border-b border-slate-100 flex items-center justify-between sticky top-0 bg-white/95 backdrop-blur z-10">
                <div>
                  <h3 className="text-xl font-black text-slate-900 flex items-center gap-3">
                    <div className="p-2 bg-blue-50 rounded-xl text-blue-600">
                      <Truck size={24} strokeWidth={2} />
                    </div>
                    {sessionModalMode === "update"
                      ? "Update Existing Session"
                      : "Create Shipment Session"}
                  </h3>
                  <p className="text-sm text-slate-500 mt-1 ml-12">
                    {sessionModalMode === "update"
                      ? "Modify details for the existing shipment linked to this thread."
                      : "Convert this inquiry into a new trackable shipment."}
                  </p>
                </div>
                <button
                  onClick={() => setShowSessionModal(false)}
                  className="text-slate-400 hover:text-slate-700 p-2 rounded-full hover:bg-slate-100 transition-colors"
                >
                  <X size={24} />
                </button>
              </div>

              <div className="p-8 space-y-8">
                {/* AI Extraction Loading State */}
                {isExtractingInfo && (
                  <div className="bg-gradient-to-r from-blue-50 to-indigo-50 p-5 rounded-xl border border-blue-200 flex items-center gap-4 animate-pulse">
                    <div className="w-5 h-5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
                    <div>
                      <p className="text-sm text-blue-900 font-bold">
                        AI is analyzing the thread...
                      </p>
                      <p className="text-xs text-blue-700 mt-1">
                        Extracting shipment details automatically
                      </p>
                    </div>
                  </div>
                )}

                {/* Info Banner */}
                {!isExtractingInfo && (
                  <div
                    className={`p-5 rounded-xl border flex items-start gap-4 ${
                      sessionModalMode === "create" &&
                      Object.keys(extractionSuggestions).length > 0
                        ? "bg-amber-50 border-amber-200"
                        : "bg-blue-50 border-blue-100"
                    }`}
                  >
                    <FileText
                      className={`mt-1 flex-shrink-0 ${
                        sessionModalMode === "create" &&
                        Object.keys(extractionSuggestions).length > 0
                          ? "text-amber-600"
                          : "text-blue-600"
                      }`}
                      size={20}
                    />
                    <div>
                      <p
                        className={`text-sm font-semibold mb-1 ${
                          sessionModalMode === "create" &&
                          Object.keys(extractionSuggestions).length > 0
                            ? "text-amber-900"
                            : "text-blue-900"
                        }`}
                      >
                        {sessionModalMode === "create" &&
                        Object.keys(extractionSuggestions).length > 0
                          ? "Additional Information Needed"
                          : sessionModalMode === "create"
                          ? "AI Auto-Populated"
                          : "View Session Details"}
                      </p>
                      <p
                        className={`text-sm leading-relaxed ${
                          sessionModalMode === "create" &&
                          Object.keys(extractionSuggestions).length > 0
                            ? "text-amber-800"
                            : "text-blue-800"
                        }`}
                      >
                        {sessionModalMode === "update"
                          ? "Updating this form will modify the active session."
                          : Object.keys(extractionSuggestions).length > 0
                          ? "AI extracted some information but needs more details. Please fill in the highlighted fields below."
                          : "AI has analyzed the thread and pre-filled available information. Review and edit as needed."}
                      </p>
                    </div>
                  </div>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                  <div className="space-y-2">
                    <label className="text-xs font-bold text-slate-500 uppercase tracking-wide flex items-center gap-2">
                      Sender Name
                      {extractionSuggestions.sender_name && (
                        <span className="text-amber-600 text-[10px] font-bold">
                          REQUIRED
                        </span>
                      )}
                    </label>
                    <input
                      type="text"
                      disabled={isExtractingInfo}
                      className={`w-full border rounded-lg p-3 text-sm focus:ring-2 focus:border-blue-500 outline-none transition-all shadow-sm ${
                        extractionSuggestions.sender_name
                          ? "border-amber-300 bg-amber-50 focus:ring-amber-500"
                          : "border-slate-300 focus:ring-blue-500"
                      } ${
                        isExtractingInfo ? "opacity-50 cursor-not-allowed" : ""
                      }`}
                      placeholder={
                        extractionSuggestions.sender_name || "E.g. John Doe"
                      }
                      value={sessionForm.sender_name || ""}
                      onChange={(e) =>
                        setSessionForm({
                          ...sessionForm,
                          sender_name: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="text-xs font-bold text-slate-500 uppercase tracking-wide">
                      Recipient Name
                    </label>
                    <input
                      type="text"
                      disabled={isExtractingInfo}
                      className={`w-full border border-slate-300 rounded-lg p-3 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none transition-all shadow-sm ${
                        isExtractingInfo ? "opacity-50 cursor-not-allowed" : ""
                      }`}
                      placeholder="E.g. Acme Corp"
                      value={sessionForm.recipient_name || ""}
                      onChange={(e) =>
                        setSessionForm({
                          ...sessionForm,
                          recipient_name: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="text-xs font-bold text-slate-500 uppercase tracking-wide flex items-center gap-2">
                      Origin City
                      {extractionSuggestions.sender_city && (
                        <span className="text-amber-600 text-[10px] font-bold">
                          NEEDED
                        </span>
                      )}
                    </label>
                    <input
                      type="text"
                      disabled={isExtractingInfo}
                      className={`w-full border rounded-lg p-3 text-sm focus:ring-2 focus:border-blue-500 outline-none transition-all shadow-sm ${
                        extractionSuggestions.sender_city
                          ? "border-amber-300 bg-amber-50 focus:ring-amber-500"
                          : "border-slate-300 focus:ring-blue-500"
                      } ${
                        isExtractingInfo ? "opacity-50 cursor-not-allowed" : ""
                      }`}
                      placeholder={
                        extractionSuggestions.sender_city || "E.g. New York"
                      }
                      value={sessionForm.sender_city || ""}
                      onChange={(e) =>
                        setSessionForm({
                          ...sessionForm,
                          sender_city: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="text-xs font-bold text-slate-500 uppercase tracking-wide flex items-center gap-2">
                      Destination City
                      {extractionSuggestions.recipient_city && (
                        <span className="text-amber-600 text-[10px] font-bold">
                          NEEDED
                        </span>
                      )}
                    </label>
                    <input
                      type="text"
                      disabled={isExtractingInfo}
                      className={`w-full border rounded-lg p-3 text-sm focus:ring-2 focus:border-blue-500 outline-none transition-all shadow-sm ${
                        extractionSuggestions.recipient_city
                          ? "border-amber-300 bg-amber-50 focus:ring-amber-500"
                          : "border-slate-300 focus:ring-blue-500"
                      } ${
                        isExtractingInfo ? "opacity-50 cursor-not-allowed" : ""
                      }`}
                      placeholder={
                        extractionSuggestions.recipient_city || "E.g. London"
                      }
                      value={sessionForm.recipient_city || ""}
                      onChange={(e) =>
                        setSessionForm({
                          ...sessionForm,
                          recipient_city: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div className="col-span-1 md:col-span-2 space-y-2">
                    <label className="text-xs font-bold text-slate-500 uppercase tracking-wide flex items-center gap-2">
                      Package Description
                      {extractionSuggestions.package_description && (
                        <span className="text-amber-600 text-[10px] font-bold">
                          REQUIRED
                        </span>
                      )}
                    </label>
                    <textarea
                      disabled={isExtractingInfo}
                      className={`w-full border rounded-lg p-3 text-sm focus:ring-2 focus:border-blue-500 outline-none transition-all shadow-sm min-h-[120px] ${
                        extractionSuggestions.package_description
                          ? "border-amber-300 bg-amber-50 focus:ring-amber-500"
                          : "border-slate-300 focus:ring-blue-500"
                      } ${
                        isExtractingInfo ? "opacity-50 cursor-not-allowed" : ""
                      }`}
                      placeholder={
                        extractionSuggestions.package_description ||
                        "E.g. 5 boxes of electronics, 50kg total. Needs temperature control."
                      }
                      value={sessionForm.package_description || ""}
                      onChange={(e) =>
                        setSessionForm({
                          ...sessionForm,
                          package_description: e.target.value,
                        })
                      }
                    />
                  </div>
                </div>
              </div>

              <div className="px-8 py-6 bg-slate-50 flex justify-end gap-3 border-t border-slate-200">
                <button
                  onClick={() => setShowSessionModal(false)}
                  className="px-6 py-2.5 text-sm text-slate-700 font-bold hover:bg-slate-200 rounded-lg border border-slate-300 bg-white shadow-sm transition-all"
                >
                  Cancel
                </button>
                <button
                  onClick={handleSaveSession}
                  disabled={isSavingSession || !sessionForm.package_description}
                  className="px-8 py-2.5 bg-blue-600 text-white text-sm font-bold rounded-lg hover:bg-blue-700 shadow-md hover:shadow-lg flex items-center gap-2 disabled:opacity-50 disabled:shadow-none transition-all"
                >
                  {isSavingSession ? (
                    <>
                      <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
                      Saving...
                    </>
                  ) : (
                    <>
                      <CheckCircle2 size={18} strokeWidth={2.5} />{" "}
                      {sessionModalMode === "create"
                        ? "Confirm & Create"
                        : "Save Changes"}
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default Emails;