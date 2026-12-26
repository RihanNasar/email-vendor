import { lazy, Suspense, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { Toaster } from "sonner";
import { ApiError, session } from "@/api/client";
import { TooltipProvider } from "@/ui";
import { ErrorBoundary } from "./error-boundary";

const page = <T extends Record<string, unknown>>(load: () => Promise<T>, name: keyof T) =>
  lazy(async () => ({ default: (await load())[name] as React.ComponentType }));

// Vendors and customers open one light page; only the team needs the full app frame.
const Shell = lazy(async () => ({ default: (await import("./shell")).Shell }));
const SignIn = page(() => import("@/features/auth/sign-in"), "SignIn");
const Landing = page(() => import("@/features/website/landing"), "Landing");
const SignUp = page(() => import("@/features/auth/sign-up"), "SignUp");
const Welcome = page(() => import("@/features/auth/sign-up"), "Welcome");
const Forgot = page(() => import("@/features/auth/reset"), "Forgot");
const Reset = page(() => import("@/features/auth/reset"), "Reset");
const Desk = page(() => import("@/features/desk/desk"), "Desk");
const Inbox = page(() => import("@/features/inbox/inbox"), "Inbox");
const Approvals = page(() => import("@/features/approvals/approvals"), "Approvals");
const Agents = page(() => import("@/features/agents/agents"), "Agents");
const Quotes = page(() => import("@/features/quotes/quotes"), "Quotes");
const QuotePage = page(() => import("@/features/quotes/quote"), "QuotePage");
const Shipments = page(() => import("@/features/shipments/shipments"), "Shipments");
const ShipmentPage = page(() => import("@/features/shipments/shipment"), "ShipmentPage");
const Invoices = page(() => import("@/features/invoices/invoices"), "Invoices");
const CustomerInvoices = page(() => import("@/features/receivables/bills"), "CustomerInvoices");
const Vendors = page(() => import("@/features/vendors/vendors"), "Vendors");
const VendorPage = page(() => import("@/features/vendors/vendor"), "VendorPage");
const RatesPage = page(() => import("@/features/rates/sheet"), "RatesPage");
const Customers = page(() => import("@/features/customers/customers"), "Customers");
const CustomerPage = page(() => import("@/features/customers/customer"), "CustomerPage");
const Reports = page(() => import("@/features/reports/reports"), "Reports");
const Clients = page(() => import("@/features/clients/clients"), "Clients");
const SettingsPage = page(() => import("@/features/settings/settings"), "SettingsPage");
const MicrosoftReturn = page(() => import("@/features/settings/microsoft"), "MicrosoftReturn");
const RatePortal = page(() => import("@/features/portal/rate"), "RatePortal");
const HubPortal = page(() => import("@/features/portal/hub"), "HubPortal");
const QuotePortal = page(() => import("@/features/portal/quote"), "QuotePortal");
const InvoicePortal = page(() => import("@/features/portal/invoice"), "InvoicePortal");
const TrackPortal = page(() => import("@/features/portal/track"), "TrackPortal");

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      // A wrong link or a missing permission will not fix itself.
      retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
});

export const Loading = () => (
  <div className="grid h-full min-h-60 place-items-center text-muted" role="status" aria-label="Loading"><Loader2 className="size-5 animate-spin" /></div>
);

function RequireSession() {
  const location = useLocation();
  const qc = useQueryClient();
  const [signedIn, setSignedIn] = useState(() => Boolean(session.get()));
  useEffect(() => {
    const out = () => { qc.clear(); setSignedIn(false); };
    window.addEventListener("fp-signed-out", out);
    return () => window.removeEventListener("fp-signed-out", out);
  }, [qc]);
  if (!signedIn && location.pathname === "/") return <Suspense fallback={<div className="min-h-dvh" />}><Landing /></Suspense>;
  if (!signedIn) return <Navigate to="/sign-in" replace state={{ from: location.pathname + location.search }} />;
  return <Shell><ErrorBoundary key={/^\/(inbox|invoices)/.exec(location.pathname)?.[1] ?? location.pathname}><Suspense fallback={<Loading />}><Outlet /></Suspense></ErrorBoundary></Shell>;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <BrowserRouter>
          <ErrorBoundary>
            <Suspense fallback={<div className="h-dvh"><Loading /></div>}>
              <Routes>
                <Route path="/sign-in" element={<SignIn />} />
                <Route path="/sign-up" element={<SignUp />} />
                <Route path="/welcome" element={<Welcome />} />
                <Route path="/forgot" element={<Forgot />} />
                <Route path="/reset" element={<Reset />} />
                <Route path="/connect/microsoft" element={<MicrosoftReturn />} />
                <Route path="/p/rate/:token" element={<RatePortal />} />
                <Route path="/p/hub/:token" element={<HubPortal />} />
                <Route path="/p/quote/:token" element={<QuotePortal />} />
                <Route path="/p/invoice/:token" element={<InvoicePortal />} />
                <Route path="/p/track/:token" element={<TrackPortal />} />
                <Route element={<RequireSession />}>
                  <Route index element={<Desk />} />
                  <Route path="inbox/:id?" element={<Inbox />} />
                  <Route path="approvals" element={<Approvals />} />
                  <Route path="agents" element={<Agents />} />
                  <Route path="quotes" element={<Quotes />} />
                  <Route path="quotes/:id" element={<QuotePage />} />
                  <Route path="shipments" element={<Shipments />} />
                  <Route path="shipments/:id" element={<ShipmentPage />} />
                  <Route path="invoices/customers/:id?" element={<CustomerInvoices />} />
                  <Route path="invoices/:id?" element={<Invoices />} />
                  <Route path="vendors" element={<Vendors />} />
                  <Route path="vendors/:id" element={<VendorPage />} />
                  <Route path="rates/:id" element={<RatesPage />} />
                  <Route path="customers" element={<Customers />} />
                  <Route path="customers/:id" element={<CustomerPage />} />
                  <Route path="reports" element={<Reports />} />
                  <Route path="clients" element={<Clients />} />
                  <Route path="settings/:section?" element={<SettingsPage />} />
                  {/* v1 addresses people may have bookmarked */}
                  <Route path="emails" element={<Navigate to="/inbox" replace />} />
                  <Route path="sessions" element={<Navigate to="/shipments" replace />} />
                  <Route path="analytics" element={<Navigate to="/reports" replace />} />
                  <Route path="config" element={<Navigate to="/settings" replace />} />
                  <Route path="*" element={<Navigate to="/" replace />} />
                </Route>
              </Routes>
            </Suspense>
          </ErrorBoundary>
        </BrowserRouter>
        <Toaster position="bottom-center" mobileOffset={{ bottom: 140 }} toastOptions={{ classNames: {
          toast: "!rounded-md !border-line !bg-panel !text-ink !shadow-pop !font-sans",
          actionButton: "!rounded !bg-action !text-action-ink !font-medium",
          error: "!text-over",
        } }} />
      </TooltipProvider>
    </QueryClientProvider>
  );
}
