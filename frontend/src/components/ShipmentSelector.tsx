import { useEffect, useMemo, useState } from "react";
import type { Shipment } from "@/types/shipment";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Loader2, Search, Send } from "lucide-react";

interface Props {
  shipments: Shipment[];
  selected: Shipment | null;
  onSelect: (shipment: Shipment) => void;
  onAssess: (query: string) => void;
  isAssessing?: boolean;
}

const MODE_LABELS = ["all", "sea", "road", "air"];

function buildQuery(s: Shipment) {
  if (s.transport_mode === "road") return `Assess road shipment #${s.shipment_id}`;
  if (s.transport_mode === "air") return `Assess air shipment #${s.shipment_id}`;
  return `Assess risk for shipment #${s.shipment_id}`;
}

export default function ShipmentSelector({
  shipments,
  selected,
  onSelect,
  onAssess,
  isAssessing,
}: Props) {
  const [search, setSearch] = useState("");
  const [modeFilter, setModeFilter] = useState<string>("all");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (selected) setQuery(buildQuery(selected));
  }, [selected]);

  const filtered = useMemo(() => {
    return shipments.filter((s) => {
      const matchMode = modeFilter === "all" || s.transport_mode === modeFilter;
      const searchLower = search.toLowerCase();
      const matchSearch = [
        s.shipment_id,
        s.cargo_type,
        s.carrier_name,
        s.airline,
        s.origin_port,
        s.destination_port,
        s.destination_airport,
      ]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(searchLower));
      return matchMode && (!search || matchSearch);
    });
  }, [shipments, search, modeFilter]);

  const handleSelect = (s: Shipment) => {
    onSelect(s);
    setQuery(buildQuery(s));
  };

  const handleSubmit = () => {
    if (!selected || isAssessing || !query.trim()) return;
    onAssess(query);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.ctrlKey && e.key === "Enter") handleSubmit();
  };

  return (
    <div className="flex h-full flex-col gap-3 p-4 overflow-hidden">
      <div className="relative">
        <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Search shipment, carrier, cargo…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="pl-8 bg-secondary border-border"
        />
      </div>

      <div className="flex gap-1.5 flex-wrap">
        {MODE_LABELS.map((m) => (
          <Button
            key={m}
            size="sm"
            variant={modeFilter === m ? "default" : "outline"}
            className="text-xs capitalize"
            onClick={() => setModeFilter(m)}
          >
            {m}
          </Button>
        ))}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto space-y-1 pr-1">
        {filtered.map((s) => (
          <button
            key={s.shipment_id}
            onClick={() => handleSelect(s)}
            className={`w-full text-left px-3 py-2 rounded-md text-sm transition-colors ${
              selected?.shipment_id === s.shipment_id
                ? "bg-primary/20 border border-primary/40"
                : "hover:bg-accent border border-transparent"
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="font-mono font-semibold text-foreground">{s.shipment_id}</span>
              <Badge variant="outline" className="text-[10px] capitalize">
                {s.transport_mode}
              </Badge>
            </div>
            <div className="text-xs text-muted-foreground mt-0.5 truncate">
              {s.cargo_type} · {s.carrier_name || s.airline || "—"}
            </div>
            <div className="text-[11px] text-muted-foreground mt-1 truncate">
              {(s.origin_port || s.origin_airport || "—")} → {(s.destination_port || s.destination_airport || "—")}
            </div>
          </button>
        ))}
        {filtered.length === 0 && (
          <p className="text-xs text-muted-foreground text-center py-4">No shipments found</p>
        )}
      </div>

      {selected ? (
        <div className="border-t border-border pt-3 space-y-3">
          <div className="flex flex-wrap gap-1.5">
            <Badge variant="secondary">{selected.shipment_id}</Badge>
            <Badge variant="outline" className="capitalize">
              {selected.transport_mode}
            </Badge>
            {selected.cargo_type ? <Badge variant="outline">{selected.cargo_type}</Badge> : null}
          </div>

          <Textarea
            placeholder="Enter assessment query…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={2}
            className="bg-secondary border-border text-sm"
          />

          <Button
            onClick={handleSubmit}
            disabled={!selected || isAssessing || !query.trim()}
            className="w-full"
          >
            {isAssessing ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Assessing…
              </>
            ) : (
              <>
                <Send className="mr-2 h-4 w-4" />
                Assess Risk
              </>
            )}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
