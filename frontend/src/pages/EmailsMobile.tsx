import React, { useRef, useEffect, useState } from "react";
import {
  Package,
  Send,
  Truck,
  User,
  X,
  AlertCircle,
  MessageSquare,
  ArrowLeft,
  Filter,
  HelpCircle,
  Menu,
  FileText,
  Bot,
  Sparkles,
  Loader2,
} from "lucide-react";
import type { Email, EmailThread } from "../types";
import { ChatBubble } from "../components/ChatBubble";
import { formatDate } from "../utils/emailUtils";
import { emailsApi } from "../services/api";

// Interface matches the props passed from the parent Emails.tsx
interface Props {
  emails: Email[];
  loading: boolean;
  customCategories: any[]; // Using any[] to avoid circular dependency issues with the parent file
  filter: string;
  setFilter: (f: string) => void;
  setSidebarOpen?: (open: boolean) => void;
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
  setSidebarOpen,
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
  const [showFilterDropdown, setShowFilterDropdown] = useState(false);
  const [selectedThread, setSelectedThread] = useState<EmailThread | null>(
    null
  );
  const [ccEmails, setCcEmails] = useState<string[]>([]);
  const [bccEmails, setBccEmails] = useState<string[]>([]);
  const [showCCBCC, setShowCCBCC] = useState(false);
  const [ccInput, setCcInput] = useState("");
  const [bccInput, setBccInput] = useState("");
  const [isGeneratingReply, setIsGeneratingReply] = useState(false);
  const [showAISuccess, setShowAISuccess] = useState(false);

  // When a thread is selected, find it and set it
  useEffect(() => {
    if (expandedThreadId) {
      const thread = threads.find((t) => t.threadId === expandedThreadId);
      setSelectedThread(thread || null);
    } else {
      setSelectedThread(null);
    }
  }, [expandedThreadId, threads]);

  // Auto-focus reply box when thread is selected
  useEffect(() => {
    if (selectedThread && replyBoxRef.current) {
      setTimeout(() => {
        replyBoxRef.current?.focus();
      }, 300);
    }
  }, [selectedThread]);

  // Helper: Get thread participants
  const getThreadParticipants = (): string[] => {
    if (!selectedThread) return [];
    const emails = new Set<string>();
    selectedThread.emails.forEach((email) => {
      if (email.sender_email) emails.add(email.sender_email);
    });
    return Array.from(emails);
  };

  // Helper: Add CC email
  const handleAddCc = () => {
    const email = ccInput.trim();
    if (email && !ccEmails.includes(email)) {
      setCcEmails([...ccEmails, email]);
      setCcInput("");
    }
  };

  // Helper: Add BCC email
  const handleAddBcc = () => {
    const email = bccInput.trim();
    if (email && !bccEmails.includes(email)) {
      setBccEmails([...bccEmails, email]);
      setBccInput("");
    }
  };

  // Helper: Remove CC email
  const handleRemoveCc = (email: string) => {
    setCcEmails(ccEmails.filter((e) => e !== email));
  };

  // Helper: Remove BCC email
  const handleRemoveBcc = (email: string) => {
    setBccEmails(bccEmails.filter((e) => e !== email));
  };

  // Helper for category badge rendering
  const renderCategoryBadge = (
    category: string | undefined,
    customCat?: string
  ) => {
    const rawCat = customCat || category || "General";
    const catLower = rawCat.toLowerCase();

    if (catLower.includes("ship") || catLower.includes("deliver")) {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-bold uppercase bg-blue-50 text-blue-700 border border-blue-200">
          <Truck size={9} />
          Ship
        </span>
      );
    }

