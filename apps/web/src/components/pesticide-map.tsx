"use client";

import { useEffect, useMemo, useState } from "react";
import { Circle, MapContainer, Marker, Polygon, Rectangle, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

type Field = { id: number; name: string; polygon: number[][]; risk_level: string; is_active: boolean };
type Props = { coordinates: { lat: number; lon: number }; fields: Field[]; apiaryName: string };
const apiaryIcon = L.divIcon({ className: "apiary-leaflet-marker", html: '<span aria-hidden="true">⌂</span>', iconSize: [42, 42], iconAnchor: [21, 21] });
const fieldIcon = L.divIcon({ className: "field-leaflet-marker", html: '<span aria-hidden="true">!</span>', iconSize: [30, 30], iconAnchor: [15, 15] });

function AddFieldMarker({ onAdd, active }: { onAdd: (point: [number, number]) => void; active: boolean }) {
  useMapEvents({ click: (event) => { if (active) onAdd([event.latlng.lat, event.latlng.lng]); } });
  return null;
}

function FitMapToFields({ coordinates, fields }: Props) {
  const map = useMap();
  useEffect(() => {
    const points: L.LatLngExpression[] = [[coordinates.lat, coordinates.lon]];
    for (const field of fields) {
      for (const point of field.polygon) points.push([point[0], point[1]]);
    }
    map.invalidateSize();
    map.fitBounds(L.latLngBounds(points).pad(0.18), { maxZoom: 14, animate: false });
  }, [coordinates.lat, coordinates.lon, fields, map]);
  return null;
}

export default function PesticideMap({ coordinates, fields, apiaryName }: Props) {
  const [markers, setMarkers] = useState<[number, number][]>([]);
  const [adding, setAdding] = useState(false);
  const center: [number, number] = [coordinates.lat, coordinates.lon];
  const apiaryBounds: [[number, number], [number, number]] = [[coordinates.lat - 0.0011, coordinates.lon - 0.0014], [coordinates.lat + 0.0011, coordinates.lon + 0.0014]];
  const nearbyFields = useMemo(() => fields.filter((field) => field.polygon.some((point) => {
    const y = (point[0] - coordinates.lat) * 111_000;
    const x = (point[1] - coordinates.lon) * 111_000 * Math.cos(coordinates.lat * Math.PI / 180);
    return Math.hypot(x, y) <= 3000;
  })), [coordinates.lat, coordinates.lon, fields]);
  return <div className="pesticide-map-shell">
    <MapContainer center={center} zoom={14} scrollWheelZoom className="pesticide-map" aria-label={`Карта пасеки ${apiaryName} и участков обработок`}>
      <FitMapToFields coordinates={coordinates} fields={nearbyFields} apiaryName={apiaryName} />
      <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <Circle center={center} radius={3000} pathOptions={{ color: "#c74612", fillColor: "#f0783f", fillOpacity: 0.08, dashArray: "7 7", weight: 2 }}><Tooltip>Зона контроля обработок: 3 км</Tooltip></Circle>
      <Rectangle bounds={apiaryBounds} pathOptions={{ color: "#b93608", fillColor: "#ffad7a", fillOpacity: 0.45, weight: 2 }}><Tooltip permanent direction="top">Поле пасеки · {apiaryName}</Tooltip></Rectangle>
      <Marker position={center} icon={apiaryIcon} title={`Пасека ${apiaryName}`}><Tooltip>Пасека в поле</Tooltip></Marker>
      {nearbyFields.map((field, index) => {
        const labelPosition: [number, number] = [
          field.polygon.reduce((sum, point) => sum + point[0], 0) / field.polygon.length,
          field.polygon.reduce((sum, point) => sum + point[1], 0) / field.polygon.length,
        ];
        const icon = L.divIcon({
          className: `pesticide-field-leaflet-label${field.is_active ? "" : " pesticide-field-leaflet-label-safe"}`,
          html: `<span>Участок ${index + 1}</span>`,
          iconSize: [86, 24],
          iconAnchor: [43, 12],
        });
        return <div key={field.id}>
          <Polygon positions={field.polygon.map((point) => [point[0], point[1]])} pathOptions={{ color: field.is_active ? "#9f321f" : "#9a6b13", fillColor: field.is_active ? "#df5438" : "#e5b64f", fillOpacity: field.is_active ? 0.5 : 0.42, weight: 3 }}>
            <Tooltip sticky><strong>{field.is_active ? "Срок ожидания не истёк" : "Срок ожидания завершён"}</strong><br />{field.name}</Tooltip>
          </Polygon>
          <Marker position={labelPosition} icon={icon} interactive={false} title={`Участок обработки ${index + 1}`} />
        </div>;
      })}
      <AddFieldMarker active={adding} onAdd={(point) => { setMarkers((existing) => [...existing, point]); setAdding(false); }} />
      {markers.map((point, index) => <Marker key={`${point[0]}-${point[1]}-${index}`} position={point} icon={fieldIcon} title="Новая метка" />)}
    </MapContainer>
    <button type="button" className={`map-add-marker${adding ? " map-add-marker-active" : ""}`} aria-pressed={adding} onClick={() => setAdding((value) => !value)}>{adding ? "Отменить добавление" : "+ Добавить метку"}</button>
    {adding && <p className="map-add-hint" role="status">Нажмите на карте, чтобы поставить временную метку</p>}
    <div className="pesticide-map-legend"><span><i className="legend-apiary" /> Поле пасеки</span><span><i className="legend-radius" /> Радиус 3 км</span><span><i className="legend-risk pesticide-legend-active" /> Срок ожидания не истёк</span><span><i className="legend-risk pesticide-legend-safe" /> Срок завершён</span></div>
  </div>;
}
