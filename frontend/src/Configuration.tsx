import { Cpu, RefreshCw, Save, ScanLine, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { MarketOptions } from "./Analysis";
import { api, day, Row } from "./api";
import { Badge, Empty, Field, Modal, Msg, Title, useData, useDesk } from "./ui";

export function Connections() {
  const { space, act, refresh } = useDesk();
  const { data: markets, error } = useData<Row[]>("marketplaces", []);
  const { data: s } = useData<Row>("scans/status", { history: [], state: {} });
  useEffect(() => {
    if (space !== "personal") return;
    const t = setInterval(refresh, 10000);
    return () => clearInterval(t);
  }, [space]);
  return (
    <>
      <Title
        title="Marketplace connections"
        sub="Manage approved collection and review local scan history."
      />
      <Msg text={error} />
      <section className="panel">
        <div className="panelhead">
          <div className="htitle">
            <ScanLine size={18} />
            <h2>Scan controls</h2>
          </div>
          <Badge tone={s.state.enabled ? "green" : ""}>
            {s.state.enabled ? "Recurring scans on" : "Recurring scans off"}
          </Badge>
        </div>
        <div className="padded">
          <p className="hint">
            {space === "demo"
              ? "Switch to Personal workspace to collect listings."
              : "Keep FlipFinder and this computer running for scheduled collection."}{" "}
            Set environment-specific eBay credentials or FLIPFINDER_FEED_DIR in
            .env and restart the backend.
          </p>
          <div className="actions wrap">
            {[
              ["Scan now", "scans/start"],
              ["Start recurring scans", "scans/start?recurring=true"],
              ["Pause recurring scans", "scans/pause"],
              ["Stop scans", "scans/stop"],
            ].map(([label, path]) => (
              <button
                key={path}
                disabled={space === "demo"}
                onClick={() =>
                  act(
                    () => api(path, space, "POST"),
                    label === "Stop scans"
                      ? "Collection stopped"
                      : label === "Pause recurring scans"
                        ? "Recurring scans paused"
                        : "Scan queued",
                  )
                }
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </section>
      <section className="panel">
        <div className="panelhead">
          <h2>Integration directory</h2>
          <Badge>{markets.length} marketplaces</Badge>
        </div>
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Marketplace</th>
                <th>Data access</th>
                <th>Automatic search</th>
                <th>Authorized feed</th>
              </tr>
            </thead>
            <tbody>
              {markets.map((m) => (
                <tr key={m.name}>
                  <td>
                    <b>{m.name}</b>
                  </td>
                  <td>
                    <Badge>{m.status}</Badge>
                    {m.name === "eBay" && (
                      <small>
                        {m.daily_requests_used} / {m.daily_request_limit} Browse
                        requests today (UTC)
                      </small>
                    )}
                  </td>
                  <td>
                    {m.name === "eBay"
                      ? "Browse API · " + m.environment
                      : "Manual / approved feed only"}
                  </td>
                  <td>
                    {m.authorized_feed
                      ? "Directory configured"
                      : "Unconfigured"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="panel">
        <div className="panelhead">
          <h2>Scan history</h2>
          <button aria-label="Refresh scan history" onClick={refresh}>
            <RefreshCw size={14} />
          </button>
        </div>
        {s.history.length ? (
          <div className="statrows">
            {s.history.map((j: Row) => (
              <p key={j.id}>
                <span>
                  {day(j.created)} · {j.status}
                  <small>{j.error}</small>
                </span>
                <b>{j.count} added</b>
              </p>
            ))}
          </div>
        ) : (
          <Empty>No scans recorded in this workspace.</Empty>
        )}
      </section>
    </>
  );
}

export function Performance() {
  const { space, act, refresh, go } = useDesk();
  const { data: d, error } = useData<Row>("ai/status", {});
  const { data: p } = useData<Row>("settings", {});
  return (
    <>
      <Title
        title="AI performance"
        sub="Local hardware, installed vision models, and measured inference activity."
      >
        <button onClick={refresh}>
          <RefreshCw size={14} />
          Refresh
        </button>
      </Title>
      <Msg text={error} />
      <div className="kpis">
        {[
          [
            "Available RAM",
            d.available_ram_gb == null ? "—" : d.available_ram_gb + " GB",
          ],
          ["Free disk", d.disk_gb == null ? "—" : d.disk_gb + " GB"],
          ["Inference device", d.device || "—"],
          [
            "Mean inference time",
            d.average_latency
              ? d.average_latency.toFixed(1) + " s"
              : "Unmeasured",
          ],
        ].map(([k, v]) => (
          <div key={k} className="kpi">
            <small>{k}</small>
            <strong className="smaller">{v}</strong>
          </div>
        ))}
      </div>
      <div className="watchgrid">
        <section className="panel">
          <div className="panelhead">
            <h2>Hardware diagnostics</h2>
            <Cpu size={17} />
          </div>
          <div className="statrows">
            {[
              ["Operating system", d.os],
              ["Processor", d.cpu],
              ["NVIDIA GPU / VRAM", d.gpu || "Not detected"],
              ["System RAM", d.ram_gb ? d.ram_gb + " GB" : "—"],
              [
                "Local image cache",
                ((d.image_cache_bytes ?? 0) / 1048576).toFixed(1) + " MiB",
              ],
              [
                "Embedding job errors",
                d.embedding_jobs?.filter((r: Row) => r.status === "failed")
                  .length ?? 0,
              ],
              [
                "OpenCLIP weights",
                d.embedding_weights ? "Configured" : "Not configured",
              ],
            ].map(([k, v]) => (
              <p key={k}>
                {k}
                <b>{v}</b>
              </p>
            ))}
          </div>
        </section>
        <section className="panel">
          <div className="panelhead">
            <h2>Ollama runtime</h2>
            <Badge tone={d.ollama_running ? "green" : ""}>
              {d.ollama_running ? "Online" : "Offline"}
            </Badge>
          </div>
          <div className="statrows">
            {[
              ["Selected model", p.model_name],
              ["Recommended", d.recommended_model],
              ["Installed models", d.models?.join(", ") || "None reported"],
              ["Service version", d.version || "Unavailable"],
              ["Daily budget", p.daily_inferences],
            ].map(([k, v]) => (
              <p key={k}>
                {k}
                <b>{v}</b>
              </p>
            ))}
          </div>
          <div className="padded">
            <button onClick={() => go("Settings")}>Configure inference</button>
          </div>
        </section>
      </div>
      <section className="panel">
        <div className="panelhead">
          <h2>Processing queue</h2>
        </div>
        {d.jobs?.length ? (
          <div className="statrows">
            {d.jobs.map((j: Row) => (
              <p key={j.id}>
                <span>
                  Listing #{j.listing_id} · {j.status}
                  <small>{j.error}</small>
                </span>
                {["queued", "running"].includes(j.status) ? (
                  <button
                    onClick={() =>
                      act(
                        () => api("ai/jobs/" + j.id + "/cancel", space, "POST"),
                        "Job cancelled",
                      )
                    }
                  >
                    Cancel
                  </button>
                ) : (
                  j.status === "failed" && (
                    <button
                      onClick={() =>
                        act(
                          () =>
                            api(
                              "listings/" + j.listing_id + "/vision",
                              space,
                              "POST",
                            ),
                          "Retry queued",
                        )
                      }
                    >
                      Retry
                    </button>
                  )
                )}
              </p>
            ))}
          </div>
        ) : (
          <Empty>
            Upload an item photo and run local vision from its details.
          </Empty>
        )}
      </section>
    </>
  );
}

const labels: Record<string, string> = {
  max_price: "Maximum purchase price ($)",
  min_profit: "Minimum profit ($)",
  min_roi: "Minimum ROI (%)",
  min_verified: "Minimum verified sales",
  min_confidence: "Minimum evidence score",
  individual_budget: "Individual acquisition budget ($)",
  daily_budget: "Daily acquisition budget ($)",
  preferred_days: "Preferred resale time (days)",
  daily_inferences: "Daily inference limit",
  market_detail_budget: "Daily market detail-page limit",
  estimated_tax_rate: "Purchase tax planning rate (0–1)",
  estimated_cleaning: "Cleaning and repair allowance",
  estimated_pickup: "Local pickup travel allowance",
  depop_light_shipping: "Depop under 1 lb shipping allowance",
  depop_standard_shipping: "Depop 1–10 lb shipping allowance",
  asking_discount: "Asking-price negotiation discount (0–0.5)",
  scanner_vision_percent: "Scanner vision allocation (%)",
  concurrency: "Concurrent analyses",
  inference_timeout: "Inference timeout (seconds)",
  resolution: "Maximum image edge (pixels)",
  max_images: "Images per listing",
  exploration_budget: "Exploration queries per cycle",
  request_limit: "Search request limit per scan",
  daily_browse_limit: "Daily eBay Browse request budget",
  scan_minutes: "Scan interval (minutes)",
  auction_minutes: "Auction refresh interval (minutes)",
  retention_days: "Marketplace retention (days)",
  alert_score: "Minimum alert score",
  alert_cooldown_hours: "Price-drop cooldown (hours)",
  quiet_start: "Quiet start (0–23)",
  quiet_end: "Quiet end (0–23)",
};
export function Preferences({
  theme,
  setTheme,
}: {
  theme: string;
  setTheme: (s: string) => void;
}) {
  const { space, act, notify } = useDesk();
  const { data: config, error } = useData<Row>("settings", {});
  const [p, setP] = useState<Row>({});
  const [market, setMarket] = useState("eBay");
  const [del, setDel] = useState(false);
  useEffect(() => setP(config), [config]);
  if (!p.fees)
    return (
      <>
        <Title title="Settings" />
        <Msg text={error} />
      </>
    );
  const set = (k: string, v: any) => setP((prev) => ({ ...prev, [k]: v }));
  const fee = p.fees[market];
  const setFee = (k: string, v: any) =>
    setP((prev) => ({
      ...prev,
      fees: { ...prev.fees, [market]: { ...prev.fees[market], [k]: v } },
    }));
  const nums = (keys: string[]) =>
    keys.map((k) => (
      <Field key={k} name={labels[k]}>
        <input
          type="number"
          step="any"
          min={0}
          value={p[k] ?? ""}
          onChange={(e) =>
            set(k, e.target.value === "" ? null : Number(e.target.value))
          }
        />
      </Field>
    ));
  return (
    <>
      <Title
        title="Settings"
        sub="Preferences apply to the selected workspace."
      />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          act(
            () => api("settings", space, "PATCH", p),
            "Workspace preferences saved",
          );
        }}
      >
        <section className="panel">
          <div className="panelhead">
            <h2>Buying preferences</h2>
          </div>
          <div className="formgrid padded">
            {nums([
              "max_price",
              "min_profit",
              "min_roi",
              "min_verified",
              "min_confidence",
              "individual_budget",
              "daily_budget",
              "preferred_days",
            ])}
            <Field name="Demand window">
              <select
                value={p.demand_days}
                onChange={(e) => set("demand_days", +e.target.value)}
              >
                {[30, 90, 180, 365].map((n) => (
                  <option key={n} value={n}>
                    {n} days
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <details className="padded">
            <summary>Opportunity score weights (%)</summary>
            <div className="formgrid">
              {[
                "Profit",
                "ROI",
                "Demand",
                "Evidence",
                "Condition and risk",
                "Freshness",
              ].map((k, i) => (
                <Field key={k} name={k}>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    value={p.weights[i]}
                    onChange={(e) =>
                      set(
                        "weights",
                        p.weights.map((v: number, j: number) =>
                          i === j ? +e.target.value : v,
                        ),
                      )
                    }
                  />
                </Field>
              ))}
            </div>
          </details>
          <details className="padded" open>
            <summary>Market research and expense estimates</summary>
            <Field name="Use market research and estimated expenses">
              <input
                type="checkbox"
                checked={!!p.market_research}
                onChange={(e) => set("market_research", e.target.checked)}
              />
            </Field>
            <p>
              Verified completed sales take priority. Asking-price estimates are
              provisional and show their source listings. Shipping estimates use
              packed weights, editable Depop label tiers and carrier guidance. Confirm the
              checkout quote and your local tax rate.
            </p>
            <div className="formgrid">
              {nums([
                "market_detail_budget",
                "estimated_tax_rate",
                "estimated_cleaning",
                "estimated_pickup",
                "depop_light_shipping",
                "depop_standard_shipping",
                "asking_discount",
              ])}
            </div>
          </details>
        </section>
        <section className="panel">
          <div className="panelhead">
            <h2>Marketplace fees</h2>
            <select
              aria-label="Fee marketplace"
              value={market}
              onChange={(e) => setMarket(e.target.value)}
            >
              <MarketOptions />
            </select>
          </div>
          <div className="padded">
            <p className="hint">
              Rate fields use fractions (0.10 = 10%). Verify your agreement
              before relying on the estimate.
            </p>
            {p.market_research && <p className="hint">Market research applies the researched US fee rules to default illustrative schedules. Editing a schedule takes precedence.</p>}
            <div className="formgrid">
              {Object.entries(fee)
                .filter(([k]) => k !== "enabled")
                .map(([k, v]) => (
                  <Field key={k} name={k.replaceAll("_", " ")}>
                    {typeof v === "boolean" ? <input type="checkbox" checked={v} onChange={e=>setFee(k,e.target.checked)}/> : <input
                      type={
                        k === "verified_on"
                          ? "date"
                          : [
                                "source",
                                "region",
                                "assumptions",
                                "currency",
                              ].includes(k)
                            ? "text"
                            : "number"
                      }
                      step="any"
                      value={String(v ?? "")}
                      onChange={(e) => setFee(k, e.target.value || null)}
                    />}
                  </Field>
                ))}
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={fee.enabled}
                onChange={(e) => setFee("enabled", e.target.checked)}
              />
              Eligible resale destination
            </label>
          </div>
        </section>
        <section className="panel">
          <div className="panelhead">
            <h2>Local inference and scanning</h2>
          </div>
          <div className="formgrid padded">
            <Field name="Performance profile">
              <select
                value={p.profile}
                onChange={(e) => {
                  const v = e.target.value;
                  const i = [
                    "Low-resource",
                    "Balanced",
                    "High-performance",
                  ].indexOf(v);
                  setP({
                    ...p,
                    profile: v,
                    model_name:
                      "qwen3-vl:" + ["2b", "4b", "8b"][i] + "-instruct",
                    max_images: [1, 2, 4][i],
                    resolution: [640, 896, 1280][i],
                    concurrency: [1, 1, 2][i],
                    daily_inferences: [12, 30, 60][i],
                  });
                }}
              >
                {["Low-resource", "Balanced", "High-performance"].map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </Field>
            <Field name="Installed local model name">
              <input
                value={p.model_name}
                onChange={(e) => set("model_name", e.target.value)}
              />
            </Field>
            {nums([
              "daily_inferences",
              "scanner_vision_percent",
              "concurrency",
              "inference_timeout",
              "resolution",
              "max_images",
              "exploration_budget",
              "request_limit",
              "daily_browse_limit",
              "scan_minutes",
              "retention_days",
            ])}
            <Field name="Authorized feed interval (minutes)">
              <input
                type="number"
                min="1"
                value={p.feed_minutes}
                onChange={(e) => set("feed_minutes", +e.target.value)}
              />
            </Field>
            <Field name="eBay search order">
              <select
                value={p.ebay_sort}
                onChange={(e) => set("ebay_sort", e.target.value)}
              >
                <option value="newlyListed">Newly listed</option>
                <option value="endingSoonest">Ending soonest</option>
              </select>
            </Field>
            <Field name="eBay buying format">
              <select
                value={p.ebay_buying}
                onChange={(e) => set("ebay_buying", e.target.value)}
              >
                <option value="">Marketplace default</option>
                <option>AUCTION</option>
                <option>FIXED_PRICE</option>
              </select>
            </Field>
            <Field name="eBay category ID">
              <input
                value={p.ebay_category}
                onChange={(e) => set("ebay_category", e.target.value)}
              />
            </Field>
            {nums(["auction_minutes"])}
            <Field name="Pages per eBay query">
              <input
                type="number"
                min="1"
                max="10"
                value={p.ebay_pages}
                onChange={(e) => set("ebay_pages", +e.target.value)}
              />
            </Field>
            <label className="check">
              <input
                type="checkbox"
                checked={p.auto_vision}
                onChange={(e) => set("auto_vision", e.target.checked)}
              />
              Queue promising and ambiguous images automatically
            </label>
          </div>
        </section>
        <section className="panel">
          <div className="panelhead">
            <h2>Alerts and appearance</h2>
          </div>
          <div className="padded">
            <label className="check">
              <input
                type="checkbox"
                checked={p.notifications}
                onChange={(e) => set("notifications", e.target.checked)}
              />
              In-app opportunity alerts
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={p.discord}
                onChange={(e) => set("discord", e.target.checked)}
              />
              Send qualifying alerts to the Discord webhook configured in .env
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={p.desktop}
                onChange={async (e) => {
                  if (!e.target.checked) {
                    set("desktop", false);
                    return;
                  }
                  if (
                    !("Notification" in window) ||
                    (await Notification.requestPermission()) !== "granted"
                  ) {
                    notify("Desktop notification permission unavailable");
                    return;
                  }
                  set("desktop", true);
                }}
              />
              Desktop notifications while the dashboard is open
            </label>
            <div className="formgrid">
              {nums([
                "alert_score",
                "alert_cooldown_hours",
                "quiet_start",
                "quiet_end",
              ])}
              <Field name="Dashboard theme">
                <select
                  value={theme}
                  onChange={(e) => setTheme(e.target.value)}
                >
                  <option>Dark</option>
                  <option>Light</option>
                </select>
              </Field>
            </div>
          </div>
        </section>
        <button className="primary stickySave">
          <Save size={15} />
          Save preferences
        </button>
      </form>
      {space === "demo" && (
        <section className="panel">
          <div className="panelhead">
            <h2>Demo data</h2>
            <button onClick={() => setDel(true)}>
              <Trash2 size={14} />
              Delete demo records
            </button>
          </div>
        </section>
      )}
      {del && (
        <Modal title="Delete synthetic records?" close={() => setDel(false)}>
          <p>
            This removes the demo catalog and demo transactions from this
            installation.
          </p>
          <div className="actions">
            <button onClick={() => setDel(false)}>Cancel</button>
            <button
              onClick={async () => {
                await act(
                  () => api("demo", space, "DELETE"),
                  "Demo records deleted",
                );
                setDel(false);
              }}
            >
              Delete demo records
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
