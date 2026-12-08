import { useEffect, useState } from "react";
import { Play, ScanLine, Upload } from "lucide-react";
import { api, Row } from "./api";
import { Badge, Field, Modal, Msg, Title, useData, useDesk } from "./ui";

const when = (v: string | null) => (v ? new Date(v).toLocaleString() : "—");

export function Scanner() {
  const { space, act, refresh } = useDesk();
  const { data, error } = useData<Row[]>("scanner", []);
  const discoveries = useData<Row[]>("scanner/discoveries", []);
  const [selected, select] = useState("");
  const [mode, setMode] = useState("feed");
  const [sample, setSample] = useState<Row[] | null>(null);
  const [receipt, setReceipt] = useState("");
  useEffect(() => {
    const t = setInterval(refresh, 15000);
    return () => clearInterval(t);
  }, [refresh]);
  const row = data.find((m) => m.slug === selected);
  const enabled = data.filter(
    (m) => m.config.enabled && (m.config.source === "web" || m.feed_available),
  ).length;
  async function runAll() {
    const result = await act(() => api("scanner/run-all", space, "POST"));
    if (result)
      setReceipt("Queued " + result.queued.length + " marketplace scans.");
  }
  return (
    <>
      <Title
        title="Marketplace Scanner"
        sub="Scan public product pages, monitor feeds, and inspect parser results."
      >
        <button className="primary" disabled={!enabled} onClick={runAll}>
          <Play size={14} /> Run enabled scanners
        </button>
      </Title>
      <Msg text={error} />
      {receipt && <p role="status">{receipt}</p>}
      <section className="panel">
        <div className="panelhead">
          <h2>Marketplace adapters</h2>
          <Badge>{enabled} enabled</Badge>
        </div>
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Marketplace</th>
                <th>Source</th>
                <th>Scan status</th>
                <th>New today</th>
                <th>Last successful scan</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {data.map((m) => (
                <tr key={m.slug}>
                  <td>
                    <b>{m.name}</b>
                  </td>
                  <td>
                    {m.config.source === "web"
                      ? "Public website"
                      : m.feed_available
                        ? "Authorized local feed"
                        : "Manual capture"}
                  </td>
                  <td>
                    <Badge tone={m.config.enabled ? "green" : ""}>
                      {m.config.enabled ? m.status : "Disabled"}
                    </Badge>
                  </td>
                  <td>{m.today}</td>
                  <td>{when(m.last_success)}</td>
                  <td>
                    <button
                      aria-label={"Manage " + m.name}
                      onClick={() => {
                        select(m.slug);
                        setMode(m.config.source);
                        setSample(null);
                        setReceipt("");
                      }}
                    >
                      Manage
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      {discoveries.data.length > 0 && (
        <section className="panel">
          <h2>Brand candidates</h2>
          {discoveries.data.map((c) => (
            <div key={c.id} className="actions wrap">
              <b>{[c.brand, c.model].filter(Boolean).join(" · ")}</b>
              {["accept", "dismiss"].map((a) => (
                <button
                  key={a}
                  onClick={() =>
                    act(
                      () =>
                        api(
                          "scanner/discoveries/" + c.id + "?action=" + a,
                          space,
                          "POST",
                        ),
                      "Review saved",
                    )
                  }
                >
                  {a === "accept" ? "Add to brand library" : "Dismiss"}
                </button>
              ))}
            </div>
          ))}
        </section>
      )}
      {row && (
        <Modal title={row.name + " scanner"} close={() => select("")}>
          <p>
            Scan public product pages or import local HTML, CSV and JSON. Parser
            v{row.parser_version}.{" "}
            <a href={row.terms} target="_blank" rel="noreferrer">
              Marketplace terms
            </a>{" "}
            ·{" "}
            <a href={row.robots} target="_blank" rel="noreferrer">
              Robots directives
            </a>
          </p>
          <div className="actions wrap">
            <button
              onClick={async () =>
                setSample(
                  await act(() =>
                    api("scanner/" + row.slug + "/fixture", space),
                  ),
                )
              }
            >
              <ScanLine size={15} /> Test synthetic fixture
            </button>
            <label className="button">
              <Upload size={15} /> Import capture
              <input
                className="scanner-file"
                type="file"
                accept=".csv,.json,.html"
                onChange={async (e) => {
                  const file = e.currentTarget.files?.[0];
                  e.currentTarget.value = "";
                  if (!file) return;
                  const result = await act(() =>
                    api(
                      "scanner/" +
                        row.slug +
                        "/import?format=" +
                        file.name.split(".").pop()?.toLowerCase(),
                      space,
                      "POST",
                      file,
                      true,
                    ),
                  );
                  if (result)
                    setReceipt(
                      result.created +
                        " added · " +
                        result.changed +
                        " updated · " +
                        result.unchanged +
                        " unchanged",
                    );
                }}
              />
            </label>
          </div>
          {receipt && <p role="status">{receipt}</p>}
          {sample && (
            <details open>
              <summary>Synthetic parser output</summary>
              <pre className="scanner-output">
                {JSON.stringify(sample, null, 2)}
              </pre>
            </details>
          )}
          <h3>Scan settings</h3>
          {mode === "feed" && !row.feed_available && (
            <p>
              {space === "demo"
                ? "Scheduled feeds run in the personal workspace."
                : "Set FLIPFINDER_SCANNER_DIR in .env and place authorized exports in its " +
                  row.slug +
                  " subfolder."}
            </p>
          )}
          <form
            key={row.slug}
            className="inlineform"
            onSubmit={async (e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              await act(
                () =>
                  api("scanner/" + row.slug, space, "PATCH", {
                    enabled: f.has("enabled"),
                    source: mode,
                    product_urls: String(f.get("urls") || "")
                      .split("\n")
                      .map((v) => v.trim())
                      .filter(Boolean),
                    page_budget: Number(
                      f.get("pages") || row.config.page_budget,
                    ),
                    interval_minutes: Number(f.get("interval")),
                    file_budget: Number(f.get("budget")),
                    queries: String(f.get("queries"))
                      .split("\n")
                      .map((s) => s.trim())
                      .filter(Boolean),
                    watchlist_modes: f.getAll("mode"),
                    max_price: f.get("price") || null,
                    category: f.get("category") || null,
                    region: f.get("region") || null,
                    distance_miles: f.get("distance") || null,
                  }),
                "Scan settings saved",
              );
            }}
          >
            <Field name="Collection source">
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="web">Public website</option>
                <option value="feed">Local feed folder</option>
              </select>
            </Field>
            <div hidden={mode !== "web"}>
              <Field name="Public product URLs (one per line)">
                <textarea
                  name="urls"
                  defaultValue={row.config.product_urls.join("\n")}
                />
              </Field>
              {row.category_discovery && (
                <p>
                  Leave URLs empty for{" "}
                  {row.slug === "craigslist"
                    ? "Bay Area clothing and accessories"
                    : "Depop men’s clothing"}{" "}
                  discovery.
                </p>
              )}
              <Field name="Target items per scan">
                <input
                  name="pages"
                  type="number"
                  min={1}
                  max={200}
                  defaultValue={row.config.page_budget}
                />
              </Field>
            </div>
            <Field name="Enable scheduled scanning">
              <input
                type="checkbox"
                name="enabled"
                defaultChecked={row.config.enabled}
                disabled={
                  space !== "personal" ||
                  (mode === "feed" && !row.feed_available)
                }
              />
            </Field>
            <Field name="Interval (minutes)">
              <input
                type="number"
                name="interval"
                min={1}
                max={1440}
                defaultValue={row.config.interval_minutes}
                required
              />
            </Field>
            <Field name="Files per scan">
              <input
                type="number"
                name="budget"
                min={1}
                max={40}
                defaultValue={row.config.file_budget}
                required
              />
            </Field>
            <Field name="Search phrases (one per line)">
              <textarea
                name="queries"
                defaultValue={row.config.queries.join("\n")}
              />
            </Field>
            {["known", "exploration", "misspelling"].map((m) => (
              <Field key={m} name={m + " watchlists"}>
                <input
                  type="checkbox"
                  name="mode"
                  value={m}
                  defaultChecked={row.config.watchlist_modes.includes(m)}
                />
              </Field>
            ))}
            {Object.entries({
              price: "Maximum USD price",
              category: "Category",
              region: "Pickup region",
              distance: "Maximum miles",
            }).map(([k, label]) => (
              <Field key={k} name={label}>
                <input
                  name={k}
                  type={["price", "distance"].includes(k) ? "number" : "text"}
                  min="0"
                  step="any"
                  defaultValue={
                    row.config[
                      { price: "max_price", distance: "distance_miles" }[k] || k
                    ] ?? ""
                  }
                />
              </Field>
            ))}
            <button>Save scan settings</button>
          </form>
          <div className="actions wrap">
            {[
              ["run", "Run now"],
              ["paused", "Pause"],
              ["stopped", "Stop"],
            ].map(([v, label]) => (
              <button
                key={v}
                disabled={!row.config.enabled}
                onClick={() =>
                  act(
                    () =>
                      api(
                        "scanner/" + row.slug + "/control?action=" + v,
                        space,
                        "POST",
                      ),
                    label + " recorded",
                  )
                }
              >
                {label}
              </button>
            ))}
          </div>
          <h3>Scan activity</h3>
          {row.status === "running" && row.progress && (
            <p role="status">
              {row.progress.parsed_products || 0} /{" "}
              {row.progress.target_products} items collected ·{" "}
              {row.progress.result_pages || 0} result pages ·{" "}
              {row.progress.failed_products || 0} item errors
            </p>
          )}
          <p>
            {row.unique} unique listings · {row.duplicates} unchanged records ·{" "}
            {row.opportunities} qualifying observations today
          </p>
          <p>
            Next scan {when(row.next_scan)} · Last failure{" "}
            {when(row.last_failure)} · Average run {row.average_ms ?? "—"} ms ·
            Target items per scan {row.config.page_budget}
          </p>
          {row.logs.length ? (
            row.logs.map((l: Row) => (
              <p key={l.started}>
                {when(l.started)} · {l.status} ·{" "}
                {l.page_requests != null
                  ? l.page_requests + " public page requests"
                  : l.files + " files"}{" "}
                · {l.created} new · {l.changed} changed{" "}
                {l.target_products && (
                  <>
                    {" "}
                    · {l.parsed_products || 0} / {l.target_products} items ·{" "}
                    {l.result_pages || 0} result pages ·{" "}
                    {l.failed_products || 0} item errors{" "}
                  </>
                )}
                {l.error && " · " + l.error}
                {l.recent_errors?.length > 0 && (
                  <small>{l.recent_errors.join(" · ")}</small>
                )}
              </p>
            ))
          ) : (
            <p>No feed runs recorded.</p>
          )}
        </Modal>
      )}
    </>
  );
}