    if (
      catLower.includes("inquir") ||
      catLower.includes("query") ||
      catLower.includes("quest")
    ) {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-bold uppercase bg-blue-50 text-blue-700 border border-blue-200">
          <HelpCircle size={9} />
          Query
        </span>
      );
    }

    if (catLower === "spam") {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-bold uppercase bg-slate-100 text-slate-600 border border-slate-200">
          <AlertCircle size={9} />
          Spam
        </span>
      );
    }

    // Custom category
    const customColor =
      customCategories.find(
        (c) => c.name.toLowerCase() === rawCat.toLowerCase()
      )?.color || "#64748b";

    return (
      <span
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-bold uppercase border"
        style={{
          backgroundColor: `${customColor}10`,
          color: customColor,
          borderColor: `${customColor}40`,
        }}
      >
        {rawCat}
      </span>
    );
  };

  const handleAutoResize = (e: React.FormEvent<HTMLTextAreaElement>) => {
    const textarea = e.currentTarget;
    textarea.style.height = "auto";
    textarea.style.height = Math.min(textarea.scrollHeight, 120) + "px";
  };

  const handleSend = () => {
    if (selectedThread) {
      handleSendReply(selectedThread.latestEmail);
      // Reset CC/BCC state
      setCcEmails([]);
      setBccEmails([]);
      setCcInput("");
      setBccInput("");
      setShowCCBCC(false);
    }
  };

  // AI Generation Logic
  const handleGenerateReply = async () => {
    if (!selectedThread || isGeneratingReply) return;

    setIsGeneratingReply(true);

    try {
      const latestEmail = selectedThread.latestEmail;
      const emailContext = selectedThread.emails.map((e) => ({
        sender: e.sender_name || e.sender_email,
        body: e.body,
        is_reply: e.is_reply,
        received_at: e.received_at,
      }));

      // Use __originalEmailId if available (for reply emails with synthetic IDs)
      const actualEmailId =
        (latestEmail as any).__originalEmailId || latestEmail.id;

      const response = await emailsApi.generateReply(
        actualEmailId,
        emailContext
      );
      setReplyText(response.data.generated_reply);
      setShowAISuccess(true);

      // Resize textarea to fit new content
      setTimeout(() => {
        if (replyBoxRef.current) {
          replyBoxRef.current.style.height = "auto";
          replyBoxRef.current.style.height =
            Math.min(replyBoxRef.current.scrollHeight, 120) + "px";
        }
        setTimeout(() => setShowAISuccess(false), 4000);
      }, 50);
    } catch (error) {
      console.error("Failed to generate reply:", error);
      alert("Failed to generate AI reply. Please try again.");
    } finally {
      setIsGeneratingReply(false);
    }
  };

  // If a thread is selected, show chat view
  if (selectedThread) {
    return (
      <>
        <div className="h-screen flex flex-col bg-white font-poppins">
        {/* Chat Header */}
        <div className="bg-white border-b border-slate-200 px-4 py-4 flex items-center gap-3 shadow-sm">
          <button
            onClick={() => {
              setSelectedThread(null);
              toggleThread(selectedThread.threadId);
            }}
            className="p-2 -ml-2 rounded-full hover:bg-slate-100 active:bg-slate-200 transition-colors"
          >
            <ArrowLeft size={20} className="text-slate-700" />
          </button>

          <div className="flex-1 min-w-0">
            <h3 className="font-bold text-sm text-slate-900 truncate">
              {selectedThread.latestEmail.subject || "(No Subject)"}
            </h3>
            <p className="text-xs text-slate-500 truncate">
              {selectedThread.latestEmail.sender_name ||
                selectedThread.latestEmail.sender_email}
            </p>
          </div>

          {/* Session Button or Badge */}
          {(selectedThread.latestEmail as any).session_id ? (
            <span className="flex items-center gap-1 text-[10px] bg-emerald-50 text-emerald-700 px-2 py-1 rounded-md border border-emerald-100 font-bold">
              <Package size={10} />
              #{(selectedThread.latestEmail as any).session_id}
            </span>
          ) : (
            <button
              onClick={() => openSessionModal(selectedThread.latestEmail)}
              className="flex items-center gap-1 px-3 py-1.5 bg-blue-600 text-white rounded-lg text-[11px] font-bold hover:bg-blue-700 transition-all shadow-sm"
            >
              <Truck size={12} strokeWidth={2.5} />
              {selectedThread.latestEmail.category === "customs_inquiry" || 
               selectedThread.latestEmail.category === "clearance_request" 
                ? "Customs" 
                : "Freight"}
            </button>
          )}
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-white">
          {selectedThread.emails.map((msg) => (
            <ChatBubble key={msg.id} email={msg} isMe={msg.is_reply || false} />
          ))}
          
          {showAISuccess && (
            <div className="flex justify-center w-full animate-in slide-in-from-bottom-2 fade-in duration-300">
              <div className="bg-gradient-to-r from-blue-600 to-indigo-600 text-white px-3 py-1.5 rounded-full text-xs font-bold shadow-lg flex items-center gap-2">
                <Sparkles size={12} className="text-yellow-300 fill-yellow-300" />
                <span>AI Draft Generated</span>
              </div>
            </div>
          )}
        </div>

        {/* Input Area */}
        <div className="bg-white border-t border-slate-200 p-4 shadow-lg space-y-3">
          {/* CC/BCC Section */}
          {showCCBCC && (
            <div className="bg-slate-50 rounded-2xl p-3 space-y-3 border border-slate-200">
              {/* CC Field */}
              <div className="space-y-2">
                <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">CC</label>
                <div className="flex flex-wrap gap-2">
                  {ccEmails.map((email, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1 px-2 py-1 bg-blue-100 text-blue-700 rounded-full text-xs font-medium"
                    >
                      {email}
                      <button
                        onClick={() => handleRemoveCc(email)}
                        className="hover:bg-blue-200 rounded-full p-0.5"
                      >
                        <X size={12} />
                      </button>
                    </span>
                  ))}
                </div>
                <div className="flex gap-2">
                  <input
                    type="email"
                    value={ccInput}
                    onChange={(e) => setCcInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        handleAddCc();
                      }
                    }}
                    placeholder="Add CC recipient..."
                    className="flex-1 px-3 py-2 bg-white border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                  <button
                    onClick={handleAddCc}
                    disabled={!ccInput.trim()}
                    className="px-3 py-2 bg-black text-white rounded-lg text-xs font-bold disabled:opacity-50 hover:bg-slate-800"
                  >
                    Add
                  </button>
                </div>
              </div>

              {/* BCC Field */}
              <div className="space-y-2">
                <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">BCC</label>
                <div className="flex flex-wrap gap-2">
                  {bccEmails.map((email, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1 px-2 py-1 bg-purple-100 text-purple-700 rounded-full text-xs font-medium"
                    >
                      {email}
                      <button
                        onClick={() => handleRemoveBcc(email)}
                        className="hover:bg-purple-200 rounded-full p-0.5"
                      >
                        <X size={12} />
                      </button>
                    </span>
                  ))}
                </div>
                <div className="flex gap-2">
                  <input
                    type="email"
                    value={bccInput}
                    onChange={(e) => setBccInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        handleAddBcc();
                      }
                    }}
                    placeholder="Add BCC recipient..."
                    className="flex-1 px-3 py-2 bg-white border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                  <button
                    onClick={handleAddBcc}
                    disabled={!bccInput.trim()}
                    className="px-3 py-2 bg-black text-white rounded-lg text-xs font-bold disabled:opacity-50 hover:bg-slate-800"
                  >
                    Add
                  </button>
                </div>
              </div>
            </div>
          )}

          <div className="flex items-end gap-2">
            {/* CC/BCC Toggle Button */}
            <button
              onClick={() => setShowCCBCC(!showCCBCC)}
              className={`p-2.5 rounded-full transition-all flex-shrink-0 ${
                showCCBCC
                  ? "bg-slate-900 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
              title="Add CC/BCC"
            >
              <svg
                className="w-4 h-4"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z"
                />
              </svg>
            </button>

            <textarea
              ref={replyBoxRef}
              value={replyText}
              onChange={(e) => setReplyText(e.target.value)}
              onInput={handleAutoResize}
              placeholder="Type a message..."
              rows={1}
              className="flex-1 bg-slate-100 border-none rounded-2xl px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none max-h-[120px] placeholder-slate-400 text-slate-800"
            />
            
            {/* AI Reply Button */}
            <button
              onClick={handleGenerateReply}
              disabled={isGeneratingReply || sendingReply || replyText.length > 20}
              className="p-2.5 rounded-full bg-blue-400 text-white transition-all flex-shrink-0 hover:bg-blue-500 active:scale-95 disabled:opacity-50"
              title="Generate AI Reply"
            >
              {isGeneratingReply ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <Sparkles size={16} />
              )}
            </button>

            <button
              onClick={handleSend}
              disabled={!replyText.trim() || sendingReply}
              className="p-3 bg-blue-600 text-white rounded-full disabled:opacity-50 shadow-md transition-all active:scale-95 hover:bg-blue-700 flex-shrink-0"
            >
              {sendingReply ? (
                <div className="w-5 h-5 border-2 border-white/50 border-t-white rounded-full animate-spin" />
              ) : (
                <Send size={18} className="ml-0.5" />
              )}
            </button>
          </div>
        </div>
      </div>

        {/* ==========================================
            MOBILE SESSION MODAL (IN CHAT VIEW)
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
                      <span className="ml-2 text-amber-600">✨ AI Suggested</span>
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
                      <span className="ml-2 text-amber-600">✨ AI Suggested</span>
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
      </>
    );
  }

  // Thread List View
  return (
    <>
      <div className="h-screen flex flex-col bg-white font-poppins">
      {/* Header with Filter */}
      <div className="bg-white border-b border-slate-200 shadow-sm">
        <div className="px-4 pt-5 pb-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            {setSidebarOpen && (
              <button
                onClick={() => setSidebarOpen(true)}
                className="p-2 -ml-2 rounded-full hover:bg-slate-100 active:bg-slate-200 transition-colors"
              >
                <Menu size={20} className="text-slate-600" />
              </button>
            )}
            <h1 className="text-xl font-bold text-slate-900">Emails</h1>
          </div>
          <button
            onClick={() => setShowFilterDropdown(!showFilterDropdown)}
            className="p-2 rounded-full hover:bg-slate-100 active:bg-slate-200 transition-colors relative"
          >
            <Filter size={20} className="text-slate-600" />
            {filter !== "all" && (
              <div className="absolute top-1 right-1 w-2 h-2 bg-blue-600 rounded-full" />
            )}
          </button>
        </div>

        {/* Filter Dropdown */}
        {showFilterDropdown && (
          <div className="px-4 pb-4 animate-in slide-in-from-top-2 fade-in duration-200">
            <div className="bg-white border border-slate-200 rounded-xl shadow-lg overflow-hidden">
              {/* Standard Filters */}
              <div className="border-b border-slate-100">
                <button
                  onClick={() => {
                    setFilter("all");
                    setShowFilterDropdown(false);
                  }}
                  className={`w-full px-4 py-3 text-left text-sm font-medium transition-colors ${
                    filter === "all"
                      ? "bg-blue-50 text-blue-700"
                      : "text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  All Messages
                </button>
                <button
                  onClick={() => {
                    setFilter("freight_quote");
                    setShowFilterDropdown(false);
                  }}
                  className={`w-full px-4 py-3 text-left text-sm font-medium transition-colors flex items-center gap-2 ${
                    filter === "freight_quote"
                      ? "bg-blue-50 text-blue-700"
                      : "text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <Truck size={16} className="text-blue-600" />
                  Freight Forwarding
                </button>
                <button
                  onClick={() => {
                    setFilter("customs_inquiry");
                    setShowFilterDropdown(false);
                  }}
                  className={`w-full px-4 py-3 text-left text-sm font-medium transition-colors flex items-center gap-2 ${
                    filter === "customs_inquiry"
                      ? "bg-green-50 text-green-700"
                      : "text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <FileText size={16} className="text-green-600" />
                  Customs Clearance
                </button>
                <button
                  onClick={() => {
                    setFilter("shipping_request");
                    setShowFilterDropdown(false);
                  }}
                  className={`w-full px-4 py-3 text-left text-sm font-medium transition-colors flex items-center gap-2 ${
                    filter === "shipping_request"
                      ? "bg-blue-50 text-blue-700"
                      : "text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <Truck size={16} />
                  Shipping (General)
                </button>
                <button
                  onClick={() => {
                    setFilter("logistics_inquiry");
                    setShowFilterDropdown(false);
                  }}
                  className={`w-full px-4 py-3 text-left text-sm font-medium transition-colors flex items-center gap-2 ${
                    filter === "logistics_inquiry"
                      ? "bg-blue-50 text-blue-700"
                      : "text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <HelpCircle size={16} />
                  Inquiries
                </button>
              </div>

              {/* Custom Categories */}
              {customCategories.length > 0 && (
                <div className="border-b border-slate-100">
                  <div className="px-4 py-2 text-xs font-bold text-slate-400 uppercase">
                    Custom
                  </div>
                  {customCategories.map((cat) => (
                    <button
                      key={cat.id}
                      onClick={() => {
                        setFilter(cat.name.toLowerCase().replace(/\s+/g, "_"));
                        setShowFilterDropdown(false);
                      }}
                      className={`w-full px-4 py-3 text-left text-sm font-medium transition-colors ${
                        filter === cat.name.toLowerCase().replace(/\s+/g, "_")
                          ? "bg-blue-50 text-blue-700"
                          : "text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <div
                          className="w-3 h-3 rounded-full"
                          style={{ backgroundColor: cat.color }}
                        />
                        {cat.name}
                      </div>
                    </button>
                  ))}
                </div>
              )}

              {/* Spam */}
              <button
                onClick={() => {
                  setFilter("spam");
                  setShowFilterDropdown(false);
                }}
                className={`w-full px-4 py-3 text-left text-sm font-medium transition-colors flex items-center gap-2 ${
                  filter === "spam"
                    ? "bg-blue-50 text-blue-700"
                    : "text-slate-700 hover:bg-slate-50"
                }`}
              >
                <AlertCircle size={16} />
                Spam
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Thread List */}
      <div className="flex-1 overflow-y-auto">
        {loading && threads.length === 0 ? (
          <div className="flex flex-col justify-center items-center py-20 gap-4">
            <div className="animate-spin w-8 h-8 border-4 border-blue-600 border-t-transparent rounded-full" />
            <p className="text-slate-400 text-sm font-medium">Loading...</p>
          </div>
        ) : threads.length === 0 ? (
          <div className="text-center py-20">
            <div className="bg-slate-100 w-16 h-16 rounded-full flex items-center justify-center mx-auto mb-3">
              <MessageSquare className="text-slate-300" size={32} />
            </div>
            <h3 className="text-slate-900 font-semibold mb-1">
              No messages found
            </h3>
            <p className="text-slate-400 text-sm">Try changing your filter.</p>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {threads.map((thread) => {
              const { latestEmail, firstEmail } = thread;
              const hasSession = (latestEmail as any).session_id;

              // Check if we have replied to this email
              const hasReplies = thread.emails.some(email => email.responses && email.responses.length > 0);
              const allResponses = thread.emails.flatMap(email => email.responses || []);
              const hasManualReply = allResponses.some(response => 
                response.response_type?.includes('manual')
              );
              const hasAutoReply = allResponses.some(response => 
                response.response_type && !response.response_type.includes('manual')
              );

              // Always show the original contact's name (from first email in thread)
              const contactName = firstEmail.sender_name || firstEmail.sender_email;

              return (
                <div
                  key={thread.threadId}
                  onClick={() => {
                    toggleThread(thread.threadId);
                  }}
                  className="bg-white px-5 py-5 hover:bg-slate-50 active:bg-slate-100 transition-colors cursor-pointer"
                >
                  <div className="flex gap-4">
                    <div className="w-12 h-12 rounded-full flex items-center justify-center text-white font-bold shadow-md bg-gradient-to-br from-blue-500 to-blue-600 flex-shrink-0">
                      {latestEmail.sender_name?.[0]?.toUpperCase() || (
                        <User size={18} />
                      )}
                    </div>

                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between mb-1">
                        <h3 className="font-bold text-sm text-slate-900 truncate">
                          {contactName}
                        </h3>
                        <span className="text-xs text-slate-400 ml-2 flex-shrink-0">
                          {formatDate(latestEmail.received_at)}
                        </span>
                      </div>

                      <p className="text-sm text-slate-600 truncate mb-2">
                        {latestEmail.subject || "(No Subject)"}
                      </p>

                      <p className="text-xs text-slate-500 line-clamp-2 leading-relaxed mb-2">
                        {latestEmail.body
                          ?.substring(0, 100)
                          .replace(/\n/g, " ") || ""}
                      </p>

                      <div className="flex items-center gap-2 flex-wrap">
                        {renderCategoryBadge(
                          latestEmail.category as string,
                          latestEmail.custom_category
                        )}
                        {hasSession && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-bold uppercase bg-emerald-50 text-emerald-700 border border-emerald-100">
                            <Package size={9} />#{hasSession}
                          </span>
                        )}
                        {thread.emails.length > 1 && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-bold uppercase bg-slate-100 text-slate-600 border border-slate-200">
                            <MessageSquare size={9} />
                            {thread.emails.length}
                          </span>
                        )}
                        {/* Reply Indicators */}
                        {hasManualReply && (
                          <span className="inline-flex items-center gap-1 px-2 py-1 rounded-full text-[10px] font-bold uppercase bg-green-50 text-green-700 border border-green-200">
                            <User size={10} />
                          </span>
                        )}
                        {hasAutoReply && !hasManualReply && (
                          <span className="inline-flex items-center gap-1 px-2 py-1 rounded-full text-[10px] font-bold uppercase bg-blue-50 text-blue-700 border border-blue-200">
                            <Bot size={10} />
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Pagination */}
      <div className="bg-white border-t border-slate-200 px-5 py-4 flex items-center justify-between shadow-lg">
        <button
          onClick={() => setPage((p: number) => Math.max(1, p - 1))}
          disabled={page === 1}
          className="px-4 py-2 bg-slate-100 text-slate-700 rounded-lg text-sm font-medium disabled:opacity-50 transition-colors"
        >
          Previous
        </button>
        <span className="text-sm font-bold text-slate-600">Page {page}</span>
        <button
          onClick={() => setPage((p: number) => p + 1)}
          className="px-4 py-2 bg-slate-100 text-slate-700 rounded-lg text-sm font-medium transition-colors"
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
    </>
  );
};

export default EmailsMobile;
