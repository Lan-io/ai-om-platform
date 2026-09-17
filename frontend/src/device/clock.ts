import type { DeviceDayPayload } from "../api/types";

/**
 * Clock is untrusted only when the contract says so.
 * Missing clock_trusted is not treated as true.
 * Axis/order always use the API collection date, never device-reported time.
 */
export function isClockUntrusted(device: DeviceDayPayload | null | undefined): boolean {
  if (!device) {
    return false;
  }
  if (device.clock_trusted === false) {
    return true;
  }
  return (device.risks ?? []).some((event) => event.clock_unreliable === true);
}
