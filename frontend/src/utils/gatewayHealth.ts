import type { NodeHealth, RoomLatest } from "../types/database";

/** Ambang batas data telemetri dianggap basi/offline (3 menit). */
export const GATEWAY_STALE_MS = 3 * 60 * 1000;

export type GatewayNodeKey = "node1cv" | "node1ir" | "node2" | "node3";
export type GatewayStatus = "online" | "offline";

export interface GatewayNodeConfig {
  key: GatewayNodeKey;
  label: string;
  desc: string;
}

export const GATEWAY_NODES: GatewayNodeConfig[] = [
  {
    key: "node1cv",
    label: "Node 1",
    desc: "Kamera & Okupansi",
  },
  {
    key: "node1ir",
    label: "Node 1",
    desc: "Sensor Suhu & Kontrol AC",
  },
  {
    key: "node2",
    label: "Node 2",
    desc: "Door Lock dan Lampu",
  },
  {
    key: "node3",
    label: "Node 3",
    desc: "Monitoring Daya",
  },
];

export const GATEWAY_STATUS_COLORS: Record<GatewayStatus, string> = {
  online: "#39c58a",
  offline: "#c0564b",
};

export const GATEWAY_STATUS_TEXT: Record<GatewayStatus, string> = {
  online: "ONLINE",
  offline: "OFFLINE",
};

function extractTs(state: unknown): string | null {
  if (state && typeof state === "object" && "ts" in state) {
    const ts = (state as { ts?: unknown }).ts;
    return typeof ts === "string" ? ts : null;
  }
  return null;
}

function getNodeTimestamps(
  key: GatewayNodeKey,
  latest: RoomLatest | null | undefined,
  healthRow: NodeHealth | undefined,
): (string | null | undefined)[] {
  const lastSeen = healthRow?.last_seen;
  switch (key) {
    case "node1cv":
      return [latest?.occupancy_at, lastSeen];
    case "node1ir":
      return [latest?.env_at, extractTs(latest?.ac_state), lastSeen];
    case "node2":
      return [latest?.door_state?.ts, extractTs(latest?.light_state), lastSeen];
    case "node3":
      return [latest?.power_at, lastSeen];
  }
}

function isAnyTimestampFresh(
  timestamps: (string | null | undefined)[],
  now: number,
): boolean {
  return timestamps.some((ts) => {
    if (!ts) return false;
    const ms = Date.parse(ts);
    return !Number.isNaN(ms) && now - ms <= GATEWAY_STALE_MS;
  });
}

/**
 * Menentukan status ONLINE/OFFLINE tiap node:
 * 1. Periksa status `online` pada view `node_health` terlebih dahulu.
 * 2. Jika `online` bernilai true (belum ada perubahan status offline), cek stale 3 menit
 *    dari data telemetri terbaru maupun `last_seen` untuk semua node.
 */
export function getGatewayNodeStatus(
  key: GatewayNodeKey,
  latest: RoomLatest | null | undefined,
  health: NodeHealth[] | null | undefined,
  now: number,
): GatewayStatus {
  const healthRow = health?.find((h) => h.node === key);
  if (!healthRow?.online) {
    return "offline";
  }
  const timestamps = getNodeTimestamps(key, latest, healthRow);
  return isAnyTimestampFresh(timestamps, now) ? "online" : "offline";
}
