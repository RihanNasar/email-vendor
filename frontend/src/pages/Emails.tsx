import React, {
  useEffect,
  useState,
  useMemo,
  useRef,
  useCallback,
} from "react";
import {
  Search,
  CheckCircle2,
  Truck,
  X,
  FileText,
  Filter,
  HelpCircle,
  AlertCircle,
  Menu,
} from "lucide-react";
import { emailsApi, sessionsApi, configApi } from "../services/api";
import api from "../services/api";
import type { Email, EmailThread, ShipmentSessionCreate } from "../types";
import { useSidebar } from "../App";

import EmailsMobile from "./EmailsMobile";

// --- Components Imported Locally for "Full File" context ---
// Ideally, these should be in separate files (ChatSidebar.tsx, ChatWindow.tsx),
// but if you haven't created those files yet, I will import them.
// Assuming you have updated ChatSidebar and ChatWindow as per previous steps.
import { ChatSidebar } from "../components/ChatSidebar";
import { ChatWindow } from "../components/ChatWindow";

// --- Types ---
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
  const { setSidebarOpen } = useSidebar();
  const [emails, setEmails] = useState<Email[]>([]);
  const [loading, setLoading] = useState(true);
  const [customCategories, setCustomCategories] = useState<CustomCategory[]>(
    []
  );
  const [userEmail, setUserEmail] = useState<string>("support@yourcompany.com");
  const [replyText, setReplyText] = useState("");

  // Filters & Search
  const [filter, setFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [isCategoryDropdownOpen, setIsCategoryDropdownOpen] = useState(false);
  const categoryDropdownRef = useRef<HTMLDivElement>(null);

  // UI State: Selection & Views
  const [expandedThreadId, setExpandedThreadId] = useState<string | null>(null);

  // Reply State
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
  const [pageSize] = useState(50); // High page size for chat context

  // ==========================================
  // 2. API ACTIONS & EFFECTS
  // ==========================================

  const loadCustomCategories = async () => {
    try {
      const response = await api.get("/categories?active_only=true");
      setCustomCategories(response.data);
    } catch (error) {
      console.error("Failed to load custom categories:", error);
    }
  };

  const loadUserEmail = async () => {
    try {
      const response = await configApi.get();
      if (response.data?.email_address) {
        setUserEmail(response.data.email_address);
      }
    } catch (error) {
      console.error("Failed to load user email:", error);
    }
  };

  const loadEmails = useCallback(async () => {
    try {
      setLoading(true);
      const offset = (page - 1) * pageSize;
      // Pass filter to API - backend handles filtering
      const categoryParam = filter !== "all" ? filter : undefined;

      const response = await emailsApi.getAll(categoryParam, pageSize, offset);

      if (Array.isArray(response)) {
        setEmails(response);
      } else if ((response as any).data) {
        setEmails((response as any).data);
      }
    } catch (error) {
      console.error("Failed to load emails:", error);
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, filter]);

  // Initial Load & Polling
  useEffect(() => {
    loadCustomCategories();
    loadUserEmail();
  }, []);

  useEffect(() => {
    loadEmails();
    const interval = setInterval(loadEmails, 15000); // Poll every 15s
    return () => clearInterval(interval);
  }, [loadEmails]);

  // Reset page on filter change
  useEffect(() => {
    setPage(1);
  }, [filter]);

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

  // ==========================================
  // 3. THREAD CONSTRUCTION LOGIC
  // ==========================================

  const threads = useMemo(() => {
    const threadMap: { [key: string]: Email[] } = {};
    const filteredList = emails; // API already filtered this list

    filteredList.forEach((email) => {
      const key =
        email.thread_id && email.thread_id.trim() !== ""
          ? email.thread_id
          : `single_${email.message_id}`;

      if (!threadMap[key]) threadMap[key] = [];

      // Add Main Email
      threadMap[key].push(email);

      // Add Nested Replies (Flattening)
      if (email.responses && email.responses.length > 0) {
        email.responses.forEach((response, idx) => {
          const uniqueReplyId = `reply_${email.id}_${response.id}_${idx}`;
          const replyAsEmail: Email = {
            id: uniqueReplyId as any,
            message_id: `reply_${response.id}`,
            thread_id: email.thread_id,
            sender_email: userEmail,
            sender_name: "You",
            subject: email.subject,
            body: response.body,
            category: email.category,
            status: "completed",
            received_at: response.sent_at,
            created_at: response.sent_at,
            updated_at: response.sent_at,
            is_reply: true,
            attachment_count: response.attachment_count,
            attachment_info: response.attachment_info,
            responses: [],
            __originalEmailId: email.id,
          } as any;

          threadMap[key].push(replyAsEmail);
        });
      }
    });

    const result: EmailThread[] = Object.entries(threadMap).map(
      ([threadId, threadEmails]) => {
        // Sort Ascending (Oldest First) for Chat View bubbling
        const sortedMessages = threadEmails.sort(
          (a, b) =>
            new Date(a.received_at).getTime() -
            new Date(b.received_at).getTime()
        );

        const latestEmail = sortedMessages[sortedMessages.length - 1];
        const firstEmail = sortedMessages[0];

        return {
          threadId,
          emails: sortedMessages,
          latestEmail: latestEmail,
          firstEmail: firstEmail,
        };
      }
    );

    // Sort threads by newest activity (Descending) for Sidebar
    return result.sort(
      (a, b) =>
        new Date(b.latestEmail.received_at).getTime() -
        new Date(a.latestEmail.received_at).getTime()
    );
  }, [emails, userEmail]);

  // Client-side Search Filtering
  const displayThreads = useMemo(() => {
    if (!searchQuery) return threads;
    const lowerQ = searchQuery.toLowerCase();
    return threads.filter(
      (t) =>
        t.latestEmail.sender_name?.toLowerCase().includes(lowerQ) ||
        t.latestEmail.subject?.toLowerCase().includes(lowerQ) ||
        t.latestEmail.body?.toLowerCase().includes(lowerQ)
    );
  }, [threads, searchQuery]);

  const selectedThread =
    displayThreads.find((t) => t.threadId === expandedThreadId) || null;

  // ==========================================
  // 4. ACTION HANDLERS
  // ==========================================

  const handleSendReply = async (latestEmail: Email, content: string, files?: File[], cc?: string[], bcc?: string[]) => {
    if (!content.trim()) return;

    try {
      setSendingReply(true);
      // Find root email ID
      const rootEmailId =
        (latestEmail as any).__originalEmailId || latestEmail.id;

      // Use appropriate API based on whether files are attached
      if (files && files.length > 0) {
        await emailsApi.replyWithAttachments(rootEmailId, content.trim(), files, cc, bcc);
        console.log(`Sent reply with ${files.length} attachment(s)`);
      } else {
        await emailsApi.reply(rootEmailId, content.trim(), cc, bcc);
      }

      await loadEmails(); // Refresh UI
    } catch (error) {
      console.error("Failed to send reply:", error);
      alert("Failed to send reply. Please try again.");
    } finally {
      setSendingReply(false);
    }
  };

  const openSessionModal = async (email: Email) => {
    const actualEmailId = (email as any).__originalEmailId || email.id;

    // Find real object if clicking a synthetic reply
    let actualEmail = email;
    if ((email as any).__originalEmailId) {
      const found = emails.find((e) => e.id === actualEmailId);
      if (found) actualEmail = found;
    }

    setSelectedEmailForSession(actualEmail);
    setExtractionSuggestions({});

    const hasSession = (actualEmail as any).session_id;

    if (hasSession) {
      // UPDATE MODE
      setSessionModalMode("update");
      try {
        const res = await sessionsApi.getById(hasSession);
        setSessionForm({
          sender_name: res.data.sender_name,
          recipient_name: res.data.recipient_name,
          sender_city: res.data.sender_city,
          recipient_city: res.data.recipient_city,
          package_description: res.data.package_description,
        });
      } catch (e) {
        setSessionForm({
          sender_name: actualEmail.sender_name || "",
          package_description: "",
        });
      }
    } else {
      // CREATE MODE
      setSessionModalMode("create");
      setSessionForm({});
      setShowSessionModal(true);
      setIsExtractingInfo(true);

      try {
        const response = await emailsApi.extractShipmentInfo(actualEmailId);
        if (response.data.success) {
          const extractedInfo = response.data.extracted_info;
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
          if (response.data.suggestions) {
            setExtractionSuggestions(response.data.suggestions);
          }
        }
      } catch (error) {
        console.error("Failed to extract info", error);
        setSessionForm({ sender_name: actualEmail.sender_name || "" });
      } finally {
        setIsExtractingInfo(false);
      }
    }
    setShowSessionModal(true);
  };

  const handleSaveSession = async () => {
    if (!selectedEmailForSession) return;
    if (!sessionForm.sender_name || !sessionForm.package_description) {
      alert("Sender Name and Package Description are required.");
      return;
    }

    try {
      setIsSavingSession(true);
      const payload: ShipmentSessionCreate = {
        email_id: selectedEmailForSession.id,
        sender_name: sessionForm.sender_name,
        package_description: sessionForm.package_description,
        recipient_name: sessionForm.recipient_name || "",
        sender_city: sessionForm.sender_city || "",
        recipient_city: sessionForm.recipient_city || "",
        sender_address: sessionForm.sender_city || "",
        recipient_address: sessionForm.recipient_city || "",
        sender_country: "",
        recipient_country: "",
        package_weight: "",
        service_type: "Standard",
      };

      await sessionsApi.create(payload);
      setShowSessionModal(false);
      setSessionForm({});
      loadEmails(); // Reload to show truck icon
      alert(
        `Session ${
          sessionModalMode === "create" ? "created" : "updated"
        } successfully!`
      );
    } catch (error) {
      console.error("Failed to save session", error);
      alert("Failed to save session.");
    } finally {
      setIsSavingSession(false);
    }
  };

  // Mobile reply handler
  const handleMobileReply = async (email: Email) => {
    if (!replyText || !replyText.trim() || sendingReply) return;

    try {
      await handleSendReply(email, replyText);
      setReplyText("");
    } catch (error) {
      console.error("Failed to send mobile reply:", error);
    }
  };

  // Shared props for mobile component
  const sharedProps = {
    emails,
    loading,
    customCategories,
    filter,
    setFilter,
    setSidebarOpen,
    threads,
    expandedThreadId,
    toggleThread: setExpandedThreadId,
    replyText,
    setReplyText,
    sendingReply,
    handleSendReply: handleMobileReply,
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
    <div className="font-poppins w-full bg-white h-screen flex flex-col overflow-hidden">
      {/* --- Mobile View (Hidden on Desktop) --- */}
      <div className="md:hidden h-full">
        <EmailsMobile {...sharedProps} />
      </div>

      {/* --- Desktop View --- */}
      <div className="hidden md:flex flex-col h-screen w-full">
        {/* Main Interface: Sidebar + Chat Window */}
        <div className="flex-1 flex min-h-0 h-full p-4 gap-4">
          {/* LEFT SIDEBAR (Inbox List) */}
          <div className="w-[380px] bg-white flex flex-col z-10">
            {/* Sidebar Header & Filter */}
            <div className="px-4 py-3 border-b border-slate-200 bg-white">
              <div className="flex items-center justify-between mb-4">
                <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
                  Inbox{" "}
                  <span className="text-xs font-bold text-slate-500 bg-slate-100 px-2 py-0.5 rounded-full">
                    {displayThreads.length}
                  </span>
                </h1>

                {/* Filter Dropdown */}
                <div className="relative" ref={categoryDropdownRef}>
                  <button
                    onClick={() =>
                      setIsCategoryDropdownOpen(!isCategoryDropdownOpen)
                    }
                    className={`p-2 rounded-full transition-colors ${
                      filter !== "all"
                        ? "bg-blue-50 text-blue-600"
                        : "hover:bg-slate-100 text-slate-400"
                    }`}
                  >
                    <Filter size={20} />
                  </button>
                  {isCategoryDropdownOpen && (
                    <div className="absolute top-full right-0 mt-2 w-56 bg-white rounded-xl shadow-xl border border-slate-100 z-50 p-2 animate-in fade-in zoom-in-95 duration-100">
                      <div className="text-[10px] font-bold text-slate-400 px-3 py-2 uppercase tracking-wider">
                        Filter By
                      </div>
                      <button
                        onClick={() => {
                          setFilter("all");
                          setIsCategoryDropdownOpen(false);
                        }}
                        className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium ${
                          filter === "all"
                            ? "bg-blue-100 text-blue-900"
                            : "hover:bg-slate-50"
                        }`}
                      >
                        All Messages
                      </button>

                      <div className="h-px bg-slate-100 my-2" />
                      <div className="text-[10px] font-bold text-slate-400 px-3 py-1 uppercase tracking-wider">
                        Standard
                      </div>

                      {/* Freight Forwarding */}
                      <button
                        onClick={() => {
                          setFilter("freight_quote");
                          setIsCategoryDropdownOpen(false);
                        }}
                        className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium flex items-center gap-2 ${
                          filter === "freight_quote"
                            ? "bg-blue-100 text-blue-900"
                            : "hover:bg-slate-50"
                        }`}
                      >
                        <Truck size={14} className="text-blue-600" />
                        Freight Forwarding
                      </button>

                      {/* Customs Clearance */}
                      <button
                        onClick={() => {
                          setFilter("customs_inquiry");
                          setIsCategoryDropdownOpen(false);
                        }}
                        className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium flex items-center gap-2 ${
                          filter === "customs_inquiry"
                            ? "bg-green-100 text-green-900"
                            : "hover:bg-slate-50"
                        }`}
                      >
                        <FileText size={14} className="text-green-600" />
                        Customs Clearance
                      </button>

                      {/* Shipping */}
                      <button
                        onClick={() => {
                          setFilter("shipping");
                          setIsCategoryDropdownOpen(false);
                        }}
                        className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium flex items-center gap-2 ${
                          filter === "shipping"
                            ? "bg-blue-100 text-blue-900"
                            : "hover:bg-slate-50"
                        }`}
                      >
                        <Truck size={14} className="text-blue-400" />
                        Shipping (General)
                      </button>

                      {/* Query/Inquiry */}
                      <button
                        onClick={() => {
                          setFilter("query");
                          setIsCategoryDropdownOpen(false);
                        }}
                        className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium flex items-center gap-2 ${
                          filter === "query"
                            ? "bg-blue-100 text-blue-900"
                            : "hover:bg-slate-50"
                        }`}
                      >
                        <HelpCircle size={14} className="text-blue-600" />
                        Inquiry
                      </button>

                      {/* Custom Categories */}
                      {customCategories.length > 0 && (
                        <>
                          <div className="h-px bg-slate-100 my-2" />
                          <div className="text-[10px] font-bold text-slate-400 px-3 py-1 uppercase tracking-wider">
                            Custom
                          </div>
                          {customCategories.map((cat) => (
                            <button
                              key={cat.id}
                              onClick={() => {
                                setFilter(
                                  cat.name.toLowerCase().replace(/\s+/g, "_")
                                );
                                setIsCategoryDropdownOpen(false);
                              }}
                              className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium hover:bg-slate-50 flex items-center gap-2 ${
                                filter ===
                                cat.name.toLowerCase().replace(/\s+/g, "_")
                                  ? "bg-slate-100"
                                  : ""
                              }`}
                            >
                              <span
                                className="w-2 h-2 rounded-full"
                                style={{ backgroundColor: cat.color }}
                              />
                              {cat.name}
                            </button>
                          ))}
                        </>
                      )}

                      {/* Spam */}
                      <div className="h-px bg-slate-100 my-2" />
                      <button
                        onClick={() => {
                          setFilter("spam");
                          setIsCategoryDropdownOpen(false);
                        }}
                        className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium flex items-center gap-2 ${
                          filter === "spam"
                            ? "bg-slate-100 text-slate-900"
                            : "hover:bg-slate-50 text-slate-500"
                        }`}
                      >
                        <AlertCircle size={14} className="text-slate-400" />
                        Spam
                      </button>
                    </div>
                  )}
                </div>
              </div>

              {/* Search Bar */}
              <div className="relative group">
                <Search
                  className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 group-focus-within:text-blue-500 transition-colors"
                  size={18}
                />
                <input
                  type="text"
                  placeholder="Search name, subject..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-10 pr-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-blue-100 focus:border-blue-400 transition-all placeholder:text-slate-400"
                />
              </div>
            </div>

            {/* Thread List */}
            <div className="flex-1 overflow-hidden relative">
              {loading && emails.length === 0 ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center space-y-3">
                  <div className="w-8 h-8 border-4 border-slate-200 border-t-blue-600 rounded-full animate-spin"></div>
                  <p className="text-xs text-slate-400 font-medium">
                    Syncing...
                  </p>
                </div>
              ) : (
                <ChatSidebar
                  threads={displayThreads}
                  selectedThreadId={expandedThreadId}
                  onSelectThread={setExpandedThreadId}
                  customCategories={customCategories}
                />
              )}
            </div>
          </div>

          {/* RIGHT SIDE: Chat Window */}
          <div className="flex-1 min-w-0 bg-white flex flex-col relative z-0">
            <ChatWindow
              thread={selectedThread}
              onReply={async (text, files, cc, bcc) => {
                if (selectedThread) {
                  await handleSendReply(selectedThread.latestEmail, text, files, cc, bcc);
                }
              }}
              onOpenSessionModal={openSessionModal}
              sendingReply={sendingReply}
            />
          </div>
        </div>

        {/* --- Session Modal (Portal) --- */}
        {showSessionModal && (
          <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-[100] p-4 animate-in fade-in duration-200">
            <div className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl max-h-[90vh] overflow-y-auto border border-slate-200 flex flex-col">
              {/* Header */}
              <div className="px-8 py-5 border-b border-slate-100 flex items-center justify-between sticky top-0 bg-white/95 backdrop-blur z-10">
                <div>
                  <h3 className="text-xl font-black text-slate-900 flex items-center gap-3 font-poppins">
                    <div className="p-2 bg-blue-50 rounded-xl text-blue-600">
                      <Truck size={24} strokeWidth={2} />
                    </div>
                    {sessionModalMode === "update"
                      ? "Update " + (selectedEmailForSession?.category === "customs_inquiry" || selectedEmailForSession?.category === "clearance_request" ? "Customs Clearance" : "Freight Quote")
                      : "Create " + (selectedEmailForSession?.category === "customs_inquiry" || selectedEmailForSession?.category === "clearance_request" ? "Customs Clearance" : "Freight Quote")}
                  </h3>
                  <p className="text-xs text-slate-500 mt-1 ml-12 font-medium font-poppins">
                    {sessionModalMode === "update"
                      ? "Modify existing order details."
                      : "Convert this inquiry into a trackable order."}
                  </p>
                </div>
                <button
                  onClick={() => setShowSessionModal(false)}
                  className="text-slate-400 hover:text-slate-700 p-2 rounded-full hover:bg-slate-100 transition-colors"
                >
                  <X size={24} />
                </button>
              </div>

              {/* Body */}
              <div className="p-8 space-y-6">
                {isExtractingInfo ? (
                  <div className="bg-gradient-to-r from-blue-50 to-purple-50 p-5 rounded-xl border border-blue-200 flex items-center gap-4 animate-pulse">
                    <div className="w-5 h-5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
                    <div>
                      <p className="text-sm text-blue-900 font-bold font-poppins">
                        AI Analyzing...
                      </p>
                      <p className="text-xs text-blue-700 mt-1 font-poppins">
                        Extracting names, addresses, and details.
                      </p>
                    </div>
                  </div>
                ) : (
                  <div
                    className={`p-4 rounded-xl border flex items-start gap-4 ${
                      sessionModalMode === "create" &&
                      Object.keys(extractionSuggestions).length > 0
                        ? "bg-amber-50 border-amber-200"
                        : "bg-slate-50 border-slate-100"
                    }`}
                  >
                    <FileText
                      className={`mt-0.5 flex-shrink-0 ${
                        sessionModalMode === "create" &&
                        Object.keys(extractionSuggestions).length > 0
                          ? "text-amber-600"
                          : "text-slate-400"
                      }`}
                      size={18}
                    />
                    <div className="font-poppins">
                      <p
                        className={`text-xs font-bold mb-1 ${
                          sessionModalMode === "create" &&
                          Object.keys(extractionSuggestions).length > 0
                            ? "text-amber-900"
                            : "text-slate-700"
                        }`}
                      >
                        {sessionModalMode === "create" &&
                        Object.keys(extractionSuggestions).length > 0
                          ? "Missing Information"
                          : "Shipment Details"}
                      </p>
                      <p className="text-xs text-slate-600 leading-relaxed">
                        {Object.keys(extractionSuggestions).length > 0
                          ? "AI extracted some info but needs help. Please fill in the highlighted fields."
                          : "AI has pre-filled the form. Please review before saving."}
                      </p>
                    </div>
                  </div>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-5 font-poppins">
                  {/* Form Inputs */}
                  <div className="space-y-1.5">
                    <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wide">
                      Sender Name{" "}
                      {extractionSuggestions.sender_name && (
                        <span className="text-amber-600">*</span>
                      )}
                    </label>
                    <input
                      type="text"
                      disabled={isExtractingInfo}
                      className={`w-full border rounded-lg p-2.5 text-sm outline-none transition-all shadow-sm focus:ring-2 focus:border-blue-500 ${
                        extractionSuggestions.sender_name
                          ? "border-amber-300 bg-amber-50"
                          : "border-slate-300"
                      }`}
                      value={sessionForm.sender_name || ""}
                      onChange={(e) =>
                        setSessionForm({
                          ...sessionForm,
                          sender_name: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wide">
                      Recipient Name
                    </label>
                    <input
                      type="text"
                      disabled={isExtractingInfo}
                      className="w-full border border-slate-300 rounded-lg p-2.5 text-sm outline-none transition-all shadow-sm focus:ring-2 focus:border-blue-500"
                      value={sessionForm.recipient_name || ""}
                      onChange={(e) =>
                        setSessionForm({
                          ...sessionForm,
                          recipient_name: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wide">
                      Origin City{" "}
                      {extractionSuggestions.sender_city && (
                        <span className="text-amber-600">*</span>
                      )}
                    </label>
                    <input
                      type="text"
                      disabled={isExtractingInfo}
                      className={`w-full border rounded-lg p-2.5 text-sm outline-none transition-all shadow-sm focus:ring-2 focus:border-blue-500 ${
                        extractionSuggestions.sender_city
                          ? "border-amber-300 bg-amber-50"
                          : "border-slate-300"
                      }`}
                      value={sessionForm.sender_city || ""}
                      onChange={(e) =>
                        setSessionForm({
                          ...sessionForm,
                          sender_city: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wide">
                      Destination City{" "}
                      {extractionSuggestions.recipient_city && (
                        <span className="text-amber-600">*</span>
                      )}
                    </label>
                    <input
                      type="text"
                      disabled={isExtractingInfo}
                      className={`w-full border rounded-lg p-2.5 text-sm outline-none transition-all shadow-sm focus:ring-2 focus:border-blue-500 ${
                        extractionSuggestions.recipient_city
                          ? "border-amber-300 bg-amber-50"
                          : "border-slate-300"
                      }`}
                      value={sessionForm.recipient_city || ""}
                      onChange={(e) =>
                        setSessionForm({
                          ...sessionForm,
                          recipient_city: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div className="col-span-1 md:col-span-2 space-y-1.5">
                    <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wide">
                      Package Description{" "}
                      {extractionSuggestions.package_description && (
                        <span className="text-amber-600">*</span>
                      )}
                    </label>
                    <textarea
                      disabled={isExtractingInfo}
                      className={`w-full border rounded-lg p-3 text-sm outline-none transition-all shadow-sm min-h-[100px] resize-none focus:ring-2 focus:border-blue-500 ${
                        extractionSuggestions.package_description
                          ? "border-amber-300 bg-amber-50"
                          : "border-slate-300"
                      }`}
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

              {/* Footer */}
              <div className="px-8 py-5 bg-slate-50 flex justify-end gap-3 border-t border-slate-200 mt-auto">
                <button
                  onClick={() => setShowSessionModal(false)}
                  className="px-6 py-2.5 text-sm text-slate-600 font-bold hover:bg-slate-200 rounded-lg transition-all font-poppins"
                >
                  Cancel
                </button>
                <button
                  onClick={handleSaveSession}
                  disabled={isSavingSession || !sessionForm.package_description}
                  className="px-8 py-2.5 bg-blue-600 text-white text-sm font-bold rounded-lg hover:bg-blue-700 shadow-md hover:shadow-lg flex items-center gap-2 disabled:opacity-50 disabled:shadow-none transition-all font-poppins"
                >
                  {isSavingSession ? (
                    <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
                  ) : (
                    <>
                      <CheckCircle2 size={16} /> Save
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
