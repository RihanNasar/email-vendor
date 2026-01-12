import React from "react";
import {
  AlertCircle,
  HelpCircle,
  Tag,
  Truck,
  User,
  Search,
  Bot,
} from "lucide-react";

import type { EmailThread } from "../types";
import type { CustomCategory } from "../types/email.types";
import { formatDate } from "../utils/emailUtils";

// --- Helpers ---

// Helper to get display color/label for custom categories
const getCategoryDisplay = (
  categoryName: string,
  customCategories: CustomCategory[]
) => {
  const normalize = (str: string) => str.toLowerCase().replace(/[\s_-]+/g, "");
  const normalizedInput = normalize(categoryName);

  const customCat = customCategories.find(
    (c) => normalize(c.name) === normalizedInput
  );

  if (customCat) {
    return { label: customCat.name, color: customCat.color };
  }

  // Fallback
  return { label: categoryName, color: "#64748b" };
};

interface ChatSidebarProps {
  threads: EmailThread[];
  selectedThreadId: string | null;
  onSelectThread: (threadId: string) => void;
  customCategories: CustomCategory[];
}

export const ChatSidebar: React.FC<ChatSidebarProps> = ({
  threads,
  selectedThreadId,
  onSelectThread,
  customCategories,
}) => {
  // --- Badge Renderer ---
  // Renders small, clean badges for categories
  const renderCategoryBadge = (
    category: string | undefined,
    customCat?: string
  ) => {
    const rawCat = customCat || category || "General";
    const catLower = rawCat.toLowerCase();

    const badgeBaseClass =
      "inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[9px] font-semibold uppercase tracking-wide leading-none shrink-0";

    // 1. CLEARANCE/CUSTOMS
    if (catLower.includes("clearance") || catLower.includes("customs")) {
      return (
        <span className={`${badgeBaseClass} bg-emerald-50 text-emerald-600`}>
          <Truck size={8} /> {catLower.includes("clearance") ? "Clearance" : "Customs"}
        </span>
      );
    }

    // 2. SHIPPING/FREIGHT
    if (catLower.includes("ship") || catLower.includes("deliver") || catLower.includes("freight")) {
      return (
        <span className={`${badgeBaseClass} bg-blue-50 text-blue-600`}>
          <Truck size={8} /> Shipping
        </span>
      );
    }

    // 3. INQUIRY
    if (
      catLower.includes("inquir") ||
      catLower.includes("query") ||
      catLower.includes("quest")
    ) {
      return (
        <span className={`${badgeBaseClass} bg-indigo-50 text-indigo-600`}>
          <HelpCircle size={8} /> Inquiry
        </span>
      );
    }

    // 4. SPAM
    if (catLower === "spam") {
      return (
        <span className={`${badgeBaseClass} bg-red-50 text-red-600`}>
          <AlertCircle size={8} /> Spam
        </span>
      );
    }

    // 5. CUSTOM / OTHER
    const display = getCategoryDisplay(rawCat, customCategories);
    return (
      <span
        className={badgeBaseClass}
        style={{
          backgroundColor: `${display.color}15`, // 15% opacity bg
          color: display.color,
        }}
      >
        <Tag size={8} />
        {display.label}
      </span>
    );
  };

  return (
    <div className="flex flex-col h-full bg-white font-sans">
      {/* --- THREAD LIST --- */}
      <div className="flex-1 overflow-y-auto px-2 py-2 space-y-1 scrollbar-hide">
        {threads.map((thread) => {
          const isSelected = selectedThreadId === thread.threadId;
          const { latestEmail, firstEmail } = thread;
          
          // Always show the original contact's name (from first email in thread)
          const contactName = firstEmail.sender_name || firstEmail.sender_email;

          // Check if we have replied to this email
          const hasReplies = thread.emails.some(email => email.responses && email.responses.length > 0);
          const allResponses = thread.emails.flatMap(email => email.responses || []);
          const hasManualReply = allResponses.some(response => 
            response.response_type?.includes('manual')
          );
          const hasAutoReply = allResponses.some(response => 
            response.response_type && !response.response_type.includes('manual')
          );

          return (
            <div
              key={thread.threadId}
              onClick={() => onSelectThread(thread.threadId)}
              className={`
                group relative p-3 rounded-xl cursor-pointer transition-all duration-200
                ${
                  isSelected
                    ? "bg-slate-100" // Active state background
                    : "hover:bg-slate-50 bg-white"
                }
              `}
            >
              <div className="flex items-start gap-3">
                {/* Avatar */}
                <div className="relative shrink-0 mt-0.5">
                  <div
                    className={`
                      w-12 h-12 rounded-full flex items-center justify-center text-lg font-bold shadow-sm overflow-hidden transition-colors
                      ${
                        latestEmail.category === "spam"
                          ? "bg-slate-200 text-slate-500"
                          : "bg-slate-200 text-slate-600"
                      }
                    `}
                  >
                    {/* Using initials for avatar from original contact */}
                    {firstEmail.sender_name ? (
                      <span className="text-slate-700 select-none">
                        {firstEmail.sender_name.charAt(0).toUpperCase()}
                      </span>
                    ) : (
                      <User size={20} />
                    )}
                  </div>
                </div>

                {/* Content */}
                <div className="flex-1 min-w-0 flex flex-col justify-center h-12">
                  {/* Row 1: Sender Name & Date */}
                  <div className="flex justify-between items-baseline mb-0.5">
                    <h3
                      className={`text-[15px] truncate pr-2 font-bold ${
                        isSelected ? "text-slate-900" : "text-slate-800"
                      }`}
                    >
                      {contactName}
                    </h3>
                    <span
                      className={`text-[11px] whitespace-nowrap font-medium ${
                        isSelected ? "text-slate-500" : "text-slate-400"
                      }`}
                    >
                      {formatDate(latestEmail.received_at)}
                    </span>
                  </div>

                  {/* Row 2: Subject & Badges */}
                  <div className="flex items-center justify-between gap-2">
                    <p
                      className={`text-[13px] truncate leading-tight ${
                        isSelected ? "text-slate-600" : "text-slate-500"
                      }`}
                    >
                      {latestEmail.subject || "(No Subject)"}
                    </p>

                    {/* Badge Container */}
                    <div className="shrink-0 flex items-center gap-1">
                      {renderCategoryBadge(
                        latestEmail.category as string,
                        latestEmail.custom_category
                      )}

                      {/* Reply Indicators */}
                      {hasManualReply && (
                        <span 
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[10px] font-semibold uppercase tracking-wide leading-none bg-green-50 text-green-600"
                          title="Manually replied"
                        >
                          <User size={10} />
                        </span>
                      )}
                      
                      {hasAutoReply && !hasManualReply && (
                        <span 
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[10px] font-semibold uppercase tracking-wide leading-none bg-blue-50 text-blue-600"
                          title="Auto-replied"
                        >
                          <Bot size={10} />
                        </span>
                      )}

                      {/* Unread Dot */}
                      {latestEmail.status === "unprocessed" && (
                        <div className="w-2 h-2 rounded-full bg-blue-600 ml-1 shadow-sm"></div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          );
        })}

        {/* Empty State */}
        {threads.length === 0 && (
          <div className="flex flex-col items-center justify-center pt-10 text-slate-400">
            <Search size={32} className="mb-2 opacity-50" />
            <p className="text-sm font-medium">No chats found</p>
          </div>
        )}
      </div>
    </div>
  );
};
