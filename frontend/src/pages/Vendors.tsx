import React, { useEffect, useState } from "react";
import {
  Users,
  Mail,
  Phone,
  MapPin,
  Plus,
  Edit,
  Trash2,
  X,
  Package,
  Eye,
  CheckCircle2,
  Truck,
  Clock,
} from "lucide-react";
import { vendorsApi, sessionsApi } from "../services/api";
import type { Vendor, ShipmentSession } from "../types";

// Define the specific union type to match backend VendorTypeEnum
type VendorType =
  | "freight_forwarder"
  | "customs_broker"
  | "logistics"
  | "courier"
  | "warehouse";

// Helper function to format vendor type for display
const formatVendorType = (type: string): string => {
  return type.split('_').map(word => 
    word.charAt(0).toUpperCase() + word.slice(1)
  ).join(' ');
};

// Define the interface for the form state
interface VendorFormData {
  name: string;
  email: string;
  phone: string;
  address: string;
  vendor_type: VendorType;
  active: boolean;
}

const Vendors: React.FC = () => {
  // =========================
  // 1. State Management
  // =========================
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [sessions, setSessions] = useState<ShipmentSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);
  const [showEditModal, setShowEditModal] = useState(false);
  const [showSessionsModal, setShowSessionsModal] = useState(false);
  const [selectedVendor, setSelectedVendor] = useState<Vendor | null>(null);

  // Explicitly type the state to allow all VendorType values
  const [formData, setFormData] = useState<VendorFormData>({
    name: "",
    email: "",
    phone: "",
    address: "",
    vendor_type: "freight_forwarder",
    active: true,
  });

  const [saving, setSaving] = useState(false);

  // =========================
  // 2. Effects & Data Loading
  // =========================
  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      setLoading(true);
      const [vendorsRes, sessionsRes] = await Promise.all([
        vendorsApi.getAll(),
        sessionsApi.getAll(),
      ]);
      setVendors(vendorsRes.data);
      setSessions(sessionsRes.data);
    } catch (error) {
      console.error("Failed to load data:", error);
    } finally {
      setLoading(false);
    }
  };

  // =========================
  // 3. Handlers (CRUD)
  // =========================
  const resetForm = () => {
    setFormData({
      name: "",
      email: "",
      phone: "",
      address: "",
      vendor_type: "freight_forwarder",
      active: true,
    });
    setSelectedVendor(null);
  };

  const handleAddVendor = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSaving(true);
      await vendorsApi.create({ ...formData } as any);
      await loadData();
      setShowAddModal(false);
      resetForm();
    } catch (error) {
      alert("Failed to add vendor.");
    } finally {
      setSaving(false);
    }
  };

  const handleEditVendor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedVendor) return;
    try {
      setSaving(true);
      // Preserve existing active status from the vendor object since it's not in the form
      await vendorsApi.update(selectedVendor.id, {
        ...formData,
        active: selectedVendor.active,
      });
      await loadData();
      setShowEditModal(false);
      resetForm();
    } catch (error) {
      alert("Failed to update vendor.");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteVendor = async (id: number) => {
    if (!confirm("Delete this vendor? This cannot be undone.")) return;
    try {
      await vendorsApi.delete(id);
      await loadData();
    } catch (error) {
      alert("Failed to delete vendor.");
    }
  };

  const openEditModal = (vendor: Vendor) => {
    setSelectedVendor(vendor);
    setFormData({
      name: vendor.name,
      email: vendor.email,
      phone: vendor.phone || "",
      address: vendor.address || "",
      vendor_type: vendor.vendor_type as VendorType, // Ensure type safety here
      active: vendor.active,
    });
    setShowEditModal(true);
  };

  // =========================
  // 4. Helpers
  // =========================
  const getVendorSessions = (vendorId: number) => {
    return sessions.filter((s) => s.vendor_id === vendorId);
  };

  const getVendorSessionStats = (vendorId: number) => {
    const vendorSessions = getVendorSessions(vendorId);
    return {
      total: vendorSessions.length,
      pending: vendorSessions.filter(
        (s) => s.vendor_notified_at && !s.vendor_replied_at
      ).length,
      replied: vendorSessions.filter((s) => s.vendor_replied_at).length,
    };
  };

  // =========================
  // 5. Render
  // =========================
  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[80vh] bg-gray-50">
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 border-4 border-blue-100 border-t-blue-600 rounded-full animate-spin" />
          <p className="text-gray-500 font-medium">Loading Vendors...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50/50 font-poppins text-[#1A1C21] pb-20">
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&display=swap'); .font-poppins { font-family: 'Poppins', sans-serif; }`}</style>

      {/* Container */}
      <div className="max-w-[1600px] mx-auto p-4 sm:p-6 lg:p-8 space-y-8">
        {/* --- Header --- */}
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-gray-900">
              Vendors & Partners
            </h1>
            <p className="text-sm text-gray-500 mt-2 font-medium max-w-md">
              Manage freight forwarders, customs brokers, and logistics providers.
            </p>
          </div>
          <button
            onClick={() => {
              resetForm();
              setShowAddModal(true);
            }}
            className="flex items-center justify-center gap-2 px-6 py-3 bg-blue-600 text-white rounded-xl hover:bg-blue-700 transition-all font-semibold text-sm shadow-sm active:scale-[0.98] w-full sm:w-auto"
          >
            <Plus className="w-5 h-5" />
            <span>Add Vendor</span>
          </button>
        </div>

        {/* --- Content Grid --- */}
        {vendors.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-24 px-4 bg-white rounded-3xl border border-dashed border-gray-200 text-center shadow-sm">
            <div className="w-24 h-24 bg-blue-50 rounded-full flex items-center justify-center mb-6">
              <Users className="w-12 h-12 text-blue-200" />
            </div>
            <h3 className="text-xl font-bold text-gray-900 mb-3">
              No vendors yet
            </h3>
            <p className="text-sm text-gray-500 max-w-sm mx-auto mb-8 leading-relaxed">
              Add freight forwarders, customs brokers, and logistics providers to start managing clearance jobs.
            </p>
            <button
              onClick={() => {
                resetForm();
                setShowAddModal(true);
              }}
              className="px-8 py-3 bg-blue-600 text-white rounded-xl hover:bg-blue-700 transition-colors font-bold shadow-sm"
            >
              Add First Vendor
            </button>
          </div>
        ) : (
          // Grid: 1 col mobile, 2 col desktop (for wide cards)
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {vendors.map((vendor) => {
              const stats = getVendorSessionStats(vendor.id);

              return (
                <div
                  key={vendor.id}
                  className="group flex flex-col bg-white rounded-2xl border border-gray-200 shadow-sm hover:shadow-md transition-all duration-300 overflow-hidden"
                >
                  <div className="p-6 flex-1">
                    {/* Card Top Row */}
                    <div className="flex items-start justify-between mb-6">
                      <div className="flex items-center gap-5">
                        {/* Avatar/Logo Placeholder */}
                        <div className="w-16 h-16 rounded-2xl bg-blue-50 flex items-center justify-center border border-blue-100 flex-shrink-0">
                          <span className="text-2xl font-black text-blue-600 uppercase">
                            {vendor.name.substring(0, 2)}
                          </span>
                        </div>
                        <div>
                          <div className="flex flex-wrap items-center gap-2 mb-1">
                            <h3 className="font-bold text-xl text-gray-900 leading-tight">
                              {vendor.name}
                            </h3>
                          </div>
                          <p className="text-sm font-medium text-gray-500">
                            {formatVendorType(vendor.vendor_type)} • ID: {vendor.id}
                          </p>
                        </div>
                      </div>

                      {/* Context Menu */}
                      <div className="flex gap-2">
                        <button
                          onClick={() => openEditModal(vendor)}
                          className="p-2.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-xl transition-colors border border-transparent hover:border-blue-100"
                        >
                          <Edit className="w-5 h-5" />
                        </button>
                        <button
                          onClick={() => handleDeleteVendor(vendor.id)}
                          className="p-2.5 text-gray-400 hover:text-gray-900 hover:bg-gray-100 rounded-xl transition-colors border border-transparent hover:border-gray-200"
                        >
                          <Trash2 className="w-5 h-5" />
                        </button>
                      </div>
                    </div>

                    {/* Contact Info */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-8">
                      <div className="flex items-center gap-3 text-sm group/item p-3 rounded-xl bg-gray-50 border border-gray-100">
                        <div className="w-8 h-8 rounded-lg bg-white flex items-center justify-center text-gray-400 border border-gray-200 group-hover/item:text-blue-600 group-hover/item:border-blue-200 transition-colors">
                          <Mail className="w-4 h-4" />
                        </div>
                        <span className="text-gray-700 font-medium truncate">
                          {vendor.email}
                        </span>
                      </div>

                      {vendor.phone && (
                        <div className="flex items-center gap-3 text-sm group/item p-3 rounded-xl bg-gray-50 border border-gray-100">
                          <div className="w-8 h-8 rounded-lg bg-white flex items-center justify-center text-gray-400 border border-gray-200 group-hover/item:text-blue-600 group-hover/item:border-blue-200 transition-colors">
                            <Phone className="w-4 h-4" />
                          </div>
                          <span className="text-gray-700 font-medium">
                            {vendor.phone}
                          </span>
                        </div>
                      )}
                    </div>

                    {/* Stats Section */}
                    {stats.total > 0 ? (
                      <div className="grid grid-cols-3 gap-4 py-5 border-t border-gray-100 px-2">
                        <div className="text-center">
                          <p className="text-[10px] uppercase tracking-wider text-gray-400 font-bold mb-1">
                            Total Jobs
                          </p>
                          <p className="text-2xl font-black text-gray-900">
                            {stats.total}
                          </p>
                        </div>
                        <div className="text-center relative after:absolute after:left-0 after:top-1/2 after:-translate-y-1/2 after:h-8 after:w-[1px] after:bg-gray-200">
                          <p className="text-[10px] uppercase tracking-wider text-gray-400 font-bold mb-1">
                            Pending
                          </p>
                          <p className="text-2xl font-black text-gray-500">
                            {stats.pending}
                          </p>
                        </div>
                        <div className="text-center relative after:absolute after:left-0 after:top-1/2 after:-translate-y-1/2 after:h-8 after:w-[1px] after:bg-gray-200">
                          <p className="text-[10px] uppercase tracking-wider text-blue-700 font-bold mb-1">
                            Completed
                          </p>
                          <p className="text-2xl font-black text-blue-600">
                            {stats.replied}
                          </p>
                        </div>
                      </div>
                    ) : (
                      <div className="py-6 border-t border-gray-100 text-center text-sm text-gray-400 italic font-medium">
                        No shipment history detected.
                      </div>
                    )}
                  </div>

                  {/* Footer Action */}
                  <button
                    onClick={() => {
                      setSelectedVendor(vendor);
                      setShowSessionsModal(true);
                    }}
                    disabled={stats.total === 0}
                    className="w-full py-4 bg-gray-50 hover:bg-gray-100 border-t border-gray-100 text-sm font-bold text-gray-600 hover:text-blue-600 transition-all flex items-center justify-center gap-2 group/btn disabled:opacity-50 disabled:hover:bg-white disabled:hover:text-gray-700 disabled:cursor-not-allowed"
                  >
                    <Eye className="w-4 h-4 group-hover/btn:text-blue-600 transition-colors" />
                    View Activity Log
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* =========================
          Modals
      ========================= */}

      {/* Add/Edit Vendor Modal */}
      {(showAddModal || showEditModal) && (
        <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4">
          <div
            className="absolute inset-0 bg-[#1A1C21]/60 backdrop-blur-sm transition-opacity"
            onClick={() => {
              setShowAddModal(false);
              setShowEditModal(false);
            }}
          />

          <div className="relative w-full max-w-lg bg-white rounded-2xl shadow-xl overflow-hidden animate-in slide-in-from-bottom-8 sm:zoom-in-95 duration-300">
            <div className="px-8 py-6 border-b border-gray-100 flex items-center justify-between bg-white">
              <h3 className="text-xl font-bold text-gray-900">
                {showAddModal ? "New Vendor" : "Edit Vendor Details"}
              </h3>
              <button
                onClick={() => {
                  setShowAddModal(false);
                  setShowEditModal(false);
                }}
                className="p-2 rounded-full bg-gray-50 hover:bg-gray-100 text-gray-400 hover:text-gray-900 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form
              onSubmit={showAddModal ? handleAddVendor : handleEditVendor}
              className="p-8 space-y-6"
            >
              <div className="space-y-6">
                <div>
                  <label className="block text-xs font-bold text-gray-500 uppercase tracking-wide mb-2">
                    Company Name <span className="text-blue-600">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={formData.name}
                    onChange={(e) =>
                      setFormData({ ...formData, name: e.target.value })
                    }
                    className="w-full px-4 py-3 bg-gray-50 border border-gray-200 rounded-xl text-sm font-medium text-gray-900 placeholder:text-gray-400 focus:bg-white focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all outline-none"
                    placeholder="e.g. Acme Logistics"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
                  <div>
                    <label className="block text-xs font-bold text-gray-500 uppercase tracking-wide mb-2">
                      Email <span className="text-blue-600">*</span>
                    </label>
                    <input
                      type="email"
                      required
                      value={formData.email}
                      onChange={(e) =>
                        setFormData({ ...formData, email: e.target.value })
                      }
                      className="w-full px-4 py-3 bg-gray-50 border border-gray-200 rounded-xl text-sm font-medium text-gray-900 placeholder:text-gray-400 focus:bg-white focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all outline-none"
                      placeholder="contact@email.com"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-gray-500 uppercase tracking-wide mb-2">
                      Phone
                    </label>
                    <input
                      type="tel"
                      value={formData.phone}
                      onChange={(e) =>
                        setFormData({ ...formData, phone: e.target.value })
                      }
                      className="w-full px-4 py-3 bg-gray-50 border border-gray-200 rounded-xl text-sm font-medium text-gray-900 placeholder:text-gray-400 focus:bg-white focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all outline-none"
                      placeholder="+1 (555) 000-0000"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-bold text-gray-500 uppercase tracking-wide mb-2">
                    Vendor Type
                  </label>
                  <select
                    value={formData.vendor_type}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        vendor_type: e.target.value as VendorType,
                      })
                    }
                    className="w-full px-4 py-3 bg-gray-50 border border-gray-200 rounded-xl text-sm font-medium text-gray-900 focus:bg-white focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all outline-none appearance-none"
                  >
                    <option value="freight_forwarder">Freight Forwarder</option>
                    <option value="customs_broker">Customs Broker</option>
                    <option value="logistics">Logistics</option>
                    <option value="courier">Courier</option>
                    <option value="warehouse">Warehouse</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-bold text-gray-500 uppercase tracking-wide mb-2">
                    Office Address
                  </label>
                  <textarea
                    value={formData.address}
                    onChange={(e) =>
                      setFormData({ ...formData, address: e.target.value })
                    }
                    className="w-full px-4 py-3 bg-gray-50 border border-gray-200 rounded-xl text-sm font-medium text-gray-900 placeholder:text-gray-400 focus:bg-white focus:ring-2 focus:ring-blue-100 focus:border-blue-500 transition-all outline-none min-h-[100px] resize-none"
                    placeholder="Full street address, city, and zip..."
                  />
                </div>
              </div>

              <div className="pt-6 border-t border-gray-100 flex gap-4">
                <button
                  type="button"
                  onClick={() => {
                    setShowAddModal(false);
                    setShowEditModal(false);
                  }}
                  className="flex-1 px-6 py-3.5 text-sm font-bold text-gray-700 bg-white border border-gray-200 rounded-xl hover:bg-gray-50 transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="flex-1 px-6 py-3.5 bg-blue-600 text-white text-sm font-bold rounded-xl hover:bg-blue-700 transition-all shadow-sm hover:shadow-md disabled:opacity-50 disabled:shadow-none"
                >
                  {saving
                    ? "Saving..."
                    : showAddModal
                    ? "Create Vendor"
                    : "Save Changes"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* View Sessions Modal */}
      {showSessionsModal && selectedVendor && (
        <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center">
          <div
            className="absolute inset-0 bg-[#1A1C21]/60 backdrop-blur-sm transition-opacity"
            onClick={() => {
              setShowSessionsModal(false);
              setSelectedVendor(null);
            }}
          />

          <div className="relative w-full sm:max-w-2xl bg-white rounded-t-2xl sm:rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh] animate-in slide-in-from-bottom-8 sm:zoom-in-95 duration-300">
            {/* Modal Header */}
            <div className="px-6 py-5 border-b border-gray-100 flex items-center justify-between bg-white sticky top-0 z-20 shadow-sm">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 rounded-xl bg-blue-50 flex items-center justify-center text-blue-600 font-black text-lg border border-blue-100">
                  {selectedVendor.name.charAt(0)}
                </div>
                <div>
                  <h3 className="text-lg font-bold text-gray-900 leading-tight">
                    {selectedVendor.name}
                  </h3>
                  <p className="text-sm text-gray-500 font-medium">
                    Activity Log &bull;{" "}
                    {getVendorSessions(selectedVendor.id).length} records
                  </p>
                </div>
              </div>
              <button
                onClick={() => {
                  setShowSessionsModal(false);
                  setSelectedVendor(null);
                }}
                className="p-2 rounded-full bg-gray-50 hover:bg-gray-100 text-gray-500 hover:text-gray-900 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto bg-gray-50/50 min-h-[300px]">
              {getVendorSessions(selectedVendor.id).length === 0 ? (
                <div className="text-center py-16">
                  <div className="w-20 h-20 bg-white rounded-full flex items-center justify-center mx-auto mb-4 shadow-sm border border-gray-200">
                    <Package className="w-10 h-10 text-gray-300" />
                  </div>
                  <h4 className="text-gray-900 font-bold mb-2 text-lg">
                    No History
                  </h4>
                  <p className="text-sm text-gray-500 max-w-xs mx-auto">
                    This vendor has not been assigned any shipments yet.
                  </p>
                </div>
              ) : (
                <div className="space-y-4">
                  {getVendorSessions(selectedVendor.id).map((session) => (
                    <div
                      key={session.id}
                      className="bg-white rounded-xl border border-gray-200 p-5 shadow-sm hover:shadow-md transition-all"
                    >
                      <div className="flex items-start justify-between mb-4">
                        <div className="flex items-center gap-3">
                          <div className="w-10 h-10 rounded-lg bg-blue-50 border border-blue-100 flex items-center justify-center">
                            <Package className="w-5 h-5 text-blue-600" />
                          </div>
                          <div>
                            <div className="flex items-center gap-2 mb-1">
                              <span className="text-xs font-mono font-bold text-gray-500 bg-gray-100 px-1.5 py-0.5 rounded border border-gray-200">
                                #{session.id}
                              </span>
                              <span className="text-xs text-gray-400 font-medium flex items-center gap-1">
                                <Clock className="w-3 h-3" />
                                {new Date(
                                  session.created_at
                                ).toLocaleDateString()}
                              </span>
                            </div>
                            <h4 className="font-bold text-gray-900 text-sm sm:text-base">
                              {session.sender_name || "Unknown Sender"}
                            </h4>
                          </div>
                        </div>

                        {/* Status Badge - STRICT Blue/Gray palette */}
                        {session.vendor_replied_at ? (
                          <span className="flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-blue-50 text-blue-700 border border-blue-100">
                            <CheckCircle2 className="w-3.5 h-3.5" /> Done
                          </span>
                        ) : session.vendor_notified_at ? (
                          <span className="flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-gray-100 text-gray-700 border border-gray-200">
                            <Truck className="w-3.5 h-3.5" /> Pending
                          </span>
                        ) : (
                          <span className="px-3 py-1 rounded-full text-xs font-bold bg-gray-50 text-gray-500 border border-gray-200">
                            Assigned
                          </span>
                        )}
                      </div>

                      <div className="grid grid-cols-2 gap-4 text-sm bg-gray-50 rounded-xl p-4 border border-gray-100/50 relative">
                        {/* Connecting line */}
                        <div className="absolute left-1/2 top-4 bottom-4 w-[1px] bg-gray-200 hidden sm:block"></div>
                        <div>
                          <p className="text-[10px] font-bold text-gray-400 uppercase tracking-wider mb-1 flex items-center gap-1">
                            <MapPin className="w-3 h-3" /> From
                          </p>
                          <p className="font-bold text-gray-900 text-base">
                            {session.sender_city || "N/A"}
                          </p>
                        </div>
                        <div className="sm:text-right">
                          <p className="text-[10px] font-bold text-gray-400 uppercase tracking-wider mb-1 flex items-center gap-1 sm:justify-end">
                            <MapPin className="w-3 h-3" /> To
                          </p>
                          <p className="font-bold text-gray-900 text-base">
                            {session.recipient_city || "N/A"}
                          </p>
                        </div>
                      </div>

                      {session.package_description && (
                        <div className="mt-4 pt-3 border-t border-gray-100 flex items-start gap-2 text-xs text-gray-500">
                          <Package className="w-4 h-4 mt-0.5 shrink-0 text-gray-400" />
                          <p className="line-clamp-2 font-medium leading-relaxed">
                            {session.package_description}
                          </p>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default Vendors;
