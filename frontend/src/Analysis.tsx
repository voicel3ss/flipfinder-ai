import {
  Bookmark,
  ClipboardPlus,
  Download,
  EyeOff,
  FileUp,
  ScanEye,
  ShoppingBag,
  Upload,
} from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { api, day, markets, money, pct, Row, url } from "./api";
import {
  Badge,
  Field,
  LinkOut,
  Modal,
  Msg,
  Photo,
  Title,
  useData,
  useDesk,
} from "./ui";
export const form = (e: FormEvent<HTMLFormElement>) => {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as Record<
    string,
    string
  >;
};
export function MarketOptions() {
  return (
    <>
      {markets.map((m) => (
        <option key={m}>{m}</option>
      ))}
    </>
  );
}
export function NumberField({
  label,
  name,
  value,
  required = false,
}: {
  label: string;
  name: string;
  value?: string;
  required?: boolean;
}) {
  return (
    <Field name={label}>
      <input
        name={name}
        type="number"
        step=".01"
        min="0"
        defaultValue={value}
        required={required}
        placeholder="Unknown"
      />
    </Field>
  );
}

export function Importer({ kind }: { kind: "listings" | "comparables" }) {
  const { space, act } = useDesk();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState("");
  return (
    <section className="panel">
      <div className="panelhead">
        <div className="htitle">
          <FileUp size={18} />
          <h2>Import {kind === "listings" ? "listings" : "completed sales"}</h2>
        </div>
        <a
          href={url("templates/" + kind + ".csv", space)}
          className="textbutton"
        >
          <Download size={14} />
          CSV template
        </a>
      </div>
      <div className="padded">
        <p className="hint">
          {kind === "comparables"
            ? "Include the actual sale price, sale date, source and verification status."
            : "Include marketplace and title. Leave unknown costs empty."}{" "}
          Upload CSV or a JSON array, up to 4 MiB.
        </p>
        <div className="toolbar bare">
          <input
            aria-label={"Import " + kind + " file"}
            type="file"
            accept=".csv,.json"
            onChange={(e) => {
              setFile(e.target.files?.[0] || null);
              setResult("");
            }}
          />
          <button
            className="button"
            disabled={!file}
            onClick={() =>
              act(async () => {
                if (!file) return;
                const type = file.name.toLowerCase().endsWith(".csv")
                  ? "csv"
                  : "json";
                const r = await api(
                  "import/" + kind + "?format=" + type,
                  space,
                  "POST",
                  file,
                  true,
                );
                setResult(
                  r.created + " created · " + r.duplicates + " duplicates",
                );
              })
            }
          >
            <Upload size={14} />
            Import file
          </button>
        </div>
        {result && (
          <p role="status" className="positive">
            {result}
          </p>
        )}
      </div>
    </section>
  );
}

export function Analyzer() {
  const { space, act, open } = useDesk();
  const [images, setImages] = useState<File[]>([]);
  async function submit(e: FormEvent<HTMLFormElement>) {
    const v = form(e);
    await act(async () => {
      if (images.length > 8) throw Error("Choose up to eight images");
      const keys = [];
      for (const file of images) {
        const res = await api("images", space, "POST", file, true);
        keys.push(res.key);
      }
      const obj = Object.fromEntries(
        Object.entries(v).filter(([, val]) => val !== ""),
      );
      const item = await api("analyze", space, "POST", {
        ...obj,
        image_keys: keys,
      });
      open(item.id);
    });
  }
  return (
    <>
      <Title
        title="Manual analyzer"
        sub="Evaluate a listing against completed sales in this workspace."
      />
      <form className="panel" onSubmit={submit}>
        <div className="panelhead">
          <div className="htitle">
            <ClipboardPlus size={18} />
            <h2>Listing details</h2>
          </div>
          <Badge>Local analysis</Badge>
        </div>
        <div className="formgrid padded">
          <Field name="Listing title">
            <input
              name="title"
              required
              maxLength={250}
              placeholder="e.g. Brown canvas work jacket"
            />
          </Field>
          <Field name="Source marketplace">
            <select name="marketplace">
              <MarketOptions />
            </select>
          </Field>
          <Field name="Description">
            <textarea
              name="description"
              placeholder="Seller description and visible details"
            />
          </Field>
          <Field name="Product photos or screenshots">
            <input
              aria-label="Product photos or screenshots"
              type="file"
              accept="image/png,image/jpeg,image/webp"
              multiple
              onChange={(e) => setImages(Array.from(e.target.files || []))}
            />
          </Field>
          {[
            "Brand",
            "Model",
            "Category",
            "Size",
            "Color",
            "Condition",
            "Style code",
            "Provenance",
          ].map((k) => (
            <Field name={k} key={k}>
              <input
                name={k.toLowerCase().replace(" ", "_")}
                placeholder={k === "Provenance" ? "Manual entry" : "Optional"}
              />
            </Field>
          ))}
          <Field name="Original listing URL">
            <input type="url" name="url" placeholder="https://…" />
          </Field>
          <Field name="Resale destination">
            <select name="destination">
              <option value="">Compare all eligible markets</option>
              <MarketOptions />
            </select>
          </Field>
          <Field name="Currency">
            <input
              name="currency"
              defaultValue="USD"
              required
              pattern="[A-Z]{3}"
              maxLength={3}
            />
          </Field>
          {[
            ["asking_price", "Purchase price"],
            ["shipping", "Inbound shipping"],
            ["package_weight_oz", "Packed weight (oz, including packaging)"],
            ["purchase_tax", "Purchase tax"],
            ["buyer_fees", "Buyer fees"],
            ["cleaning", "Cleaning and repairs"],
          ].map(([k, l]) => (
            <NumberField key={k} name={k} label={l} />
          ))}
          <p className="hint full">
            Enter 0 for a known zero cost. Blank costs keep projected profit
            unknown.
          </p>
        </div>
        <div className="formfooter">
          <button className="button primary">
            <ScanEye size={16} />
            Analyze listing
          </button>
        </div>
      </form>
      <Importer kind="listings" />
      <Importer kind="comparables" />
    </>
  );
}

