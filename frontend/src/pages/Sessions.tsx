import React, { useEffect, useState, useMemo } from "react";
import {
  Package,
  Box,
  Truck,
  CheckCircle,
  Clock,
  AlertCircle,
  ArrowRight,
  RefreshCw,
  X,
  ChevronLeft,
  ChevronRight,
  User,
  MoreHorizontal,
} from "lucide-react";
import { sessionsApi, vendorsApi } from "../services/api";
import type { ShipmentSession, Vendor } from "../types";

// ==========================================
// 1. SUB-COMPONENT: CLEAN PAGINATION
// ==========================================

interface PaginationProps {
  currentPage: number;
  totalItems: number;
  pageSize: number;
  onPageChange: (page: number) => void;
}

const Pagination: React.FC<PaginationProps> = ({
  currentPage,
  totalItems,
  pageSize,
  onPageChange,
}) => {
  const totalPages = Math.ceil(totalItems / pageSize);

  const paginationRange = useMemo(() => {
    const delta = 1;
    const range = [];
    for (let i = 1; i <= totalPages; i++) {
      if (
        i === 1 ||
        i === totalPages ||
        (i >= currentPage - delta && i <= currentPage + delta)
      ) {
        range.push(i);
      } else if (range[range.length - 1] !== "...") {
        range.push("...");
      }
    }
    return range;
  }, [currentPage, totalPages]);

  if (totalItems === 0) return null;

  const startItem = (currentPage - 1) * pageSize + 1;
  const endItem = Math.min(currentPage * pageSize, totalItems);

  return (
    <div className="flex flex-col sm:flex-row items-center justify-between gap-4 border-t border-gray-200 pt-6 mt-8 pb-8">
      <p className="text-xs sm:text-sm text-gray-500 font-medium order-2 sm:order-1">
        Viewing{" "}
        <span className="text-gray-900 font-bold">
          {startItem}-{endItem}
        </span>{" "}
        of <span className="text-gray-900 font-bold">{totalItems}</span>{" "}
        shipments
      </p>

      <div className="flex items-center gap-2 bg-white p-1.5 rounded-xl border border-gray-200 shadow-sm order-1 sm:order-2 w-full sm:w-auto justify-between sm:justify-start">
        <button
          onClick={() => onPageChange(currentPage - 1)}
          disabled={currentPage === 1}
          className="p-2 rounded-lg text-gray-500 hover:text-gray-900 hover:bg-gray-50 disabled:opacity-30 transition-colors flex items-center gap-1 disabled:cursor-not-allowed"
        >
          <ChevronLeft className="w-4 h-4" />
          <span className="text-xs font-bold sm:hidden">Prev</span>
        </button>

        <div className="hidden sm:flex items-center gap-1 px-2">
          {paginationRange.map((page, idx) =>
            typeof page === "number" ? (
              <button
                key={idx}
                onClick={() => onPageChange(page)}
                className={`w-8 h-8 flex items-center justify-center text-xs font-bold rounded-lg transition-all ${
                  currentPage === page
                    ? "bg-gray-900 text-white shadow-md"
                    : "text-gray-500 hover:bg-gray-100"
                }`}
              >
                {page}
              </button>
            ) : (
              <span key={idx} className="text-gray-300 text-xs px-1">
                ...
              </span>
            )
          )}
        </div>

        {/* Mobile Page Indicator */}
        <span className="text-xs font-bold text-gray-900 sm:hidden">
          Page {currentPage} of {totalPages}
        </span>

        <button
          onClick={() => onPageChange(currentPage + 1)}
          disabled={currentPage === totalPages}
          className="p-2 rounded-lg text-gray-500 hover:text-gray-900 hover:bg-gray-50 disabled:opacity-30 transition-colors flex items-center gap-1 disabled:cursor-not-allowed"
        >
          <span className="text-xs font-bold sm:hidden">Next</span>
          <ChevronRight className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
};

// ==========================================
// 2. MAIN COMPONENT
// ==========================================

const Sessions: React.FC = () => {
  // --- Data State ---
  const [sessions, setSessions] = useState<ShipmentSession[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [loading, setLoading] = useState(true);

  // --- Pagination State ---
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);
  const [totalItems, setTotalItems] = useState(0);

  // --- Filter State ---
  const [filterStatus, setFilterStatus] = useState<string>("all");

  // --- Modal States ---
  const [selectedSession, setSelectedSession] =
    useState<ShipmentSession | null>(null);
  const [showAssignModal, setShowAssignModal] = useState(false);
  const [selectedVendor, setSelectedVendor] = useState<string>("");
  const [assigning, setAssigning] = useState(false);
  const [viewSession, setViewSession] = useState<ShipmentSession | null>(null);

  // --- Data Loading ---
  const loadData = async () => {
    try {
      setLoading(true);
      const offset = (page - 1) * pageSize;
      const [sessionsRes, vendorsRes] = await Promise.all([
        sessionsApi.getAll(undefined, undefined, pageSize, offset),
        vendorsApi.getAll(),
      ]);

      const sortedSessions = sessionsRes.data.sort(
        (a: any, b: any) =>
          new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      );
      setSessions(sortedSessions);
      setVendors(vendorsRes.data);

      const calculatedTotal =
        sessionsRes.data.length < pageSize
          ? offset + sessionsRes.data.length
          : offset + pageSize * page;
      setTotalItems(calculatedTotal);
    } catch (error: any) {
      console.error("Failed to load data:", error);
    } finally {
      setLoading(false);
    }
  };

  const handleManualRefresh = () => {
    loadData();
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 30000);
    return () => clearInterval(interval);
  }, [page, pageSize]);

  // --- Assignment Logic ---
  const handleAssignVendor = async () => {
    if (!selectedSession || !selectedVendor) return;
    try {
      setAssigning(true);
      await sessionsApi.assignVendor(
        selectedSession.id,
        parseInt(selectedVendor)
      );
      setShowAssignModal(false);
      setSelectedSession(null);
      setSelectedVendor("");
      loadData();
    } catch (error) {
      console.error("Failed to assign vendor:", error);
      alert("Failed to assign vendor");
    } finally {
      setAssigning(false);
    }
  };

  // --- Helpers ---
  const getVendorName = (vendorId?: number) => {
    if (!vendorId) return null;
    return vendors.find((v) => v.id === vendorId)?.name;
  };

  // --- STATUS CONFIGURATION ---
  const getSessionDisplayStatus = (session: ShipmentSession) => {
    if (!session.vendor_id) {
      return {
        label: "Needs Action",
        style: "bg-gray-900 text-white border-transparent",
        icon: AlertCircle,
      };
    }
    if (session.vendor_replied_at) {
      return {
        label: "Completed",
        style: "bg-blue-50 text-blue-700 border-blue-200",
        icon: CheckCircle,
      };
    }
    if (session.vendor_notified_at) {
      return {
        label: "Pending Reply",
        style: "bg-amber-50 text-amber-700 border-amber-200",
        icon: Clock,
      };
    }
    return {
      label: "Assigned",
      style: "bg-white text-gray-900 border-gray-200 shadow-sm",
      icon: Truck,
    };
  };

  const filteredSessions = sessions.filter((session) => {
    if (filterStatus === "all") return true;
    if (filterStatus === "replied") return session.vendor_replied_at;
    if (filterStatus === "pending_reply")
      return session.vendor_id && !session.vendor_replied_at;
    if (filterStatus === "unassigned") return !session.vendor_id;
    return session.status === filterStatus;
  });

  const counts = {
    all: sessions.length,
    unassigned: sessions.filter((s) => !s.vendor_id).length,
    pending_reply: sessions.filter((s) => s.vendor_id && !s.vendor_replied_at)
      .length,
    replied: sessions.filter((s) => s.vendor_replied_at).length,
  };

  // --- Loading State ---
  if (loading && sessions.length === 0) {
    return (
      <div className="flex items-center justify-center min-h-[80vh] font-poppins bg-gray-50/50">
        <div className="flex flex-col items-center gap-4 animate-pulse">
          <div className="w-12 h-12 border-4 border-gray-200 border-t-black rounded-full animate-spin" />
          <p className="text-gray-500 font-medium tracking-tight">
            Syncing Shipments...
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F8F9FA] font-poppins text-gray-900 pb-20">
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&display=swap'); .font-poppins { font-family: 'Poppins', sans-serif; } .scrollbar-hide::-webkit-scrollbar { display: none; } .scrollbar-hide { -ms-overflow-style: none; scrollbar-width: none; }`}</style>

      <div className="max-w-7xl mx-auto p-4 sm:p-6 lg:p-8 space-y-6">
        {/* --- Header Section --- */}
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-gray-900 flex items-center gap-3">
              Shipments
            </h1>
            <p className="text-sm text-gray-500 mt-1 font-medium">
              Manage assignments and track vendor status.
            </p>
          </div>
          <button
            onClick={handleManualRefresh}
            className="flex items-center justify-center gap-2 px-4 py-3 sm:py-2.5 bg-white hover:bg-gray-50 border border-gray-200 rounded-xl transition-all font-semibold text-sm shadow-sm text-gray-700 active:scale-95"
          >
            <RefreshCw className="w-4 h-4" />
            <span>Sync Data</span>
          </button>
        </div>

        {/* --- Sticky Tabs for Mobile --- */}
        <div className="sticky top-0 z-20 bg-[#F8F9FA]/95 backdrop-blur-sm pt-2 pb-2 -mx-4 px-4 sm:static sm:mx-0 sm:px-0 sm:pt-0 sm:pb-0 sm:bg-transparent">
          <div className="flex overflow-x-auto scrollbar-hide snap-x">
            <div className="inline-flex p-1 bg-gray-200/50 rounded-xl min-w-max">
              {[
                { key: "all", label: "All" },
                { key: "unassigned", label: "Needs Action" },
                { key: "pending_reply", label: "Pending" },
                { key: "replied", label: "Completed" },
              ].map((filter) => {
                const isActive = filterStatus === filter.key;
                return (
                  <button
                    key={filter.key}
                    onClick={() => {
                      setFilterStatus(filter.key);
                      setPage(1); // Reset page on filter change
                    }}
                    className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs sm:text-sm font-semibold transition-all whitespace-nowrap snap-start ${
                      isActive
                        ? "bg-white text-gray-900 shadow-sm"
                        : "text-gray-500 hover:text-gray-700 hover:bg-gray-200/50"
                    }`}
                  >
                    {filter.label}
                    <span
                      className={`min-w-[18px] h-5 flex items-center justify-center rounded-md text-[10px] font-bold ${
                        isActive
                          ? "bg-gray-100 text-gray-900"
                          : "bg-gray-300/40 text-gray-600"
                      }`}
                    >
                      {counts[filter.key as keyof typeof counts]}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* --- Content Grid --- */}
        {filteredSessions.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 px-4 bg-white rounded-3xl border border-dashed border-gray-300 text-center">
            <div className="w-16 h-16 bg-gray-50 rounded-full flex items-center justify-center mb-4">
              <Package className="w-8 h-8 text-gray-300" />
            </div>
            <h3 className="text-lg font-bold text-gray-900">
              No shipments found
            </h3>
            <p className="text-sm text-gray-500 mt-1 max-w-[250px]">
              Adjust your filters or sync data to check for new requests.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 sm:gap-6">
            {filteredSessions.map((session) => {
              const status = getSessionDisplayStatus(session);
              const StatusIcon = status.icon;

              return (
                <div
                  key={session.id}
                  className="group flex flex-col bg-white rounded-2xl border border-gray-200 shadow-sm hover:shadow-md hover:border-blue-200 transition-all duration-300 overflow-hidden"
                >
                  {/* Card Header */}
                  <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/50">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[10px] font-bold text-gray-500 bg-white border border-gray-200 px-1.5 py-0.5 rounded">
                        ID: {session.id}
                      </span>
                      <span className="text-xs text-gray-400 font-medium">
                        {new Date(session.created_at).toLocaleDateString()}
                      </span>
                    </div>
                    <div
                      className={`px-2.5 py-1 rounded-full border text-[10px] font-bold flex items-center gap-1 uppercase tracking-wide ${status.style}`}
                    >
                      <StatusIcon className="w-3 h-3" />
                      {status.label}
                    </div>
                  </div>

                  {/* Body: Responsive Layout */}
                  <div className="p-5 flex-1">
                    {/* Visual Route Timeline - Responsive Switch */}
                    <div className="relative mb-5">
                      {/* --- Mobile: Vertical Layout --- */}
                      <div className="flex flex-col gap-4 sm:hidden">
                        {/* Connecting Line Vertical */}
                        <div className="absolute top-4 bottom-4 left-[11px] w-[2px] border-l-2 border-dashed border-gray-300 z-0"></div>

                        {/* From Node */}
                        <div className="relative z-10 pl-8">
                          <div className="absolute left-0 top-1 w-6 h-6 rounded-full bg-white border-[3px] border-blue-600 shadow-sm z-10"></div>
                          <p className="text-[10px] font-bold text-gray-400 uppercase tracking-wider mb-0.5">
                            Origin
                          </p>
                          <p className="text-base font-bold text-gray-900 leading-tight">
                            {session.sender_city || "Unknown"}
                          </p>
                          <p className="text-xs text-gray-500 mt-0.5">
                            {session.sender_country}
                          </p>
                        </div>

                        {/* To Node */}
                        <div className="relative z-10 pl-8">
                          <div className="absolute left-0 top-1 w-6 h-6 rounded-full bg-gray-900 border-2 border-white ring-1 ring-gray-200 shadow-sm z-10 flex items-center justify-center">
                            <div className="w-1.5 h-1.5 bg-white rounded-full"></div>
                          </div>
                          <p className="text-[10px] font-bold text-gray-400 uppercase tracking-wider mb-0.5">
                            Destination
                          </p>
                          <p className="text-base font-bold text-gray-900 leading-tight">
                            {session.recipient_city || "Unknown"}
                          </p>
                          <p className="text-xs text-gray-500 mt-0.5">
                            {session.recipient_country}
                          </p>
                        </div>
                      </div>

                      {/* --- Tablet/Desktop: Horizontal Layout --- */}
                      <div className="hidden sm:flex items-center justify-between gap-4">
                        {/* Origin */}
                        <div className="flex-1 min-w-0">
                          <p className="text-[10px] font-bold text-blue-600 uppercase tracking-wider mb-1">
                            From
                          </p>
                          <p className="text-lg font-bold text-gray-900 truncate">
                            {session.sender_city || "Unknown"}
                          </p>
                          <p className="text-xs text-gray-500 truncate">
                            {session.sender_country}
                          </p>
                        </div>

                        {/* Connector */}
                        <div className="flex-shrink-0 flex flex-col items-center justify-center px-2">
                          <div className="w-16 h-[1px] border-t-2 border-dashed border-gray-300 relative top-1/2"></div>
                          <Truck className="w-4 h-4 text-gray-300 mt-[-9px] bg-white px-0.5" />
                        </div>

                        {/* Destination */}
                        <div className="flex-1 min-w-0 text-right">
                          <p className="text-[10px] font-bold text-gray-400 uppercase tracking-wider mb-1">
                            To
                          </p>
                          <p className="text-lg font-bold text-gray-900 truncate">
                            {session.recipient_city || "Unknown"}
                          </p>
                          <p className="text-xs text-gray-500 truncate">
                            {session.recipient_country}
                          </p>
                        </div>
                      </div>
                    </div>

                    {/* Cargo Info Snippet */}
                    <div className="bg-gray-50 rounded-xl p-3.5 border border-gray-100 flex justify-between items-center gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 mb-1">
                          <Box className="w-3.5 h-3.5 text-gray-400" />
                          <span className="text-[10px] font-bold text-gray-400 uppercase tracking-widest">
                            Cargo
                          </span>
                        </div>
                        <p className="text-xs sm:text-sm font-medium text-gray-700 line-clamp-1">
                          {session.package_description ||
                            "Standard cargo details..."}
                        </p>
                      </div>
                      <button
                        onClick={() => setViewSession(session)}
                        className="p-2 bg-white border border-gray-200 rounded-lg hover:bg-blue-50 hover:border-blue-200 hover:text-blue-600 transition-colors shadow-sm shrink-0"
                      >
                        <ArrowRight className="w-4 h-4" />
                      </button>
                    </div>
                  </div>

                  {/* Card Footer: Actions */}
                  <div className="px-5 py-3.5 bg-gray-50/50 border-t border-gray-100 mt-auto">
                    {session.vendor_id ? (
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 rounded-lg bg-white border border-gray-200 flex items-center justify-center text-xs font-bold text-gray-700 shadow-sm">
                            {getVendorName(session.vendor_id)?.charAt(0)}
                          </div>
                          <div className="min-w-0">
                            <p className="text-[10px] uppercase font-bold text-gray-400 tracking-wider">
                              Partner
                            </p>
                            <p className="text-xs sm:text-sm font-bold text-gray-900 truncate max-w-[120px] sm:max-w-none">
                              {getVendorName(session.vendor_id)}
                            </p>
                          </div>
                        </div>
                        {session.vendor_replied_at && (
                          <span className="text-xs font-bold text-blue-600 bg-blue-50 px-2 py-1 rounded-md border border-blue-100">
                            Quote Received
                          </span>
                        )}
                      </div>
                    ) : (
                      <button
                        onClick={() => {
                          setSelectedSession(session);
                          setShowAssignModal(true);
                        }}
                        className="w-full py-2.5 bg-gray-900 text-white rounded-lg text-sm font-bold hover:bg-gray-800 transition-all flex items-center justify-center gap-2 shadow-sm active:scale-[0.98]"
                      >
                        <Truck className="w-4 h-4" />
                        Assign Vendor
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        <Pagination
          currentPage={page}
          totalItems={totalItems}
          pageSize={pageSize}
          onPageChange={(p) => setPage(p)}
        />
      </div>

      {/* ========================================== */}
      {/* 3. MODALS */}
      {/* ========================================== */}

      {/* --- View Details Modal (Full Screen on Mobile / Center on Desktop) --- */}
      {viewSession && (
        <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center">
          <div
            className="absolute inset-0 bg-gray-900/60 backdrop-blur-sm transition-opacity"
            onClick={() => setViewSession(null)}
          />

          <div className="relative w-full sm:max-w-xl bg-white rounded-t-2xl sm:rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh] animate-in slide-in-from-bottom-4 sm:zoom-in-95 duration-200">
            {/* Modal Header */}
            <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-white sticky top-0 z-20">
              <div>
                <h3 className="text-lg font-bold text-gray-900 flex items-center gap-2">
                  Shipment Manifest
                </h3>
                <p className="text-xs text-gray-500 font-mono mt-0.5">
                  #{viewSession.id}
                </p>
              </div>
              <button
                onClick={() => setViewSession(null)}
                className="p-2 rounded-full bg-gray-100 hover:bg-gray-200 text-gray-500 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto bg-white">
              {/* Timeline Visual */}
              <div className="relative pl-4 pb-6">
                <div className="absolute top-3 bottom-3 left-[11px] w-[2px] bg-gray-100"></div>

                {/* Origin Item */}
                <div className="relative z-10 flex gap-5 mb-8">
                  <div className="w-6 h-6 rounded-full bg-white border-[4px] border-blue-600 shadow-sm flex-shrink-0"></div>
                  <div className="flex-1">
                    <span className="text-[10px] font-bold bg-blue-50 text-blue-700 px-2 py-0.5 rounded uppercase tracking-wider mb-1 inline-block">
                      Origin
                    </span>
                    <h4 className="text-xl font-bold text-gray-900">
                      {viewSession.sender_city}
                    </h4>
                    <p className="text-sm text-gray-500 mb-3">
                      {viewSession.sender_country}
                    </p>

                    <div className="bg-gray-50 p-3 rounded-xl border border-gray-100 flex gap-3">
                      <div className="w-8 h-8 rounded-full bg-white flex items-center justify-center text-gray-400 border border-gray-200 shrink-0">
                        <User className="w-4 h-4" />
                      </div>
                      <div>
                        <p className="text-xs font-bold text-gray-900">
                          {viewSession.sender_name}
                        </p>
                        <p className="text-xs text-gray-500 mt-0.5 break-all">
                          {viewSession.sender_address}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Destination Item */}
                <div className="relative z-10 flex gap-5">
                  <div className="w-6 h-6 rounded-full bg-gray-900 border-2 border-white ring-1 ring-gray-100 shadow-sm flex-shrink-0 flex items-center justify-center">
                    <div className="w-1.5 h-1.5 bg-white rounded-full"></div>
                  </div>
                  <div className="flex-1">
                    <span className="text-[10px] font-bold bg-gray-100 text-gray-600 px-2 py-0.5 rounded uppercase tracking-wider mb-1 inline-block">
                      Destination
                    </span>
                    <h4 className="text-xl font-bold text-gray-900">
                      {viewSession.recipient_city}
                    </h4>
                    <p className="text-sm text-gray-500 mb-3">
                      {viewSession.recipient_country}
                    </p>

                    <div className="bg-gray-50 p-3 rounded-xl border border-gray-100 flex gap-3">
                      <div className="w-8 h-8 rounded-full bg-white flex items-center justify-center text-gray-400 border border-gray-200 shrink-0">
                        <User className="w-4 h-4" />
                      </div>
                      <div>
                        <p className="text-xs font-bold text-gray-900">
                          {viewSession.recipient_name}
                        </p>
                        <p className="text-xs text-gray-500 mt-0.5 break-all">
                          {viewSession.recipient_address}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Package Details Box */}
              <div className="border-t border-gray-100 pt-6 mt-2">
                <h4 className="text-xs font-bold text-gray-900 mb-3 flex items-center gap-2 uppercase tracking-wide">
                  <Box className="w-4 h-4 text-gray-400" /> Package Info
                </h4>
                <div className="bg-gray-50 p-4 rounded-xl border border-gray-200 text-sm text-gray-700 leading-relaxed">
                  {viewSession.package_description ||
                    "No specific details provided."}
                </div>
              </div>
            </div>

            <div className="p-4 bg-gray-50 border-t border-gray-100 flex justify-end">
              <button
                onClick={() => setViewSession(null)}
                className="w-full sm:w-auto px-6 py-3 bg-white border border-gray-200 text-gray-700 font-bold rounded-xl hover:bg-gray-100 transition-all shadow-sm active:scale-[0.98]"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* --- Assign Vendor Modal --- */}
      {showAssignModal && selectedSession && (
        <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center">
          <div
            className="absolute inset-0 bg-gray-900/60 backdrop-blur-sm transition-opacity"
            onClick={() => setShowAssignModal(false)}
          />

          <div className="relative w-full sm:max-w-md bg-white rounded-t-2xl sm:rounded-2xl shadow-2xl overflow-hidden animate-in slide-in-from-bottom-4 sm:zoom-in-95 duration-200">
            <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/50">
              <h3 className="text-lg font-bold text-gray-900">
                Assign Partner
              </h3>
              <button
                onClick={() => setShowAssignModal(false)}
                className="text-gray-400 hover:text-gray-900 p-1"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-6">
              <div className="bg-blue-50 p-4 rounded-xl border border-blue-100 flex gap-3 items-start">
                <Package className="w-5 h-5 text-blue-600 mt-0.5 shrink-0" />
                <div>
                  <p className="text-xs font-bold text-blue-700 uppercase tracking-wide mb-0.5">
                    Shipment #{selectedSession.id}
                  </p>
                  <p className="text-sm text-gray-700 line-clamp-2">
                    {selectedSession.package_description ||
                      "Standard shipment details..."}
                  </p>
                </div>
              </div>

              <div>
                <label className="block text-sm font-bold text-gray-900 mb-2">
                  Select Vendor
                </label>
                <div className="relative">
                  <select
                    value={selectedVendor}
                    onChange={(e) => setSelectedVendor(e.target.value)}
                    className="w-full appearance-none bg-white border border-gray-200 rounded-xl px-4 py-3.5 text-sm font-medium focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all text-gray-700"
                  >
                    <option value="">Choose a partner...</option>
                    {vendors.map((vendor) => (
                      <option key={vendor.id} value={vendor.id}>
                        {vendor.name} • {vendor.company || "Freelance"}
                      </option>
                    ))}
                  </select>
                  <div className="pointer-events-none absolute inset-y-0 right-0 flex items-center px-4 text-gray-500">
                    <MoreHorizontal className="w-4 h-4" />
                  </div>
                </div>
              </div>
            </div>

            <div className="p-6 border-t border-gray-100 flex flex-col sm:flex-row gap-3 bg-gray-50/50">
              <button
                onClick={() => {
                  setShowAssignModal(false);
                  setSelectedVendor("");
                }}
                className="order-2 sm:order-1 w-full sm:w-auto px-5 py-3 text-sm font-bold text-gray-600 bg-white border border-gray-200 rounded-xl hover:bg-gray-50 transition-colors active:scale-[0.98]"
              >
                Cancel
              </button>
              <button
                onClick={handleAssignVendor}
                disabled={!selectedVendor || assigning}
                className="order-1 sm:order-2 w-full sm:w-auto px-5 py-3 text-sm font-bold text-white bg-gray-900 rounded-xl hover:bg-gray-800 disabled:opacity-50 transition-all shadow-sm active:scale-[0.98] flex justify-center items-center gap-2"
              >
                {assigning ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : (
                  "Confirm Assignment"
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default Sessions;
