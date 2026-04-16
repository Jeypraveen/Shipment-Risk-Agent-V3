import { useMemo, useState, type ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createShipment } from "@/lib/api";
import type { CreateShipmentRequest } from "@/types/shipment";
import TopBar from "@/components/TopBar";
import { useAuth } from "@/hooks/useAuth";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { toast } from "sonner";
import { Loader2, Plane, Ship, Truck } from "lucide-react";

const cargoOptions = ["general", "bulk", "electronics", "pharmaceuticals", "perishables", "hazmat", "auto_parts", "seafood"];

type Mode = "sea" | "road" | "air";

type FormState = CreateShipmentRequest;

const baseState: FormState = {
  shipment_id: "",
  transport_mode: "sea",
  cargo_type: "general",
  cargo_value_usd: 0,
  temp_controlled: false,
  carrier_name: "",
  hazmat_class: "",
  origin_port: "",
  origin_lat: undefined,
  origin_lon: undefined,
  destination_port: "",
  destination_lat: undefined,
  destination_lon: undefined,
  carrier_reliability_index: 0.75,
  historical_avg_transit_days: 0,
  route_delay_p95: 0,
  estimated_arrival: "",
};

function parseNumber(value: string): number | undefined {
  if (value === "" || value == null) return undefined;
  const n = Number(value);
  return Number.isFinite(n) ? n : undefined;
}

function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <Card className="border-border/80 bg-card/80 backdrop-blur">
      <CardHeader className="pb-4">
        <CardTitle className="text-base">{title}</CardTitle>
        {description ? <CardDescription>{description}</CardDescription> : null}
      </CardHeader>
      <CardContent className="space-y-4">{children}</CardContent>
    </Card>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-2">
      <Label>{label}</Label>
      {children}
    </div>
  );
}

