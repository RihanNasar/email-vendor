import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Mail,
  Package,
  CheckCircle,
  Clock,
  Activity,
  Users,
  ArrowRight,
  MoreHorizontal,
  LayoutDashboard,
  Settings,
  ChevronRight,
  RefreshCw,
  Calendar,
  Plane,
  Ship,
  Truck as TruckIcon,
  FileCheck,
} from "lucide-react";
import { dashboardApi, emailsApi, jobsApi } from "../services/api";
import type { DashboardStats, Email, ClearanceJob } from "../types";
import { getJobStatusDisplay, getTransportModeIcon } from "../utils/jobUtils";

// ==========================================
// 1. SUB-COMPONENTS
// ==========================================

const MetricCard = ({ title, value, icon: Icon, colorClass, trend }: any) => (
  <div className="bg-white p-5 sm:p-6 rounded-3xl border border-gray-100 shadow-sm hover:shadow-md transition-all duration-300 group relative overflow-hidden">
    <div className="relative z-10 flex justify-between items-start mb-4">
      <div
        className={`p-3 rounded-2xl ${colorClass} bg-opacity-10 group-hover:scale-110 transition-transform duration-300`}
      >
        <Icon
          className={`w-6 h-6 ${colorClass.replace("bg-", "text-")}`}
          strokeWidth={2}
        />
      </div>
      {trend && (
        <span className="text-[10px] font-bold uppercase tracking-wider text-gray-500 bg-gray-50 px-2.5 py-1 rounded-full border border-gray-100">
          {trend}
        </span>
      )}
    </div>
    <div className="relative z-10">
      <h3 className="text-2xl sm:text-3xl font-bold text-[#1A1C21] tracking-tight">
        {value}
      </h3>
      <p className="text-sm font-medium text-gray-500 mt-1 ml-0.5">{title}</p>
    </div>
    {/* Decorative background blob */}
    <div
      className={`absolute -right-6 -bottom-6 w-24 h-24 rounded-full opacity-5 ${colorClass} group-hover:scale-125 transition-transform duration-500`}
    ></div>
  </div>
);

const ActivityItem = ({
  title,
  subtitle,
  time,
  icon: Icon,
  colorClass,
}: any) => (
  <div className="flex items-start gap-4 p-4 rounded-2xl hover:bg-gray-50/80 transition-colors border border-transparent hover:border-gray-100 group cursor-default">
    <div
      className={`mt-1 w-10 h-10 rounded-full flex items-center justify-center shrink-0 ${colorClass} bg-opacity-10`}
    >
      <Icon className={`w-5 h-5 ${colorClass.replace("bg-", "text-")}`} />
    </div>
    <div className="flex-1 min-w-0">
      <div className="flex flex-col sm:flex-row sm:justify-between sm:items-start gap-1 sm:gap-0">
        <p className="text-sm font-bold text-gray-900 truncate pr-2 group-hover:text-blue-600 transition-colors">
          {title}
        </p>
        <span className="text-[10px] font-semibold text-gray-400 whitespace-nowrap bg-white px-2 py-0.5 rounded-md border border-gray-100 w-fit">
          {time}
        </span>
      </div>
      <p className="text-xs text-gray-500 truncate mt-0.5">{subtitle}</p>
    </div>
  </div>
);

const ActionTile = ({ title, subtitle, icon: Icon, onClick, color }: any) => (
  <button
    onClick={onClick}
    className="flex flex-col items-start justify-between p-5 bg-white rounded-3xl border border-gray-100 shadow-sm hover:border-blue-200 hover:shadow-md hover:-translate-y-1 transition-all duration-300 group min-h-[140px] w-full text-left relative overflow-hidden"
  >
    <div
      className={`w-10 h-10 rounded-2xl ${color} bg-opacity-10 flex items-center justify-center group-hover:scale-110 transition-transform duration-300`}
    >
      <Icon className={`w-5 h-5 ${color.replace("bg-", "text-")}`} />
    </div>
    <div className="relative z-10 mt-4">
      <h4 className="font-bold text-gray-900 group-hover:text-blue-700 transition-colors text-base">
        {title}
      </h4>
      <p className="text-xs text-gray-400 group-hover:text-blue-400 transition-colors mt-1 font-medium">
        {subtitle}
      </p>
    </div>
  </button>
);

// ==========================================
// 2. MAIN DASHBOARD COMPONENT
// ==========================================

