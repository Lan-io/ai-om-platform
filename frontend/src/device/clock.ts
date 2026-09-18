import type { DeviceDayPayload } from "../api/types";

/**
 * Clock is untrusted only when the contract says so.
 * Prefer device-level `clock_unreliable` (LAN-71). Risk-row fallback remains.
 * Axis/order always use the API collection date, never a device-reported clock.
 */
export function isClockUntrusted(device: DeviceDayPayload | null | undefined): boolean {
  if (!device) {
    return false;
  }
  if (device.clock_unreliable === true) {
    return true;
  }
  if (device.clock_trusted === false) {
    return true;
  }
  return (device.risks ?? []).some((event) => event.clock_unreliable === true);
}
