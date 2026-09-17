import { useCallback, useState } from "react";

type HealthState =
  | { kind: "idle" }
  | { kind: "ok"; status: number }
  | { kind: "bad"; detail: string };

export function ApiHealth() {
  const [state, setState] = useState<HealthState>({ kind: "idle" });

  const check = useCallback(async () => {
    try {
      const response = await fetch("/api/overview");
      if (response.ok) {
        setState({ kind: "ok", status: response.status });
        return;
      }
      setState({ kind: "bad", detail: `HTTP ${response.status}` });
    } catch (err) {
      const message = err instanceof Error ? err.message : "network error";
      setState({ kind: "bad", detail: message });
    }
  }, []);

  return (
    <div className="panel">
      <h2>API 健康检查</h2>
      <div className="health-row">
        <button type="button" className="health-btn" onClick={() => void check()}>
          GET /api/overview
        </button>
        {state.kind === "idle" ? (
          <span className="health-idle">未检查</span>
        ) : null}
        {state.kind === "ok" ? (
          <span className="health-ok">可用（HTTP {state.status}）</span>
        ) : null}
        {state.kind === "bad" ? (
          <span className="health-bad">失败：{state.detail}</span>
        ) : null}
      </div>
    </div>
  );
}
