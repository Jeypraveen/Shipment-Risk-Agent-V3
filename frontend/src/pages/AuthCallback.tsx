import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";

export default function AuthCallback() {
  const [error, setError] = useState("");

  useEffect(() => {
    const finishLogin = async () => {
      try {
        const params = new URLSearchParams(window.location.search);
        const code = params.get("code");

        if (code) {
          const { error } = await supabase.auth.exchangeCodeForSession(code);
          if (error) {
            setError(error.message);
            return;
          }
        }

        // Double-check session exists
        const {
          data: { session },
        } = await supabase.auth.getSession();

        if (!session) {
          setError("Google login completed, but no active session was found.");
          return;
        }

        // Full reload makes sure AuthProvider/NavTabs pick up the session cleanly
        window.location.replace("/");
      } catch (err) {
        setError(err instanceof Error ? err.message : "OAuth callback failed.");
      }
    };

    finishLogin();
  }, []);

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