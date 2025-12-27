import React from "react";
import { Truck, X, FileText, CheckCircle2 } from "lucide-react";
import type { ShipmentSessionCreate } from "../types";

interface SessionModalProps {
  show: boolean;
  mode: "create" | "update";
  sessionForm: Partial<ShipmentSessionCreate>;
  setSessionForm: (form: Partial<ShipmentSessionCreate>) => void;
  isSaving: boolean;
  isExtracting: boolean;
  extractionSuggestions: Record<string, string>;
  onSave: () => void;
  onClose: () => void;
}

export const SessionModal: React.FC<SessionModalProps> = ({
  show,
  mode,
  sessionForm,
  setSessionForm,
  isSaving,
  isExtracting,
  extractionSuggestions,
  onSave,
  onClose,
}) => {
  if (!show) return null;

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-50 p-4 animate-in fade-in duration-200">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl max-h-[90vh] overflow-y-auto transform transition-all scale-100 border border-slate-200">
        {/* Header */}
        <div className="px-8 py-6 border-b border-slate-100 flex items-center justify-between sticky top-0 bg-white/95 backdrop-blur z-10">
          <div>
            <h3 className="text-xl font-black text-slate-900 flex items-center gap-3">
              <div className="p-2 bg-blue-50 rounded-xl text-blue-600">
                <Truck size={24} strokeWidth={2} />
              </div>
              {mode === "update"
                ? "Update Existing Session"
                : "Create Shipment Session"}
            </h3>
            <p className="text-sm text-slate-500 mt-1 ml-12">
              {mode === "update"
                ? "Modify details for the existing shipment linked to this thread."
                : "Convert this inquiry into a new trackable shipment."}
            </p>
          </div>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-700 p-2 rounded-full hover:bg-slate-100 transition-colors"
          >
            <X size={24} />
          </button>
        </div>

        <div className="p-8 space-y-8">
          {/* AI Extraction Loading State */}
          {isExtracting && (
            <div className="bg-gradient-to-r from-blue-50 to-blue-50 p-5 rounded-xl border border-blue-200 flex items-center gap-4 animate-pulse">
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
          {!isExtracting && (
            <div
              className={`p-5 rounded-xl border flex items-start gap-4 ${
                mode === "create" &&
                Object.keys(extractionSuggestions).length > 0
                  ? "bg-amber-50 border-amber-200"
                  : "bg-blue-50 border-blue-100"
              }`}
            >
              <FileText
                className={`mt-1 flex-shrink-0 ${
                  mode === "create" &&
                  Object.keys(extractionSuggestions).length > 0
                    ? "text-amber-600"
                    : "text-blue-600"
                }`}
                size={20}
              />
              <div>
                <p
                  className={`text-sm font-semibold mb-1 ${
                    mode === "create" &&
                    Object.keys(extractionSuggestions).length > 0
                      ? "text-amber-900"
                      : "text-blue-900"
                  }`}
                >
                  {mode === "create" &&
                  Object.keys(extractionSuggestions).length > 0
                    ? "Additional Information Needed"
                    : mode === "create"
                    ? "AI Auto-Populated"
                    : "View Session Details"}
                </p>
                <p
                  className={`text-sm leading-relaxed ${
                    mode === "create" &&
                    Object.keys(extractionSuggestions).length > 0
                      ? "text-amber-800"
                      : "text-blue-800"
                  }`}
                >
                  {mode === "update"
                    ? "Updating this form will modify the active session."
                    : Object.keys(extractionSuggestions).length > 0
                    ? "AI extracted some information but needs more details. Please fill in the highlighted fields below."
                    : "AI has analyzed the thread and pre-filled available information. Review and edit as needed."}
                </p>
              </div>
            </div>
          )}

          {/* Form Fields */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Sender Name */}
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
                disabled={isExtracting}
                className={`w-full border rounded-lg p-3 text-sm focus:ring-2 focus:border-blue-500 outline-none transition-all shadow-sm ${
                  extractionSuggestions.sender_name
                    ? "border-amber-300 bg-amber-50 focus:ring-amber-500"
                    : "border-slate-300 focus:ring-blue-500"
                } ${isExtracting ? "opacity-50 cursor-not-allowed" : ""}`}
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

            {/* Recipient Name */}
            <div className="space-y-2">
              <label className="text-xs font-bold text-slate-500 uppercase tracking-wide">
                Recipient Name
              </label>
              <input
                type="text"
                disabled={isExtracting}
                className={`w-full border border-slate-300 rounded-lg p-3 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none transition-all shadow-sm ${
                  isExtracting ? "opacity-50 cursor-not-allowed" : ""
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

            {/* Origin City */}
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
                disabled={isExtracting}
                className={`w-full border rounded-lg p-3 text-sm focus:ring-2 focus:border-blue-500 outline-none transition-all shadow-sm ${
                  extractionSuggestions.sender_city
                    ? "border-amber-300 bg-amber-50 focus:ring-amber-500"
                    : "border-slate-300 focus:ring-blue-500"
                } ${isExtracting ? "opacity-50 cursor-not-allowed" : ""}`}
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

            {/* Destination City */}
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
                disabled={isExtracting}
                className={`w-full border rounded-lg p-3 text-sm focus:ring-2 focus:border-blue-500 outline-none transition-all shadow-sm ${
                  extractionSuggestions.recipient_city
                    ? "border-amber-300 bg-amber-50 focus:ring-amber-500"
                    : "border-slate-300 focus:ring-blue-500"
                } ${isExtracting ? "opacity-50 cursor-not-allowed" : ""}`}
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

            {/* Package Description */}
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
                disabled={isExtracting}
                className={`w-full border rounded-lg p-3 text-sm focus:ring-2 focus:border-blue-500 outline-none transition-all shadow-sm min-h-[120px] ${
                  extractionSuggestions.package_description
                    ? "border-amber-300 bg-amber-50 focus:ring-amber-500"
                    : "border-slate-300 focus:ring-blue-500"
                } ${isExtracting ? "opacity-50 cursor-not-allowed" : ""}`}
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

        {/* Footer Actions */}
        <div className="px-8 py-6 bg-slate-50 flex justify-end gap-3 border-t border-slate-200">
          <button
            onClick={onClose}
            className="px-6 py-2.5 text-sm text-slate-700 font-bold hover:bg-slate-200 rounded-lg border border-slate-300 bg-white shadow-sm transition-all"
          >
            Cancel
          </button>
          <button
            onClick={onSave}
            disabled={isSaving || !sessionForm.package_description}
            className="px-8 py-2.5 bg-blue-600 text-white text-sm font-bold rounded-lg hover:bg-blue-700 shadow-md hover:shadow-lg flex items-center gap-2 disabled:opacity-50 disabled:shadow-none transition-all"
          >
            {isSaving ? (
              <>
                <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
                Saving...
              </>
            ) : (
              <>
                <CheckCircle2 size={18} strokeWidth={2.5} />{" "}
                {mode === "create" ? "Confirm & Create" : "Save Changes"}
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
};
