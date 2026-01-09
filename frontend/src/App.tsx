import React, { useState, useEffect, createContext, useContext } from "react";
import {
  BrowserRouter as Router,
  Routes,
  Route,
  Link,
  useLocation,
  Navigate,
} from "react-router-dom";
import {
  LayoutDashboard,
  Package,
  Users,
  Mail,
  BarChart3,
  Settings,
  Tags,
  Zap,
  Menu,
  ChevronLeft,
  ChevronRight,
  LogOut,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { AuthProvider } from "./contexts/AuthContext";
import { useAuth } from "./hooks/useAuth";
import ProtectedRoute from "./components/ProtectedRoute";

// Create Sidebar Context
const SidebarContext = createContext<{
  setSidebarOpen: (open: boolean) => void;
} | null>(null);

export const useSidebar = () => {
  const context = useContext(SidebarContext);
  if (!context) {
    throw new Error('useSidebar must be used within SidebarContext.Provider');
  }
  return context;
};

// --- Page Component Imports ---
// Ensure these files exist in your project structure
import Dashboard from "./pages/Dashboard";
import Vendors from "./pages/Vendors";
import Emails from "./pages/Emails";
import Sessions from "./pages/Sessions";
import Analytics from "./pages/Analytics";
import Config from "./pages/Config";
import CategoryManagement from "./pages/CategoryManagement";
import AIUsage from "./pages/AIUsage";
import Login from "./pages/Login";

// ==========================================
// Main App Layout Structure
// ==========================================

const App: React.FC = () => {
  const [sidebarOpen, setSidebarOpen] = useState(false); // Mobile drawer state
  const [collapsed, setCollapsed] = useState(false); // Desktop collapse state
  const location = useLocation();

  // Automatically close the mobile sidebar when the route changes
  useEffect(() => {
    setSidebarOpen(false);
  }, [location]);

  return (
    <SidebarContext.Provider value={{ setSidebarOpen }}>
      <div className="flex h-screen bg-[#f8fafc] overflow-hidden font-poppins text-slate-900">
        {/* Global Styles for Font & Hiding Scrollbars */}
        <style>{`
          @import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600;700&display=swap'); 
          .font-poppins { font-family: 'Poppins', sans-serif; }
          
          /* Utility to hide scrollbar but allow scrolling */
          .no-scrollbar::-webkit-scrollbar { display: none; }
          .no-scrollbar { -ms-overflow-style: none; scrollbar-width: none; }
        `}</style>

      {/* Mobile Sidebar Overlay (Backdrop) */}
      <div
        className={cn(
          "fixed inset-0 z-40 bg-slate-900/20 backdrop-blur-sm transition-opacity duration-300 lg:hidden",
          sidebarOpen ? "opacity-100" : "opacity-0 pointer-events-none"
        )}
        onClick={() => setSidebarOpen(false)}
        aria-hidden="true"
      />

      {/* Sidebar Component */}
      <Sidebar
        sidebarOpen={sidebarOpen}
        setSidebarOpen={setSidebarOpen}
        collapsed={collapsed}
        setCollapsed={setCollapsed}
      />

      {/* Main Content Wrapper */}
      {/* Adjusts left margin based on sidebar state for smooth layout shift */}
      <div
        className={cn(
          "flex-1 flex flex-col min-w-0 overflow-hidden transition-all duration-500 cubic-bezier(0.25, 1, 0.5, 1)",
          // Adjusted Margins: 80px (collapsed) vs 224px (expanded/w-56)
          collapsed ? "lg:ml-[80px]" : "lg:ml-56"
        )}
      >
        {/* Hide TopNav for Emails page */}
        {location.pathname !== "/emails" && (
          <TopNav setSidebarOpen={setSidebarOpen} />
        )}

        <main className="flex-1 overflow-y-auto overflow-x-hidden bg-[#f8fafc] scroll-smooth p-0 no-scrollbar">
          <div className="h-full w-full">
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route
                path="/"
                element={
                  <ProtectedRoute>
                    <Dashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/sessions"
                element={
                  <ProtectedRoute>
                    <Sessions />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/vendors"
                element={
                  <ProtectedRoute>
                    <Vendors />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/emails"
                element={
                  <ProtectedRoute>
                    <Emails />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/analytics"
                element={
                  <ProtectedRoute>
                    <Analytics />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/usage"
                element={
                  <ProtectedRoute>
                    <AIUsage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/categories"
                element={
                  <ProtectedRoute>
                    <CategoryManagement />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/config"
                element={
                  <ProtectedRoute>
                    <Config />
                  </ProtectedRoute>
                }
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </div>
        </main>
      </div>
      </div>
    </SidebarContext.Provider>
  );
};

// ==========================================
// Sidebar Component
// ==========================================

interface SidebarProps {
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  collapsed: boolean;
  setCollapsed: (collapsed: boolean) => void;
}

const Sidebar: React.FC<SidebarProps> = ({
  sidebarOpen,
  collapsed,
  setCollapsed,
}) => {
  const location = useLocation();
  const { logout } = useAuth();

  const handleLogout = () => {
    logout();
    // Navigation will be handled by AuthContext
  };

  // Navigation Items
  const navItems = [
    { path: "/", label: "Dashboard", icon: LayoutDashboard },
    { path: "/emails", label: "Emails", icon: Mail },
    { path: "/sessions", label: "Shipments", icon: Package },
    { path: "/vendors", label: "Vendors", icon: Users },
    {
      path: "/analytics",
      label: "Analytics",
      icon: BarChart3,
      hideOnMobile: true,
    },
    { path: "/categories", label: "Categories", icon: Tags },
    { path: "/usage", label: "AI Usage", icon: Zap, hideOnMobile: true },
    { path: "/config", label: "Settings", icon: Settings },
  ];

  return (
    <aside
      className={cn(
        "fixed top-0 left-0 z-50 h-full bg-white border-r border-slate-100/80 transition-all duration-500 cubic-bezier(0.25, 1, 0.5, 1) flex flex-col font-poppins shadow-[4px_0_24px_rgba(0,0,0,0.02)]",
        // Mobile Toggle Logic
        sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        // Desktop Width Logic (Reduced to w-56 for a tighter look)
        collapsed ? "w-[80px]" : "w-56"
      )}
    >
      {/* Floating Collapse Toggle Button */}
      <button
        onClick={() => setCollapsed(!collapsed)}
        className="hidden lg:flex absolute -right-3 top-10 z-50 w-6 h-6 bg-white border border-slate-200 rounded-full items-center justify-center text-slate-400 hover:text-blue-600 hover:border-blue-300 hover:shadow-md transition-all duration-300 hover:scale-110"
      >
        {collapsed ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
      </button>

      {/* --- Sidebar Header --- */}
      <div
        className={cn(
          "h-20 flex items-center px-6 bg-white transition-all duration-500",
          collapsed ? "justify-center px-0" : "justify-start"
        )}
      >
        <div className="flex items-center gap-3 overflow-hidden whitespace-nowrap">
          {/* Logo Icon */}
          <div className="flex-shrink-0 w-9 h-9 rounded-xl bg-blue-600 flex items-center justify-center shadow-lg shadow-blue-600/30 text-white transition-transform duration-500 hover:rotate-6">
            <Mail className="w-5 h-5" strokeWidth={3} />
          </div>

          {/* Logo Text */}
          <div
            className={cn(
              "flex flex-col transition-all duration-500 origin-left",
              collapsed
                ? "w-0 opacity-0 translate-x-10"
                : "w-auto opacity-100 translate-x-0"
            )}
          >
            <span className="text-lg font-bold text-slate-900 tracking-tight leading-none">
              Fortune<span className="text-blue-600">Pro</span>
            </span>
          </div>
        </div>
      </div>

      {/* --- Navigation Links --- */}
      <div className="flex-1 overflow-y-auto py-4 px-3 space-y-1.5 no-scrollbar">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = location.pathname === item.path;

          return (
            <Link
              key={item.path}
              to={item.path}
              className={cn(
                "group relative flex items-center rounded-2xl font-medium transition-all duration-300 ease-out",
                item.hideOnMobile ? "hidden lg:flex" : "flex",
                // Dynamic Padding based on collapsed state
                collapsed ? "justify-center py-3.5 px-2" : "py-3 px-3.5",
                // Active State Styling (Blue High Contrast)
                isActive
                  ? "bg-blue-600 text-white shadow-lg shadow-blue-600/30 translate-x-1"
                  : "text-slate-500 hover:bg-slate-50 hover:text-slate-900 hover:translate-x-1"
              )}
            >
              {/* Icon */}
              <Icon
                size={20}
                className={cn(
                  "transition-all duration-300 flex-shrink-0",
                  isActive
                    ? "text-white"
                    : "text-slate-400 group-hover:text-slate-600",
                  // Subtle zoom when collapsed
                  collapsed ? "scale-110" : ""
                )}
                strokeWidth={isActive ? 2.5 : 2}
              />

              {/* Label (Hidden when collapsed) */}
              <span
                className={cn(
                  "ml-3 text-sm transition-all duration-500 origin-left whitespace-nowrap overflow-hidden",
                  collapsed
                    ? "w-0 opacity-0 hidden"
                    : "w-auto opacity-100 block"
                )}
              >
                {item.label}
              </span>

              {/* Floating Tooltip (Visible Only When Collapsed) */}
              {collapsed && (
                <div className="absolute left-full top-1/2 -translate-y-1/2 ml-4 px-3 py-2 bg-slate-900 text-white text-xs font-semibold rounded-lg opacity-0 group-hover:opacity-100 transition-all duration-200 pointer-events-none whitespace-nowrap z-50 shadow-xl translate-x-2 group-hover:translate-x-0">
                  {item.label}
                  <div className="absolute left-0 top-1/2 -translate-y-1/2 -ml-1 w-2 h-2 bg-slate-900 rotate-45"></div>
                </div>
              )}
            </Link>
          );
        })}
      </div>

      {/* --- Logout Button --- */}
      <div className="px-3 py-4 border-t border-slate-100">
        <button
          onClick={handleLogout}
          className={cn(
            "group relative flex items-center w-full rounded-2xl font-medium transition-all duration-300 ease-out text-slate-500 hover:bg-red-50 hover:text-red-600 hover:translate-x-1",
            collapsed ? "justify-center py-3.5 px-2" : "py-3 px-3.5"
          )}
        >
          <LogOut
            size={20}
            className="transition-all duration-300 flex-shrink-0 text-slate-400 group-hover:text-red-600"
            strokeWidth={2}
          />
          <span
            className={cn(
              "ml-3 text-sm transition-all duration-500 origin-left whitespace-nowrap overflow-hidden",
              collapsed ? "w-0 opacity-0 hidden" : "w-auto opacity-100 block"
            )}
          >
            Logout
          </span>
          {collapsed && (
            <div className="absolute left-full top-1/2 -translate-y-1/2 ml-4 px-3 py-2 bg-slate-900 text-white text-xs font-semibold rounded-lg opacity-0 group-hover:opacity-100 transition-all duration-200 pointer-events-none whitespace-nowrap z-50 shadow-xl translate-x-2 group-hover:translate-x-0">
              Logout
              <div className="absolute left-0 top-1/2 -translate-y-1/2 -ml-1 w-2 h-2 bg-slate-900 rotate-45"></div>
            </div>
          )}
        </button>
      </div>
    </aside>
  );
};

// ==========================================
// Top Navigation Component
// ==========================================

interface TopNavProps {
  setSidebarOpen: (open: boolean) => void;
}

const TopNav: React.FC<TopNavProps> = ({ setSidebarOpen }) => {
  const location = useLocation();

  // Dynamic Page Titles
  const getPageTitle = () => {
    switch (location.pathname) {
      case "/":
        return "Overview";
      case "/sessions":
        return "Shipments";
      case "/vendors":
        return "Vendor List";
      case "/emails":
        return "Emails";
      case "/analytics":
        return "Analytics";
      case "/usage":
        return "AI Credits";
      case "/categories":
        return "Categories";
      case "/config":
        return "Configuration";
      default:
        return "Dashboard";
    }
  };

  return (
    <header className="sticky top-0 z-30 bg-[#f8fafc]/80 backdrop-blur-md h-20 transition-all duration-300 font-poppins">
      <div className="flex items-center justify-between px-6 lg:px-8 h-full">
        {/* Left: Title & Mobile Toggle */}
        <div className="flex items-center gap-4">
          <button
            onClick={() => setSidebarOpen(true)}
            className="lg:hidden p-2 -ml-2 rounded-xl text-slate-600 hover:bg-white hover:shadow-sm transition-all"
          >
            <Menu className="w-6 h-6" />
          </button>

          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            {getPageTitle()}
          </h1>
        </div>

        {/* Right: Actions (Kept empty for now) */}
        <div className="flex items-center gap-4">
          {/* Add header items here if needed later */}
        </div>
      </div>
    </header>
  );
};

// ==========================================
// Root Wrapper
// ==========================================

// Login Route Wrapper to redirect authenticated users
const LoginRoute: React.FC = () => {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-slate-50">
        <div className="text-center">
          <div className="w-12 h-12 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-slate-600 font-poppins">Loading...</p>
        </div>
      </div>
    );
  }

  if (isAuthenticated) {
    return <Navigate to="/config" replace />;
  }

  return <Login />;
};

const WrappedApp = () => (
  <Router>
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginRoute />} />
        <Route path="*" element={<App />} />
      </Routes>
    </AuthProvider>
  </Router>
);

export default WrappedApp;
