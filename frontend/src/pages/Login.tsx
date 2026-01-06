import React, { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { configApi } from "../services/api";
import { Mail, Lock, ArrowRight, Eye, EyeOff, User } from "lucide-react";

const Login: React.FC = () => {
  const navigate = useNavigate();
  const { login } = useAuth();

  // State management
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // Handle Login Submission
  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      await login(username, password);
      
      // Check if email config exists
      try {
        const configResponse = await configApi.get();
        if (configResponse.data && configResponse.data.email_address) {
          // Config exists, redirect to emails page
          navigate("/emails", { replace: true });
        } else {
          // No config, redirect to config page
          navigate("/config", { replace: true });
        }
      } catch (configError) {
        // If config check fails, default to config page
        navigate("/config", { replace: true });
      }
    } catch (err: any) {
      // Handle error safely
      const errorMessage =
        err.response?.data?.detail || "Invalid username or password";
      setError(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen w-full flex items-center justify-center bg-[#F2F3F5] p-4 font-sans overflow-hidden relative">
      {/* Inject Poppins Font locally to ensure design consistency */}
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600;700&display=swap');
        .font-poppins { font-family: 'Poppins', sans-serif; }
      `}</style>

      {/* Abstract Background Shapes (Blue Theme) */}
      <div className="absolute top-[-10%] left-[-5%] w-[500px] h-[500px] bg-blue-600/5 rounded-full blur-[100px] pointer-events-none" />
      <div className="absolute bottom-[-10%] right-[-5%] w-[500px] h-[500px] bg-blue-300/20 rounded-full blur-[100px] pointer-events-none" />

      {/* Main Container - Wide "Access Card" Design */}
      <div className="w-full max-w-[900px] bg-white rounded-[40px] shadow-2xl shadow-slate-200/60 flex flex-col md:flex-row overflow-hidden relative z-10 min-h-[500px] animate-in fade-in zoom-in-95 duration-500 border border-white font-poppins">
        {/* Left Side: Brand Identity (Blue Gradient) */}
        <div className="md:w-[45%] bg-gradient-to-br from-blue-600 to-blue-800 relative p-10 flex flex-col justify-center text-white overflow-hidden">
          {/* Decorative Pattern Overlay */}
          <div
            className="absolute inset-0 opacity-10"
            style={{
              backgroundImage:
                "radial-gradient(circle at 2px 2px, white 1px, transparent 0)",
              backgroundSize: "24px 24px",
            }}
          ></div>

          {/* Abstract Glow */}
          <div className="absolute -right-20 -bottom-20 w-64 h-64 bg-white/10 rounded-full blur-2xl pointer-events-none" />

          {/* Logo & Title Area - Centered Vertically */}
          <div className="relative z-10">
            {/* Flex container to put Logo and Text on one line */}
            <div className="flex items-center gap-4 mb-4">
              <div className="w-12 h-12 bg-white/20 backdrop-blur-md rounded-xl flex items-center justify-center border border-white/20 shadow-lg shadow-blue-900/20 flex-shrink-0">
                <Mail className="w-6 h-6 text-white" />
              </div>

              <h1 className="text-3xl font-bold leading-tight tracking-tight">
                FortunePro
              </h1>
            </div>

            {/* Divider Line */}
            <div className="h-1 w-12 bg-blue-300 rounded-full mb-4 ml-1"></div>

            <p className="text-blue-100 text-sm font-medium leading-relaxed opacity-90 ml-1">
              Email Vendor Management
            </p>
          </div>
        </div>

        {/* Right Side: Login Form (Clean White) */}
        <div className="md:w-[55%] p-10 md:p-12 flex flex-col justify-center bg-white relative">
          <div className="mb-8">
            <h2 className="text-2xl font-bold text-slate-900">Welcome Back</h2>
            <p className="text-sm text-slate-400 font-medium mt-1">
              Please enter your credentials to continue.
            </p>
          </div>

          {/* Error Message Display */}
          {error && (
            <div className="mb-6 p-3 rounded-xl bg-red-50 border border-red-100 text-red-600 text-sm font-medium flex items-center gap-2 animate-in slide-in-from-top-2">
              <div className="w-1.5 h-1.5 rounded-full bg-red-500 flex-shrink-0" />
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-5">
            {/* Username Field */}
            <div className="group">
              <label className="block text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-1.5 ml-1">
                Username
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none">
                  <User
                    size={18}
                    className="text-slate-400 group-focus-within:text-blue-600 transition-colors"
                  />
                </div>
                <input
                  type="text"
                  placeholder="Enter username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                  autoComplete="username"
                  className="w-full bg-slate-50 text-sm font-medium text-slate-900 placeholder:text-slate-400 pl-11 pr-4 py-3.5 rounded-xl border border-transparent focus:bg-white focus:border-blue-100 focus:ring-4 focus:ring-blue-50/50 outline-none transition-all"
                />
              </div>
            </div>

            {/* Password Field */}
            <div className="group">
              <label className="block text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-1.5 ml-1">
                Password
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none">
                  <Lock
                    size={18}
                    className="text-slate-400 group-focus-within:text-blue-600 transition-colors"
                  />
                </div>
                <input
                  type={showPassword ? "text" : "password"}
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  autoComplete="current-password"
                  className="w-full bg-slate-50 text-sm font-medium text-slate-900 placeholder:text-slate-400 pl-11 pr-12 py-3.5 rounded-xl border border-transparent focus:bg-white focus:border-blue-100 focus:ring-4 focus:ring-blue-50/50 outline-none transition-all"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute inset-y-0 right-0 pr-4 flex items-center text-slate-400 hover:text-slate-600 transition-colors focus:outline-none"
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>

            {/* Form Footer (Keep Signed In ONLY) */}
            <div className="flex items-center pt-2">
              <label className="flex items-center gap-2 cursor-pointer group select-none">
                <div className="relative flex items-center">
                  <input
                    type="checkbox"
                    className="peer h-4 w-4 cursor-pointer appearance-none rounded border border-slate-300 shadow transition-all checked:border-blue-600 checked:bg-blue-600 hover:shadow-md"
                  />
                  <span className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 text-white opacity-0 peer-checked:opacity-100 pointer-events-none">
                    <svg
                      xmlns="http://www.w3.org/2000/svg"
                      className="h-3 w-3"
                      viewBox="0 0 20 20"
                      fill="currentColor"
                    >
                      <path
                        fillRule="evenodd"
                        d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                        clipRule="evenodd"
                      />
                    </svg>
                  </span>
                </div>
                <span className="text-xs font-bold text-slate-500 group-hover:text-slate-700 transition-colors">
                  Keep me signed in
                </span>
              </label>
            </div>

            {/* Submit Button */}
            <button
              type="submit"
              disabled={loading}
              className="w-full mt-2 py-3.5 bg-blue-600 text-white rounded-xl font-bold text-sm shadow-xl shadow-blue-600/20 hover:bg-blue-700 hover:scale-[1.02] active:scale-[0.98] transition-all flex items-center justify-center gap-2 disabled:opacity-70 disabled:cursor-not-allowed group"
            >
              {loading ? (
                <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              ) : (
                <>
                  Access Dashboard
                  <ArrowRight
                    size={16}
                    className="group-hover:translate-x-1 transition-transform"
                  />
                </>
              )}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};

export default Login;
