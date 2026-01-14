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
  Plane,
  Ship,
  FileText,
} from "lucide-react";
import { jobsApi, vendorsApi } from "../services/api";
import type { ClearanceJob, Vendor } from "../types";
import EmailBodyRenderer from "../components/EmailBodyRenderer";
import { getJobStatusDisplay, getJobStatusColor, getTransportModeIcon, formatIncoterm } from "../utils/jobUtils";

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
        clearance jobs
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

// Thread interface for grouped sessions
interface SessionThread {
  threadKey: string;
  sessions: ClearanceJob[];
  latestSession: ClearanceJob;
  firstSession: ClearanceJob;
  emailCount: number;
}

const Sessions: React.FC = () => {
  // --- Data State ---
  const [sessions, setSessions] = useState<ClearanceJob[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [loading, setLoading] = useState(true);

  // --- Pagination State ---
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);
  const [totalItems, setTotalItems] = useState(0);

  // --- Filter State ---
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [jobType, setJobType] = useState<'all' | 'freight' | 'clearance'>('all');
  
  // --- Threading State ---
  const [expandedThreads, setExpandedThreads] = useState<Set<string>>(new Set());

  // --- Modal States ---
  const [selectedSession, setSelectedSession] =
    useState<ClearanceJob | null>(null);
  const [showAssignModal, setShowAssignModal] = useState(false);
  const [selectedVendor, setSelectedVendor] = useState<string>("");
  const [assigning, setAssigning] = useState(false);
  const [viewSession, setViewSession] = useState<ClearanceJob | null>(null);
  
  // --- Edit Modal State ---
  const [editSession, setEditSession] = useState<ClearanceJob | null>(null);
  const [editForm, setEditForm] = useState<Partial<ClearanceJob>>({});
  const [isSavingEdit, setIsSavingEdit] = useState(false);
  const [shouldRenotifyVendor, setShouldRenotifyVendor] = useState(false);

  // --- Helper: Check if job is freight type (can be assigned) ---
  const isFreightJob = (job: ClearanceJob): boolean => {
    return !!job.transport_mode;
  };

  // --- Data Loading ---
  const loadData = async () => {
    try {
      setLoading(true);
      const offset = (page - 1) * pageSize;
      const [sessionsRes, vendorsRes] = await Promise.all([
        jobsApi.getAll(undefined, undefined, jobType === 'all' ? undefined : jobType, pageSize, offset),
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
  }, [page, pageSize, jobType]);

  // --- Assignment Logic ---
  const handleAssignVendor = async () => {
    if (!selectedSession || !selectedVendor) return;
    try {
      setAssigning(true);
      await jobsApi.assignVendor(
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

  // Handle Edit Session
  const handleEditSession = (session: ClearanceJob) => {
    setEditSession(session);
    setShouldRenotifyVendor(false);
    setEditForm({
      shipper_name: session.shipper_name,
      consignee_name: session.consignee_name,
      shipper_city: session.shipper_city,
      consignee_city: session.consignee_city,
      shipper_country: session.shipper_country,
      consignee_country: session.consignee_country,
      shipper_address: session.shipper_address,
      consignee_address: session.consignee_address,
      cargo_description: session.cargo_description,
      cargo_weight: session.cargo_weight,
      transport_mode: session.transport_mode,
      incoterm: session.incoterm,
      customs_status: session.customs_status,
    });
  };

  const handleSaveEdit = async () => {
    if (!editSession) return;
    
    try {
      setIsSavingEdit(true);
      
      // Check if critical fields changed
      const criticalFieldsChanged = 
        editForm.cargo_description !== editSession.cargo_description ||
        editForm.shipper_city !== editSession.shipper_city ||
        editForm.consignee_city !== editSession.consignee_city;
      
      // If critical fields changed and vendor already replied, clear the reply
      const updatePayload = { ...editForm };
      if (criticalFieldsChanged && editSession.vendor_replied_at) {
        updatePayload.vendor_replied_at = null as any;
        updatePayload.vendor_reply_content = null as any;
      }
      
      await jobsApi.update(editSession.id, updatePayload);
      
      // Re-notify vendor if requested and vendor is assigned
      if (shouldRenotifyVendor && editSession.vendor_id) {
        try {
          await jobsApi.assignVendor(editSession.id, editSession.vendor_id);
        } catch (error) {
          console.error("Failed to re-notify vendor:", error);
        }
      }
      
      await loadData();
      setEditSession(null);
      setEditForm({});
      setShouldRenotifyVendor(false);
    } catch (error) {
      console.error("Failed to update session:", error);
      alert("Failed to update session");
    } finally {
      setIsSavingEdit(false);
    }
  };

  // --- Helpers ---
  const getVendorName = (vendorId?: number) => {
    if (!vendorId) return null;
    return vendors.find((v) => v.id === vendorId)?.name;
  };

  // --- STATUS CONFIGURATION ---
  const getSessionDisplayStatus = (session: ClearanceJob) => {
    if (!session.vendor_id) {
      return {
        label: "Needs Action",
        style: "bg-gray-900 text-white border-transparent",
        icon: AlertCircle,
      };
    }
    if (session.status === "delivered") {
      return {
        label: "Delivered",
        style: "bg-emerald-50 text-emerald-700 border-emerald-200",
        icon: CheckCircle,
      };
    }
    if (session.status === "cleared") {
      return {
        label: "Customs Cleared",
        style: "bg-blue-50 text-blue-700 border-blue-200",
        icon: CheckCircle,
      };
    }
    if (session.status === "customs_processing") {
      return {
        label: "Customs Processing",
        style: "bg-purple-50 text-purple-700 border-purple-200",
        icon: FileText,
      };
    }
    if (session.vendor_replied_at) {
      return {
        label: "Quote Received",
        style: "bg-blue-50 text-blue-700 border-blue-200",
        icon: CheckCircle,
      };
    }
    if (session.vendor_notified_at) {
      return {
        label: "Pending Quote",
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
    if (filterStatus === "replied") return session.vendor_replied_at || session.status === "delivered" || session.status === "cleared";
    if (filterStatus === "pending_reply")
      return session.vendor_id && !session.vendor_replied_at && session.status !== "delivered" && session.status !== "cleared";
    if (filterStatus === "unassigned") return !session.vendor_id;
    return session.status === filterStatus;
  });

  // ==========================================
  // THREADING LOGIC - Group sessions by sender email or thread
  // ==========================================
  const sessionThreads = useMemo<SessionThread[]>(() => {
    const threadMap: { [key: string]: ClearanceJob[] } = {};
    
    filteredSessions.forEach((session) => {
      // Create a thread key based on:
      // 1. thread_id if available
      // 2. shipper_name + shipper_city combination (assuming same client)
      // 3. email_id as fallback (single email sessions)
      let threadKey: string;
      
      if (session.thread_id && session.thread_id.trim() !== "") {
        threadKey = session.thread_id;
      } else if (session.shipper_name) {
        // Group by shipper name + shipper_city to identify same client
        const shipperKey = `${session.shipper_name}_${session.shipper_city || 'unknown'}`
          .toLowerCase()
          .replace(/\s+/g, '_');
        threadKey = `shipper_${shipperKey}`;
      } else {
        // Fallback to unique per email
        threadKey = `single_${session.email_id}`;
      }
      
      if (!threadMap[threadKey]) {
        threadMap[threadKey] = [];
      }
      threadMap[threadKey].push(session);
    });
    
    // Convert to thread objects
    const threads: SessionThread[] = Object.entries(threadMap).map(
      ([threadKey, threadSessions]) => {
        // Sort by creation date (oldest first)
        const sortedSessions = threadSessions.sort(
          (a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
        );
        
        return {
          threadKey,
          sessions: sortedSessions,
          latestSession: sortedSessions[sortedSessions.length - 1],
          firstSession: sortedSessions[0],
          emailCount: sortedSessions.length
        };
      }
    );
    
    // Sort threads by latest activity (newest first)
    return threads.sort(
      (a, b) => 
        new Date(b.latestSession.created_at).getTime() - 
        new Date(a.latestSession.created_at).getTime()
    );
  }, [filteredSessions]);

  const toggleThread = (threadKey: string) => {
    setExpandedThreads(prev => {
      const newSet = new Set(prev);
      if (newSet.has(threadKey)) {
        newSet.delete(threadKey);
      } else {
        newSet.add(threadKey);
      }
      return newSet;
    });
  };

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
            Loading Clearance Jobs...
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
              Clearance Jobs
            </h1>
            <p className="text-sm text-gray-500 mt-1 font-medium">
              Manage freight forwarding and customs clearance workflows.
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

        {/* --- Job Type Tabs --- */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-1">
          <div className="inline-flex w-full">
            <button
              onClick={() => {
                setJobType('all');
                setPage(1);
              }}
              className={`flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-sm font-semibold transition-all ${
                jobType === 'all'
                  ? 'bg-gray-900 text-white shadow-sm'
                  : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'
              }`}
            >
              <Package className="w-4 h-4" />
              All Jobs
            </button>
            <button
              onClick={() => {
                setJobType('freight');
                setPage(1);
              }}
              className={`flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-sm font-semibold transition-all ${
                jobType === 'freight'
                  ? 'bg-gray-900 text-white shadow-sm'
                  : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'
              }`}
            >
              <Truck className="w-4 h-4" />
              Freight Forwarding
            </button>
            <button
              onClick={() => {
                setJobType('clearance');
                setPage(1);
              }}
              className={`flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-sm font-semibold transition-all ${
                jobType === 'clearance'
                  ? 'bg-gray-900 text-white shadow-sm'
                  : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'
              }`}
            >
              <FileText className="w-4 h-4" />
              Customs Clearance
            </button>
          </div>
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
        {sessionThreads.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 px-4 bg-white rounded-3xl border border-dashed border-gray-300 text-center">
            <div className="w-16 h-16 bg-gray-50 rounded-full flex items-center justify-center mb-4">
              <Package className="w-8 h-8 text-gray-300" />
            </div>
            <h3 className="text-lg font-bold text-gray-900">
              No clearance jobs found
            </h3>
            <p className="text-sm text-gray-500 mt-1 max-w-[250px]">
              Adjust your filters or sync data to check for new freight requests.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 sm:gap-6">
            {sessionThreads.map((thread) => {
              const session = thread.latestSession; // Display the latest session in the thread
              const isExpanded = expandedThreads.has(thread.threadKey);
              const hasMultipleEmails = thread.emailCount > 1;
              const status = getSessionDisplayStatus(session);
              const StatusIcon = status.icon;

              // Determine job type based on fields
              const isFreight = session.transport_mode !== null && session.transport_mode !== undefined;
              const isClearance = session.customs_status || session.required_documents;
              const jobTypeDisplay = isFreight && isClearance ? 'Mixed' : isFreight ? 'Freight' : isClearance ? 'Clearance' : 'Unknown';
              const jobTypeBadge = isFreight && !isClearance ? (
                <span className="px-2 py-1 rounded-md bg-blue-100 text-blue-700 text-[10px] font-bold flex items-center gap-1 uppercase tracking-wide">
                  <Truck className="w-3 h-3" />
                  Freight
                </span>
              ) : isClearance && !isFreight ? (
                <span className="px-2 py-1 rounded-md bg-green-100 text-green-700 text-[10px] font-bold flex items-center gap-1 uppercase tracking-wide">
                  <FileText className="w-3 h-3" />
                  Clearance
                </span>
              ) : isFreight && isClearance ? (
                <span className="px-2 py-1 rounded-md bg-purple-100 text-purple-700 text-[10px] font-bold flex items-center gap-1 uppercase tracking-wide">
                  <Package className="w-3 h-3" />
                  Mixed
                </span>
              ) : null;

              return (
                <div
                  key={thread.threadKey}
                  className="group flex flex-col bg-white rounded-2xl border border-gray-200 shadow-sm hover:shadow-md hover:border-blue-200 transition-all duration-300 overflow-hidden"
                >
                  {/* Card Header */}
                  <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/50">
                    <div className="flex items-center gap-2 flex-wrap">
                      {hasMultipleEmails && (
                        <button
                          onClick={() => toggleThread(thread.threadKey)}
                          className="flex items-center gap-1 px-2 py-1 bg-blue-100 text-blue-700 rounded-md text-[10px] font-bold hover:bg-blue-200 transition-colors"
                          title={isExpanded ? "Collapse thread" : "Expand thread"}
                        >
                          <span className="flex items-center justify-center w-4 h-4 bg-blue-600 text-white rounded-full text-[9px]">
                            {thread.emailCount}
                          </span>
                          <span className="uppercase tracking-wide">
                            {isExpanded ? "▼" : "▶"} Thread
                          </span>
                        </button>
                      )}
                      {jobTypeBadge}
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
                            Shipper
                          </p>
                          <p className="text-base font-bold text-gray-900 leading-tight">
                            {session.shipper_city || session.sender_city || "Unknown"}
                          </p>
                          <p className="text-xs text-gray-500 mt-0.5">
                            {session.shipper_country || session.sender_country}
                          </p>
                        </div>

                        {/* To Node */}
                        <div className="relative z-10 pl-8">
                          <div className="absolute left-0 top-1 w-6 h-6 rounded-full bg-gray-900 border-2 border-white ring-1 ring-gray-200 shadow-sm z-10 flex items-center justify-center">
                            <div className="w-1.5 h-1.5 bg-white rounded-full"></div>
                          </div>
                          <p className="text-[10px] font-bold text-gray-400 uppercase tracking-wider mb-0.5">
                            Consignee
                          </p>
                          <p className="text-base font-bold text-gray-900 leading-tight">
                            {session.consignee_city || session.recipient_city || "Unknown"}
                          </p>
                          <p className="text-xs text-gray-500 mt-0.5">
                            {session.consignee_country || session.recipient_country}
                          </p>
                        </div>
                      </div>

                      {/* --- Tablet/Desktop: Horizontal Layout --- */}
                      <div className="hidden sm:flex items-center justify-between gap-4">
                        {/* Origin */}
                        <div className="flex-1 min-w-0">
                          <p className="text-[10px] font-bold text-blue-600 uppercase tracking-wider mb-1 flex items-center gap-1">
                            <span>{getTransportModeIcon(session.transport_mode)}</span>
                            <span>POL</span>
                          </p>
                          <p className="text-lg font-bold text-gray-900 truncate">
                            {session.shipper_city || session.sender_city || "Unknown"}
                          </p>
                          <p className="text-xs text-gray-500 truncate">
                            {session.shipper_country || session.sender_country}
                          </p>
                          {session.incoterm && (
                            <p className="text-[10px] font-semibold text-purple-600 mt-1">
                              {formatIncoterm(session.incoterm)}
                            </p>
                          )}
                        </div>

                        {/* Connector */}
                        <div className="flex-shrink-0 flex flex-col items-center justify-center px-2">
                          <div className="w-16 h-[1px] border-t-2 border-dashed border-gray-300 relative top-1/2"></div>
                          {session.transport_mode === 'Air' ? (
                            <Plane className="w-4 h-4 text-gray-400 mt-[-9px] bg-white px-0.5" />
                          ) : session.transport_mode === 'Sea' ? (
                            <Ship className="w-4 h-4 text-gray-400 mt-[-9px] bg-white px-0.5" />
                          ) : (
                            <Truck className="w-4 h-4 text-gray-300 mt-[-9px] bg-white px-0.5" />
                          )}
                        </div>

                        {/* Destination */}
                        <div className="flex-1 min-w-0 text-right">
                          <p className="text-[10px] font-bold text-gray-400 uppercase tracking-wider mb-1">
                            POD
                          </p>
                          <p className="text-lg font-bold text-gray-900 truncate">
                            {session.consignee_city || session.recipient_city || "Unknown"}
                          </p>
                          <p className="text-xs text-gray-500 truncate">
                            {session.consignee_country || session.recipient_country}
                          </p>
                          {session.customs_status && (
                            <p className="text-[10px] font-semibold text-purple-600 mt-1">
                              {session.customs_status.replace('_', ' ').toUpperCase()}
                            </p>
                          )}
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
                          {session.cargo_description || session.package_description ||
                            "Standard cargo details..."}
                        </p>
                      </div>
                      <button
                        onClick={() => setViewSession(session)}
                        className="p-2 bg-white border border-gray-200 rounded-lg hover:bg-blue-50 hover:border-blue-200 hover:text-blue-600 transition-colors shadow-sm shrink-0"
                      >
                        <ArrowRight className="w-4 h-4" />
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleEditSession(session);
                        }}
                        className="p-2 bg-white border border-gray-200 rounded-lg hover:bg-gray-100 transition-colors shadow-sm shrink-0"
                        title="Edit Shipment"
                      >
                        <MoreHorizontal className="w-4 h-4" />
                      </button>
                    </div>
                  </div>

                  {/* Expanded Thread View - Show all emails in thread */}
                  {isExpanded && hasMultipleEmails && (
                    <div className="px-5 py-3 bg-blue-50/30 border-t border-blue-100">
                      <p className="text-xs font-bold text-gray-700 mb-2">
                        Thread History ({thread.emailCount} emails):
                      </p>
                      <div className="space-y-2">
                        {thread.sessions.map((threadSession, idx) => {
                          const threadStatus = getSessionDisplayStatus(threadSession);
                          const ThreadStatusIcon = threadStatus.icon;
                          
                          return (
                            <div
                              key={threadSession.id}
                              className="p-3 bg-white rounded-lg border border-gray-200 text-xs"
                            >
                              <div className="flex items-center justify-between mb-2">
                                <div className="flex items-center gap-2">
                                  <span className="font-mono text-[9px] font-bold text-gray-500 bg-gray-100 px-1.5 py-0.5 rounded">
                                    #{idx + 1} - ID: {threadSession.id}
                                  </span>
                                  <span className="text-[10px] text-gray-400">
                                    {new Date(threadSession.created_at).toLocaleString()}
                                  </span>
                                </div>
                                <div
                                  className={`px-2 py-0.5 rounded-full border text-[9px] font-bold flex items-center gap-1 ${threadStatus.style}`}
                                >
                                  <ThreadStatusIcon className="w-2.5 h-2.5" />
                                  {threadStatus.label}
                                </div>
                              </div>
                              
                              <div className="grid grid-cols-2 gap-2 text-[10px]">
                                <div>
                                  <span className="text-gray-500 font-medium">From:</span>
                                  <span className="ml-1 text-gray-900 font-semibold">
                                    {threadSession.shipper_city || threadSession.sender_city || "Unknown"}
                                  </span>
                                </div>
                                <div>
                                  <span className="text-gray-500 font-medium">To:</span>
                                  <span className="ml-1 text-gray-900 font-semibold">
                                    {threadSession.consignee_city || threadSession.recipient_city || "Unknown"}
                                  </span>
                                </div>
                              </div>
                              
                              {threadSession.cargo_description && (
                                <p className="mt-2 text-[10px] text-gray-600 line-clamp-1">
                                  {threadSession.cargo_description}
                                </p>
                              )}
                              
                              <div className="mt-2 flex gap-2">
                                <button
                                  onClick={() => setViewSession(threadSession)}
                                  className="text-[10px] px-2 py-1 bg-blue-50 text-blue-600 rounded hover:bg-blue-100 font-semibold"
                                >
                                  View Details
                                </button>
                                <button
                                  onClick={() => handleEditSession(threadSession)}
                                  className="text-[10px] px-2 py-1 bg-gray-100 text-gray-700 rounded hover:bg-gray-200 font-semibold"
                                >
                                  Edit
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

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
                            Vendor Message Received
                          </span>
                        )}
                      </div>
                    ) : isFreightJob(session) ? (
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
                    ) : (
                      <div className="text-center py-2.5 text-xs text-gray-500 font-medium italic border border-dashed border-gray-200 rounded-lg bg-gray-50">
                        Clearance jobs cannot be assigned
                      </div>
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
                  Clearance Job Details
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
                      Shipper (POL)
                    </span>
                    <h4 className="text-xl font-bold text-gray-900">
                      {viewSession.shipper_city || viewSession.sender_city}
                    </h4>
                    <p className="text-sm text-gray-500 mb-3">
                      {viewSession.shipper_country || viewSession.sender_country}
                    </p>

                    <div className="bg-gray-50 p-3 rounded-xl border border-gray-100 flex gap-3">
                      <div className="w-8 h-8 rounded-full bg-white flex items-center justify-center text-gray-400 border border-gray-200 shrink-0">
                        <User className="w-4 h-4" />
                      </div>
                      <div>
                        <p className="text-xs font-bold text-gray-900">
                          {viewSession.shipper_name || viewSession.sender_name}
                        </p>
                        <p className="text-xs text-gray-500 mt-0.5 break-all">
                          {viewSession.shipper_address || viewSession.sender_address}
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
                      Consignee (POD)
                    </span>
                    <h4 className="text-xl font-bold text-gray-900">
                      {viewSession.consignee_city || viewSession.recipient_city}
                    </h4>
                    <p className="text-sm text-gray-500 mb-3">
                      {viewSession.consignee_country || viewSession.recipient_country}
                    </p>

                    <div className="bg-gray-50 p-3 rounded-xl border border-gray-100 flex gap-3">
                      <div className="w-8 h-8 rounded-full bg-white flex items-center justify-center text-gray-400 border border-gray-200 shrink-0">
                        <User className="w-4 h-4" />
                      </div>
                      <div>
                        <p className="text-xs font-bold text-gray-900">
                          {viewSession.consignee_name || viewSession.recipient_name}
                        </p>
                        <p className="text-xs text-gray-500 mt-0.5 break-all">
                          {viewSession.consignee_address || viewSession.recipient_address}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Package Details Box */}
              <div className="border-t border-gray-100 pt-6 mt-2">
                <h4 className="text-xs font-bold text-gray-900 mb-3 flex items-center gap-2 uppercase tracking-wide">
                  <Box className="w-4 h-4 text-gray-400" /> Cargo Details
                </h4>
                <div className="bg-gray-50 p-4 rounded-xl border border-gray-200 text-sm text-gray-700 leading-relaxed">
                  {viewSession.cargo_description || viewSession.package_description ||
                    "No specific details provided."}
                </div>
              </div>

              {/* Documents Section */}
              {viewSession.required_documents && viewSession.required_documents.length > 0 && (
                <div className="border-t border-gray-100 pt-6 mt-2">
                  <h4 className="text-xs font-bold text-gray-900 mb-3 flex items-center gap-2 uppercase tracking-wide">
                    <FileText className="w-4 h-4 text-gray-400" /> Documents Received
                  </h4>
                  <div className="space-y-2">
                    {viewSession.required_documents.map((doc, idx) => (
                      <div 
                        key={idx} 
                        className="flex items-center gap-2 bg-green-50 px-3 py-2 rounded-lg border border-green-200"
                      >
                        <CheckCircle className="w-4 h-4 text-green-600 shrink-0" />
                        <span className="text-sm font-medium text-green-900">{doc}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Vendor Reply Section */}
              {viewSession.vendor_reply_content && (
                <div className="border-t border-gray-100 pt-6 mt-2">
                  <h4 className="text-xs font-bold text-gray-900 mb-3 flex items-center gap-2 uppercase tracking-wide">
                    <CheckCircle className="w-4 h-4 text-blue-600" /> Vendor Reply
                  </h4>
                  <div className="bg-blue-50 p-4 rounded-xl border border-blue-200 text-sm text-gray-700 leading-relaxed">
                    <EmailBodyRenderer body={viewSession.vendor_reply_content} />
                  </div>
                  {viewSession.vendor_replied_at && (
                    <p className="text-xs text-gray-500 mt-2">
                      Received: {new Date(viewSession.vendor_replied_at).toLocaleString()}
                    </p>
                  )}
                </div>
              )}
            </div>

            <div className="p-4 bg-gray-50 border-t border-gray-100 flex justify-between gap-3">
              <button
                onClick={() => {
                  handleEditSession(viewSession);
                  setViewSession(null);
                }}
                className="px-6 py-3 bg-gray-900 text-white font-bold rounded-xl hover:bg-gray-800 transition-all shadow-sm active:scale-[0.98]"
              >
                Edit Job Details
              </button>
              <button
                onClick={() => setViewSession(null)}
                className="px-6 py-3 bg-white border border-gray-200 text-gray-700 font-bold rounded-xl hover:bg-gray-100 transition-all shadow-sm active:scale-[0.98]"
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
                    Clearance Job #{selectedSession.id}
                  </p>
                  <p className="text-sm text-gray-700 line-clamp-2">
                    {selectedSession.cargo_description || selectedSession.package_description ||
                      "Standard clearance job details..."}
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

      {/* --- Edit Session Modal --- */}
      {editSession && (
        <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4">
          <div
            className="absolute inset-0 bg-gray-900/60 backdrop-blur-sm transition-opacity"
            onClick={() => setEditSession(null)}
          />

          <div className="relative w-full sm:max-w-2xl bg-white rounded-t-2xl sm:rounded-2xl shadow-2xl overflow-hidden animate-in slide-in-from-bottom-4 sm:zoom-in-95 duration-200 max-h-[90vh] overflow-y-auto">
            <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/50 sticky top-0 z-10">
              <div>
                <h3 className="text-lg font-bold text-gray-900">
                  Edit Clearance Job
                </h3>
                <p className="text-xs text-gray-500 mt-0.5">
                  Job #{editSession.id}
                </p>
              </div>
              <button
                onClick={() => setEditSession(null)}
                className="text-gray-400 hover:text-gray-900 p-1"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-5">
              {/* Warning Banner for Assigned Shipments */}
              {editSession.vendor_id && (
                <div className="bg-amber-50 border border-amber-200 rounded-xl p-4">
                  <div className="flex gap-3">
                    <AlertCircle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
                    <div className="flex-1">
                      <h4 className="text-sm font-bold text-amber-900 mb-1">
                        Job Already Assigned to Vendor
                      </h4>
                      <p className="text-xs text-amber-700 leading-relaxed mb-3">
                        This clearance job is assigned to <strong>{getVendorName(editSession.vendor_id)}</strong>.
                        {editSession.vendor_replied_at && " The vendor has already provided a quote."}
                        {" "}If you make significant changes, the vendor may need to be re-notified.
                      </p>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={shouldRenotifyVendor}
                          onChange={(e) => setShouldRenotifyVendor(e.target.checked)}
                          className="w-4 h-4 rounded border-amber-300 text-amber-600 focus:ring-amber-500"
                        />
                        <span className="text-xs font-semibold text-amber-900">
                          Re-notify vendor about changes
                        </span>
                      </label>
                    </div>
                  </div>
                </div>
              )}

              {/* Sender Information */}
              <div>
                <h4 className="text-sm font-bold text-gray-900 mb-3 flex items-center gap-2">
                  <User className="w-4 h-4 text-gray-400" />
                  Sender Information
                </h4>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      Name
                    </label>
                    <input
                      type="text"
                      value={editForm.sender_name || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, sender_name: e.target.value })
                      }
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      City
                    </label>
                    <input
                      type="text"
                      value={editForm.sender_city || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, sender_city: e.target.value })
                      }
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      Country
                    </label>
                    <input
                      type="text"
                      value={editForm.sender_country || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, sender_country: e.target.value })
                      }
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      Address
                    </label>
                    <input
                      type="text"
                      value={editForm.sender_address || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, sender_address: e.target.value })
                      }
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                    />
                  </div>
                </div>
              </div>

              {/* Recipient Information */}
              <div>
                <h4 className="text-sm font-bold text-gray-900 mb-3 flex items-center gap-2">
                  <User className="w-4 h-4 text-gray-400" />
                  Recipient Information
                </h4>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      Name
                    </label>
                    <input
                      type="text"
                      value={editForm.recipient_name || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, recipient_name: e.target.value })
                      }
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      City
                    </label>
                    <input
                      type="text"
                      value={editForm.recipient_city || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, recipient_city: e.target.value })
                      }
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      Country
                    </label>
                    <input
                      type="text"
                      value={editForm.recipient_country || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, recipient_country: e.target.value })
                      }
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      Address
                    </label>
                    <input
                      type="text"
                      value={editForm.recipient_address || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, recipient_address: e.target.value })
                      }
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                    />
                  </div>
                </div>
              </div>

              {/* Cargo Information */}
              <div>
                <h4 className="text-sm font-bold text-gray-900 mb-3 flex items-center gap-2">
                  <Box className="w-4 h-4 text-gray-400" />
                  Cargo Information
                </h4>
                <div className="space-y-4">
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      Description
                    </label>
                    <textarea
                      value={editForm.cargo_description || editForm.package_description || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, cargo_description: e.target.value })
                      }
                      rows={3}
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all resize-none"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-bold text-gray-600 mb-1">
                        Weight
                      </label>
                      <input
                        type="text"
                        value={editForm.cargo_weight || editForm.package_weight || ""}
                        onChange={(e) =>
                          setEditForm({ ...editForm, cargo_weight: e.target.value })
                        }
                        placeholder="e.g. 50kg"
                        className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-bold text-gray-600 mb-1">
                        Transport Mode
                      </label>
                      <select
                        value={editForm.transport_mode || ""}
                        onChange={(e) =>
                          setEditForm({ ...editForm, transport_mode: e.target.value })
                        }
                        className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                      >
                        <option value="">Select...</option>
                        <option value="Air">Air</option>
                        <option value="Sea">Sea</option>
                        <option value="Road">Road</option>
                        <option value="Rail">Rail</option>
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-600 mb-1">
                      Incoterm
                    </label>
                    <select
                      value={editForm.incoterm || ""}
                      onChange={(e) =>
                        setEditForm({ ...editForm, incoterm: e.target.value })
                      }
                      className="w-full px-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all"
                    >
                      <option value="">Select...</option>
                      <option value="FOB">FOB - Free On Board</option>
                      <option value="CIF">CIF - Cost, Insurance & Freight</option>
                      <option value="EXW">EXW - Ex Works</option>
                      <option value="DDP">DDP - Delivered Duty Paid</option>
                      <option value="DAP">DAP - Delivered At Place</option>
                      <option value="FCA">FCA - Free Carrier</option>
                      <option value="CFR">CFR - Cost and Freight</option>
                    </select>
                  </div>
                </div>
              </div>
            </div>

            <div className="p-6 border-t border-gray-100 flex flex-col sm:flex-row gap-3 bg-gray-50/50">
              <button
                onClick={() => setEditSession(null)}
                className="order-2 sm:order-1 w-full sm:w-auto px-5 py-3 text-sm font-bold text-gray-600 bg-white border border-gray-200 rounded-xl hover:bg-gray-50 transition-colors active:scale-[0.98]"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveEdit}
                disabled={isSavingEdit}
                className="order-1 sm:order-2 w-full sm:w-auto px-5 py-3 text-sm font-bold text-white bg-gray-900 rounded-xl hover:bg-gray-800 disabled:opacity-50 transition-all shadow-sm active:scale-[0.98] flex justify-center items-center gap-2"
              >
                {isSavingEdit ? (
                  <>
                    <RefreshCw className="w-4 h-4 animate-spin" />
                    Saving...
                  </>
                ) : (
                  "Save Changes"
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
