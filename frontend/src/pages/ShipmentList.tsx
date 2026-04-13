import { useQuery } from "@tanstack/react-query";
import { fetchShipments } from "@/lib/api";
import { useNavigate } from "react-router-dom";
import type { Shipment } from "@/types/shipment";
import { useState, useMemo } from "react";
import TopBar from "@/components/TopBar";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import ErrorBanner from "@/components/ErrorBanner";
import { Search, ArrowRight, Loader2 } from "lucide-react";

const MODE_LABELS = ["all", "sea", "road", "air"] as const;

export default function ShipmentList() {
  const navigate = useNavigate();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["shipments"], queryFn: fetchShipments });
  const [search, setSearch] = useState("");
  const [modeFilter, setModeFilter] = useState<string>("all");

  const filtered = useMemo(() => {
    const list = data?.shipments ?? [];
    return list.filter((s) => {
      const matchMode = modeFilter === "all" || s.transport_mode === modeFilter;
      const term = search.toLowerCase();
      const matchSearch = s.shipment_id.toLowerCase().includes(term) ||
        (s.cargo_type?.toLowerCase().includes(term) ?? false) ||
        (s.carrier_name?.toLowerCase().includes(term) ?? false);
      return matchMode && matchSearch;
    });
  }, [data, search, modeFilter]);

  const handleAssess = (s: Shipment) => {
    navigate(`/?shipment=${s.shipment_id}`);
  };

  const formatValue = (v: number | null) => v != null ? `$${v.toLocaleString()}` : "—";

  return (
    <div className="flex flex-col h-screen bg-background">
      <TopBar />
      <div className="flex-1 overflow-auto p-6">
        <div className="max-w-6xl mx-auto space-y-4">
          <h2 className="text-xl font-bold text-foreground">Shipment Risk Agent • Shipment Operations</h2>

          <div className="flex items-center gap-3">
            <div className="relative flex-1 max-w-sm">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input placeholder="Search…" value={search} onChange={(e) => setSearch(e.target.value)} className="pl-8 bg-secondary" />
            </div>
            {MODE_LABELS.map((m) => (
              <Button key={m} size="sm" variant={modeFilter === m ? "default" : "outline"} className="capitalize text-xs" onClick={() => setModeFilter(m)}>
                {m}
              </Button>
            ))}
          </div>

          {isLoading ? (
            <div className="flex justify-center py-12"><Loader2 className="h-8 w-8 animate-spin text-primary" /></div>
          ) : error ? (
            <ErrorBanner error={error} onRetry={() => refetch()} />
          ) : (
            <div className="rounded-lg border border-border overflow-hidden">
              <Table>
                <TableHeader>
                  <TableRow className="bg-secondary/50">
                    <TableHead>Shipment ID</TableHead>
                    <TableHead>Mode</TableHead>
                    <TableHead>Origin</TableHead>
                    <TableHead>Destination</TableHead>
                    <TableHead>Cargo</TableHead>
                    <TableHead>Carrier</TableHead>
                    <TableHead className="text-right">Value</TableHead>
                    <TableHead></TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filtered.map((s) => (
                    <TableRow key={s.shipment_id} className="hover:bg-accent/50 cursor-pointer" onClick={() => handleAssess(s)}>
                      <TableCell className="font-mono font-semibold">{s.shipment_id}</TableCell>
                      <TableCell><Badge variant="outline" className="capitalize text-[10px]">{s.transport_mode}</Badge></TableCell>
                      <TableCell className="text-sm">{s.origin_port || "—"}</TableCell>
                      <TableCell className="text-sm">{s.destination_port || s.destination_airport || "—"}</TableCell>
                      <TableCell className="text-sm">{s.cargo_type || "—"}</TableCell>
                      <TableCell className="text-sm truncate max-w-[180px]">{s.carrier_name || s.airline || "—"}</TableCell>
                      <TableCell className="text-right text-sm font-mono">{formatValue(s.cargo_value_usd)}</TableCell>
                      <TableCell>
                        <Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); handleAssess(s); }}>
                          <ArrowRight className="h-4 w-4" />
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                  {filtered.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={8} className="text-center text-muted-foreground py-8">No shipments found</TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