const Dashboard: React.FC = () => {
  const navigate = useNavigate();

  // --- State ---
  const [stats, setStats] = useState<DashboardStats>({
    total_emails: 0,
    shipping_requests: 0,
    queries: 0,
    total_shipments: 0,
    complete_shipments: 0,
    incomplete_shipments: 0,
    vendor_replied_sessions: 0,
  });
  const [recentEmails, setRecentEmails] = useState<Email[]>([]);
  const [recentJobs, setRecentJobs] = useState<ClearanceJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [showActivityMenu, setShowActivityMenu] = useState(false);
  const [transportStats, setTransportStats] = useState<{ mode: string; count: number }[]>([]);
  const [customsStats, setCustomsStats] = useState<{ status: string; count: number }[]>([]);

  // --- Effects ---
  useEffect(() => {
    loadDashboardData();
    const interval = setInterval(loadDashboardData, 30000); // 30s Auto-refresh
    return () => clearInterval(interval);
  }, []);

  // --- Data Fetching ---
  const loadDashboardData = async () => {
    setRefreshing(true);
    try {
      const [statsRes, emailsRes, jobsRes] = await Promise.all([
        dashboardApi.getStats(),
        emailsApi.getAll(),
        jobsApi.getAll(),
      ]);
      setStats(statsRes.data);
      setRecentEmails(emailsRes.data.slice(0, 3));
      setRecentJobs(jobsRes.data.slice(0, 5));
      
      // Calculate transport mode breakdown
      const transportCounts = jobsRes.data.reduce((acc: any, job: ClearanceJob) => {
        if (job.transport_mode) {
          acc[job.transport_mode] = (acc[job.transport_mode] || 0) + 1;
        }
        return acc;
      }, {});
      setTransportStats(Object.entries(transportCounts).map(([mode, count]) => ({ mode, count: count as number })));
      
      // Calculate customs status breakdown
      const customsCounts = jobsRes.data.reduce((acc: any, job: ClearanceJob) => {
        if (job.customs_status) {
          acc[job.customs_status] = (acc[job.customs_status] || 0) + 1;
        }
        return acc;
      }, {});
      setCustomsStats(Object.entries(customsCounts).map(([status, count]) => ({ status, count: count as number })));
    } catch (error) {
      console.error("Failed to load dashboard data", error);
    } finally {
      setLoading(false);
      setTimeout(() => setRefreshing(false), 500); // Visual delay for spinner
    }
  };

  // --- Helpers ---
  const formatTimeAgo = (dateString: string) => {
    const diff = new Date().getTime() - new Date(dateString).getTime();
    const mins = Math.floor(diff / 60000);
    if (mins < 1) return "Just now";
    if (mins < 60) return `${mins}m ago`;
    const hours = Math.floor(mins / 60);
    if (hours < 24) return `${hours}h ago`;
    return `${Math.floor(hours / 24)}d ago`;
  };

  // --- Loading View ---
  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-[#F8F9FB]">
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 border-4 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
          <p className="text-gray-500 font-medium font-poppins text-sm tracking-wide animate-pulse">
            LOADING DASHBOARD...
          </p>
        </div>
      </div>
    );
  }

  // --- Main Render ---
  return (
    <div className="min-h-screen bg-[#F8F9FB] p-4 sm:p-6 lg:p-8 font-poppins text-[#1A1C21]">
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600;700&display=swap'); .font-poppins { font-family: 'Poppins', sans-serif; }`}</style>

      <div className="max-w-[1600px] mx-auto space-y-6 sm:space-y-8">
        {/* Header Section */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="text-sm text-gray-500 font-medium mt-1 flex items-center gap-2">
              <Calendar className="w-3.5 h-3.5" />
              {new Date().toLocaleDateString("en-US", {
                weekday: "long",
                month: "long",
                day: "numeric",
              })}
            </p>
          </div>
          <button
            onClick={() => loadDashboardData()}
            className="self-start sm:self-auto p-2 bg-white border border-gray-200 rounded-xl text-gray-500 hover:text-blue-600 hover:border-blue-200 transition-all shadow-sm active:scale-95"
            title="Refresh Data"
          >
            <RefreshCw
              className={`w-5 h-5 ${
                refreshing ? "animate-spin text-blue-600" : ""
              }`}
            />
          </button>
        </div>

        {/* Key Metrics Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <MetricCard
            title="Total Emails"
            value={stats.total_emails.toLocaleString()}
            icon={Mail}
            colorClass="bg-blue-600 text-blue-600"
            trend="Inbound"
          />
          <MetricCard
            title="Freight Requests"
            value={stats.shipping_requests.toLocaleString()}
            icon={Package}
            colorClass="bg-purple-600 text-purple-600"
            trend="Classified"
          />
          <MetricCard
            title="Active Jobs"
            value={stats.total_shipments.toLocaleString()}
            icon={Activity}
            colorClass="bg-blue-500 text-blue-500"
            trend="Processing"
          />
          <MetricCard
            title="Cleared & Delivered"
            value={stats.complete_shipments.toLocaleString()}
            icon={CheckCircle}
            colorClass="bg-emerald-600 text-emerald-600"
            trend="Complete"
          />
        </div>

        {/* Content Split: Uses XL grid to allow 2 columns on wide screens, stacked on tablets/mobile */}
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
          {/* Left: Activity Feed (Takes 2/3 width on XL) */}
          <div className="xl:col-span-2 flex flex-col h-full">
            <div className="bg-white p-6 sm:p-8 rounded-3xl border border-gray-100 shadow-sm flex-1">
              <div className="flex items-center justify-between mb-6 sm:mb-8">
                <div>
                  <h3 className="text-lg font-bold text-[#1A1C21]">
                    Activity Feed
                  </h3>
                  <p className="text-xs text-gray-400 mt-1">
                    Real-time system updates
                  </p>
                </div>
                <div className="relative">
                  <button
                    onClick={() => setShowActivityMenu(!showActivityMenu)}
                    className="p-2 hover:bg-gray-50 rounded-full transition-colors text-gray-400 hover:text-gray-600"
                  >
                    <MoreHorizontal className="w-5 h-5" />
                  </button>

                  {/* Dropdown Menu */}
                  {showActivityMenu && (
                    <>
                      {/* Backdrop to close menu */}
                      <div
                        className="fixed inset-0 z-10"
                        onClick={() => setShowActivityMenu(false)}
                      />

                      {/* Menu */}
                      <div className="absolute right-0 mt-2 w-48 bg-white rounded-xl shadow-lg border border-gray-100 py-2 z-20">
                        <button
                          onClick={() => {
                            loadDashboardData();
                            setShowActivityMenu(false);
                          }}
                          className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center gap-2"
                        >
                          <RefreshCw className="w-4 h-4" />
                          Refresh Activity
                        </button>
                        <button
                          onClick={() => {
                            navigate("/analytics");
                            setShowActivityMenu(false);
                          }}
                          className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center gap-2"
                        >
                          <Activity className="w-4 h-4" />
                          View All Activity
                        </button>
                        <button
                          onClick={() => {
                            navigate("/sessions");
                            setShowActivityMenu(false);
                          }}
                          className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center gap-2"
                        >
                          <Package className="w-4 h-4" />
                          View Clearance Jobs
                        </button>
                        <button
                          onClick={() => {
                            navigate("/emails");
                            setShowActivityMenu(false);
                          }}
                          className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center gap-2"
                        >
                          <Mail className="w-4 h-4" />
                          View Emails
                        </button>
                      </div>
                    </>
                  )}
                </div>
              </div>

              <div className="space-y-2">
                {recentEmails.length === 0 && recentJobs.length === 0 ? (
                  <div className="h-64 flex flex-col items-center justify-center text-gray-400 text-sm border-2 border-dashed border-gray-50 rounded-2xl bg-gray-50/30">
                    <LayoutDashboard className="w-8 h-8 mb-2 opacity-20" />
                    No recent activity detected.
                  </div>
                ) : (
                  <>
                    {/* Combine and map activities */}
                    {recentJobs.map((job) => (
                      <ActivityItem
                        key={`j-${job.id}`}
                        title={
                          job.status === "delivered"
                            ? "✓ Clearance Job Delivered"
                            : job.status === "cleared"
                            ? "✓ Customs Cleared"
                            : `${getTransportModeIcon(job.transport_mode)} ${getJobStatusDisplay(job.status)}`
                        }
                        subtitle={`${job.sender_name || job.sender_city || 'Unknown'} → ${job.recipient_name || job.recipient_city || 'Unknown'} | Job #${job.id.toString().substring(0, 8)}`}
                        time={formatTimeAgo(job.created_at)}
                        icon={job.transport_mode === 'Air' ? Plane : job.transport_mode === 'Sea' ? Ship : TruckIcon}
                        colorClass={
                          job.status === "delivered"
                            ? "bg-emerald-600"
                            : job.status === "cleared"
                            ? "bg-blue-600"
                            : job.status === "customs_processing"
                            ? "bg-purple-600"
                            : "bg-blue-500"
                        }
                      />
                    ))}
                    {recentEmails.map((email) => (
                      <ActivityItem
                        key={`e-${email.message_id}`}
                        title={
                          email.is_shipping_request
                            ? "Freight Request Received"
                            : "Email Received"
                        }
                        subtitle={email.subject || "No Subject"}
                        time={formatTimeAgo(email.received_at)}
                        icon={Mail}
                        colorClass={
                          email.is_shipping_request
                            ? "bg-purple-600"
                            : "bg-gray-500"
                        }
                      />
                    ))}
                  </>
                )}
              </div>

              <div className="mt-8 pt-6 border-t border-gray-50 flex justify-center">
                <button
                  onClick={() => navigate("/analytics")}
                  className="px-4 py-2 text-sm font-semibold text-gray-500 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-all flex items-center gap-1"
                >
                  View Full History <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>

          {/* Right: Control Panel (Takes 1/3 width on XL, full width otherwise) */}
          <div className="xl:col-span-1 flex flex-col gap-6">
            {/* 1. Pending Tasks Queue Card */}
            <div className="bg-[#1A1C21] p-6 sm:p-8 rounded-3xl relative overflow-hidden text-white shadow-xl shadow-gray-200">
              {/* Abstract decorative circles */}
              <div className="absolute top-0 right-0 w-32 h-32 bg-blue-600 rounded-full blur-3xl -mr-10 -mt-10 opacity-30 pointer-events-none"></div>
              <div className="absolute bottom-0 left-0 w-24 h-24 bg-purple-600 rounded-full blur-2xl -ml-10 -mb-10 opacity-20 pointer-events-none"></div>

              <div className="relative z-10">
                <div className="flex items-center gap-2 mb-6">
                  <div className="p-2 bg-white/10 backdrop-blur-sm rounded-lg text-white">
                    <Clock className="w-5 h-5" />
                  </div>
                  <span className="text-xs font-bold text-gray-300 uppercase tracking-wider">
                    Queue Status
                  </span>
                </div>

                <div className="mb-8">
                  <div className="flex items-baseline gap-2">
                    <span className="text-5xl font-bold">
                      {stats.incomplete_shipments}
                    </span>
                    <span className="text-sm font-medium text-gray-400 mb-1">
                      pending items
                    </span>
                  </div>
                  <p className="text-sm text-gray-400 mt-3 leading-relaxed">
                    Clearance jobs requiring vendor assignment or customs documentation.
                  </p>
                </div>

                {stats.incomplete_shipments > 0 ? (
                  <button
                    onClick={() => navigate("/sessions")}
                    className="w-full py-4 bg-blue-600 text-white rounded-xl text-sm font-bold hover:bg-blue-500 hover:shadow-lg hover:shadow-blue-900/20 active:scale-[0.98] transition-all flex items-center justify-center gap-2"
                  >
                    Process Queue <ArrowRight className="w-4 h-4" />
                  </button>
                ) : (
                  <div className="w-full py-4 bg-white/5 backdrop-blur-md text-gray-400 rounded-xl font-medium text-sm text-center border border-white/5">
                    All caught up! 🎉
                  </div>
                )}
              </div>
            </div>

            {/* 2. Quick Actions Grid */}
            <div className="grid grid-cols-2 gap-4">
              <ActionTile
                title="Inbox"
                subtitle="View Emails"
                icon={Mail}
                color="bg-blue-500"
                onClick={() => navigate("/emails")}
              />
              <ActionTile
                title="Clearance Jobs"
                subtitle="Manage"
                icon={Package}
                color="bg-purple-600"
                onClick={() => navigate("/sessions")}
              />
              <ActionTile
                title="Vendors"
                subtitle="Partners"
                icon={Users}
                color="bg-blue-600"
                onClick={() => navigate("/vendors")}
              />
              <ActionTile
                title="Settings"
                subtitle="Config"
                icon={Settings}
                color="bg-slate-500"
                onClick={() => navigate("/config")}
              />
            </div>
            
            {/* 3. Transport Mode Breakdown */}
            {transportStats.length > 0 && (
              <div className="bg-gradient-to-br from-blue-50 to-purple-50 p-6 rounded-3xl border border-blue-100">
                <div className="flex items-center gap-2 mb-4">
                  <TruckIcon className="w-5 h-5 text-blue-600" />
                  <h4 className="text-sm font-bold text-gray-900 uppercase tracking-wider">Transport Modes</h4>
                </div>
                <div className="space-y-3">
                  {transportStats.map(({ mode, count }) => (
                    <div key={mode} className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="text-xl">{getTransportModeIcon(mode)}</span>
                        <span className="text-sm font-medium text-gray-700">{mode}</span>
                      </div>
                      <span className="text-sm font-bold text-gray-900 bg-white px-3 py-1 rounded-lg">{count}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
            
            {/* 4. Customs Status Summary */}
            {customsStats.length > 0 && (
              <div className="bg-gradient-to-br from-purple-50 to-pink-50 p-6 rounded-3xl border border-purple-100">
                <div className="flex items-center gap-2 mb-4">
                  <FileCheck className="w-5 h-5 text-purple-600" />
                  <h4 className="text-sm font-bold text-gray-900 uppercase tracking-wider">Customs Status</h4>
                </div>
                <div className="space-y-3">
                  {customsStats.map(({ status, count }) => (
                    <div key={status} className="flex items-center justify-between">
                      <span className="text-xs font-medium text-gray-700 uppercase tracking-wide">{status.replace('_', ' ')}</span>
                      <span className="text-sm font-bold text-gray-900 bg-white px-3 py-1 rounded-lg">{count}</span>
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

export default Dashboard;
