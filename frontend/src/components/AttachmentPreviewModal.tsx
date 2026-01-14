import React, { useState, useEffect } from "react";
import { createPortal } from "react-dom";
import { X, Download, ZoomIn, ZoomOut, RotateCw } from "lucide-react";

interface AttachmentPreviewModalProps {
  emailId: number;
  filename: string;
  onClose: () => void;
}

export const AttachmentPreviewModal: React.FC<AttachmentPreviewModalProps> = ({
  emailId,
  filename,
  onClose,
}) => {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [fileType, setFileType] = useState<"pdf" | "image" | "unknown">(
    "unknown"
  );
  const [zoom, setZoom] = useState(100);
  const [rotation, setRotation] = useState(0);

  useEffect(() => {
    // Lock body scroll when modal opens
    document.body.style.overflow = "hidden";

    return () => {
      // Restore body scroll when modal closes
      document.body.style.overflow = "unset";
    };
  }, []);

  useEffect(() => {
    fetchAttachment();
  }, [emailId, filename]);

  const fetchAttachment = async () => {
    try {
      setLoading(true);
      setError(null);

      const url = `https://emailvendor-backend-ev.whitestone-5ed98667.eastus.azurecontainerapps.io/api/v1/emails/${emailId}/attachments/${encodeURIComponent(
        filename
      )}`;
      console.log("[ATTACHMENT] Fetching:", url);

      const response = await fetch(url);

      console.log(
        "[ATTACHMENT] Response status:",
        response.status,
        response.statusText
      );

      if (!response.ok) {
        const errorText = await response.text();
        console.error("[ATTACHMENT] Error response:", errorText);
        throw new Error(
          `Failed to fetch attachment: ${response.status} ${response.statusText}`
        );
      }

      const blob = await response.blob();
      console.log(
        "[ATTACHMENT] Blob received:",
        blob.size,
        "bytes, type:",
        blob.type
      );

      const url_obj = URL.createObjectURL(blob);
      setPreviewUrl(url_obj);

      // Determine file type
      const ext = filename.split(".").pop()?.toLowerCase() || "";
      if (ext === "pdf") {
        setFileType("pdf");
      } else if (["jpg", "jpeg", "png", "gif", "webp", "bmp"].includes(ext)) {
        setFileType("image");
      } else {
        setFileType("unknown");
      }

      console.log(
        "[ATTACHMENT] File type:",
        ext,
        "-> Display as:",
        ext === "pdf"
          ? "pdf"
          : ["jpg", "jpeg", "png", "gif", "webp", "bmp"].includes(ext)
          ? "image"
          : "unknown"
      );
    } catch (err) {
      console.error("[ATTACHMENT] Fetch error:", err);
      setError(
        err instanceof Error ? err.message : "Failed to load attachment"
      );
    } finally {
      setLoading(false);
    }
  };

  const handleDownload = () => {
    if (previewUrl) {
      const a = document.createElement("a");
      a.href = previewUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
    }
  };

  const handleZoomIn = () => setZoom((prev) => Math.min(prev + 25, 200));
  const handleZoomOut = () => setZoom((prev) => Math.max(prev - 25, 50));
  const handleRotate = () => setRotation((prev) => (prev + 90) % 360);

  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  return createPortal(
    <div
      className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/70 backdrop-blur-md"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="relative w-full max-w-4xl h-[90vh] mx-4 flex flex-col">
        {/* Header */}
        <div className="bg-slate-900 rounded-t-xl px-6 py-4 flex items-center justify-between shadow-lg">
          <div className="flex-1 min-w-0 mr-4">
            <h3 className="text-lg font-bold text-white truncate">
              {filename}
            </h3>
            <p className="text-sm text-slate-400">Attachment Preview</p>
          </div>

          <div className="flex items-center gap-2 flex-shrink-0">
            {fileType === "image" && (
              <>
                <button
                  onClick={handleZoomOut}
                  disabled={zoom <= 50}
                  className="p-2 rounded-lg bg-slate-800 text-white hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                  title="Zoom Out"
                >
                  <ZoomOut size={18} />
                </button>
                <span className="text-white text-sm font-medium min-w-[3.5rem] text-center">
                  {zoom}%
                </span>
                <button
                  onClick={handleZoomIn}
                  disabled={zoom >= 200}
                  className="p-2 rounded-lg bg-slate-800 text-white hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                  title="Zoom In"
                >
                  <ZoomIn size={18} />
                </button>
                <button
                  onClick={handleRotate}
                  className="p-2 rounded-lg bg-slate-800 text-white hover:bg-slate-700 transition-colors"
                  title="Rotate"
                >
                  <RotateCw size={18} />
                </button>
              </>
            )}
            <button
              onClick={handleDownload}
              disabled={!previewUrl}
              className="p-2 rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              title="Download"
            >
              <Download size={18} />
            </button>
            <button
              onClick={onClose}
              className="p-2 rounded-lg bg-slate-800 text-white hover:bg-slate-700 transition-colors"
              title="Close"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        {/* Content */}
        <div className="flex-1 bg-slate-800 rounded-b-xl overflow-hidden shadow-2xl">
          {loading && (
            <div className="w-full h-full flex items-center justify-center">
              <div className="text-center">
                <div className="w-12 h-12 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
                <p className="text-white font-medium">Loading attachment...</p>
              </div>
            </div>
          )}

          {error && (
            <div className="w-full h-full flex items-center justify-center">
              <div className="text-center max-w-md">
                <div className="w-16 h-16 bg-red-500/20 rounded-full flex items-center justify-center mx-auto mb-4">
                  <X size={32} className="text-red-500" />
                </div>
                <p className="text-white font-semibold mb-2">
                  Failed to load attachment
                </p>
                <p className="text-slate-400 text-sm">{error}</p>
              </div>
            </div>
          )}

          {!loading && !error && previewUrl && (
            <div className="w-full h-full overflow-auto flex items-center justify-center p-6">
              {fileType === "pdf" && (
                <iframe
                  src={previewUrl}
                  className="w-full h-full border-0 rounded-lg shadow-2xl bg-white"
                  title={filename}
                />
              )}

              {fileType === "image" && (
                <img
                  src={previewUrl}
                  alt={filename}
                  className="max-w-full max-h-full object-contain rounded-lg shadow-2xl transition-transform duration-200"
                  style={{
                    transform: `scale(${zoom / 100}) rotate(${rotation}deg)`,
                  }}
                />
              )}

              {fileType === "unknown" && (
                <div className="text-center">
                  <div className="w-16 h-16 bg-slate-700 rounded-full flex items-center justify-center mx-auto mb-4">
                    <span className="text-3xl">📎</span>
                  </div>
                  <p className="text-white font-semibold mb-2">
                    Preview not available
                  </p>
                  <p className="text-slate-400 text-sm mb-4">
                    This file type cannot be previewed in the browser.
                  </p>
                  <button
                    onClick={handleDownload}
                    className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors inline-flex items-center gap-2"
                  >
                    <Download size={16} />
                    Download File
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
};
