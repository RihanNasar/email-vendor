import { useState, useCallback, useEffect, useMemo } from "react";
import type { Email, EmailThread } from "../types";
import type { CustomCategory } from "../types/email.types";
import { emailsApi, configApi } from "../services/api";
import api from "../services/api";

interface UseEmailsReturn {
  emails: Email[];
  loading: boolean;
  customCategories: CustomCategory[];
  filter: string;
  setFilter: (filter: string) => void;
  page: number;
  setPage: React.Dispatch<React.SetStateAction<number>>;
  pageSize: number;
  threads: EmailThread[];
  loadEmails: () => Promise<void>;
  loadCustomCategories: () => Promise<void>;
}

export const useEmails = (): UseEmailsReturn => {
  const [emails, setEmails] = useState<Email[]>([]);
  const [loading, setLoading] = useState(true);
  const [customCategories, setCustomCategories] = useState<CustomCategory[]>([]);
  const [filter, setFilter] = useState<string>("all");
  const [page, setPage] = useState(1);
  const [userEmail, setUserEmail] = useState<string>("support@yourcompany.com");
  const pageSize = 20;

  const loadCustomCategories = useCallback(async () => {
    try {
      const response = await api.get("/categories?active_only=true");
      setCustomCategories(response.data);
    } catch (error) {
      console.error("Failed to load custom categories:", error);
    }
  }, []);

  const loadUserEmail = useCallback(async () => {
    try {
      const response = await configApi.get();
      if (response.data?.email_address) {
        setUserEmail(response.data.email_address);
      }
    } catch (error) {
      console.error("Failed to load user email:", error);
    }
  }, []);

  const loadEmails = useCallback(async () => {
    try {
      setLoading(true);
      const offset = (page - 1) * pageSize;

      // Pass filter to API - backend will handle filtering
      const categoryParam = filter !== "all" ? filter : undefined;
      console.log(
        "[useEmails] Loading with filter:",
        categoryParam,
        "page:",
        page
      );
      const response = await emailsApi.getAll(categoryParam, pageSize, offset);

      if (Array.isArray(response)) {
        setEmails(response);
        console.log("[useEmails] Loaded", response.length, "emails");
      } else if ((response as any).data) {
        setEmails((response as any).data);
        console.log("[useEmails] Loaded", (response as any).data.length, "emails");
      }
    } catch (error) {
      console.error("Failed to load emails:", error);
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, filter]);

  // Load custom categories and user email on mount
  useEffect(() => {
    loadCustomCategories();
    loadUserEmail();
  }, [loadCustomCategories, loadUserEmail]);

  // Initial Load & Polling
  useEffect(() => {
    loadEmails();
    const interval = setInterval(loadEmails, 15000); // Poll every 15s
    return () => clearInterval(interval);
  }, [loadEmails]);

  // Reset to page 1 when filter changes
  useEffect(() => {
    setPage(1);
  }, [filter]);

  // Thread construction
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

          const replyAsEmail: Email & { __originalEmailId?: number } = {
            id: Number(uniqueReplyId.replace(/[^0-9]/g, '')) || Math.floor(Math.random() * 1000000),
            message_id: `reply_${response.id}`,
            thread_id: email.thread_id,
            sender_email: userEmail,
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
          };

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
  }, [emails, userEmail]);

  return {
    emails,
    loading,
    customCategories,
    filter,
    setFilter,
    page,
    setPage,
    pageSize,
    threads,
    loadEmails,
    loadCustomCategories,
  };
};
