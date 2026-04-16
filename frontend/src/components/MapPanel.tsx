import { useEffect, useMemo } from "react";
import type { AssessmentResponse, Position, Shipment } from "@/types/shipment";
import { MapContainer, TileLayer, Marker, Popup, useMap, CircleMarker, Polyline } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { MapPin } from "lucide-react";

delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png",
  iconUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png",
  shadowUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png",
});

type Mode = "sea" | "road" | "air";

const shipIcon = L.divIcon({
  className: "",
  html: `
    <div style="
      width:34px;height:34px;
      display:flex;align-items:center;justify-content:center;
      background:#0b1220;
      border:2px solid #38bdf8;
      border-radius:50%;
      box-shadow:0 0 10px rgba(56,189,248,0.35);
      font-size:18px;
    ">🚢</div>
  `,
  iconAnchor: [17, 17],
});

const truckIcon = L.divIcon({
  className: "",
  html: `
    <div style="
      width:34px;height:34px;
      display:flex;align-items:center;justify-content:center;
      background:#1e1b4b;
      border:2px solid #818cf8;
      border-radius:50%;
      box-shadow:0 0 10px rgba(129,140,248,0.35);
      font-size:18px;
    ">🚚</div>
  `,
  iconAnchor: [17, 17],
});

const planeIcon = L.divIcon({
  className: "",
  html: `
    <div style="
      width:34px;height:34px;
      display:flex;align-items:center;justify-content:center;
      background:#172554;
      border:2px solid #60a5fa;
      border-radius:50%;
      box-shadow:0 0 10px rgba(96,165,250,0.35);
      font-size:18px;
    ">✈️</div>
  `,
  iconAnchor: [17, 17],
});

function getPosition(a: AssessmentResponse): { pos: Position; mode: Mode } | null {
  if (a.vessel_position?.lat != null && a.vessel_position?.lon != null) {
    return { pos: a.vessel_position, mode: "sea" };
  }
  if (a.truck_position?.lat != null && a.truck_position?.lon != null) {
    return { pos: a.truck_position, mode: "road" };
  }
  if (a.flight_position?.lat != null && a.flight_position?.lon != null) {
    return { pos: a.flight_position, mode: "air" };
  }
  return null;
}

function getAssetIcon(mode: Mode) {
  if (mode === "road") return truckIcon;
  if (mode === "air") return planeIcon;
  return shipIcon;
}

function getDestinationCoords(selectedShipment: Shipment | null): [number, number] | null {
  if (!selectedShipment) return null;
  if (selectedShipment.destination_lat != null && selectedShipment.destination_lon != null) {
    return [selectedShipment.destination_lat, selectedShipment.destination_lon];
  }
  return null;
}

function FitBounds({ points }: { points: [number, number][] }) {
  const map = useMap();

  useEffect(() => {
    if (points.length === 0) return;
    if (points.length === 1) {
      map.setView(points[0], 6);
      return;
    }
    map.fitBounds(points, { padding: [40, 40], maxZoom: 7 });
  }, [points, map]);

  return null;
}

function PositionPopup({ shipmentId, mode, pos }: { shipmentId: string; mode: Mode; pos: Position }) {
  return (
    <div className="text-xs space-y-1 min-w-[220px]">
      <div className="font-semibold">{shipmentId} · {mode.toUpperCase()}</div>
      <div>Backend coordinates used directly</div>
      <div>Lat: {pos.lat?.toFixed(4)}</div>
      <div>Lon: {pos.lon?.toFixed(4)}</div>
      {pos.speed_knots != null && <div>Speed: {pos.speed_knots} kn</div>}
      {pos.speed_kmh != null && <div>Speed: {pos.speed_kmh} km/h</div>}
      {pos.velocity_mps != null && <div>Velocity: {pos.velocity_mps} m/s</div>}
      {pos.heading != null && <div>Heading: {pos.heading}°</div>}
      {pos.distance_to_port_nm != null && <div>Dist to port: {pos.distance_to_port_nm} nm</div>}
      {pos.distance_to_dest_km != null && <div>Dist to destination: {pos.distance_to_dest_km} km</div>}
      {pos.estimated_arrival && <div>ETA: {pos.estimated_arrival}</div>}
      {pos.altitude_m != null && <div>Altitude: {pos.altitude_m} m</div>}
      {pos.source && <div>Source: <span className="font-mono">{pos.source}</span></div>}
      {pos.fallback_reason && <div className="text-warning">Fallback: {pos.fallback_reason}</div>}
    </div>
  );
}

