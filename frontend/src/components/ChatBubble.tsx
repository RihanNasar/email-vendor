import React from "react";
import type { Email } from "../types";
import { formatDate } from "../utils/emailUtils"; // Ensure this util exists or replace with local helper
import EmailBodyRenderer from "./EmailBodyRenderer"; // Ensure this component is imported correctly
import { Paperclip } from "lucide-react";

interface ChatBubbleProps {
  email: Email;
  isMe: boolean;
}

export const ChatBubble: React.FC<ChatBubbleProps> = ({ email, isMe }) => {
  return (
    <div
      className={`
        flex w-full mb-6 group animate-in fade-in slide-in-from-bottom-2 duration-300
        ${isMe ? "justify-end" : "justify-start"}
      `}
    >
      <div
        className={`flex max-w-[85%] md:max-w-[70%] gap-3 ${
          isMe ? "flex-row-reverse" : "flex-row"
        }`}
      >
        {/* ================= AVATAR ================= */}
        <div className="flex-shrink-0 mt-auto">
          <div
            className={`
                w-10 h-10 rounded-full flex items-center justify-center text-sm font-bold shadow-md border-3 border-white
                ${
                  isMe
                    ? "bg-gradient-to-br from-blue-500 to-blue-600 text-white"
                    : "bg-slate-200 text-slate-600"
                }
            `}
          >
            {isMe ? "You" : email.sender_name?.[0]?.toUpperCase() || "C"}
          </div>
        </div>

        {/* ================= CONTENT CONTAINER ================= */}
        <div className="flex flex-col min-w-0">
          {/* Name & Timestamp Label */}
          <div
            className={`flex items-center gap-2 mb-1 px-1 ${
              isMe ? "flex-row-reverse" : "flex-row"
            }`}
          >
            <span className="text-xs font-bold text-slate-600">
              {isMe ? "You" : email.sender_name || email.sender_email}
            </span>
            <span className="text-[10px] text-slate-400">
              {formatDate(email.received_at)}
            </span>
          </div>

          {/* The Message Card */}
          <div
            className={`
                    px-5 py-4 rounded-2xl shadow-sm text-sm leading-relaxed border relative
                    ${
                      isMe
                        ? "bg-blue-600 text-white border-blue-600 rounded-tr-none shadow-blue-100"
                        : "bg-white text-slate-800 border-slate-200 rounded-tl-none"
                    }
                `}
          >
            {/* Content Wrapper:
                   We use specific selector classes ([&_*]) to force inner HTML elements 
                   (like <p>, <span> from the email body) to inherit the correct text color.
                */}
            <div
              className={`break-words ${
                isMe ? "[&_*]:text-white/95" : "[&_*]:text-slate-700"
              }`}
            >
              <EmailBodyRenderer
                body={email.body || ""}
                bodyHtml={email.body_html}
              />
            </div>

            {/* Attachments Display */}
            {email.attachment_count && email.attachment_count > 0 && email.attachment_info && (
              <div className="mt-3 pt-3 border-t border-white/20">
                <div className="flex items-center gap-2 mb-2">
                  <Paperclip className="w-4 h-4" />
                  <span className="text-xs font-semibold">
                    {email.attachment_count} attachment{email.attachment_count > 1 ? 's' : ''}
                  </span>
                </div>
                <div className="space-y-1">
                  {email.attachment_info.files.map((file, idx) => (
                    <div
                      key={idx}
                      className={`text-xs px-2 py-1 rounded ${
                        isMe ? 'bg-white/10' : 'bg-slate-100'
                      }`}
                    >
                      {file.filename} ({Math.round(file.size / 1024)}KB)
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
