import { useNavigate } from "react-router-dom";
import { useAuth } from "@/hooks/useAuth";
import { Button } from "@/components/ui/button";

export default function Profile() {
  const navigate = useNavigate();
  const { session, profile, signOut } = useAuth();

  const handleLogout = async () => {
    await signOut();
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen bg-background px-6 py-8">
      <div className="mx-auto max-w-2xl rounded-xl border border-border bg-card p-6 shadow-sm">
        <h1 className="text-2xl font-semibold text-foreground">My Profile</h1>

        <div className="mt-6 space-y-3 text-sm">
          <div>
            <span className="text-muted-foreground">Email: </span>
            <span className="text-foreground">{profile?.email || session?.user?.email || "—"}</span>
          </div>
          <div>
            <span className="text-muted-foreground">Role: </span>
            <span className="text-foreground">{profile?.role || "general_user"}</span>
          </div>
          <div>
            <span className="text-muted-foreground">Full name: </span>
            <span className="text-foreground">{profile?.full_name || "—"}</span>
          </div>
          <div>
            <span className="text-muted-foreground">User ID: </span>
            <span className="text-foreground break-all">{profile?.id || session?.user?.id || "—"}</span>
          </div>
        </div>

        <div className="mt-6">
          <Button variant="outline" onClick={handleLogout}>
            Logout
          </Button>
        </div>
      </div>
    </div>
  );
}