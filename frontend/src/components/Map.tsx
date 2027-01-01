import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect } from "react";
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from "react-leaflet";

import type { GeoPoint } from "../api/types";

export interface Pin { id: string; point: GeoPoint; letter: string; title: string }

// Tile requests tell the tile server which area is being viewed.
const TILES = import.meta.env.VITE_TILE_URL ?? "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const CENTER: [number, number] = [22, 80];

function Focus({ point }: { point: GeoPoint | null }) {
  const map = useMap();
  useEffect(() => {
    if (point) map.setView([point.latitude, point.longitude], Math.max(map.getZoom(), 13));
  }, [map, point?.latitude, point?.longitude]);
  return null;
}

function Click({ onPick }: { onPick: (point: GeoPoint) => void }) {
  useMapEvents({
    click: (e) => {
      const { lat, lng } = e.latlng.wrap();
      onPick({ latitude: Number(lat.toFixed(6)), longitude: Number(lng.toFixed(6)) });
    },
  });
  return null;
}

export function MapView({ pins, selectedId, onSelect, onPick, className = "h-96" }: {
  pins: Pin[];
  selectedId?: string | null;
  onSelect?: (id: string) => void;
  onPick?: (point: GeoPoint) => void;
  className?: string;
}) {
  const focused = pins.find((p) => p.id === selectedId)?.point ?? null;
  return (
    <MapContainer center={focused ? [focused.latitude, focused.longitude] : CENTER}
      zoom={focused ? 13 : 5} className={`z-0 w-full rounded-lg border border-slate-300 ${className}`}>
      <TileLayer url={TILES} attribution="&copy; OpenStreetMap contributors" />
      <Focus point={focused} />
      {onPick && <Click onPick={onPick} />}
      {pins.map((pin) => (
        <Marker key={pin.id} position={[pin.point.latitude, pin.point.longitude]} title={pin.title}
          alt={pin.title} eventHandlers={{ click: () => onSelect?.(pin.id) }}
          icon={L.divIcon({
            className: "",
            iconSize: [28, 28],
            html: `<span class="pin ${pin.id === selectedId ? "pin-selected" : ""}">${pin.letter}</span>`,
          })} />
      ))}
    </MapContainer>
  );
}