export default function ShipmentEntry() {
  const queryClient = useQueryClient();
  const { profile, loading } = useAuth();
  const [form, setForm] = useState<FormState>(baseState);

  const modeMeta = useMemo(() => ({
    sea: { icon: <Ship className="h-4 w-4" />, label: "Sea" },
    road: { icon: <Truck className="h-4 w-4" />, label: "Road" },
    air: { icon: <Plane className="h-4 w-4" />, label: "Air" },
  }), []);

  if (loading) {
    return <div className="p-6 text-sm text-muted-foreground">Checking access…</div>;
  }

  if ((profile?.role || "").toLowerCase() !== "admin") {
    return <Navigate to="/" replace />;
  }

  const mutation = useMutation({
    mutationFn: createShipment,
    onSuccess: async (data) => {
      toast.success(data.message || "Shipment saved successfully.");
      await queryClient.invalidateQueries({ queryKey: ["shipments"] });
      setForm((prev) => ({ ...baseState, transport_mode: prev.transport_mode }));
    },
    onError: (error: any) => {
      toast.error(error?.message || "Unable to save shipment.");
    },
  });

  const setField = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((prev) => ({ ...prev, [key]: value }));
  const mode = form.transport_mode as Mode;

  const handleSubmit = () => {
    if (!form.shipment_id.trim()) {
      toast.error("Shipment ID is required.");
      return;
    }
    if (form.origin_lat == null || form.origin_lon == null || form.destination_lat == null || form.destination_lon == null) {
      toast.error("Origin and destination coordinates are required.");
      return;
    }
    mutation.mutate({
      ...form,
      shipment_id: form.shipment_id.trim(),
      carrier_name: form.carrier_name || null,
      hazmat_class: form.hazmat_class || null,
      origin_port: form.origin_port || null,
      destination_port: form.destination_port || null,
      estimated_arrival: form.estimated_arrival || null,
      vessel_imo: form.vessel_imo || null,
      vessel_mmsi: form.vessel_mmsi || null,
      vessel_name: form.vessel_name || null,
      device_id: form.device_id || null,
      flight_number: form.flight_number || null,
      airline: form.airline || null,
      origin_airport: form.origin_airport || null,
      destination_airport: form.destination_airport || null,
    });
  };

  return (
    <div className="min-h-screen bg-background">
      <TopBar />
      <div className="mx-auto max-w-7xl px-6 py-8 space-y-6">
        <div className="rounded-2xl border border-border/70 bg-gradient-to-br from-card via-card to-card/60 p-6 shadow-sm">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div>
              <Badge variant="outline" className="mb-3 border-primary/30 bg-primary/10 text-primary">Shipment Risk Agent</Badge>
              <h2 className="text-3xl font-semibold tracking-tight">Create multimodal shipment records</h2>
              <p className="mt-2 max-w-3xl text-sm text-muted-foreground">
                Add sea, road, or air shipments with mode-specific fields, then run assessments from the dashboard without changing your scoring backend.
              </p>
            </div>
            <div className="rounded-xl border border-border/70 bg-secondary/40 px-4 py-3 text-sm text-muted-foreground">
              <div className="font-medium text-foreground">Data entry workflow</div>
              <div>Supabase-backed records • Dynamic field sections • Ready for dashboard assessment</div>
            </div>
          </div>
        </div>

        <div className="grid gap-6 xl:grid-cols-[1.4fr_0.8fr]">
          <div className="space-y-6">
            <Section title="Transport mode" description="Choose the shipment mode to unlock the relevant operational fields.">
              <Tabs value={mode} onValueChange={(value) => setField("transport_mode", value as Mode)}>
                <TabsList className="grid w-full grid-cols-3">
                  {(Object.keys(modeMeta) as Mode[]).map((item) => (
                    <TabsTrigger key={item} value={item} className="gap-2">{modeMeta[item].icon}{modeMeta[item].label}</TabsTrigger>
                  ))}
                </TabsList>
              </Tabs>
            </Section>

            <Section title="Core shipment profile" description="These fields are shared across sea, road, and air records.">
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                <Field label="Shipment ID"><Input value={form.shipment_id} onChange={(e) => setField("shipment_id", e.target.value)} placeholder="SEA101" /></Field>
                <Field label="Cargo type">
                  <Select value={form.cargo_type} onValueChange={(value) => setField("cargo_type", value)}>
                    <SelectTrigger><SelectValue placeholder="Select cargo type" /></SelectTrigger>
                    <SelectContent>{cargoOptions.map((opt) => <SelectItem key={opt} value={opt}>{opt}</SelectItem>)}</SelectContent>
                  </Select>
                </Field>
                <Field label="Cargo value (USD)"><Input type="number" value={form.cargo_value_usd ?? ""} onChange={(e) => setField("cargo_value_usd", Number(e.target.value || 0))} /></Field>
                <Field label="Carrier / operator"><Input value={form.carrier_name ?? ""} onChange={(e) => setField("carrier_name", e.target.value)} placeholder="Carrier name" /></Field>
                <Field label="Historical avg transit days"><Input type="number" step="0.1" value={form.historical_avg_transit_days ?? ""} onChange={(e) => setField("historical_avg_transit_days", parseNumber(e.target.value))} /></Field>
                <Field label="Route delay P95"><Input type="number" step="0.1" value={form.route_delay_p95 ?? ""} onChange={(e) => setField("route_delay_p95", parseNumber(e.target.value))} /></Field>
                <Field label="Carrier reliability index"><Input type="number" step="0.01" min="0" max="1" value={form.carrier_reliability_index ?? ""} onChange={(e) => setField("carrier_reliability_index", parseNumber(e.target.value))} /></Field>
                <Field label="Hazmat class"><Input value={form.hazmat_class ?? ""} onChange={(e) => setField("hazmat_class", e.target.value)} placeholder="Optional" /></Field>
                <Field label="Estimated arrival"><Input type="datetime-local" value={form.estimated_arrival ?? ""} onChange={(e) => setField("estimated_arrival", e.target.value)} /></Field>
              </div>
              <div className="flex items-center justify-between rounded-xl border border-border/70 bg-secondary/30 p-4">
                <div>
                  <div className="font-medium text-foreground">Temperature controlled cargo</div>
                  <div className="text-sm text-muted-foreground">Turn this on for pharmaceuticals, perishables, or other sensitive freight.</div>
                </div>
                <Switch checked={form.temp_controlled} onCheckedChange={(checked) => setField("temp_controlled", checked)} />
              </div>
            </Section>

            <Section title="Location and route" description="Use accurate origin and destination coordinates so the platform can compute route-aware risk.">
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                <Field label="Origin port / hub"><Input value={form.origin_port ?? ""} onChange={(e) => setField("origin_port", e.target.value)} placeholder={mode === "air" ? "Airport city / hub" : "Origin port / hub"} /></Field>
                <Field label="Origin latitude"><Input type="number" step="0.0001" value={form.origin_lat ?? ""} onChange={(e) => setField("origin_lat", parseNumber(e.target.value))} /></Field>
                <Field label="Origin longitude"><Input type="number" step="0.0001" value={form.origin_lon ?? ""} onChange={(e) => setField("origin_lon", parseNumber(e.target.value))} /></Field>
                <Field label="Destination port / hub"><Input value={form.destination_port ?? ""} onChange={(e) => setField("destination_port", e.target.value)} placeholder={mode === "air" ? "Airport city / hub" : "Destination port / hub"} /></Field>
                <Field label="Destination latitude"><Input type="number" step="0.0001" value={form.destination_lat ?? ""} onChange={(e) => setField("destination_lat", parseNumber(e.target.value))} /></Field>
                <Field label="Destination longitude"><Input type="number" step="0.0001" value={form.destination_lon ?? ""} onChange={(e) => setField("destination_lon", parseNumber(e.target.value))} /></Field>
              </div>
            </Section>

            {mode === "sea" && (
              <Section title="Sea shipment details" description="Populate vessel identifiers and optional in-water position snapshots.">
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                  <Field label="Vessel IMO"><Input value={form.vessel_imo ?? ""} onChange={(e) => setField("vessel_imo", e.target.value)} /></Field>
                  <Field label="Vessel MMSI"><Input value={form.vessel_mmsi ?? ""} onChange={(e) => setField("vessel_mmsi", e.target.value)} /></Field>
                  <Field label="Vessel name"><Input value={form.vessel_name ?? ""} onChange={(e) => setField("vessel_name", e.target.value)} /></Field>
                  <Field label="Vessel size (TEU)"><Input type="number" value={form.vessel_size_teu ?? ""} onChange={(e) => setField("vessel_size_teu", parseNumber(e.target.value))} /></Field>
                  <Field label="Current latitude"><Input type="number" step="0.0001" value={form.vessel_current_lat ?? ""} onChange={(e) => setField("vessel_current_lat", parseNumber(e.target.value))} /></Field>
                  <Field label="Current longitude"><Input type="number" step="0.0001" value={form.vessel_current_lon ?? ""} onChange={(e) => setField("vessel_current_lon", parseNumber(e.target.value))} /></Field>
                </div>
              </Section>
            )}

            {mode === "road" && (
              <Section title="Road shipment details" description="Use live GPS or latest known truck position fields for route-aware congestion scoring.">
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                  <Field label="Device ID"><Input value={form.device_id ?? ""} onChange={(e) => setField("device_id", e.target.value)} /></Field>
                  <Field label="Truck current latitude"><Input type="number" step="0.0001" value={form.truck_current_lat ?? ""} onChange={(e) => setField("truck_current_lat", parseNumber(e.target.value))} /></Field>
                  <Field label="Truck current longitude"><Input type="number" step="0.0001" value={form.truck_current_lon ?? ""} onChange={(e) => setField("truck_current_lon", parseNumber(e.target.value))} /></Field>
                  <Field label="Truck speed (km/h)"><Input type="number" step="0.1" value={form.truck_speed_kmh ?? ""} onChange={(e) => setField("truck_speed_kmh", parseNumber(e.target.value))} /></Field>
                  <Field label="Truck heading"><Input type="number" step="0.1" value={form.truck_heading ?? ""} onChange={(e) => setField("truck_heading", parseNumber(e.target.value))} /></Field>
                </div>
              </Section>
            )}

            {mode === "air" && (
              <Section title="Air shipment details" description="Flight identifiers and current flight snapshot fields improve operational assessment quality.">
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                  <Field label="Flight number"><Input value={form.flight_number ?? ""} onChange={(e) => setField("flight_number", e.target.value)} /></Field>
                  <Field label="Airline"><Input value={form.airline ?? ""} onChange={(e) => setField("airline", e.target.value)} /></Field>
                  <Field label="Origin airport"><Input value={form.origin_airport ?? ""} onChange={(e) => setField("origin_airport", e.target.value)} /></Field>
                  <Field label="Destination airport"><Input value={form.destination_airport ?? ""} onChange={(e) => setField("destination_airport", e.target.value)} /></Field>
                  <Field label="Flight current latitude"><Input type="number" step="0.0001" value={form.flight_current_lat ?? ""} onChange={(e) => setField("flight_current_lat", parseNumber(e.target.value))} /></Field>
                  <Field label="Flight current longitude"><Input type="number" step="0.0001" value={form.flight_current_lon ?? ""} onChange={(e) => setField("flight_current_lon", parseNumber(e.target.value))} /></Field>
                  <Field label="Altitude (m)"><Input type="number" step="1" value={form.flight_altitude_m ?? ""} onChange={(e) => setField("flight_altitude_m", parseNumber(e.target.value))} /></Field>
                  <Field label="Velocity (m/s)"><Input type="number" step="0.1" value={form.flight_velocity_mps ?? ""} onChange={(e) => setField("flight_velocity_mps", parseNumber(e.target.value))} /></Field>
                  <Field label="Heading"><Input type="number" step="0.1" value={form.flight_heading ?? ""} onChange={(e) => setField("flight_heading", parseNumber(e.target.value))} /></Field>
                </div>
              </Section>
            )}
          </div>

          <div className="space-y-6">
            <Section title="Record preview" description="Check the payload before saving to Supabase.">
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Badge variant="outline" className="capitalize">{mode}</Badge>
                <span>{modeMeta[mode].label} shipment profile</span>
              </div>
              <Separator />
              <div className="grid gap-3 text-sm">
                <div className="flex justify-between gap-4"><span className="text-muted-foreground">Shipment</span><span className="font-medium">{form.shipment_id || "—"}</span></div>
                <div className="flex justify-between gap-4"><span className="text-muted-foreground">Carrier</span><span className="font-medium">{form.carrier_name || form.airline || "—"}</span></div>
                <div className="flex justify-between gap-4"><span className="text-muted-foreground">Cargo</span><span className="font-medium capitalize">{form.cargo_type}</span></div>
                <div className="flex justify-between gap-4"><span className="text-muted-foreground">Origin</span><span className="font-medium">{form.origin_port || form.origin_airport || "—"}</span></div>
                <div className="flex justify-between gap-4"><span className="text-muted-foreground">Destination</span><span className="font-medium">{form.destination_port || form.destination_airport || "—"}</span></div>
                <div className="flex justify-between gap-4"><span className="text-muted-foreground">Coordinates ready</span><span className="font-medium">{form.origin_lat != null && form.destination_lat != null ? "Yes" : "Pending"}</span></div>
              </div>
              <Button className="w-full" onClick={handleSubmit} disabled={mutation.isPending}>
                {mutation.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                Save shipment record
              </Button>
            </Section>

            <Section title="Why this page matters" description="This workflow gives you a professional, demo-ready data entry experience without rewriting the current scoring engine.">
              <ul className="space-y-3 text-sm text-muted-foreground">
                <li>• Mode-specific fields keep sea, road, and air inputs clean and operationally relevant.</li>
                <li>• The backend stays deterministic: Supabase record → assess endpoint → explanation and mitigation.</li>
                <li>• New records appear in the shipments list after save, ready for assessment from the main dashboard.</li>
              </ul>
            </Section>
          </div>
        </div>
      </div>
    </div>
  );
}
