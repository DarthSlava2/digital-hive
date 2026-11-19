"use client";

import { useMemo, useState } from "react";
import { Circle, MapContainer, Marker, Polygon, TileLayer, Tooltip, useMapEvents } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

type Field = { id: number; name: string; polygon: number[][]; risk_level: string; is_active: boolean };
type Props = { coordinates: { lat: number; lon: number }; fields: Field[]; apiaryName: string };
const apiaryIcon = L.divIcon({ className: "apiary-leaflet-marker", html: "П", iconSize: [28, 28], iconAnchor: [14, 14] });
const fieldIcon = L.divIcon({ className: "field-leaflet-marker", html: "+", iconSize: [24, 24], iconAnchor: [12, 12] });

function AddFieldMarker({ onAdd, active }: { onAdd: (point: [number, number]) => void; active: boolean }) {
  useMapEvents({ click: (event) => { if (active) onAdd([event.latlng.lat, event.latlng.lng]); } });
  return null;
}

export default function PesticideMap({ coordinates, fields, apiaryName }: Props) {
  const [markers, setMarkers] = useState<[number, number][]>([]);
  const [adding, setAdding] = useState(false);
  const center: [number, number] = [coordinates.lat, coordinates.lon];
  const bounds = useMemo(() => fields.flatMap((field) => field.polygon.map((point) => [point[0], point[1]] as [number, number])), [fields]);
  return <div className="pesticide-map-shell">
    <MapContainer center={center} zoom={12} scrollWheelZoom className="pesticide-map" aria-label={`Карта участков и пасеки ${apiaryName}`}>
      <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <Circle center={center} radius={3000} pathOptions={{ color: "#d9532f", fillColor: "#d9532f", fillOpacity: 0.08 }}><Tooltip>Р Р°РґРёСѓСЃ СЂРёСЃРєР°: 3 РєРј</Tooltip></Circle>
      <Marker position={center} icon={apiaryIcon} title={`Пасека ${apiaryName}`} />
      {fields.map((field) => <Polygon key={field.id} positions={field.polygon.map((point) => [point[0], point[1]])} pathOptions={{ color: field.is_active ? "#b83e23" : "#d87925", fillColor: "#e9892c", fillOpacity: 0.3 }}><Tooltip>{field.name}</Tooltip></Polygon>)}
      <AddFieldMarker active={adding} onAdd={(point) => { setMarkers((existing) => [...existing, point]); setAdding(false); }} />
      {markers.map((point, index) => <Marker key={`${point[0]}-${point[1]}-${index}`} position={point} icon={fieldIcon} title="Новая метка" />)}
    </MapContainer>
    <button type="button" className={`map-add-marker${adding ? " map-add-marker-active" : ""}`} aria-pressed={adding} onClick={() => setAdding((value) => !value)}>+ Добавить метку</button>
    {bounds.length === 0 && <span className="map-empty-hint">Пасека · {coordinates.lat.toFixed(3)}, {coordinates.lon.toFixed(3)}</span>}
  </div>;
}
