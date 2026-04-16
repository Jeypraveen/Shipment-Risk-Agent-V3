import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { supabase } from "@/lib/supabase";
import { useAuth } from "@/hooks/useAuth";

export default function AuthCallback() {
  const navigate = useNavigate();
  const { refreshProfile } = useAuth();
  const [error, setError] = useState("");

  useEffect(() => {
    const run = async () => {
      try {
        // Important for OAuth redirect flows
        const { data, error } = await supabase.auth.exchangeCodeForSession(
          window.location.href
        );

        if (error) {
          setError(error.message);
          return;
        }

        // In some cases session is already available, this still keeps things synced
        if (data.session || (await supabase.auth.getSession()).data.session) {
          await refreshProfile();
          navigate("/", { replace: true });
          return;
        }

        setError("No active session found after Google login.");
      } catch (err) {
        setError(err instanceof Error ? err.message : "OAuth callback failed.");
      }
    };

    run();
  }, [navigate, refreshProfile]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-background px-4">
      <div className="w-full max-w-md rounded-xl border border-border bg-card p-6 shadow-sm text-center">
        {error ? (
          <>
            <h1 className="text-xl font-semibold text-destructive">Login failed</h1>
            <p className="mt-2 text-sm text-muted-foreground">{error}</p>
          </>
        ) : (
          <>
            <h1 className="text-xl font-semibold text-foreground">Signing you in…</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Completing Google login and loading your session.
            </p>
          </>
        )}
      </div>
    </div>
  );
}