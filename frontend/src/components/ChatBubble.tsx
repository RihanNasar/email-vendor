import React, { useState } from "react";
import type { Email } from "../types";
import { formatDate } from "../utils/emailUtils"; // Ensure this util exists or replace with local helper
import EmailBodyRenderer from "./EmailBodyRenderer"; // Ensure this component is imported correctly
import { Paperclip, Eye } from "lucide-react";
import { AttachmentPreviewModal } from "./AttachmentPreviewModal";

interface ChatBubbleProps {
  email: Email;
  isMe: boolean;
}

export const ChatBubble: React.FC<ChatBubbleProps> = ({ email, isMe }) => {
  const [previewFile, setPreviewFile] = useState<{ emailId: number; filename: string } | null>(null);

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
                isMe ? "text-white [&_*]:!text-white [&_p]:!text-white [&_div]:!text-white [&_span]:!text-white" : "[&_*]:text-slate-700"
              }`}
            >
              <EmailBodyRenderer
                body={email.body || ""}
                bodyHtml={email.body_html}
              />
            </div>

            {/* Attachments Display */}
            {email.attachment_count > 0 && email.attachment_info && (
              <div className="mt-4 pt-3 border-t border-opacity-20" style={{ borderColor: isMe ? 'rgba(255,255,255,0.3)' : 'rgba(0,0,0,0.1)' }}>
                <div className="flex items-center gap-2 mb-2.5">
                  <Paperclip className="w-4 h-4" />
                  <span className="text-xs font-bold uppercase tracking-wide opacity-90">
                    {email.attachment_count} Attachment{email.attachment_count > 1 ? 's' : ''}
                  </span>
                </div>
                <div className="space-y-2">
                  {email.attachment_info.files.map((file, idx) => {
                    // Determine file type for icon
                    const ext = file.filename.split('.').pop()?.toLowerCase() || '';
                    const isPdf = ext === 'pdf';
                    const isImage = ['jpg', 'jpeg', 'png', 'gif', 'svg', 'webp'].includes(ext);
                    const isDoc = ['doc', 'docx', 'txt', 'rtf'].includes(ext);
                    const isSpreadsheet = ['xls', 'xlsx', 'csv'].includes(ext);
                    const canPreview = isPdf || isImage;
                    
                    return (
                      <div
                        key={idx}
                        className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs transition-all ${
                          isMe 
                            ? 'bg-white bg-opacity-15 hover:bg-opacity-25' 
                            : 'bg-slate-50 hover:bg-slate-100 border border-slate-200'
                        }`}
                      >
                        <div className={`flex-shrink-0 w-8 h-8 rounded flex items-center justify-center text-sm font-bold ${
                          isPdf ? 'bg-red-500 text-white' :
                          isImage ? 'bg-blue-500 text-white' :
                          isDoc ? 'bg-blue-600 text-white' :
                          isSpreadsheet ? 'bg-green-600 text-white' :
                          isMe ? 'bg-white bg-opacity-20 text-white' : 'bg-slate-200 text-slate-600'
                        }`}>
                          {isPdf ? '📄' : isImage ? '🖼️' : isDoc ? '📝' : isSpreadsheet ? '📊' : '📎'}
                        </div>
                        <div className="flex-1 min-w-0">
                          <div className={`font-medium truncate ${isMe ? 'text-white' : 'text-slate-800'}`}>
                            {file.filename}
                          </div>
                          <div className={`text-[10px] mt-0.5 ${isMe ? 'text-white text-opacity-70' : 'text-slate-500'}`}>
                            {(file.size / 1024).toFixed(1)} KB · {ext.toUpperCase()}
                          </div>
                        </div>
                        {canPreview && (
                          <button
                            onClick={() => setPreviewFile({ emailId: email.id, filename: file.filename })}
                            className={`flex-shrink-0 p-2 rounded-lg transition-all hover:scale-110 ${
                              isMe 
                                ? 'bg-white bg-opacity-20 hover:bg-opacity-30 text-white' 
                                : 'bg-blue-100 hover:bg-blue-200 text-blue-700'
                            }`}
                            title="Preview"
                          >
                            <Eye size={14} />
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Preview Modal */}
      {previewFile && (
        <AttachmentPreviewModal
          emailId={previewFile.emailId}
          filename={previewFile.filename}
          onClose={() => setPreviewFile(null)}
        />
      )}
    </div>
  );
};
