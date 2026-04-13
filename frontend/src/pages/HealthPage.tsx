import { useQuery } from "@tanstack/react-query";
import { fetchHealth, fetchShipments } from "@/lib/api";
import TopBar from "@/components/TopBar";
import { Badge } from "@/components/ui/badge";
import { CheckCircle, XCircle, Database, Cpu, HardDrive, Server } from "lucide-react";

function StatusRow({ icon, label, ok }: { icon: React.ReactNode; label: string; ok: boolean }) {
  return (
    <div className="flex items-center justify-between bg-secondary rounded-lg px-4 py-3">
      <div className="flex items-center gap-3">
        <span className="text-muted-foreground">{icon}</span>
        <span className="text-sm font-medium text-foreground">{label}</span>
      </div>
      {ok ? (
        <Badge className="bg-success/15 text-success border-success/30"><CheckCircle className="h-3 w-3 mr-1" /> Online</Badge>
      ) : (
        <Badge variant="destructive"><XCircle className="h-3 w-3 mr-1" /> Offline</Badge>
      )}
    </div>
  );
}

export default function HealthPage() {
  const { data: health, isLoading } = useQuery({ queryKey: ["health"], queryFn: fetchHealth, refetchInterval: 10000 });
  const { data: shipments } = useQuery({ queryKey: ["shipments"], queryFn: fetchShipments });

  return (
    <div className="flex flex-col h-screen bg-background">
      <TopBar />
      <div className="flex-1 overflow-auto p-6">
        <div className="max-w-lg mx-auto space-y-4">
          <h2 className="text-xl font-bold text-foreground">System Health</h2>
          {isLoading ? (
            <p className="text-muted-foreground text-sm">Checking…</p>
          ) : health ? (
            <div className="space-y-2">
              <StatusRow icon={<Server className="h-4 w-4" />} label="API Server" ok={health.status === "ok"} />
              <StatusRow icon={<Cpu className="h-4 w-4" />} label="ML Model" ok={health.ml_model_loaded} />
              <StatusRow icon={<HardDrive className="h-4 w-4" />} label="Cache" ok={health.cache_connected} />
              <StatusRow icon={<Database className="h-4 w-4" />} label="Database" ok={health.db_connected} />
            </div>
          ) : (
            <p className="text-destructive text-sm">Backend unreachable</p>
          )}
          {shipments && (
            <div className="bg-secondary rounded-lg px-4 py-3 text-sm">
              <span className="text-muted-foreground">Total shipments: </span>
              <span className="font-semibold text-foreground">{shipments.count}</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
