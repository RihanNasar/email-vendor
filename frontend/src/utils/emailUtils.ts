import type { CustomCategory } from "../types/email.types";

/**
 * Cleans email body preview by removing forwarded message headers
 */
export const getCleanPreview = (body: string | undefined): string => {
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

/**
 * Gets display label and color for a category
 */
export const getCategoryDisplay = (
  categoryName: string,
  customCategories: CustomCategory[]
): { label: string; color: string } => {
  const categoryMap: { [key: string]: { label: string; color: string } } = {
    shipping_request: { label: "Shipping", color: "#3b82f6" },
    freight_quote: { label: "Freight Quote", color: "#3b82f6" },
    clearance_request: { label: "Customs Clearance", color: "#10b981" },
    customs_inquiry: { label: "Customs Inquiry", color: "#8b5cf6" },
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

/**
 * Gets Tailwind CSS classes for status badge based on status and category
 */
export const getStatusColor = (status: string, category: string): string => {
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

/**
 * Formats date string to readable format
 */
export const formatDate = (dateString: string): string => {
  // Backend sends UTC timestamps without 'Z' suffix
  // Append 'Z' to treat as UTC if not already present
  const isoString = dateString.endsWith("Z") ? dateString : dateString + "Z";
  const date = new Date(isoString);
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
};

/**
 * Normalize strings for comparison (removes spaces, underscores, hyphens)
 */
export const normalizeString = (str: string): string => {
  return str.toLowerCase().replace(/[\s_-]+/g, "");
};
