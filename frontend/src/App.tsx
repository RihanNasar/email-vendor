import React, { useState, useEffect } from "react";
import {
  BrowserRouter as Router,
  Routes,
  Route,
  Link,
  useLocation,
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
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import Dashboard from "./pages/Dashboard";
import Vendors from "./pages/Vendors";
import Emails from "./pages/Emails";
import Sessions from "./pages/Sessions";
import Analytics from "./pages/Analytics";
import Config from "./pages/Config";
import CategoryManagement from "./pages/CategoryManagement";
import AIUsage from "./pages/AIUsage";

// ==========================================
// Main App Layout Structure
// ==========================================

const App: React.FC = () => {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();

  // Automatically close the mobile sidebar when the route changes
  useEffect(() => {
    setSidebarOpen(false);
  }, [location]);

  return (
    <div className="flex h-screen bg-gray-50 overflow-hidden font-poppins text-slate-900">
      {/* Font Injection */}
      <style>{`@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600;700&display=swap'); .font-poppins { font-family: 'Poppins', sans-serif; }`}</style>

      {/* Mobile Sidebar Overlay (Backdrop) */}
      <div
        className={cn(
          "fixed inset-0 z-40 bg-slate-900/60 backdrop-blur-sm transition-opacity duration-300 lg:hidden",
          sidebarOpen ? "opacity-100" : "opacity-0 pointer-events-none"
        )}
        onClick={() => setSidebarOpen(false)}
        aria-hidden="true"
      />

      {/* Sidebar Component */}
      <Sidebar sidebarOpen={sidebarOpen} setSidebarOpen={setSidebarOpen} />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden lg:ml-64 transition-all duration-300">
        <TopNav setSidebarOpen={setSidebarOpen} />

        <main className="flex-1 overflow-y-auto overflow-x-hidden bg-slate-50 p-4 md:p-6 lg:p-8 scroll-smooth">
          <div className="max-w-7xl mx-auto h-full">
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/sessions" element={<Sessions />} />
              <Route path="/vendors" element={<Vendors />} />
              <Route path="/emails" element={<Emails />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/usage" element={<AIUsage />} />
              <Route path="/categories" element={<CategoryManagement />} />
              <Route path="/config" element={<Config />} />
            </Routes>
          </div>
        </main>
      </div>
    </div>
  );
};

// ==========================================
// Sidebar Component
// ==========================================

interface SidebarProps {
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
}

const Sidebar: React.FC<SidebarProps> = ({ sidebarOpen, setSidebarOpen }) => {
  const location = useLocation();

  const navItems = [
    { path: "/", label: "Dashboard", icon: LayoutDashboard },
    { path: "/sessions", label: "Sessions", icon: Package },
    { path: "/vendors", label: "Vendors", icon: Users },
    { path: "/emails", label: "Emails", icon: Mail },
    { path: "/analytics", label: "Analytics", icon: BarChart3 },
    // These items have 'hideOnMobile: true' so they vanish on mobile screens
    {
      path: "/categories",
      label: "Categories",
      icon: Tags,
      hideOnMobile: true,
    },
    { path: "/usage", label: "AI Usage", icon: Zap, hideOnMobile: true },
    { path: "/config", label: "Config", icon: Settings, hideOnMobile: true },
  ];

  return (
    <aside
      className={cn(
        "fixed top-0 left-0 z-50 h-full w-72 lg:w-64 bg-white border-r border-slate-200 transform transition-transform duration-300 ease-in-out shadow-2xl lg:shadow-none flex flex-col font-poppins",
        sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
      )}
    >
      {/* Sidebar Header (Logo) */}
      <div className="h-16 flex items-center justify-between px-6 border-b border-slate-100 bg-white">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center shadow-md shadow-blue-500/30">
            <Mail className="w-5 h-5 text-white" />
          </div>
          <span className="text-lg font-bold text-slate-900 tracking-tight">
            FortunePro
          </span>
        </div>
        <button
          onClick={() => setSidebarOpen(false)}
          className="lg:hidden p-2 rounded-md text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Navigation Links */}
      <div className="flex-1 overflow-y-auto py-6 px-3 space-y-1">
        <p className="px-3 text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">
          Menu
        </p>
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = location.pathname === item.path;

          return (
            <Link
              key={item.path}
              to={item.path}
              className={cn(
                "group flex items-center justify-between px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-200",
                // Conditional hiding logic based on screen size
                item.hideOnMobile ? "hidden lg:flex" : "flex",
                isActive
                  ? "bg-blue-50 text-blue-700 shadow-sm ring-1 ring-blue-100"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              )}
            >
              <div className="flex items-center gap-3">
                <Icon
                  className={cn(
                    "w-5 h-5 transition-colors",
                    isActive
                      ? "text-blue-600"
                      : "text-slate-400 group-hover:text-slate-600"
                  )}
                />
                <span>{item.label}</span>
              </div>
              {isActive && (
                <div className="w-1.5 h-1.5 rounded-full bg-blue-600 shadow-[0_0_8px_rgba(37,99,235,0.5)]" />
              )}
            </Link>
          );
        })}
      </div>

      {/* Footer Area (No User Profile) */}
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

  const getPageTitle = () => {
    switch (location.pathname) {
      case "/":
        return "Dashboard";
      case "/sessions":
        return "Sessions";
      case "/vendors":
        return "Vendors";
      case "/emails":
        return "Emails";
      case "/analytics":
        return "Analytics";
      case "/usage":
        return "AI Usage & Credits";
      case "/categories":
        return "Categories";
      case "/config":
        return "Settings";
      default:
        return "Dashboard";
    }
  };

  return (
    <header className="sticky top-0 z-30 bg-white/80 backdrop-blur-md border-b border-slate-200 h-16 transition-all duration-200 font-poppins">
      <div className="flex items-center justify-between px-4 lg:px-8 h-full">
        {/* Left: Hamburger & Mobile Title */}
        <div className="flex items-center gap-3 lg:hidden">
          <button
            onClick={() => setSidebarOpen(true)}
            className="p-2 -ml-2 rounded-lg text-slate-600 hover:bg-slate-100 transition-colors active:scale-95"
            aria-label="Open sidebar"
          >
            <Menu className="w-6 h-6" />
          </button>
        </div>

        {/* Center/Left: Page Title */}
        <div className="flex-1 flex justify-center lg:justify-start">
          <h1 className="text-lg font-bold text-slate-900 lg:text-xl lg:ml-0">
            {getPageTitle()}
          </h1>
        </div>

        {/* Right: Actions */}
      </div>
    </header>
  );
};

// ==========================================
// Root Wrapper
// ==========================================

const WrappedApp = () => (
  <Router>
    <App />
  </Router>
);

export default WrappedApp;
