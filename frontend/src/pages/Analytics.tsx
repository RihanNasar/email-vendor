import React, { useEffect, useState, useMemo } from "react";
import {
  TrendingUp,
  Mail,
  Target,
  CheckCircle2,
  AlertCircle,
  Filter,
  Activity,
  MessageSquare,
  MoreHorizontal,
  ChevronRight,
  ShieldCheck,
} from "lucide-react";
import { dashboardApi, sessionsApi, vendorsApi } from "../services/api";
import type { DashboardStats, ShipmentSession, Vendor } from "../types";

// --- 1. Modern Interactive Donut Chart Component ---

const ModernDonutChart = ({
  data,
}: {
  data: {
    label: string;
    value: number;
    color: string;
    icon: React.ReactNode;
  }[];
}) => {
  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);

  const { segments, total } = useMemo(() => {
    const totalVal = data.reduce((sum, item) => sum + item.value, 0);
    let currentAngle = 0;

    const segs = data.map((item, index) => {
      const percentage = totalVal > 0 ? item.value / totalVal : 0;
      const angle = percentage * 360;

      const startAngle = currentAngle;
      const endAngle = currentAngle + angle;
      currentAngle += angle;

      const radius = 80;
      // Convert to radians, subtract 90deg to start at 12 o'clock
      const x1 = 100 + radius * Math.cos((Math.PI / 180) * (startAngle - 90));
      const y1 = 100 + radius * Math.sin((Math.PI / 180) * (startAngle - 90));
      const x2 = 100 + radius * Math.cos((Math.PI / 180) * (endAngle - 90));
      const y2 = 100 + radius * Math.sin((Math.PI / 180) * (endAngle - 90));

      const isFullCircle = angle === 360;
      const largeArc = angle > 180 ? 1 : 0;

      const pathData = isFullCircle
        ? `M 100, 100 m -${radius}, 0 a ${radius},${radius} 0 1,0 ${
            radius * 2
          },0 a ${radius},${radius} 0 1,0 -${radius * 2},0`
        : `M 100 100 L ${x1} ${y1} A ${radius} ${radius} 0 ${largeArc} 1 ${x2} ${y2} Z`;

      return {
        ...item,
        percentage: (percentage * 100).toFixed(1),
        pathData,
        index,
      };
    });

    return { segments: segs, total: totalVal };
  }, [data]);

  const activeItem = hoveredIndex !== null ? segments[hoveredIndex] : null;
  const centerValue = activeItem ? activeItem.value : total;
  const centerLabel = activeItem ? activeItem.label : "Total Volume";
  const centerColor = activeItem ? activeItem.color : "#1e3a8a"; // dark blue

  return (
    <div className="flex flex-col xl:flex-row items-center justify-center gap-12 w-full h-full">
      {/* Chart Graphic */}
      <div className="relative w-72 h-72 flex-shrink-0">
        <svg viewBox="0 0 200 200" className="w-full h-full drop-shadow-lg">
          {total === 0 && (
            <circle
              cx="100"
              cy="100"
              r="80"
              fill="none"
              stroke="#F1F5F9"
              strokeWidth="20"
            />
          )}
          {segments.map((segment) => (
            <path
              key={segment.index}
              d={segment.pathData}
              fill={segment.color}
              stroke="white"
              strokeWidth="3"
              className="transition-all duration-300 ease-out cursor-pointer hover:brightness-110"
              style={{
                opacity:
                  hoveredIndex !== null && hoveredIndex !== segment.index
                    ? 0.4
                    : 1,
                transform:
                  hoveredIndex === segment.index ? "scale(1.05)" : "scale(1)",
                transformOrigin: "center",
              }}
              onMouseEnter={() => setHoveredIndex(segment.index)}
              onMouseLeave={() => setHoveredIndex(null)}
            />
          ))}
          <circle cx="100" cy="100" r="55" fill="white" />
        </svg>

        {/* Center Text */}
        <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
          <p
            className="text-4xl font-bold transition-colors duration-300"
            style={{ color: centerColor }}
          >
            {centerValue.toLocaleString()}
          </p>
          <p className="text-xs text-gray-400 font-semibold uppercase tracking-wider mt-1">
            {activeItem ? "Selected" : "Total Emails"}
          </p>
        </div>
      </div>

      {/* Enhanced Detail View (Replaces the "Weird" Category section) */}
      <div className="flex-1 w-full space-y-4">
        {segments.map((segment) => (
          <div
            key={segment.index}
            onMouseEnter={() => setHoveredIndex(segment.index)}
            onMouseLeave={() => setHoveredIndex(null)}
            className={`
              group flex items-center justify-between p-4 rounded-2xl border transition-all duration-200 cursor-pointer
              ${
                hoveredIndex === segment.index
                  ? "bg-blue-50/50 border-blue-200 shadow-sm transform scale-[1.01]"
                  : "bg-white border-gray-100 hover:border-blue-100 hover:bg-gray-50"
              }
            `}
          >
            <div className="flex items-center gap-4 flex-1">
              <div
                className={`w-12 h-12 rounded-xl flex items-center justify-center transition-colors shadow-sm ${
                  hoveredIndex === segment.index ? "bg-white" : "bg-gray-50"
                }`}
                style={{ color: segment.color }}
              >
                {segment.icon}
              </div>
              <div className="flex-1">
                <div className="flex justify-between items-center mb-1">
                  <p className="text-sm font-bold text-gray-700">
                    {segment.label}
                  </p>
                  <span className="text-xs font-bold text-gray-400">
                    {segment.percentage}%
                  </span>
                </div>

                <div className="w-full h-2 bg-gray-100 rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-500"
                    style={{
                      width: `${segment.percentage}%`,
                      backgroundColor: segment.color,
                    }}
                  />
                </div>
              </div>
            </div>
            <div className="text-right pl-6 min-w-[80px]">
              <p className="text-lg font-bold text-gray-900">
                {segment.value.toLocaleString()}
              </p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

// --- 2. Supporting UI Components ---

const ElegantProgressBar = ({
  percentage,
  colorClass = "bg-blue-600",
  trackClass = "bg-gray-100",
}: {
  percentage: number;
  colorClass?: string;
  trackClass?: string;
}) => {
  const safePercentage = Math.min(Math.max(percentage, 0), 100);
  return (
    <div className="relative h-2.5 flex items-center w-full bg-transparent">
      <div className={`absolute w-full h-1.5 ${trackClass} rounded-full`}></div>
      <div
        className={`absolute h-1.5 ${colorClass} rounded-full transition-all duration-1000 ease-out shadow-sm`}
        style={{ width: `${safePercentage}%` }}
      ></div>
    </div>
  );
};

// --- 3. Main Analytics Component ---

const Analytics: React.FC = () => {
  const [stats, setStats] = useState<DashboardStats>({
    total_emails: 0,
    shipping_requests: 0,
    queries: 0,
    total_shipments: 0,
    complete_shipments: 0,
    incomplete_shipments: 0,
    vendor_replied_sessions: 0,
  });
  const [sessions, setSessions] = useState<ShipmentSession[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadAllData();
  }, []);

  const loadAllData = async () => {
    try {
      const [statsRes, sessionsRes, vendorsRes] = await Promise.all([
        dashboardApi.getStats(),
        sessionsApi.getAll(),
        vendorsApi.getAll(),
      ]);
      setStats(statsRes.data);
      setSessions(sessionsRes.data);
      setVendors(vendorsRes.data);
    } catch (error) {
      console.error("Failed to load analytics data:", error);
    } finally {
      setLoading(false);
    }
  };

  // --- Calculations ---
  const completionRate =
    stats.total_shipments > 0
      ? Math.round((stats.complete_shipments / stats.total_shipments) * 100)
      : 0;

  const processingRate =
    stats.total_emails > 0
      ? Math.round((stats.shipping_requests / stats.total_emails) * 100)
      : 0;

  const queriesRate =
    stats.total_emails > 0
      ? Math.round((stats.queries / stats.total_emails) * 100)
      : 0;

  const vendorStats = vendors
    .map((vendor) => {
      const vSessions = sessions.filter((s) => s.vendor_id === vendor.id);
      const replies = vSessions.filter((s) => s.vendor_replied_at);
      const rate =
        vSessions.length > 0
          ? Math.round((replies.length / vSessions.length) * 100)
          : 0;
      return { ...vendor, totalSessions: vSessions.length, rate };
    })
    .sort((a, b) => b.totalSessions - a.totalSessions);

  const unassignedCount = sessions.filter((s) => !s.vendor_id).length;
  const overallResponseRate =
    stats.total_shipments > 0
      ? Math.round(
          (stats.vendor_replied_sessions / stats.total_shipments) * 100
        )
      : 0;

  const hasData = stats.total_emails > 0;

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-[#F8F9FB]">
        <div className="w-12 h-12 border-4 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F8F9FB] p-8 font-poppins text-[#1A1C21]">
      <style>
        {`@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600;700&display=swap');
          .font-poppins { font-family: 'Poppins', sans-serif; }`}
      </style>

      <div className="max-w-[1600px] mx-auto space-y-8 font-poppins">
        {/* Header */}
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            Analytics Overview
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Real-time performance metrics
          </p>
        </div>

        {!hasData ? (
          <div className="bg-white rounded-3xl p-16 text-center shadow-sm border border-gray-100">
            <p className="text-gray-500">No data available yet.</p>
          </div>
        ) : (
          <>
            {/* Top KPIs - All Blue Theme */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
              {[
                {
                  title: "Inbound Emails",
                  value: stats.total_emails,
                  sub: "Total Received",
                  icon: <Mail className="w-6 h-6 text-indigo-600" />,
                  color: "bg-indigo-50",
                  trend: "+12%",
                },
                {
                  title: "Valid Requests",
                  value: stats.shipping_requests,
                  sub: `${processingRate}% Conversion`,
                  icon: <Target className="w-6 h-6 text-blue-600" />,
                  color: "bg-blue-50",
                  trend: "Stable",
                },
                {
                  title: "Client Queries",
                  value: stats.queries,
                  sub: "Support Needed",
                  icon: <MessageSquare className="w-6 h-6 text-sky-600" />,
                  color: "bg-sky-50",
                  trend: "Low",
                },
                {
                  title: "Completed Jobs",
                  value: stats.complete_shipments,
                  sub: `${completionRate}% Success Rate`,
                  icon: <CheckCircle2 className="w-6 h-6 text-blue-700" />,
                  color: "bg-blue-100",
                  trend: "High",
                },
              ].map((kpi, i) => (
                <div
                  key={i}
                  className="bg-white p-6 rounded-3xl border border-gray-100 shadow-[0_2px_15px_-3px_rgba(0,0,0,0.07),0_10px_20px_-2px_rgba(0,0,0,0.04)] hover:shadow-lg transition-all duration-300"
                >
                  <div className="flex justify-between items-start mb-4">
                    <div className={`p-3 rounded-2xl ${kpi.color}`}>
                      {kpi.icon}
                    </div>
                    <button className="text-gray-300 hover:text-gray-600">
                      <MoreHorizontal size={20} />
                    </button>
                  </div>
                  <h3 className="text-3xl font-bold text-gray-900">
                    {kpi.value.toLocaleString()}
                  </h3>
                  <div className="flex items-center justify-between mt-1">
                    <p className="text-sm font-medium text-gray-400">
                      {kpi.title}
                    </p>
                    <span className="text-[10px] font-bold text-gray-500 bg-gray-50 px-2 py-0.5 rounded-full border border-gray-100">
                      {kpi.trend}
                    </span>
                  </div>
                </div>
              ))}
            </div>

            {/* --- NEW SECTION: Traffic Composition & Pipeline --- */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Left Column: Interactive Donut + Details */}
              <div className="lg:col-span-8 bg-white p-8 rounded-3xl border border-gray-100 shadow-[0_2px_15px_-3px_rgba(0,0,0,0.07),0_10px_20px_-2px_rgba(0,0,0,0.04)]">
                <div className="flex items-center justify-between mb-8">
                  <div>
                    <h3 className="text-lg font-bold text-gray-900">
                      Traffic Composition
                    </h3>
                    <p className="text-sm text-gray-400">
                      Breakdown of incoming communication types
                    </p>
                  </div>
                  <button className="p-2 bg-gray-50 hover:bg-gray-100 rounded-lg transition-colors text-gray-400">
                    <Filter className="w-4 h-4" />
                  </button>
                </div>

                <div className="h-[320px] w-full flex items-center justify-center">
                  <ModernDonutChart
                    data={[
                      {
                        label: "Shipping Requests",
                        value: stats.shipping_requests,
                        color: "#2563EB", // Blue 600
                        icon: <Target className="w-5 h-5" />,
                      },
                      {
                        label: "General Inquiries",
                        value: stats.queries,
                        color: "#6366F1", // Indigo 500
                        icon: <MessageSquare className="w-5 h-5" />,
                      },
                      {
                        label: "Spam / Other",
                        value:
                          stats.total_emails -
                          (stats.shipping_requests + stats.queries),
                        color: "#94A3B8", // Slate 400
                        icon: <AlertCircle className="w-5 h-5" />,
                      },
                    ]}
                  />
                </div>
              </div>

              {/* Right Column: Pipeline Health (Vertical Stack) */}
              <div className="lg:col-span-4 bg-white p-8 rounded-3xl border border-gray-100 shadow-[0_2px_15px_-3px_rgba(0,0,0,0.07),0_10px_20px_-2px_rgba(0,0,0,0.04)] flex flex-col">
                <div className="flex items-center justify-between mb-8">
                  <div>
                    <h3 className="text-lg font-bold text-gray-900">
                      Pipeline Status
                    </h3>
                    <p className="text-sm text-gray-400">Operational health</p>
                  </div>
                  <Activity className="w-5 h-5 text-gray-400" />
                </div>

                <div className="flex-1 space-y-8">
                  {/* Status 1 */}
                  <div>
                    <div className="flex justify-between items-end mb-2">
                      <span className="text-sm font-bold text-gray-700">
                        Completion Rate
                      </span>
                      <span className="text-2xl font-bold text-gray-900">
                        {completionRate}%
                      </span>
                    </div>
                    <ElegantProgressBar
                      percentage={completionRate}
                      colorClass="bg-blue-600"
                    />
                  </div>

                  {/* Status 2 */}
                  <div>
                    <div className="flex justify-between items-end mb-2">
                      <span className="text-sm font-bold text-gray-700">
                        Vendor Response
                      </span>
                      <span className="text-2xl font-bold text-gray-900">
                        {overallResponseRate}%
                      </span>
                    </div>
                    <ElegantProgressBar
                      percentage={overallResponseRate}
                      colorClass="bg-indigo-500"
                    />
                  </div>

                  {/* Alert Box - Blue theme for success, Red for alert */}
                  <div
                    className={`p-5 rounded-2xl border ${
                      unassignedCount > 0
                        ? "bg-red-50 border-red-100"
                        : "bg-blue-50 border-blue-100"
                    } mt-auto`}
                  >
                    <div className="flex gap-3">
                      {unassignedCount > 0 ? (
                        <AlertCircle className="text-red-500 shrink-0" />
                      ) : (
                        <ShieldCheck className="text-blue-600 shrink-0" />
                      )}
                      <div>
                        <p
                          className={`font-bold text-sm ${
                            unassignedCount > 0
                              ? "text-red-900"
                              : "text-blue-900"
                          }`}
                        >
                          {unassignedCount > 0
                            ? "Action Required"
                            : "System Healthy"}
                        </p>
                        <p
                          className={`text-xs mt-1 ${
                            unassignedCount > 0
                              ? "text-red-600"
                              : "text-blue-700"
                          }`}
                        >
                          {unassignedCount > 0
                            ? `${unassignedCount} sessions require vendor assignment.`
                            : "All active sessions are assigned."}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Bottom Section: Vendors Table */}
            <div className="bg-white rounded-3xl border border-gray-100 shadow-[0_2px_15px_-3px_rgba(0,0,0,0.07),0_10px_20px_-2px_rgba(0,0,0,0.04)] overflow-hidden">
              <div className="p-8 border-b border-gray-50 flex justify-between items-center">
                <div>
                  <h3 className="text-lg font-bold text-gray-900">
                    Vendor Performance
                  </h3>
                  <p className="text-sm text-gray-400 mt-1">
                    Real-time response tracking
                  </p>
                </div>
                <button className="text-sm font-semibold text-blue-600 hover:text-blue-700 px-4 py-2 bg-blue-50 rounded-lg transition-colors">
                  View All
                </button>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead className="bg-gray-50/50">
                    <tr className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                      <th className="py-4 px-8">Vendor</th>
                      <th className="py-4 px-8 text-center">Total Jobs</th>
                      <th className="py-4 px-8 text-center">Response Rate</th>
                      <th className="py-4 px-8 text-right">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-50">
                    {vendorStats.slice(0, 5).map((vendor) => (
                      <tr
                        key={vendor.id}
                        className="hover:bg-gray-50 transition-colors group"
                      >
                        <td className="py-4 px-8">
                          <div className="flex items-center gap-4">
                            <div className="w-10 h-10 rounded-full bg-gradient-to-br from-gray-100 to-gray-200 flex items-center justify-center text-sm font-bold text-gray-600 shadow-sm">
                              {vendor.name.charAt(0)}
                            </div>
                            <span className="font-bold text-sm text-gray-900 group-hover:text-blue-600 transition-colors">
                              {vendor.name}
                            </span>
                          </div>
                        </td>
                        <td className="py-4 px-8 text-center font-medium text-gray-600">
                          {vendor.totalSessions}
                        </td>
                        <td className="py-4 px-8 text-center">
                          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-gray-100 border border-gray-200">
                            <div
                              className={`w-2 h-2 rounded-full ${
                                vendor.rate > 80
                                  ? "bg-blue-600"
                                  : vendor.rate > 50
                                  ? "bg-indigo-500"
                                  : "bg-red-500"
                              }`}
                            ></div>
                            <span className="text-xs font-bold text-gray-700">
                              {vendor.rate}%
                            </span>
                          </div>
                        </td>
                        <td className="py-4 px-8 text-right">
                          <span className="text-xs font-medium text-blue-700 bg-blue-50 px-3 py-1 rounded-full border border-blue-100">
                            Active
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
};

export default Analytics;
