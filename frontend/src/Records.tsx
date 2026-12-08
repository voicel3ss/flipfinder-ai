import { Download, Plus, Tag } from "lucide-react";
import { useState } from "react";
import { form, Importer, MarketOptions, NumberField } from "./Analysis";
import { api, day, money, pct, Row, url } from "./api";
import { Badge, Empty, Field, Modal, Msg, Title, useData, useDesk } from "./ui";

export function Research() {
  const { space, act } = useDesk();
  const research = useData<Row>(
    "market-research",
    { state: {}, quotes: 0 },
    15000,
  );
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const { data, error } = useData<Row>(
    "comparables?limit=30&offset=" + offset + "&q=" + encodeURIComponent(q),
    { items: [], total: 0 },
  );
  const [editing, setEditing] = useState<Row | null>(null);
  const [salePhoto, setSalePhoto] = useState<File | null>(null);
  return (
    <>
      <Title
        title="Market research"
        sub="Review the completed transactions used to value your listings."
      >
        <button
          className="primary"
          onClick={() => {
            setEditing({});
            setSalePhoto(null);
          }}
        >
          <Plus size={15} />
          Add completed sale
        </button>
      </Title>
      <Importer kind="comparables" />
      <section className="panel padded">
        <h2>Market reference library</h2>
        <p>{research.data.detailed_quotes || 0} references checked against full product pages · {research.data.details?.status || "Pending"}</p>
        <p>
          {research.data.quotes} observed asking prices ·{" "}
          {research.data.state.status} · Last refresh{" "}
          {day(research.data.state.finished)}
        </p>
        <button
          onClick={() =>
            act(
              () => api("market-research/refresh", space, "POST"),
              "Market refresh queued",
            )
          }
        >
          Refresh market evidence
        </button>
        <p>
          Asking-price references support provisional estimates. Completed
          transactions below supply stronger resale evidence.
        </p>
        {research.data.state.errors?.map((error: string, i: number) => (
          <p key={i} className="hint">
            {error}
          </p>
        ))}
      </section>
      <section className="panel">
        <div className="panelhead">
          <h2>
            Comparable sales <Badge>{data.total}</Badge>
          </h2>
          <input
            aria-label="Search comparable sales"
            placeholder="Search sale titles…"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOffset(0);
            }}
          />
        </div>
        <Msg text={error} />
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Product</th>
                <th>Marketplace</th>
                <th>Sold</th>
                <th>Price</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {data.items.map((s: Row) => (
                <tr key={s.id}>
                  <td>
                    <b>{s.title}</b>
                    <small>{s.provenance}</small>
                  </td>
                  <td>{s.marketplace}</td>
                  <td>{day(s.sale_date)}</td>
                  <td>{money(s.sale_price, s.currency, 2)}</td>
                  <td>
                    <Badge tone={s.verified && !s.excluded ? "green" : ""}>
                      {s.excluded
                        ? "Excluded"
                        : s.verified
                          ? "Verified"
                          : "Unverified"}
                    </Badge>
                  </td>
                  <td>
                    <button
                      onClick={() => {
                        setEditing(s);
                        setSalePhoto(null);
                      }}
                    >
                      Edit
                    </button>
                    {s.image_keys?.length > 0 && (
                      <button
                        onClick={() =>
                          act(
                            () =>
                              api("index/comparable/" + s.id, space, "POST"),
                            "Comparable image indexed",
                          )
                        }
                      >
                        Index image
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!data.total && (
          <Empty>
            Add completed sales to start building valuation evidence.
          </Empty>
        )}
        <div className="pager">
          <button disabled={!offset} onClick={() => setOffset(offset - 30)}>
            Previous
          </button>
          <span>{data.total} sales</span>
          <button
            disabled={offset + 30 >= data.total}
            onClick={() => setOffset(offset + 30)}
          >
            Next
          </button>
        </div>
      </section>
      {editing && (
        <Modal
          title={editing.id ? "Edit comparable" : "Add completed sale"}
          close={() => setEditing(null)}
        >
          <form
            onSubmit={async (e) => {
              const f = form(e);
              const body = {
                ...Object.fromEntries(
                  Object.entries(f).filter(([, v]) => v !== ""),
                ),
                verified: f.verified === "on",
                excluded: f.excluded === "on",
              };
              const res = await act(async () => {
                const data: Row = { ...body };
                if (salePhoto)
                  data.image_keys = [
                    (await api("images", space, "POST", salePhoto, true)).key,
                  ];
                return editing.id
                  ? api("comparables/" + editing.id, space, "PATCH", data)
                  : api("import/comparables", space, "POST", [data]);
              }, "Completed sale saved");
              if (res) setEditing(null);
            }}
          >
            <div className="formgrid">
              {[
                "title",
                "brand",
                "model",
                "category",
                "size",
                "condition",
                "color",
                "style_code",
                "url",
                "provenance",
              ].map((k) => (
                <Field key={k} name={k.replace("_", " ")}>
                  <input
                    name={k}
                    defaultValue={editing[k]}
                    required={k === "title"}
                  />
                </Field>
              ))}
              <Field name="Marketplace">
                <select name="marketplace" defaultValue={editing.marketplace}>
                  <MarketOptions />
                </select>
              </Field>
              <NumberField
                label="Actual sale price"
                name="sale_price"
                value={editing.sale_price}
                required
              />
              <NumberField
                label="Buyer shipping revenue"
                name="shipping_revenue"
                value={editing.shipping_revenue}
              />
              <Field name="Sale date">
                <input
                  type="date"
                  name="sale_date"
                  defaultValue={editing.sale_date}
                  required
                />
              </Field>
              <Field name="Currency">
                <input
                  name="currency"
                  defaultValue={editing.currency || "USD"}
                  required
                />
              </Field>
            </div>
            <Field name="Authorized product photo">
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setSalePhoto(e.target.files?.[0] || null)}
              />
            </Field>
            <label className="check">
              <input
                type="checkbox"
                name="verified"
                defaultChecked={editing.verified}
              />
              I verified this completed transaction
            </label>
            <label className="check">
              <input
                type="checkbox"
                name="excluded"
                defaultChecked={editing.excluded}
              />
              Exclude from valuations
            </label>
            <button className="primary">Save completed sale</button>
          </form>
        </Modal>
      )}
    </>
  );
}

export function Watchlists() {
  const { space, act } = useDesk();
  const { data: brands, error } = useData<Row[]>("brands", []);
  const { data: watches } = useData<Row[]>("watchlists", []);
  const [editing, setEditing] = useState<Row | null>(null);
  const [kind, setKind] = useState("brand");
  const [q, setQ] = useState("");
  const edit = (k: string, r: Row) => {
    setKind(k);
    setEditing(r);
  };
  return (
    <>
      <Title
        title="Watchlists"
        sub="Set the products and broad discovery queries used during scans."
      >
        <button onClick={() => edit("brand", {})}>
          <Tag size={15} />
          Add brand
        </button>
        <button className="primary" onClick={() => edit("watchlist", {})}>
          <Plus size={15} />
          New watchlist
        </button>
      </Title>
      <Msg text={error} />
      <div className="watchgrid">
        {watches.map((w) => (
          <section key={w.id} className="panel">
            <div className="panelhead">
              <div>
                <Badge tone={w.enabled ? "green" : ""}>
                  {w.enabled ? "Enabled" : "Paused"}
                </Badge>
                <h2>{w.name}</h2>
              </div>
              <button onClick={() => edit("watchlist", w)}>Edit</button>
            </div>
            <div className="pills">
              {w.queries.map((v: string) => (
                <Badge key={v}>{v}</Badge>
              ))}
            </div>
          </section>
        ))}
      </div>
      <section className="panel">
        <div className="panelhead">
          <h2>
            Brand library <Badge>{brands.length}</Badge>
          </h2>
          <input
            aria-label="Find brand"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Find brand…"
          />
        </div>
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Brand</th>
                <th>Family</th>
                <th>Aliases</th>
                <th>Priority</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {brands
                .filter((b) => b.name.toLowerCase().includes(q.toLowerCase()))
                .map((b) => (
                  <tr key={b.id}>
                    <td>{b.name}</td>
                    <td>{b.group}</td>
                    <td>{b.aliases.join(", ") || "—"}</td>
                    <td>{b.priority}</td>
                    <td>
                      <button onClick={() => edit("brand", b)}>Edit</button>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </section>
      {editing && (
        <Modal title={"Edit " + kind} close={() => setEditing(null)}>
          <form
            onSubmit={async (e) => {
              const f = form(e);
              let data: Row = { name: f.name };
              if (kind === "watchlist")
                data = {
                  ...data,
                  queries: f.queries
                    .split("\n")
                    .map((x) => x.trim())
                    .filter(Boolean),
                  mode: f.mode,
                  enabled: f.enabled === "on",
                };
              else {
                data = {
                  ...data,
                  group: f.group,
                  priority: Number(f.priority),
                  max_price: f.max_price || null,
                };
                for (const k of [
                  "aliases",
                  "families",
                  "collaborations",
                  "style_codes",
                  "visual_features",
                  "risk_indicators",
                ])
                  data[k] = f[k]
                    .split(",")
                    .map((v) => v.trim())
                    .filter(Boolean);
              }
              const res = await act(
                () =>
                  api(
                    kind === "brand" ? "brands" : "watchlists",
                    space,
                    "POST",
                    data,
                  ),
                "Saved",
              );
              if (res) setEditing(null);
            }}
          >
            <div className="formgrid">
              <Field name="Name">
                <input
                  name="name"
                  required
                  defaultValue={editing.name}
                  readOnly={!!editing.id}
                />
              </Field>
              {kind === "brand" ? (
                <>
                  <Field name="Group">
                    <input
                      name="group"
                      required
                      defaultValue={editing.group || "Custom"}
                    />
                  </Field>
                  <NumberField
                    name="max_price"
                    label="Maximum purchase price"
                    value={editing.max_price}
                  />
                  <Field name="Priority (0–5)">
                    <input
                      type="number"
                      name="priority"
                      min={0}
                      max={5}
                      defaultValue={editing.priority ?? 2}
                    />
                  </Field>
                  {[
                    "aliases",
                    "families",
                    "collaborations",
                    "style_codes",
                    "visual_features",
                    "risk_indicators",
                  ].map((k) => (
                    <Field
                      key={k}
                      name={k.replace("_", " ") + " (comma-separated)"}
                    >
                      <textarea
                        name={k}
                        defaultValue={editing[k]?.join(", ")}
                      />
                    </Field>
                  ))}
                </>
              ) : (
                <>
                  <Field name="Discovery mode">
                    <select name="mode" defaultValue={editing.mode}>
                      <option value="known">Known product</option>
                      <option value="exploration">Hidden gem</option>
                      <option value="misspelling">
                        Misspellings & aliases
                      </option>
                    </select>
                  </Field>
                  <Field name="One search per line">
                    <textarea
                      name="queries"
                      required
                      defaultValue={editing.queries?.join("\n")}
                    />
                  </Field>
                  <label className="check">
                    <input
                      type="checkbox"
                      name="enabled"
                      defaultChecked={editing.enabled ?? true}
                    />
                    Enabled
                  </label>
                </>
              )}
            </div>
            <button className="primary">Save {kind}</button>
          </form>
        </Modal>
      )}
    </>
  );
}

export function Ledger({ sold }: { sold: boolean }) {
  const { space, act, go } = useDesk();
  const { data: stock, error } = useData<Row[]>("inventory", []);
  const { data: sales } = useData<Row[]>("sales", []);
  const [item, setItem] = useState<Row | null>(null);
  const [listing, setListing] = useState<Row | null>(null);
  const { data: performance } = useData<Row[]>("performance", []);
  const rows = sold ? sales : stock;
  const unsold = stock.filter((r) => r.status !== "Sold");
  const usd = sales.filter((r) => r.currency === "USD");
  const agg = (key: string) =>
    Object.entries(
      usd.reduce(
        (acc: Row, r) => (
          (acc[r[key] || "Unknown"] =
            (acc[r[key] || "Unknown"] || 0) + Number(r.realized_profit)),
          acc
        ),
        {},
      ),
    );
  return (
    <>
      <Title
        title={sold ? "Sales history" : "Inventory"}
        sub={
          sold
            ? "Actual proceeds, realized profit, and prediction accuracy."
            : "Track purchase costs, holding periods, and resale status."
        }
      >
        <a
          className="button"
          href={url("export/" + (sold ? "sales" : "inventory") + ".csv", space)}
        >
          <Download size={15} />
          Export CSV
        </a>
      </Title>
      <Msg text={error} />
      <div className="kpis">
        {(sold
          ? [
              ["Recorded sales", sales.length],
              [
                "Realized profit · USD",
                money(usd.reduce((n, r) => n + Number(r.realized_profit), 0)),
              ],
              [
                "Average days held",
                sales.length
                  ? Math.round(
                      sales.reduce((n, r) => n + r.days_held, 0) / sales.length,
                    )
                  : "—",
              ],
              [
                "Average realized ROI",
                pct(
                  sales.some((r) => r.realized_roi != null)
                    ? sales.reduce((n, r) => n + Number(r.realized_roi), 0) /
                        sales.filter((r) => r.realized_roi != null).length
                    : null,
                ),
              ],
            ]
          : [
              ["Items purchased", stock.length],
              ["Unsold inventory", unsold.length],
              [
                "Invested in stock · USD",
                money(
                  unsold
                    .filter((r) => r.currency === "USD")
                    .reduce((n, r) => n + Number(r.actual_cost), 0),
                ),
              ],
              ["Sold", sales.length],
            ]
        ).map(([label, v]) => (
          <div className="kpi" key={label}>
            <small>{label}</small>
            <strong>{v}</strong>
          </div>
        ))}
      </div>
      <section className="panel">
        <div className="panelhead">
          <h2>{sold ? "Completed sales" : "Purchase ledger"}</h2>
        </div>
        {!rows.length ? (
          <Empty>
            {sold
              ? "Record a sale from an inventory item."
              : "Record a purchase from an opportunity to start your inventory."}{" "}
            <button
              className="textbutton"
              onClick={() => go(sold ? "Inventory" : "Opportunities")}
            >
              {sold ? "Open inventory" : "Browse opportunities"} →
            </button>
          </Empty>
        ) : (
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Item</th>
                  <th>Acquired</th>
                  <th>Actual cost</th>
                  <th>{sold ? "Sale price" : "Status"}</th>
                  <th>{sold ? "Realized profit" : "Actions"}</th>
                  {sold && <th>Predicted price</th>}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <b>{r.title}</b>
                      <small>{r.marketplace}</small>
                    </td>
                    <td>{day(r.purchase_date)}</td>
                    <td>{money(r.actual_cost, r.currency, 2)}</td>
                    <td>
                      {sold ? (
                        money(r.sale_price, r.currency, 2)
                      ) : (
                        <Badge>{r.status}</Badge>
                      )}
                    </td>
                    <td>
                      {sold
                        ? money(r.realized_profit, r.currency, 2)
                        : r.status !== "Sold" && (
                            <div className="actions">
                              <button onClick={() => setListing(r)}>
                                Edit
                              </button>
                              <button onClick={() => setItem(r)}>
                                Record sale
                              </button>
                            </div>
                          )}
                    </td>
                    {sold && <td>{money(r.predicted, r.currency, 2)}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {sold && usd.length > 0 && (
        <div className="watchgrid">
          {["brand", "marketplace", "category"].map((k) => (
            <section className="panel" key={k}>
              <div className="panelhead">
                <h2>Realized profit by {k}</h2>
              </div>
              <div className="statrows">
                {agg(k).map(([v, n]) => (
                  <p key={v}>
                    {v}
                    <b>{money(n)}</b>
                  </p>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
      {sold && performance.length > 0 && (
        <section className="panel">
          <div className="panelhead">
            <h2>Monthly resale performance</h2>
          </div>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Month</th>
                  <th>Currency</th>
                  <th>Sales</th>
                  <th>Realized profit</th>
                  <th>Predictions recorded</th>
                  <th>Mean absolute price error</th>
                </tr>
              </thead>
              <tbody>
                {performance.map((r) => (
                  <tr key={r.month + r.currency}>
                    <td>{r.month}</td>
                    <td>{r.currency}</td>
                    <td>{r.sales}</td>
                    <td>{money(r.profit, r.currency, 2)}</td>
                    <td>{r.paired_predictions}</td>
                    <td>{money(r.mean_absolute_error, r.currency, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {listing && (
        <Modal title="Update inventory" close={() => setListing(null)}>
          <form
            onSubmit={async (e) => {
              const f = form(e);
              const res = await act(
                () =>
                  api(
                    "inventory/" + listing.id,
                    space,
                    "PATCH",
                    Object.fromEntries(
                      Object.entries(f).filter(([, v]) => v !== ""),
                    ),
                  ),
                "Inventory updated",
              );
              if (res) setListing(null);
            }}
          >
            <div className="formgrid">
              <Field name="Status">
                <select name="status" defaultValue={listing.status}>
                  <option>In stock</option>
                  <option>Listed</option>
                </select>
              </Field>
              <Field name="Listed date">
                <input
                  type="date"
                  name="listed_date"
                  defaultValue={listing.listed_date}
                />
              </Field>
              <NumberField
                name="asking_price"
                label="Resale asking price"
                value={listing.asking_price}
              />
              <Field name="Resale platform">
                <select
                  name="resale_platform"
                  defaultValue={listing.resale_platform}
                >
                  <MarketOptions />
                </select>
              </Field>
            </div>
            <button className="primary">Save inventory</button>
          </form>
        </Modal>
      )}
      {item && (
        <Modal title="Record completed sale" close={() => setItem(null)}>
          <h3>{item.title}</h3>
          <form
            onSubmit={async (e) => {
              const f = form(e);
              const res = await act(
                () =>
                  api("sales", space, "POST", { ...f, inventory_id: item.id }),
                "Sale and realized profit recorded",
              );
              if (res) setItem(null);
            }}
          >
            <div className="formgrid">
              <Field name="Resale marketplace">
                <select name="marketplace">
                  <MarketOptions />
                </select>
              </Field>
              <Field name="Sale date">
                <input
                  name="sale_date"
                  type="date"
                  defaultValue={new Date().toLocaleDateString("en-CA")}
                  required
                />
              </Field>
              {[
                ["sale_price", "Actual sale price"],
                ["fees", "Actual selling fees"],
                ["shipping_cost", "Seller shipping expense"],
                ["shipping_revenue", "Buyer shipping paid"],
                ["other_costs", "Other expenses"],
              ].map(([k, l]) => (
                <NumberField
                  key={k}
                  name={k}
                  label={l}
                  value={k === "sale_price" ? undefined : "0"}
                  required
                />
              ))}
            </div>
            <button className="primary">Save sale</button>
          </form>
        </Modal>
      )}
    </>
  );
}
