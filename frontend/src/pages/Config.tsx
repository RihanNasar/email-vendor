import React, { useEffect, useState } from "react";
import {
  Save,
  Server,
  Mail,
  Zap,
  ArrowLeft,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Globe,
  User,
  Briefcase,
  Building2,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { configApi } from "../services/api";
import type { EmailConfig } from "../types";

const Config: React.FC = () => {
  const navigate = useNavigate();

  // --- State ---
  const [loading, setLoading] = useState(false);
  const [testing, setTesting] = useState(false);
  const [usesAppPassword, setUsesAppPassword] = useState(true); // Track if provider uses app passwords
  const [status, setStatus] = useState<{
    type: "success" | "error" | "idle";
    message: string;
  }>({ type: "idle", message: "" });

  const [config, setConfig] = useState<EmailConfig>({
    smtp_server: "",
    smtp_port: 587,
    imap_server: "",
    imap_port: 993,
    email_address: "",
    email_password: "",
    user_name: "",
    user_position: "",
    company_name: "",
  });

  // --- Load Initial Data ---
  useEffect(() => {
    loadConfig();
  }, []);

  const loadConfig = async () => {
    try {
      const response = await configApi.get();
      // Ensure we set defaults if the server returns nulls
      setConfig({
        smtp_server: response.data.smtp_server || "",
        smtp_port: response.data.smtp_port || 587,
        imap_server: response.data.imap_server || "",
        imap_port: response.data.imap_port || 993,
        email_address: response.data.email_address || "",
        email_password: response.data.email_password || "",
        user_name: response.data.user_name || "",
        user_position: response.data.user_position || "",
        company_name: response.data.company_name || "",
      });
    } catch (error) {
      console.error("Failed to load config", error);
      setStatus({
        type: "error",
        message: "Failed to load current configuration.",
      });
    }
  };

  // --- Handlers ---
  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    setConfig((prev) => ({
      ...prev,
      [name]: name.includes("port") ? parseInt(value) || 0 : value,
    }));
    // Reset status on user edit so they know to test/save again
    if (status.type !== "idle") setStatus({ type: "idle", message: "" });
  };

  const applyPreset = (provider: "gmail" | "hostinger" | "outlook") => {
    switch (provider) {
      case "gmail":
        setConfig((prev) => ({
          ...prev,
          smtp_server: "smtp.gmail.com",
          smtp_port: 587,
          imap_server: "imap.gmail.com",
          imap_port: 993,
        }));
        setUsesAppPassword(true); // Gmail uses app passwords
        break;
      case "hostinger":
        setConfig((prev) => ({
          ...prev,
          smtp_server: "smtp.hostinger.com",
          smtp_port: 465,
          imap_server: "imap.hostinger.com",
          imap_port: 993,
        }));
        setUsesAppPassword(false); // Hostinger uses regular passwords
        break;
      case "outlook":
        setConfig((prev) => ({
          ...prev,
          smtp_server: "smtp.office365.com",
          smtp_port: 587,
          imap_server: "outlook.office365.com",
          imap_port: 993,
        }));
        setUsesAppPassword(true); // Outlook uses app passwords
        break;
    }
  };

  const handleTestConnection = async () => {
    setTesting(true);
    setStatus({ type: "idle", message: "" });
    try {
      const res = await configApi.testConnection(config);
      if (res.data.success) {
        setStatus({
          type: "success",
          message: "Connection successful! Credentials are valid.",
        });
      } else {
        setStatus({
          type: "error",
          message: res.data.message || "Connection failed.",
        });
      }
    } catch (error: any) {
      const errorMsg =
        error.response?.data?.message || "Failed to reach server.";
      setStatus({ type: "error", message: errorMsg });
    } finally {
      setTesting(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setStatus({ type: "idle", message: "" });

    try {
      await configApi.save(config);
      setStatus({
        type: "success",
        message: "Configuration saved successfully. System updated.",
      });
    } catch (error: any) {
      const errorMsg =
        error.response?.data?.detail || "Failed to save configuration.";
      setStatus({ type: "error", message: errorMsg });
    } finally {
      setLoading(false);
    }
  };

  // --- Render ---
  return (
    <div className="min-h-screen bg-[#F8F9FB] p-8 font-poppins text-[#1A1C21]">
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600;700&display=swap'); .font-poppins { font-family: 'Poppins', sans-serif; }`}</style>

      <div className="max-w-5xl mx-auto">
        {/* Header Navigation */}
        <button
          onClick={() => navigate("/")}
          className="flex items-center text-sm font-semibold text-gray-400 hover:text-[#1A1C21] transition-colors mb-8 group"
        >
          <ArrowLeft className="w-4 h-4 mr-1 group-hover:-translate-x-1 transition-transform" />
          Back to Dashboard
        </button>

        <div className="flex flex-col md:flex-row justify-between items-start mb-8 gap-4">
          <div>
            <h1 className="text-3xl font-bold text-[#1A1C21] tracking-tight">
              System Configuration
            </h1>
            <p className="text-sm text-gray-500 mt-2 font-medium">
              Manage email provider settings and connection protocols.
            </p>
          </div>

          {/* Status Banner */}
          {status.type !== "idle" && (
            <div
              className={`px-4 py-3 rounded-xl flex items-center gap-3 text-sm font-semibold shadow-sm animate-in fade-in slide-in-from-right-4 duration-300 ${
                status.type === "success"
                  ? "bg-emerald-50 text-emerald-700 border border-emerald-100"
                  : "bg-red-50 text-red-700 border border-red-100"
              }`}
            >
              {status.type === "success" ? (
                <CheckCircle2 className="w-5 h-5" />
              ) : (
                <AlertTriangle className="w-5 h-5" />
              )}
              {status.message}
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          {/* Left Column: Info & Presets (4 Cols) */}
          <div className="lg:col-span-4 space-y-6">
            {/* Presets Card */}
            <div className="bg-white p-6 rounded-3xl border border-gray-100 shadow-[0_2px_8px_rgba(0,0,0,0.02)]">
              <h3 className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-4 flex items-center gap-2">
                <Zap className="w-4 h-4 text-blue-600" /> Quick Setup
              </h3>
              <div className="space-y-3">
                <button
                  type="button"
                  onClick={() => applyPreset("gmail")}
                  className="w-full flex items-center justify-between p-4 rounded-2xl border border-gray-100 hover:border-blue-500 hover:bg-blue-50 transition-all duration-300 group bg-gray-50/50"
                >
                  <span className="font-semibold text-gray-700 group-hover:text-blue-700">
                    Gmail
                  </span>
                  <div className="w-2 h-2 rounded-full bg-red-500 shadow-sm"></div>
                </button>
                <button
                  type="button"
                  onClick={() => applyPreset("hostinger")}
                  className="w-full flex items-center justify-between p-4 rounded-2xl border border-gray-100 hover:border-blue-500 hover:bg-blue-50 transition-all duration-300 group bg-gray-50/50"
                >
                  <span className="font-semibold text-gray-700 group-hover:text-blue-700">
                    Hostinger
                  </span>
                  <div className="w-2 h-2 rounded-full bg-violet-600 shadow-sm"></div>
                </button>
                <button
                  type="button"
                  onClick={() => applyPreset("outlook")}
                  className="w-full flex items-center justify-between p-4 rounded-2xl border border-gray-100 hover:border-blue-500 hover:bg-blue-50 transition-all duration-300 group bg-gray-50/50"
                >
                  <span className="font-semibold text-gray-700 group-hover:text-blue-700">
                    Outlook
                  </span>
                  <div className="w-2 h-2 rounded-full bg-blue-500 shadow-sm"></div>
                </button>
              </div>
            </div>
          </div>

          {/* Right Column: The Form (8 Cols) */}
          <div className="lg:col-span-8">
            <form
              onSubmit={handleSave}
              className="bg-white p-8 rounded-3xl border border-gray-100 shadow-[0_4px_20px_rgba(0,0,0,0.03)] relative"
            >
              <div className="space-y-8">
                {/* Section 0: Personal Information */}
                <div>
                  <h3 className="text-lg font-bold text-[#1A1C21] mb-6 flex items-center gap-2">
                    <User className="w-5 h-5 text-gray-400" /> Personal Information
                  </h3>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div className="space-y-2">
                      <label className="text-xs font-bold text-gray-500 uppercase tracking-wide ml-1 flex items-center gap-1.5">
                        <User className="w-3 h-3" />
                        Your Name
                      </label>
                      <input
                        type="text"
                        name="user_name"
                        value={config.user_name || ""}
                        onChange={handleChange}
                        placeholder="John Doe"
                        className="w-full bg-[#F8F9FB] border border-gray-200 rounded-xl px-4 py-3.5 text-sm font-medium text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all placeholder:text-gray-400"
                      />
                    </div>
                    <div className="space-y-2">
                      <label className="text-xs font-bold text-gray-500 uppercase tracking-wide ml-1 flex items-center gap-1.5">
                        <Briefcase className="w-3 h-3" />
                        Position
                      </label>
                      <input
                        type="text"
                        name="user_position"
                        value={config.user_position || ""}
                        onChange={handleChange}
                        placeholder="Logistics Manager"
                        className="w-full bg-[#F8F9FB] border border-gray-200 rounded-xl px-4 py-3.5 text-sm font-medium text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all placeholder:text-gray-400"
                      />
                    </div>
                    <div className="space-y-2 md:col-span-2">
                      <label className="text-xs font-bold text-gray-500 uppercase tracking-wide ml-1 flex items-center gap-1.5">
                        <Building2 className="w-3 h-3" />
                        Company Name
                      </label>
                      <input
                        type="text"
                        name="company_name"
                        value={config.company_name || ""}
                        onChange={handleChange}
                        placeholder="Acme Logistics Inc."
                        className="w-full bg-[#F8F9FB] border border-gray-200 rounded-xl px-4 py-3.5 text-sm font-medium text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all placeholder:text-gray-400"
                      />
                    </div>
                  </div>
                </div>

                <div className="h-px bg-gray-50 w-full"></div>

                {/* Section 1: Credentials */}
                <div>
                  <h3 className="text-lg font-bold text-[#1A1C21] mb-6 flex items-center gap-2">
                    <Mail className="w-5 h-5 text-gray-400" /> Account Details
                  </h3>
                  <div className="grid grid-cols-1 gap-6">
                    <div className="space-y-2">
                      <label className="text-xs font-bold text-gray-500 uppercase tracking-wide ml-1">
                        Email Address
                      </label>
                      <input
                        type="email"
                        name="email_address"
                        value={config.email_address}
                        onChange={handleChange}
                        placeholder="user@example.com"
                        required
                        className="w-full bg-[#F8F9FB] border border-gray-200 rounded-xl px-4 py-3.5 text-sm font-medium text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all placeholder:text-gray-400"
                      />
                    </div>
                    <div className="space-y-2">
                      <label className="text-xs font-bold text-gray-500 uppercase tracking-wide ml-1">
                        {usesAppPassword ? "App Password" : "Password"}
                      </label>
                      <input
                        type="password"
                        name="email_password"
                        value={config.email_password}
                        onChange={handleChange}
                        placeholder="•••• •••• •••• ••••"
                        required
                        className="w-full bg-[#F8F9FB] border border-gray-200 rounded-xl px-4 py-3.5 text-sm font-medium text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all placeholder:text-gray-400"
                      />
                      {usesAppPassword && (
                        <p className="text-[11px] text-gray-400 ml-1 font-medium">
                          <span className="text-blue-600">Tip:</span> Use an App
                          Password if 2FA is enabled on your account.
                        </p>
                      )}
                    </div>
                  </div>
                </div>

                <div className="h-px bg-gray-50 w-full"></div>

                {/* Section 2: Server Settings */}
                <div>
                  <h3 className="text-lg font-bold text-[#1A1C21] mb-6 flex items-center gap-2">
                    <Server className="w-5 h-5 text-gray-400" /> Server
                    Configuration
                  </h3>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
                    {/* SMTP */}
                    <div className="space-y-4">
                      <div className="flex items-center gap-2 mb-2 p-2 bg-blue-50 rounded-lg w-fit">
                        <Globe className="w-3.5 h-3.5 text-blue-600" />
                        <span className="text-xs font-bold text-blue-700 uppercase tracking-wider">
                          Outgoing (SMTP)
                        </span>
                      </div>
                      <div className="space-y-2">
                        <label className="text-xs font-bold text-gray-400 uppercase tracking-wide">
                          Host
                        </label>
                        <input
                          type="text"
                          name="smtp_server"
                          value={config.smtp_server}
                          onChange={handleChange}
                          placeholder="smtp.example.com"
                          className="w-full bg-[#F8F9FB] border border-gray-200 rounded-xl px-4 py-3 text-sm font-medium text-gray-900 focus:border-blue-500 focus:outline-none transition-colors"
                        />
                      </div>
                      <div className="space-y-2">
                        <label className="text-xs font-bold text-gray-400 uppercase tracking-wide">
                          Port
                        </label>
                        <input
                          type="number"
                          name="smtp_port"
                          value={config.smtp_port}
                          onChange={handleChange}
                          className="w-full bg-[#F8F9FB] border border-gray-200 rounded-xl px-4 py-3 text-sm font-medium text-gray-900 focus:border-blue-500 focus:outline-none transition-colors"
                        />
                      </div>
                    </div>

                    {/* IMAP */}
                    <div className="space-y-4">
                      <div className="flex items-center gap-2 mb-2 p-2 bg-purple-50 rounded-lg w-fit">
                        <Server className="w-3.5 h-3.5 text-purple-600" />
                        <span className="text-xs font-bold text-purple-700 uppercase tracking-wider">
                          Incoming (IMAP)
                        </span>
                      </div>
                      <div className="space-y-2">
                        <label className="text-xs font-bold text-gray-400 uppercase tracking-wide">
                          Host
                        </label>
                        <input
                          type="text"
                          name="imap_server"
                          value={config.imap_server}
                          onChange={handleChange}
                          placeholder="imap.example.com"
                          className="w-full bg-[#F8F9FB] border border-gray-200 rounded-xl px-4 py-3 text-sm font-medium text-gray-900 focus:border-blue-500 focus:outline-none transition-colors"
                        />
                      </div>
                      <div className="space-y-2">
                        <label className="text-xs font-bold text-gray-400 uppercase tracking-wide">
                          Port
                        </label>
                        <input
                          type="number"
                          name="imap_port"
                          value={config.imap_port}
                          onChange={handleChange}
                          className="w-full bg-[#F8F9FB] border border-gray-200 rounded-xl px-4 py-3 text-sm font-medium text-gray-900 focus:border-blue-500 focus:outline-none transition-colors"
                        />
                      </div>
                    </div>
                  </div>
                </div>

                {/* Footer Action */}
                <div className="pt-8 mt-4 border-t border-gray-50 flex items-center justify-between">
                  {/* Test Connection Button */}
                  <button
                    type="button"
                    onClick={handleTestConnection}
                    disabled={testing || loading}
                    className="px-6 py-3 rounded-xl text-sm font-bold text-gray-600 bg-gray-50 hover:bg-gray-100 hover:text-gray-900 transition-all flex items-center gap-2 disabled:opacity-50"
                  >
                    {testing ? (
                      <>
                        <RefreshCw className="w-4 h-4 animate-spin" />{" "}
                        Testing...
                      </>
                    ) : (
                      <>
                        <Zap className="w-4 h-4" /> Test Connection
                      </>
                    )}
                  </button>

                  {/* Save Button */}
                  <div className="flex gap-3">
                    <button
                      type="button"
                      onClick={() => navigate("/")}
                      className="px-6 py-3 rounded-xl text-sm font-bold text-gray-400 hover:text-gray-600 transition-all"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={loading || testing}
                      className="px-8 py-3 bg-[#1A1C21] hover:bg-blue-600 text-white rounded-xl text-sm font-bold shadow-lg shadow-gray-200 hover:shadow-blue-200 transition-all duration-300 flex items-center gap-2 disabled:opacity-70 disabled:cursor-not-allowed transform hover:-translate-y-0.5"
                    >
                      {loading ? (
                        <>
                          <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
                          Saving...
                        </>
                      ) : (
                        <>
                          <Save className="w-4 h-4" /> Save Configuration
                        </>
                      )}
                    </button>
                  </div>
                </div>
              </div>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Config;