function riskColor(level?: string) {
  return {
    LOW: "#22c55e",
    MEDIUM: "#f59e0b",
    HIGH: "#ef4444",
    CRITICAL: "#dc2626",
  }[level || ""] || "#38bdf8";
}

function normalizePoints(points?: number[][] | null): [number, number][] {
  return (points || [])
    .filter((p) => Array.isArray(p) && p.length >= 2)
    .map((p) => [p[0], p[1]] as [number, number]);
}

export default function MapPanel({
  assessment,
  selectedShipment,
}: {
  assessment: AssessmentResponse | null;
  selectedShipment: Shipment | null;
}) {
  const posData = assessment ? getPosition(assessment) : null;

  if (!assessment || !posData) {
    return (
      <div className="flex items-center justify-center h-full text-muted-foreground text-sm">
        <MapPin className="h-5 w-5 mr-2" /> No position returned by backend
      </div>
    );
  }

  const { pos, mode } = posData;
  const asset: [number, number] = [pos.lat, pos.lon];
  const destination = getDestinationCoords(selectedShipment);
  const assetIcon = getAssetIcon(mode);
  const originalRoute = normalizePoints(assessment.route_points);
  const rerouteRoute = normalizePoints(assessment.reroute_route_points);
  const lineFallback = destination ? [asset, destination] : [];

  const fitPoints = useMemo(() => {
    const pts: [number, number][] = [asset];
    if (destination) pts.push(destination);
    originalRoute.forEach((p) => pts.push(p));
    rerouteRoute.forEach((p) => pts.push(p));
    return pts;
  }, [asset, destination, originalRoute, rerouteRoute]);

  return (
    <MapContainer center={asset} zoom={5} className="h-full w-full rounded-lg" style={{ minHeight: 300 }}>
      <TileLayer
        attribution='&copy; <a href="https://carto.com/">CARTO</a>'
        url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
      />

      <FitBounds points={fitPoints} />

      <Marker position={asset} icon={assetIcon}>
        <Popup>
          <PositionPopup shipmentId={assessment.shipment_id} mode={mode} pos={pos} />
        </Popup>
      </Marker>

      {destination && (
        <CircleMarker
          center={destination}
          radius={7}
          pathOptions={{
            color: "#f59e0b",
            fillColor: "#f59e0b",
            fillOpacity: 0.9,
          }}
        >
          <Popup>
            <div className="text-xs">
              <div className="font-semibold">Destination marker</div>
              <div>Loaded from Supabase shipment data</div>
              <div>
                {selectedShipment?.destination_airport || selectedShipment?.destination_port || "-"}
              </div>
              <div>
                Lat: {destination[0].toFixed(4)}, Lon: {destination[1].toFixed(4)}
              </div>
            </div>
          </Popup>
        </CircleMarker>
      )}

      {originalRoute.length > 1 ? (
        <Polyline
          positions={originalRoute}
          pathOptions={{
            color: assessment.rerouting_active ? "#94a3b8" : riskColor(assessment.risk_level),
            weight: 4,
            dashArray: assessment.rerouting_active ? "8 6" : undefined,
            opacity: 0.9,
          }}
        />
      ) : lineFallback.length === 2 ? (
        <Polyline
          positions={lineFallback as [number, number][]}
          pathOptions={{
            color: riskColor(assessment.risk_level),
            weight: 3,
            dashArray: "8 6",
            opacity: 0.85,
          }}
        />
      ) : null}

      {assessment.rerouting_active && rerouteRoute.length > 1 ? (
        <Polyline
          positions={rerouteRoute}
          pathOptions={{
            color: "#22d3ee",
            weight: 5,
            opacity: 0.95,
          }}
        />
      ) : null}
    </MapContainer>
  );
}
