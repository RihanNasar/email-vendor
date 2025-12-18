import React, { useRef, useEffect } from "react";
import {
  Search,
  CheckCircle2,
  Package,
  Send,
  Truck,
  User,
  X,
  AlertCircle,
  MessageSquare,
} from "lucide-react";
import type { Email, EmailThread } from "../types";
import EmailBodyRenderer from "../components/EmailBodyRenderer";

// Interface matches the props passed from the parent Emails.tsx
interface Props {
  emails: Email[];
  loading: boolean;
  customCategories: any[]; // Using any[] to avoid circular dependency issues with the parent file
  filter: string;
  setFilter: (f: string) => void;
  threads: EmailThread[];
  expandedThreadId: string | null;
  toggleThread: (id: string) => void;
  replyText: string;
  setReplyText: (t: string) => void;
  sendingReply: boolean;
  handleSendReply: (email: Email) => void;
  openSessionModal: (email: Email) => void;
  page: number;
  setPage: (p: any) => void;
  pageSize: number;
  showSessionModal: boolean;
  setShowSessionModal: (s: boolean) => void;
  sessionModalMode: "create" | "update";
  sessionForm: any;
  setSessionForm: (f: any) => void;
  isSavingSession: boolean;
  handleSaveSession: () => void;
  isExtractingInfo: boolean;
  extractionSuggestions: Record<string, string>;
}

