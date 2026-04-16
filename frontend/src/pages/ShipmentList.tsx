import { useQuery } from "@tanstack/react-query";
import { fetchShipments } from "@/lib/api";
import { useNavigate } from "react-router-dom";
import type { Shipment } from "@/types/shipment";
import { useState, useMemo } from "react";
import TopBar from "@/components/TopBar";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import ErrorBanner from "@/components/ErrorBanner";
import { Search, ArrowRight, Loader2 } from "lucide-react";

const MODE_LABELS = ["all", "sea", "road", "air"] as const;

export default function ShipmentList() {
  const navigate = useNavigate();
  const {
    data,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["shipments"],
    queryFn: fetchShipments,
  });

  const [search, setSearch] = useState("");
  const [modeFilter, setModeFilter] = useState<string>("all");

  const filtered = useMemo(() => {
    const list = data?.shipments ?? [];
    return list.filter((s) => {
      const matchMode = modeFilter === "all" || s.transport_mode === modeFilter;
      const term = search.toLowerCase();

      const matchSearch =
        s.shipment_id.toLowerCase().includes(term) ||
        (s.cargo_type?.toLowerCase().includes(term) ?? false) ||
        (s.carrier_name?.toLowerCase().includes(term) ?? false) ||
        (s.origin_port?.toLowerCase().includes(term) ?? false) ||
        (s.destination_port?.toLowerCase().includes(term) ?? false) ||
        (s.origin_airport?.toLowerCase().includes(term) ?? false) ||
        (s.destination_airport?.toLowerCase().includes(term) ?? false);

      return matchMode && matchSearch;
    });
  }, [data, search, modeFilter]);

  const handleOpenInDashboard = (s: Shipment) => {
    navigate(`/?shipment=${encodeURIComponent(s.shipment_id)}`);
  };

  const renderOrigin = (s: Shipment) => s.origin_port || s.origin_airport || "—";
  const renderDestination = (s: Shipment) =>
    s.destination_port || s.destination_airport || "—";

  return (
    <div className="flex flex-col h-screen bg-background">
      <TopBar />

      <div className="flex-1 overflow-auto p-6">
        <div className="max-w-7xl mx-auto space-y-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <h2 className="text-xl font-bold text-foreground">Shipments</h2>
              <p className="text-sm text-muted-foreground">
                Click any shipment to open it in the dashboard and assess risk.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {MODE_LABELS.map((m) => (
                <Button
                  key={m}
                  size="sm"
                  variant={modeFilter === m ? "default" : "outline"}
                  className="capitalize text-xs"
                  onClick={() => setModeFilter(m)}
                >
                  {m}
                </Button>
              ))}
            </div>
          </div>

          <div className="relative max-w-md">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search shipment, cargo, carrier, route..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-8 bg-secondary"
            />
          </div>

          {isLoading ? (
            <div className="flex justify-center py-12">
              <Loader2 className="h-8 w-8 animate-spin text-primary" />
            </div>
          ) : error ? (
            <ErrorBanner error={error} onRetry={() => refetch()} />
          ) : (
            <div className="rounded-lg border border-border overflow-hidden bg-card">
              <div className="max-h-[72vh] overflow-auto">
                <Table>
                  <TableHeader className="sticky top-0 z-10 bg-secondary/95 backdrop-blur">
                    <TableRow>
                      <TableHead>Shipment ID</TableHead>
                      <TableHead>Mode</TableHead>
                      <TableHead>Origin</TableHead>
                      <TableHead>Destination</TableHead>
                      <TableHead>Cargo</TableHead>
                      <TableHead>Carrier</TableHead>
                      <TableHead>Transit Days</TableHead>
                      <TableHead className="text-right">Action</TableHead>
                    </TableRow>
                  </TableHeader>

                  <TableBody>
                    {filtered.map((s) => (
                      <TableRow
                        key={s.shipment_id}
                        className="hover:bg-accent/50 cursor-pointer"
                        onClick={() => handleOpenInDashboard(s)}
                      >
                        <TableCell className="font-mono font-semibold">
                          {s.shipment_id}
                        </TableCell>
                        <TableCell>
                          <Badge variant="outline" className="capitalize text-[10px]">
                            {s.transport_mode}
                          </Badge>
                        </TableCell>
                        <TableCell>{renderOrigin(s)}</TableCell>
                        <TableCell>{renderDestination(s)}</TableCell>
                        <TableCell>{s.cargo_type || "—"}</TableCell>
                        <TableCell>{s.carrier_name || "—"}</TableCell>
                        <TableCell>{s.historical_avg_transit_days ?? "—"}</TableCell>
                        <TableCell className="text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleOpenInDashboard(s);
                            }}
                          >
                            Open
                            <ArrowRight className="ml-1 h-4 w-4" />
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}

                    {filtered.length === 0 ? (
                      <TableRow>
                        <TableCell
                          colSpan={8}
                          className="py-10 text-center text-sm text-muted-foreground"
                        >
                          No shipments matched your search.
                        </TableCell>
                      </TableRow>
                    ) : null}
                  </TableBody>
                </Table>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}