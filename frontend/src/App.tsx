import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes, Link, useLocation } from "react-router-dom";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import Dashboard from "./pages/Dashboard";
import ShipmentList from "./pages/ShipmentList";
import ShipmentEntry from "./pages/ShipmentEntry";
import HealthPage from "./pages/HealthPage";
import NotFound from "./pages/NotFound";
import { LayoutDashboard, List, HeartPulse, PlusSquare } from "lucide-react";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 30000 } },
});

function NavTabs() {
  const { pathname } = useLocation();
  const tabs = [
    { to: "/", icon: <LayoutDashboard className="h-4 w-4" />, label: "Dashboard" },
    { to: "/shipments", icon: <List className="h-4 w-4" />, label: "Shipments" },
    { to: "/new-shipment", icon: <PlusSquare className="h-4 w-4" />, label: "New Shipment" },
    { to: "/health", icon: <HeartPulse className="h-4 w-4" />, label: "Health" },
  ];
  return (
    <nav className="flex items-center gap-1 px-6 py-1.5 bg-card border-b border-border">
      {tabs.map((t) => (
        <Link
          key={t.to}
          to={t.to}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
            pathname === t.to ? "bg-primary/15 text-primary" : "text-muted-foreground hover:text-foreground hover:bg-accent"
          }`}
        >
          {t.icon} {t.label}
        </Link>
      ))}
    </nav>
  );
}

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <BrowserRouter>
        <NavTabs />
        <div className="flex-1" style={{ height: "calc(100vh - 40px)" }}>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/shipments" element={<ShipmentList />} />
            <Route path="/new-shipment" element={<ShipmentEntry />} />
            <Route path="/health" element={<HealthPage />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </div>
      </BrowserRouter>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