export function Detail({ id, close }: { id: number; close: () => void }) {
  const { space, act, version } = useDesk();
  const { data: original, error } = useData<Row>("opportunities/" + id, {});
  const [changes, setChanges] = useState<Row>({});
  const [preview, setPreview] = useState<Row | null>(null);
  const [warning, setWarning] = useState("");
  const [reference, setReference] = useState<Row | null>(null);
  const [buy, setBuy] = useState(false);
  const [similar, setSimilar] = useState<Row[] | null>(null);
  useEffect(() => {
    setChanges({});
    setPreview(null);
  }, [id, version]);
  useEffect(() => {
    if (!Object.keys(changes).length) return;
    let live = true;
    const timer = setTimeout(
      () =>
        api("opportunities/" + id + "/preview", space, "POST", changes)
          .then((r) => {
            if (live) {
              setPreview(r);
              setWarning("");
            }
          })
          .catch((e) => live && setWarning(e.message)),
      180,
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [id, changes, space]);
  const r = preview || original;
  const patch = (v: Row) =>
    act(() => api("listings/" + id, space, "PATCH", v), "Listing updated");
  const symbol = (v: unknown) => money(v, r.currency, 2);
  return (
    <Modal title="Opportunity details" close={close}>
      <Msg text={error || warning} />
      {r.id && (
        <>
          <div className="detailintro">
            <Photo r={r} />
            <div>
              <div className="pills slim">
                <Badge>{r.marketplace}</Badge>
                <Badge tone={r.high_confidence ? "green" : "amber"}>
                  {r.opportunity_status}
                </Badge>
              </div>
              <h2>{r.title}</h2>
              <p>
                {[r.brand, r.model, r.size, r.condition]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              <small>
                {r.provenance} · Discovered {day(r.discovered)}
              </small>
            </div>
          </div>
          <div className="actions wrap">
            <LinkOut href={r.url} />
            <button onClick={() => patch({ saved: !r.saved })}>
              <Bookmark size={14} />
              {r.saved ? "Unsave" : "Save"}
            </button>
            <button onClick={() => patch({ dismissed: !r.dismissed })}>
              <EyeOff size={14} />
              {r.dismissed ? "Restore" : "Dismiss"}
            </button>
            {!r.purchased && (
              <button className="primary" onClick={() => setBuy(!buy)}>
                <ShoppingBag size={14} />
                Record purchase
              </button>
            )}
          </div>
          {r.price_history?.length > 0 && (
            <details>
              <summary>Observed prices and availability</summary>
              {r.price_history.map((h: Row) => (
                <p key={h.observed}>
                  {new Date(h.observed).toLocaleString()} ·{" "}
                  {money(
                    h.current.current_bid ?? h.current.asking_price,
                    h.current.currency,
                    2,
                  )}{" "}
                  {h.percent != null && " (" + h.percent + "%)"} ·{" "}
                  {h.current.availability} · Shipping{" "}
                  {money(h.current.shipping, h.current.currency, 2)} ·{" "}
                  {h.source}
                </p>
              ))}
            </details>
          )}
          {r.physical_sources?.length > 1 && (
            <details>
              <summary>Other sources · lowest asking price first</summary>
              {r.physical_sources.map((s: Row, i: number) => (
                <p key={i}>
                  {s.marketplace} · {symbol(s.price)} <LinkOut href={s.url} />
                </p>
              ))}
            </details>
          )}
          {buy && (
            <form
              className="inlineform"
              onSubmit={async (e) => {
                const f = form(e);
                const result = await act(
                  () =>
                    api("inventory", space, "POST", {
                      listing_id: id,
                      actual_cost: f.actual_cost,
                      purchase_date: f.purchase_date,
                    }),
                  "Purchase added to inventory",
                );
                if (result) setBuy(false);
              }}
            >
              <NumberField
                name="actual_cost"
                label="Actual all-in acquisition cost"
                value={r.acquisition ?? ""}
                required
              />
              <Field name="Purchase date">
                <input
                  name="purchase_date"
                  type="date"
                  defaultValue={new Date().toLocaleDateString("en-CA")}
                  required
                />
              </Field>
              <button>Confirm purchase record</button>
            </form>
          )}
          <div className="summarygrid detailmetrics">
            {[
              ["Expected resale", symbol(r.expected)],
              ["Expected net profit", symbol(r.profit)],
              ["Return on cost", pct(r.roi)],
              ["Opportunity score", r.score + "/100"],
            ].map(([k, v]) => (
              <div key={k}>
                <small>{k}</small>
                <b>{v}</b>
              </div>
            ))}
          </div>
          <h3>Valuation evidence</h3>
          <p className="hint">
            {r.expected == null
              ? "Insufficient market evidence for a resale estimate."
              : r.method}{" "}
            {r.verified_count} verified of {r.comparable_count} matched sales.
            Evidence score {r.confidence}/100.
            {r.comparable_date_range?.length === 2 &&
              " Sale dates " +
                day(r.comparable_date_range[0]) +
                " to " +
                day(r.comparable_date_range[1]) +
                "."}
          </p>
          {r.valuation_basis && (
            <p>
              <Badge
                tone={
                  r.valuation_basis === "Active asking prices" ? "amber" : ""
                }
              >
                {r.valuation_basis}
              </Badge>
            </p>
          )}
          {r.market_references?.length > 0 && (
            <details open>
              <summary>
                Market asking-price evidence ({r.market_reference_count})
              </summary>
              <p>
                Observed median {symbol(r.market_asking_median)}. These listings
                show seller asking prices. Negotiation, shipping and sale timing
                can change the result.
              </p>
              {r.market_references.map((q: Row) => (
                <p key={q.url}>
                  <a href={q.url} target="_blank" rel="noreferrer">
                    {q.title}
                  </a>{" "}
                  · {symbol(q.asking_price)} ·{" "}
                  {q.condition || "Condition unreported"} · Observed{" "}
                  {day(q.observed || q.last_checked)}
                </p>
              ))}
            </details>
          )}
          {r.cost_assumptions?.length > 0 && (
            <details open>
              <summary>Estimated expenses and sources</summary>
              {r.cost_assumptions.map((c: Row) => (
                <p key={c.field}>
                  {c.field.replaceAll("_", " ")} · {symbol(c.amount)} (
                  {symbol(c.low)}–{symbol(c.high)}) · {c.basis}{" "}
                  {c.source && (
                    <a href={c.source} target="_blank" rel="noreferrer">
                      Source
                    </a>
                  )}
                </p>
              ))}
            </details>
          )}
          <div className="statrows">
            <p>
              Conservative → optimistic resale{" "}
              <b>
                {symbol(r.conservative)} → {symbol(r.optimistic)}
              </b>
            </p>
            <p>
              Conservative → optimistic profit{" "}
              <b>
                {symbol(r.conservative_profit)} → {symbol(r.optimistic_profit)}
              </b>
            </p>
            <p>
              Recommended maximum {r.auction ? "auction bid" : "purchase price"}{" "}
              <b>{symbol(r.recommended_max)}</b>
            </p>
            <p>
              Break-even sale price <b>{symbol(r.break_even)}</b>
            </p>
            <p>
              Demand · {r.recent_sales} sales / {r.demand_window} days{" "}
              <b>{r.demand}</b>
            </p>
            <p>
              Median observed time to sale{" "}
              <b>
                {r.observed_days == null
                  ? "Unknown"
                  : r.observed_days + " days"}
              </b>
            </p>
            {r.auction && (
              <p>
                Auction closes{" "}
                <b>
                  {r.auction_end
                    ? new Date(r.auction_end).toLocaleString()
                    : "Unknown"}
                </b>
              </p>
            )}
            {r.destination && (
              <p>
                Matching active listings in your {r.destination} data{" "}
                <b>{r.active_competition?.[r.destination] ?? 0}</b>
              </p>
            )}
          </div>
          {r.expected == null && (
            <>
              <button
                onClick={() =>
                  act(async () =>
                    setReference(
                      await api(
                        "opportunities/" + id + "/asking-reference",
                        space,
                      ),
                    ),
                  )
                }
              >
                Show speculative asking-price reference
              </button>
              {reference && (
                <p className="hint">
                  {reference.type}: {symbol(reference.median_ask)} from{" "}
                  {reference.count} active listings. {reference.limitation}
                </p>
              )}
            </>
          )}
          <h3>Purchase assumptions</h3>
          <div className="formgrid compact">
            {[
              ["asking_price", "Ask"],
              ["shipping", "Inbound shipping"],
              ["package_weight_oz", "Packed weight (oz, including packaging)"],
              ["purchase_tax", "Purchase tax"],
              ["buyer_fees", "Buyer fees"],
              ["cleaning", "Repairs"],
            ].map(([k, l]) => (
              <Field name={l} key={k}>
                <input
                  aria-label={l + " assumption"}
                  type="number"
                  min="0"
                  step=".01"
                  value={(k in changes ? changes[k] : original[k]) ?? ""}
                  placeholder="Unknown"
                  onChange={(e) =>
                    setChanges({ ...changes, [k]: e.target.value || null })
                  }
                />
              </Field>
            ))}
            <Field name="Destination">
              <select
                value={
                  ("destination" in changes
                    ? changes.destination
                    : original.intended_destination) || ""
                }
                onChange={(e) =>
                  setChanges({
                    ...changes,
                    destination: e.target.value || null,
                  })
                }
              >
                <option value="">Compare destinations</option>
                <MarketOptions />
              </select>
            </Field>
          </div>
          <button
            disabled={!Object.keys(changes).length}
            onClick={() => patch(changes)}
          >
            Save assumptions
          </button>
          <h3>Destination comparison</h3>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Market</th>
                  <th>Resale</th>
                  <th>Selling costs</th>
                  <th>Net proceeds</th>
                </tr>
              </thead>
              <tbody>
                {r.alternatives.map((a: Row) => (
                  <tr key={a.destination}>
                    <td>
                      {a.destination}
                      {r.destination === a.destination ? " ✓" : ""}
                    </td>
                    <td>{symbol(a.expected)}</td>
                    <td>{symbol(a.selling_costs)}</td>
                    <td>{symbol(a.net_proceeds)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="hint">
            {r.fee_source?.startsWith("https://") ? <a href={r.fee_source} target="_blank" rel="noreferrer">Published fee schedule</a> : r.fee_source || "No eligible destination."}{" "}
            {r.fee_assumptions}{" "}
            {r.fee_source && !r.fee_verified
              ? "Fee schedule is unverified."
              : ""}
          </p>
          <details>
            <summary>Fee breakdown and score factors</summary>
            <div className="statrows">
              {Object.entries(r.fee_breakdown || {}).map(([k, v]) => (
                <p key={k}>
                  {k.replace("_", " ")}
                  <b>{symbol(v)}</b>
                </p>
              ))}
              {Object.entries(r.breakdown || {}).map(([k, v]) => (
                <p key={k}>
                  {k}
                  <b>{String(v)} points</b>
                </p>
              ))}
            </div>
          </details>
          <details open>
            <summary>Completed-sale comparables ({r.comparable_count})</summary>
            <div className="tablewrap">
              <table>
                <thead>
                  <tr>
                    <th>Completed sale</th>
                    <th>Date</th>
                    <th>Price</th>
                    <th>Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {r.comparables.map((s: Row) => (
                    <tr key={s.id}>
                      <td>
                        {s.image_keys?.length > 0 && (
                          <img
                            className="photo"
                            src={url("images/" + s.image_keys[0], space)}
                            alt="Comparable product"
                          />
                        )}
                        {s.url ? (
                          <a href={s.url} target="_blank" rel="noreferrer">
                            {s.title}
                          </a>
                        ) : (
                          s.title
                        )}
                        <small>
                          {s.marketplace} · {s.provenance}
                        </small>
                      </td>
                      <td>{day(s.sale_date)}</td>
                      <td>{symbol(s.sale_price)}</td>
                      <td>{s.verified ? "Verified" : "Unverified"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
          <h3>Product identification</h3>
          <p>{r.description || "No seller description supplied."}</p>
          {(r.image_keys?.length > 0 || r.image_urls?.length > 0) && (
            <div className="gallery">
              {[
                ...(r.image_keys || []).map((k: string) =>
                  url("images/" + k, space),
                ),
                ...(r.image_urls || [])
                  .slice(r.photo_attempt_url && r.image_keys?.length ? 1 : 0)
                  .filter((u: string) => {
                    try {
                      return new URL(u).protocol === "https:";
                    } catch {
                      return false;
                    }
                  }),
              ].map((src: string) => (
                <img
                  key={src}
                  src={src}
                  loading="lazy"
                  referrerPolicy="no-referrer"
                  alt={r.title + " product view"}
                />
              ))}
            </div>
          )}
          <p className="hint">
            Vision status: {r.ai_status}.{" "}
            {r.ai_model ||
              "Text and user-supplied attributes are available offline."}
          </p>
          <div className="actions wrap">
            {r.provenance?.startsWith("eBay Browse") &&
              r.image_urls?.length > 0 &&
              !r.image_keys?.length && (
                <button
                  onClick={() =>
                    act(
                      () =>
                        api("listings/" + id + "/cache-image", space, "POST"),
                      "Marketplace photo cached locally",
                    )
                  }
                >
                  Cache eBay photo
                </button>
              )}
            {r.image_keys?.length > 0 && (
              <button
                onClick={() =>
                  act(
                    () => api("index/listing/" + id, space, "POST"),
                    "Embedding indexed",
                  )
                }
              >
                Index with OpenCLIP
              </button>
            )}
            <button
              disabled={!r.image_keys?.length}
              onClick={() =>
                act(
                  () => api("listings/" + id + "/vision", space, "POST"),
                  "Vision analysis queued. View progress in AI Performance.",
                )
              }
            >
              <ScanEye size={15} />
              Run local vision
            </button>
            <button
              onClick={() =>
                act(async () => {
                  setSimilar(await api("similar/" + id, space));
                })
              }
            >
              Find visually similar items
            </button>
          </div>
          {r.vision && (
            <>
              <p>{r.vision.reasoning_summary}</p>
              <div className="statrows">
                {[
                  ["Model", r.vision.possible_model],
                  ["Category", r.vision.category],
                  ["Condition", r.vision.condition],
                  ["Visible tag text", r.vision.tag_text?.join(", ")],
                  ["Style codes", r.vision.style_codes?.join(", ")],
                  ["Country of origin", r.vision.origin],
                  ["Material", r.vision.material],
                  ["Collaboration", r.vision.collaboration],
                  [
                    "Vintage indicators",
                    r.vision.vintage_indicators?.join(", "),
                  ],
                  ["Authenticity concerns", r.vision.warning_signs?.join(", ")],
                ]
                  .filter(([, value]) => Boolean(value))
                  .map(([label, value]) => (
                    <p key={label}>
                      {label}
                      <b>{value}</b>
                    </p>
                  ))}
              </div>
              <div className="pills">
                {[
                  ...r.vision.features,
                  ...r.vision.defects,
                  ...r.vision.alternative_identities,
                ].map((v: string, i: number) => (
                  <Badge key={i}>{v}</Badge>
                ))}
              </div>
              {r.vision.brand_candidates?.map((b: Row) => (
                <button
                  key={b.brand}
                  onClick={() =>
                    patch({ brand: b.brand, model: r.vision.possible_model })
                  }
                >
                  Use {b.brand} · heuristic {pct(b.confidence * 100)}
                </button>
              ))}
            </>
          )}
          {similar && (
            <p>
              {similar
                .map(
                  (s) => s.title + " (" + s.method + " " + s.similarity + ")",
                )
                .join(" · ") || "No indexed comparison images."}
            </p>
          )}
          <h3>Manual review</h3>
          <div className="pills slim">
            {r.risks.map((f: string) => (
              <Badge tone="amber" key={f}>
                {f}
              </Badge>
            ))}
          </div>
          {[
            "Verify product identity, size and condition",
            "Inspect tags and construction for authenticity concerns",
            "Confirm availability, shipping and current seller fees",
          ].map((v) => (
            <label className="check" key={v}>
              <input type="checkbox" />
              {v}
            </label>
          ))}
        </>
      )}
    </Modal>
  );
}
