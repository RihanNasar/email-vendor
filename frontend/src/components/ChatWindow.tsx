import React, { useRef, useState, useEffect } from "react";
import { Send, Truck, MoreHorizontal, Sparkles, Loader2 } from "lucide-react";

// --- Types ---
import type { EmailThread, Email } from "../types";

// --- Components ---
import { ChatBubble } from "./ChatBubble";
import { FileUpload } from "./FileUpload";
import type { AttachedFile } from "./FileUpload";

// --- Services ---
import { emailsApi } from "../services/api";

interface ChatWindowProps {
  thread: EmailThread | null;
  onReply: (text: string, files?: File[]) => Promise<void>;
  onOpenSessionModal: (email: Email) => void;
  sendingReply: boolean;
}

export const ChatWindow: React.FC<ChatWindowProps> = ({
  thread,
  onReply,
  onOpenSessionModal,
  sendingReply,
}) => {
  // --- State Management ---
  const [replyText, setReplyText] = useState("");
  const [isGeneratingReply, setIsGeneratingReply] = useState(false);
  const [showAISuccess, setShowAISuccess] = useState(false);
  const [attachedFiles, setAttachedFiles] = useState<AttachedFile[]>([]);

  // --- Refs ---
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // --- Helpers ---

  // Auto-scroll to bottom
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [thread?.emails, showAISuccess]);

  // Handle Sending Message
  const handleSend = async () => {
    if (!replyText.trim()) return;

    const files = attachedFiles.map((f) => f.file);
    await onReply(replyText, files);

    // Reset State
    setReplyText("");
    setAttachedFiles([]);
    setShowAISuccess(false);

    // Reset textarea height to default
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  };

  // Auto-resize textarea logic
  const handleInput = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setReplyText(e.target.value);

    // Reset height to auto to get the correct scrollHeight, then set it
    e.target.style.height = "auto";
    e.target.style.height = Math.min(e.target.scrollHeight, 250) + "px"; // Cap at 250px
  };

  // AI Generation Logic
  const handleGenerateReply = async () => {
    if (!thread || isGeneratingReply) return;

    setIsGeneratingReply(true);

    try {
      const latestEmail = thread.latestEmail;
      const emailContext = thread.emails.map((e) => ({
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
        if (textareaRef.current) {
          textareaRef.current.style.height = "auto";
          textareaRef.current.style.height =
            Math.min(textareaRef.current.scrollHeight, 250) + "px";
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

  // --- Empty State (No Thread Selected) ---
  if (!thread) {
    return (
      <div className="h-full flex flex-col items-center justify-center bg-gradient-to-br from-blue-50 via-purple-50 to-pink-50 font-sans">
        <div className="w-24 h-24 bg-white rounded-full flex items-center justify-center mb-6 shadow-sm">
          <svg
            viewBox="0 0 24 24"
            fill="none"
            className="w-12 h-12 text-blue-500 opacity-50"
            stroke="currentColor"
            strokeWidth={1.5}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z"
            />
          </svg>
        </div>
        <h3 className="text-xl font-bold text-slate-700 tracking-tight">
          No Conversation Selected
        </h3>
        <p className="text-slate-400 text-sm mt-2 max-w-xs text-center font-medium">
          Select a thread from the inbox to start chatting.
        </p>
      </div>
    );
  }

  const { latestEmail } = thread;
  const hasSession = (latestEmail as any).session_id;

  return (
    <div className="flex flex-col h-full bg-gradient-to-br from-blue-50 via-purple-50 to-pink-50 font-sans relative">
      {/* Style block to hide scrollbars on the textarea 
         while maintaining scroll functionality 
      */}
      <style>{`
        .no-scrollbar::-webkit-scrollbar {
          display: none;
        }
        .no-scrollbar {
          -ms-overflow-style: none;
          scrollbar-width: none;
        }
      `}</style>

      {/* ================= HEADER ================= */}
      <div className="px-6 py-3 bg-white border-b border-slate-200 flex justify-between items-center shadow-sm sticky top-0 z-30">
        <div className="flex items-center gap-3">
          <div className="relative cursor-pointer hover:opacity-90 transition-opacity">
            <div className="w-10 h-10 rounded-full bg-gradient-to-br from-blue-500 to-blue-600 flex items-center justify-center text-white font-bold text-lg shadow-sm border border-white">
              {latestEmail.sender_name
                ? latestEmail.sender_name.charAt(0).toUpperCase()
                : latestEmail.sender_email.charAt(0).toUpperCase()}
            </div>
          </div>

          <div className="flex flex-col">
            <h2 className="text-[17px] font-bold text-slate-900 leading-tight">
              {latestEmail.sender_name || latestEmail.sender_email}
            </h2>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => onOpenSessionModal(latestEmail)}
            className={`
              flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-bold transition-all duration-200 shadow-sm
              ${
                hasSession
                  ? "bg-emerald-500 text-white hover:bg-emerald-600 shadow-emerald-200"
                  : "bg-blue-600 text-white hover:bg-blue-700 shadow-blue-200"
              }
            `}
          >
            <Truck size={16} strokeWidth={2.5} />
            {hasSession ? `Order #${hasSession}` : "Create Shipment"}
          </button>

          <button className="p-2 text-blue-600 hover:bg-blue-50 rounded-full transition-colors">
            <MoreHorizontal size={24} />
          </button>
        </div>
      </div>

      {/* ================= MESSAGE LIST ================= */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4 scroll-smooth">
        <div className="flex justify-center my-4">
          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
            Today
          </span>
        </div>

        {thread.emails.map((email) => (
          <ChatBubble key={email.id} email={email} isMe={!!email.is_reply} />
        ))}

        {showAISuccess && (
          <div className="flex justify-center w-full animate-in slide-in-from-bottom-2 fade-in duration-300">
            <div className="bg-gradient-to-r from-blue-600 to-indigo-600 text-white px-4 py-1.5 rounded-full text-xs font-bold shadow-lg flex items-center gap-2">
              <Sparkles size={12} className="text-yellow-300 fill-yellow-300" />
              <span>AI Draft Generated</span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} className="h-2" />
      </div>

      {/* ================= COMPOSER AREA ================= */}
      <div className="p-2 bg-white/80 backdrop-blur-sm z-20 sticky bottom-0 border-t border-slate-200/50">
        <div className="w-full space-y-2">
          {/* File Attachments */}
          {attachedFiles.length > 0 && (
            <div className="px-3">
              <FileUpload files={attachedFiles} onFilesChange={setAttachedFiles} />
            </div>
          )}

          {/* Input Wrapper: White rounded bubble with shadow */}
          <div className="relative flex items-end bg-white rounded-[24px] px-3 py-1 shadow-lg border border-slate-200 focus-within:border-blue-300 focus-within:shadow-xl transition-all duration-300">
            {/* Text Input:
              - outline-none / focus:ring-0 removes the black/blue borders
              - no-scrollbar removes visual scrollbar
            */}
            <textarea
              ref={textareaRef}
              value={replyText}
              onChange={handleInput}
              disabled={sendingReply || isGeneratingReply}
              placeholder="Type a message..."
              rows={1}
              className="w-full bg-transparent border-none outline-none focus:ring-0 focus:outline-none text-slate-800 placeholder:text-slate-400 text-base resize-none py-3 px-2 leading-relaxed no-scrollbar"
              style={{
                minHeight: "56px",
                maxHeight: "250px",
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
            />

            {/* Actions: Attach, AI and Send */}
            <div className="flex items-center gap-2 pb-2 pr-1">
              {/* File Attach Button */}
              <button
                onClick={() => {
                  const input = document.createElement("input");
                  input.type = "file";
                  input.multiple = true;
                  input.accept = ".pdf,.doc,.docx,.xls,.xlsx,.csv,.png,.jpg,.jpeg,.gif,.webp";
                  input.onchange = (e: any) => {
                    const files = Array.from(e.target.files || []) as File[];
                    const newAttachments: AttachedFile[] = files.map((file) => ({
                      name: file.name,
                      size: file.size,
                      type: file.type,
                      file: file,
                    }));
                    setAttachedFiles([...attachedFiles, ...newAttachments]);
                  };
                  input.click();
                }}
                disabled={sendingReply || isGeneratingReply || attachedFiles.length >= 5}
                className="flex items-center justify-center p-2.5 rounded-full transition-all duration-200 text-slate-500 hover:bg-slate-50 disabled:opacity-50"
                title="Attach files"
              >
                <svg
                  className="w-5 h-5"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13"
                  />
                </svg>
              </button>

              <button
                onClick={handleGenerateReply}
                disabled={
                  isGeneratingReply || sendingReply || replyText.length > 20
                }
                className={`
                  flex items-center justify-center p-2.5 rounded-full transition-all duration-200
                  ${
                    isGeneratingReply
                      ? "bg-blue-100 text-blue-600"
                      : "text-blue-500 hover:bg-blue-50"
                  }
                `}
                title="Generate AI Reply"
              >
                {isGeneratingReply ? (
                  <Loader2 size={20} className="animate-spin" />
                ) : (
                  <Sparkles size={20} />
                )}
              </button>

              <button
                onClick={handleSend}
                disabled={!replyText.trim() || sendingReply}
                className={`
                  h-9 w-9 rounded-full flex items-center justify-center transition-all duration-200 shadow-sm
                  ${
                    replyText.trim()
                      ? "bg-blue-600 text-white hover:bg-blue-700 hover:scale-105 active:scale-95"
                      : "bg-slate-200 text-slate-400 cursor-default"
                  }
                `}
              >
                {sendingReply ? (
                  <Loader2 size={16} className="animate-spin" />
                ) : (
                  <Send
                    size={16}
                    className={replyText.trim() ? "translate-x-0.5" : ""}
                    strokeWidth={2.5}
                  />
                )}
              </button>
            </div>
          </div>

          {/* Footer Hint */}
          <div className="text-center mt-2 h-4">
            <p className="text-[10px] text-slate-400 font-medium opacity-0 focus-within:opacity-100 transition-opacity duration-300">
              Press <strong>Enter</strong> to send
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