const EmailsMobile: React.FC<Props> = ({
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
  showSessionModal,
  setShowSessionModal,
  sessionForm,
  setSessionForm,
  isSavingSession,
  handleSaveSession,
  isExtractingInfo,
  extractionSuggestions,
}) => {
  const replyBoxRef = useRef<HTMLTextAreaElement>(null);

  // Auto-focus reply box when a thread is expanded
  useEffect(() => {
    if (expandedThreadId && replyBoxRef.current) {
      setTimeout(() => {
        replyBoxRef.current?.scrollIntoView({ behavior: "smooth" });
        replyBoxRef.current?.focus();
      }, 300);
    }
  }, [expandedThreadId]);

  // Helper for status colors
  const getStatusColor = (status: string, category: string) => {
    if (category === "spam" || status === "ignored")
      return "bg-slate-100 text-slate-500 border-slate-200";
    switch (status) {
      case "completed":
        return "bg-emerald-100 text-emerald-700 border-emerald-200";
      case "processing":
        return "bg-blue-100 text-blue-700 border-blue-200";
      case "failed":
        return "bg-red-100 text-red-700 border-red-200";
      default:
        return "bg-amber-100 text-amber-700 border-amber-200";
    }
  };

  const formatDate = (dateString: string) => {
    // Backend sends UTC timestamps without 'Z' suffix
    // Append 'Z' to treat as UTC if not already present
    const isoString = dateString.endsWith('Z') ? dateString : dateString + 'Z';
    const date = new Date(isoString);
    const now = new Date();
    const isToday = date.toDateString() === now.toDateString();
    return new Intl.DateTimeFormat("en-US", {
      month: "short",
      day: "numeric",
      hour: isToday ? "2-digit" : undefined,
      minute: isToday ? "2-digit" : undefined,
    }).format(date);
  };

  return (
    <div className="pb-24 bg-slate-50 min-h-screen font-poppins">
      {/* ==========================================
          1. MOBILE HEADER & FILTERS
      ========================================== */}
      <div className="bg-white px-4 pt-4 pb-2 sticky top-0 z-30 shadow-sm border-b border-slate-100">
        <div className="flex justify-between items-center mb-4">
          <h1 className="text-xl font-bold text-slate-900 flex items-center gap-2">
            Inbox
          </h1>
          <div className="p-2 bg-slate-50 rounded-full border border-slate-100 active:bg-slate-100 transition-colors">
            <Search size={20} className="text-slate-400" />
          </div>
        </div>

        {/* Horizontal Scrollable Tabs */}
        <div className="flex gap-2 overflow-x-auto pb-2 scrollbar-hide -mx-4 px-4">
          {[
            { value: "all", label: "All" },
            { value: "shipping", label: "Shipping" },
            { value: "query", label: "Queries" },
            { value: "spam", label: "Spam" },
            ...customCategories.map((c) => ({
              value: c.name.toLowerCase().replace(/\s+/g, "_"),
              label: c.name,
            })),
          ].map((filterOption) => {
            const isActive = filter === filterOption.value;

            return (
              <button
                key={filterOption.value}
                onClick={() => setFilter(filterOption.value)}
                className={`px-4 py-2 rounded-full text-xs font-semibold whitespace-nowrap transition-all border ${
                  isActive
                    ? "bg-slate-900 text-white border-slate-900 shadow-md transform scale-105"
                    : "bg-white text-slate-600 border-slate-200"
                }`}
              >
                {filterOption.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* ==========================================
          2. EMAIL LIST
      ========================================== */}
      <div className="px-4 py-4 space-y-4">
        {loading && threads.length === 0 ? (
          <div className="flex flex-col justify-center items-center py-20 gap-4">
            <div className="animate-spin w-8 h-8 border-4 border-blue-600 border-t-transparent rounded-full" />
            <p className="text-slate-400 text-sm font-medium">Syncing...</p>
          </div>
        ) : threads.length === 0 ? (
          <div className="text-center py-20 animate-in fade-in zoom-in-95 duration-300">
            <div className="bg-slate-100 w-16 h-16 rounded-full flex items-center justify-center mx-auto mb-3 border border-slate-200">
              <Search className="text-slate-300" size={32} />
            </div>
            <h3 className="text-slate-900 font-semibold mb-1">
              No emails found
            </h3>
            <p className="text-slate-400 text-sm">Try changing your filters.</p>
          </div>
        ) : (
          threads.map((thread) => {
            const { latestEmail } = thread;
            const isExpanded = expandedThreadId === thread.threadId;
            const hasSession = (latestEmail as any).session_id;

            return (
              <div
                key={thread.threadId}
                className={`bg-white rounded-2xl border transition-all duration-300 overflow-hidden ${
                  isExpanded
                    ? "border-blue-200 shadow-md ring-1 ring-blue-100"
                    : "border-slate-200 shadow-sm"
                }`}
              >
                {/* --- Card Summary (Always Visible) --- */}
                <div
                  onClick={() => toggleThread(thread.threadId)}
                  className="p-4 active:bg-slate-50 transition-colors cursor-pointer"
                >
                  <div className="flex justify-between items-start mb-3">
                    <div className="flex items-center gap-3">
                      <div
                        className={`w-10 h-10 rounded-full flex items-center justify-center text-white font-bold shrink-0 shadow-sm ${
                          latestEmail.category === "spam"
                            ? "bg-slate-300"
                            : "bg-blue-600"
                        }`}
                      >
                        {latestEmail.category === "spam" ? (
                          <AlertCircle size={18} />
                        ) : latestEmail.sender_name ? (
                          latestEmail.sender_name[0].toUpperCase()
                        ) : (
                          <User size={18} />
                        )}
                      </div>
                      <div className="overflow-hidden">
                        <h3 className="font-bold text-sm text-slate-900 truncate pr-2 w-40 sm:w-auto">
                          {latestEmail.sender_name || latestEmail.sender_email}
                        </h3>
                        <p className="text-[10px] text-slate-400 font-medium">
                          {formatDate(latestEmail.received_at)}
                        </p>
                      </div>
                    </div>

                    {/* Status Badge */}
                    <span
                      className={`text-[10px] px-2 py-1 rounded-full font-bold uppercase tracking-wide border ${getStatusColor(
                        latestEmail.status,
                        latestEmail.category as string
                      )} bg-opacity-20`}
                    >
                      {latestEmail.status.replace("_", " ")}
                    </span>
                  </div>

                  <h4
                    className={`text-sm mb-1.5 truncate ${
                      latestEmail.status === "unprocessed"
                        ? "font-bold text-slate-900"
                        : "text-slate-700"
                    }`}
                  >
                    {latestEmail.subject || "(No Subject)"}
                  </h4>
                  <p className="text-xs text-slate-500 line-clamp-2 leading-relaxed">
                    {latestEmail.body
                      ? latestEmail.body.substring(0, 100).replace(/\n/g, " ")
                      : "No content"}
                    ...
                  </p>

                  {/* Badges Row */}
                  <div className="flex gap-2 mt-3 overflow-hidden flex-wrap">
                    {hasSession && (
                      <span className="flex items-center gap-1 text-[10px] bg-emerald-50 text-emerald-700 px-2 py-1 rounded-md border border-emerald-100 font-bold">
                        <Truck size={10} /> #{hasSession}
                      </span>
                    )}
                    {latestEmail.is_shipping_request && (
                      <span className="flex items-center gap-1 text-[10px] bg-blue-50 text-blue-700 px-2 py-1 rounded-md border border-blue-100 font-bold">
                        <Package size={10} /> Shipping Request
                      </span>
                    )}
                    {thread.emails.length > 1 && (
                      <span className="flex items-center gap-1 text-[10px] bg-slate-100 text-slate-600 px-2 py-1 rounded-md border border-slate-200 font-bold">
                        <MessageSquare size={10} /> {thread.emails.length} Msgs
                      </span>
                    )}
                  </div>
                </div>

                {/* --- Expanded View (Accordion) --- */}
                {isExpanded && (
                  <div className="border-t border-slate-100 bg-slate-50/50 animate-in slide-in-from-top-2">
                    {/* Action Bar */}
                    <div className="p-3 bg-white border-b border-slate-100 flex justify-between items-center shadow-sm relative z-10">
                      <span className="text-xs font-bold text-slate-400 uppercase tracking-wider pl-1">
                        Actions
                      </span>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          openSessionModal(latestEmail);
                        }}
                        className={`flex items-center gap-2 text-xs font-bold px-4 py-2 rounded-lg shadow-sm transition-all active:scale-95 ${
                          hasSession
                            ? "bg-white border border-emerald-200 text-emerald-700"
                            : "bg-slate-900 text-white"
                        }`}
                      >
                        {hasSession ? (
                          <>
                            <CheckCircle2 size={12} /> View Shipment
                          </>
                        ) : (
                          <>
                            <Truck size={12} /> Create Shipment
                          </>
                        )}
                      </button>
                    </div>

                    {/* Thread Messages (Chat Style) */}
                    <div className="p-3 space-y-4 max-h-[400px] overflow-y-auto">
                      {thread.emails.map((msg) => {
                        const isMe = msg.is_reply;
                        return (
                          <div
                            key={msg.id}
                            className={`flex flex-col ${
                              isMe ? "items-end" : "items-start"
                            }`}
                          >
                            <div
                              className={`max-w-[90%] rounded-2xl p-4 text-sm shadow-sm ${
                                isMe
                                  ? "bg-blue-600 text-white rounded-br-none"
                                  : "bg-white border border-slate-200 text-slate-700 rounded-bl-none"
                              }`}
                            >
                              {!isMe && (
                                <p className="text-xs font-bold mb-1 opacity-70 text-slate-900">
                                  {msg.sender_name || msg.sender_email}
                                </p>
                              )}
                              <div
                                className={
                                  isMe ? "text-blue-50" : "text-slate-600"
                                }
                              >
                                <EmailBodyRenderer
                                  body={msg.body || ""}
                                  bodyHtml={msg.body_html}
                                />
                              </div>
                              <p
                                className={`text-[10px] mt-2 text-right opacity-60 ${
                                  isMe ? "text-white" : "text-slate-400"
                                }`}
                              >
                                {formatDate(msg.received_at)}
                              </p>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {/* Quick Reply Box */}
                    <div className="p-3 bg-white border-t border-slate-200 sticky bottom-0 z-20">
                      <div className="relative">
                        <textarea
                          ref={replyBoxRef}
                          value={replyText}
                          onChange={(e) => setReplyText(e.target.value)}
                          placeholder="Write a reply..."
                          rows={1}
                          className="w-full bg-slate-100 rounded-2xl px-4 py-3 text-sm focus:ring-2 focus:ring-blue-500 outline-none pr-12 min-h-[50px] max-h-[120px] resize-none border-none placeholder-slate-400 text-slate-700"
                        />
                        <button
                          onClick={() => handleSendReply(latestEmail)}
                          disabled={!replyText.trim() || sendingReply}
                          className="absolute right-2 bottom-2 p-2 bg-blue-600 text-white rounded-full disabled:opacity-50 shadow-md transition-all active:scale-95 hover:bg-blue-700"
                        >
                          {sendingReply ? (
                            <div className="w-4 h-4 border-2 border-white/50 border-t-white rounded-full animate-spin" />
                          ) : (
                            <Send size={16} className="ml-0.5" />
                          )}
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* ==========================================
          3. PAGINATION
      ========================================== */}
      <div className="flex justify-center gap-4 mt-4 pb-8 px-4">
        <button
          onClick={() => setPage((p: number) => Math.max(1, p - 1))}
          disabled={page === 1}
          className="flex-1 px-4 py-3 bg-white border border-slate-200 rounded-xl text-sm font-bold text-slate-600 shadow-sm disabled:opacity-50 active:bg-slate-50 transition-colors"
        >
          Previous
        </button>
        <div className="flex items-center justify-center px-4 font-bold text-slate-500 text-sm bg-white rounded-xl border border-slate-200 shadow-sm min-w-[50px]">
          {page}
        </div>
        <button
          onClick={() => setPage((p: number) => p + 1)}
          className="flex-1 px-4 py-3 bg-white border border-slate-200 rounded-xl text-sm font-bold text-slate-600 shadow-sm active:bg-slate-50 transition-colors"
        >
          Next
        </button>
      </div>

      {/* ==========================================
          4. MOBILE SESSION MODAL
      ========================================== */}
      {showSessionModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-end sm:items-center justify-center">
          {/* Click backdrop to close */}
          <div
            className="absolute inset-0"
            onClick={() => setShowSessionModal(false)}
          ></div>

          <div className="bg-white w-full rounded-t-3xl sm:rounded-2xl max-h-[85vh] overflow-y-auto p-6 animate-in slide-in-from-bottom-10 relative z-10 shadow-2xl">
            {/* Handle for drag indication */}
            <div className="w-12 h-1.5 bg-slate-200 rounded-full mx-auto mb-6"></div>

            <div className="flex justify-between items-center mb-6">
              <div>
                <h3 className="font-black text-xl text-slate-900">
                  Shipment Details
                </h3>
                <p className="text-xs text-slate-500 mt-1">
                  Create or update shipment info
                </p>
              </div>
              <button
                onClick={() => setShowSessionModal(false)}
                className="p-2 bg-slate-100 rounded-full hover:bg-slate-200 transition-colors"
              >
                <X size={20} className="text-slate-500" />
              </button>
            </div>

            {/* AI Extraction Banner */}
            {isExtractingInfo && (
              <div className="p-4 bg-blue-50 text-blue-700 rounded-xl mb-6 text-sm flex items-center gap-3 border border-blue-100 animate-pulse">
                <div className="animate-spin w-5 h-5 border-2 border-blue-600 border-t-transparent rounded-full shrink-0" />
                <span className="font-semibold">
                  AI is extracting details...
                </span>
              </div>
            )}

            {/* Form Fields */}
            <div className="space-y-5">
              <div>
                <label className="text-xs font-bold text-slate-400 uppercase ml-1 mb-1 block">
                  Sender Name
                  {extractionSuggestions.sender_name && (
                    <span className="text-amber-600 ml-2">● Needed</span>
                  )}
                </label>
                <input
                  className={`w-full p-3.5 border rounded-xl text-sm font-medium focus:bg-white focus:ring-2 focus:ring-blue-500 outline-none transition-all ${
                    extractionSuggestions.sender_name
                      ? "border-amber-300 bg-amber-50"
                      : "border-slate-200 bg-slate-50"
                  }`}
                  placeholder="E.g. John Doe"
                  value={sessionForm.sender_name || ""}
                  onChange={(e) =>
                    setSessionForm({
                      ...sessionForm,
                      sender_name: e.target.value,
                    })
                  }
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-bold text-slate-400 uppercase ml-1 mb-1 block">
                    Origin
                  </label>
                  <input
                    className="w-full p-3.5 border border-slate-200 bg-slate-50 rounded-xl text-sm font-medium focus:bg-white focus:ring-2 focus:ring-blue-500 outline-none transition-all"
                    placeholder="City"
                    value={sessionForm.sender_city || ""}
                    onChange={(e) =>
                      setSessionForm({
                        ...sessionForm,
                        sender_city: e.target.value,
                      })
                    }
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-slate-400 uppercase ml-1 mb-1 block">
                    Destination
                  </label>
                  <input
                    className="w-full p-3.5 border border-slate-200 bg-slate-50 rounded-xl text-sm font-medium focus:bg-white focus:ring-2 focus:ring-blue-500 outline-none transition-all"
                    placeholder="City"
                    value={sessionForm.recipient_city || ""}
                    onChange={(e) =>
                      setSessionForm({
                        ...sessionForm,
                        recipient_city: e.target.value,
                      })
                    }
                  />
                </div>
              </div>

              <div>
                <label className="text-xs font-bold text-slate-400 uppercase ml-1 mb-1 block">
                  Description
                  {extractionSuggestions.package_description && (
                    <span className="text-amber-600 ml-2">● Needed</span>
                  )}
                </label>
                <textarea
                  className={`w-full p-3.5 border rounded-xl text-sm font-medium min-h-[100px] focus:bg-white focus:ring-2 focus:ring-blue-500 outline-none transition-all ${
                    extractionSuggestions.package_description
                      ? "border-amber-300 bg-amber-50"
                      : "border-slate-200 bg-slate-50"
                  }`}
                  placeholder="Package details..."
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

            <button
              onClick={handleSaveSession}
              disabled={isSavingSession}
              className="w-full bg-blue-600 text-white font-bold py-4 rounded-xl mt-8 shadow-lg shadow-blue-600/20 active:scale-[0.98] transition-all flex justify-center items-center gap-2 disabled:opacity-50 disabled:shadow-none"
            >
              {isSavingSession ? (
                <>
                  <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  Saving...
                </>
              ) : (
                "Save Shipment"
              )}
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default EmailsMobile;
