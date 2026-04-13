import { useQuery } from "@tanstack/react-query";
import { fetchHealth } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { RefreshCw, Activity, Ship } from "lucide-react";

interface TopBarProps {
  onNewAssessment?: () => void;
}

export default function TopBar({ onNewAssessment }: TopBarProps) {
  const { data: health, isLoading, isError, refetch } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30000,
  });

  return (
    <header className="flex items-center justify-between px-6 py-3 border-b border-border bg-card">
      <div className="flex items-center gap-3">
        <Ship className="h-6 w-6 text-primary" />
        <h1 className="text-lg font-bold text-foreground">Shipment Risk Agent</h1>
      </div>
      <div className="flex items-center gap-3">
        {isLoading ? (
          <Badge variant="outline" className="animate-pulse">Connecting…</Badge>
        ) : isError ? (
          <Badge variant="destructive">Backend Offline</Badge>
        ) : (
          <>
            <StatusDot ok={health?.status === "ok"} label="API" />
            <StatusDot ok={!!health?.ml_model_loaded} label="ML" />
            <StatusDot ok={!!health?.cache_connected} label="Cache" />
            <StatusDot ok={!!health?.db_connected} label="DB" />
          </>
        )}
        <Button variant="ghost" size="icon" onClick={() => refetch()} className="text-muted-foreground hover:text-foreground">
          <RefreshCw className="h-4 w-4" />
        </Button>
        {onNewAssessment && (
          <Button size="sm" onClick={onNewAssessment}>
            <Activity className="h-4 w-4 mr-1" /> New Assessment
          </Button>
        )}
      </div>
    </header>
  );
}

function StatusDot({ ok, label }: { ok: boolean; label: string }) {
  return (
    <div className="flex items-center gap-1.5 text-xs">
      <span className={`inline-block h-2 w-2 rounded-full ${ok ? "bg-success" : "bg-destructive"}`} />
      <span className="text-muted-foreground">{label}</span>
    </div>
  );
}
