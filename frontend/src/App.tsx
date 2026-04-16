import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes, Link, useLocation, useNavigate } from "react-router-dom";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";

import Dashboard from "./pages/Dashboard";
import ShipmentList from "./pages/ShipmentList";
import ShipmentEntry from "./pages/ShipmentEntry";
import HealthPage from "./pages/HealthPage";
import NotFound from "./pages/NotFound";
import Login from "./pages/Login";
import Signup from "./pages/Signup";
import Profile from "./pages/Profile";
import AuthCallback from "./pages/AuthCallback";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import GuestRoute from "@/components/auth/GuestRoute";

import {
  LayoutDashboard,
  List,
  HeartPulse,
  PlusSquare,
  UserCircle,
  LogOut,
} from "lucide-react";

import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { Button } from "@/components/ui/button";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 30000,
    },
  },
});

function NavTabs() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { session, profile, signOut, loading } = useAuth();

  if (loading) return null;
  if (!session) return null;

  const tabs = [
    {
      to: "/",
      icon: <LayoutDashboard className="h-4 w-4" />,
      label: "Dashboard",
      show: true,
    },
    {
      to: "/shipments",
      icon: <List className="h-4 w-4" />,
      label: "Shipments",
      show: true,
    },
    {
      to: "/new-shipment",
      icon: <PlusSquare className="h-4 w-4" />,
      label: "New Shipment",
      show: (profile?.role || "").toLowerCase() === "admin",
    },
    {
      to: "/health",
      icon: <HeartPulse className="h-4 w-4" />,
      label: "Health",
      show: true,
    },
    {
      to: "/profile",
      icon: <UserCircle className="h-4 w-4" />,
      label: "Profile",
      show: true,
    },
  ];

  const handleLogout = async () => {
    await signOut();
    navigate("/login", { replace: true });
  };

  return (
    <nav className="flex items-center justify-between gap-3 px-6 py-2 bg-card border-b border-border">
      <div className="flex items-center gap-1">
        {tabs
          .filter((tab) => tab.show)
          .map((tab) => (
            <Link
              key={tab.to}
              to={tab.to}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                pathname === tab.to
                  ? "bg-primary/15 text-primary"
                  : "text-muted-foreground hover:text-foreground hover:bg-accent"
              }`}
            >
              {tab.icon}
              {tab.label}
            </Link>
          ))}
      </div>

      <div className="flex items-center gap-3">
        <span className="text-xs text-muted-foreground">
          {profile?.email || session.user.email} · {profile?.role || "general_user"}
        </span>
        <Button variant="outline" size="sm" onClick={handleLogout}>
          <LogOut className="h-4 w-4 mr-1" />
          Logout
        </Button>
      </div>
    </nav>
  );
}

function AppRoutes() {
  return (
    <>
      <NavTabs />
      <div className="flex-1" style={{ height: "calc(100vh - 48px)" }}>
        <Routes>
          <Route
            path="/login"
            element={
              <GuestRoute>
                <Login />
              </GuestRoute>
            }
          />

          <Route
            path="/signup"
            element={
              <GuestRoute>
                <Signup />
              </GuestRoute>
            }
          />

          <Route path="/auth/callback" element={<AuthCallback />} />

          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Dashboard />
              </ProtectedRoute>
            }
          />

          <Route
            path="/shipments"
            element={
              <ProtectedRoute>
                <ShipmentList />
              </ProtectedRoute>
            }
          />

          <Route
            path="/new-shipment"
            element={
              <ProtectedRoute requireAdmin>
                <ShipmentEntry />
              </ProtectedRoute>
            }
          />

          <Route
            path="/health"
            element={
              <ProtectedRoute>
                <HealthPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/profile"
            element={
              <ProtectedRoute>
                <Profile />
              </ProtectedRoute>
            }
          />

          <Route path="*" element={<NotFound />} />
        </Routes>
      </div>
    </>
  );
}

const App = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <AuthProvider>
          <Toaster />
          <Sonner />
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </TooltipProvider>
    </QueryClientProvider>
  );
};

export default App;