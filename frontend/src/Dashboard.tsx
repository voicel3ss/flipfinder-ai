import {
  ArrowDownUp,
  ArrowRight,
  Boxes,
  CircleDollarSign,
  ClipboardPlus,
  Focus,
  Layers3,
  Radio,
  ScanLine,
  SlidersHorizontal,
  Target,
  TrendingUp,
} from "lucide-react";
import { useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { day, money, pct, Row } from "./api";
import {
  Badge,
  Empty,
  Field,
  Msg,
  Photo,
  ProductTable,
  Rank,
  Title,
  useData,
  useDesk,
} from "./ui";

export function Overview() {
  const { go, space } = useDesk();
  const { data: d, error, loading } = useData<Row>("dashboard", {});
  const [days, setDays] = useState(14);
  const { data: ai } = useData<Row>("ai/status", {});
  const { data: connections } = useData<Row[]>("marketplaces", []);
  const history = (d.history || []).slice(-days);
  const cats = Object.entries(d.categories || {})
    .sort((a, b) => Number(b[1]) - Number(a[1]))
    .slice(0, 5);
  const kpis = [
    {
      label: "Listings evaluated",
      value: d.evaluated,
      sub: (d.scanned_week ?? "—") + " scanned this week",
      icon: ScanLine,
    },
    {
      label: "Qualified opportunities",
      value: d.high_confidence,
      sub: "Meet your buying criteria",
      icon: Focus,
    },
    {
      label: "Potential net profit",
      value: money(d.potential_profit),
      sub: "Positive projections · USD",
      icon: CircleDollarSign,
    },
    {
      label: "Average projected ROI",
      value: pct(d.average_roi),
      sub: "Across costed USD listings",
      icon: TrendingUp,
    },
  ];
  return (
    <>
      <Title
        title="Market overview"
        sub="Discovery activity and resale opportunities across your workspace."
      >
        <button
          className="button primary"
          onClick={() => go("Manual Analyzer")}
        >
          <ClipboardPlus size={15} />
          Analyze an item
        </button>
      </Title>
      <Msg text={error} />
      <div className="kpis">
        {kpis.map(({ label, value, sub, icon: Icon }, i) => (
          <section className={"kpi k" + i} key={label}>
            <div className="kpiline">
              <span>{label}</span>
              <Icon size={17} />
            </div>
            <strong>{value ?? (loading ? "…" : "—")}</strong>
            <small>{sub}</small>
          </section>
        ))}
      </div>
      <div className="analytics">
        <section className="panel trend">
          <div className="panelhead">
            <div>
              <h2>Discovery activity</h2>
              <p>Listings evaluated by discovery date</p>
            </div>
            <select
              aria-label="Activity period"
              value={days}
              onChange={(e) => setDays(+e.target.value)}
            >
              <option value={14}>14 days</option>
              <option value={7}>7 days</option>
            </select>
          </div>
          <div className="legend">
            <i /> Listings scanned <i className="qualified" /> Qualified
            opportunities
          </div>
          <div className="chart">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <AreaChart
                data={history}
                margin={{ top: 8, right: 8, left: -24, bottom: 0 }}
              >
                <defs>
                  <linearGradient
                    id="activity-fill"
                    x1="0"
                    y1="0"
                    x2="0"
                    y2="1"
                  >
                    <stop offset="0%" stopColor="#a8cc75" stopOpacity={0.33} />
                    <stop
                      offset="100%"
                      stopColor="#a8cc75"
                      stopOpacity={0.015}
                    />
                  </linearGradient>
                </defs>
                <CartesianGrid
                  stroke="var(--border)"
                  strokeDasharray="3 5"
                  vertical={false}
                />
                <XAxis
                  dataKey="date"
                  tickFormatter={day}
                  tickLine={false}
                  axisLine={false}
                  minTickGap={26}
                  tick={{ fill: "var(--muted)", fontSize: 10 }}
                />
                <YAxis
                  allowDecimals={false}
                  tickLine={false}
                  axisLine={false}
                  tick={{ fill: "var(--muted)", fontSize: 10 }}
                />
                <Tooltip
                  labelFormatter={(s) => day(String(s))}
                  contentStyle={{
                    background: "var(--panel)",
                    border: "1px solid var(--border)",
                    borderRadius: 8,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="listings"
                  name="Listings scanned"
                  stroke="#b6db84"
                  strokeWidth={2.4}
                  fill="url(#activity-fill)"
                  isAnimationActive={false}
                />
                <Area
                  type="monotone"
                  dataKey="qualified"
                  name="Qualified"
                  stroke="#77a6ce"
                  strokeDasharray="5 5"
                  strokeWidth={1.8}
                  fill="transparent"
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section className="panel">
          <div className="panelhead">
            <div>
              <h2>Category mix</h2>
              <p>Available opportunities</p>
            </div>
            <Layers3 className="muted" size={17} />
          </div>
          <div className="bars">
            {cats.map(([k, v], i) => (
              <div key={k}>
                <div>
                  <span>{k}</span>
                  <b>{String(v)}</b>
                </div>
                <div className="bar">
                  <i
                    style={{
                      width:
                        (100 * Number(v)) / Math.max(1, Number(cats[0][1])) +
                        "%",
                      background: [
                        "#b9dc87",
                        "#8fb693",
                        "#719d99",
                        "#7295ac",
                        "#8b91ac",
                      ][i],
                    }}
                  />
                </div>
              </div>
            ))}
            {!cats.length && <Empty>Import listings to see categories.</Empty>}
          </div>
        </section>
      </div>
      <section className="panel">
        <div className="panelhead">
          <div className="htitle">
            <span className="sectionicon">
              <Target size={18} />
            </span>
            <div>
              <h2>Top opportunities</h2>
              <p>Highest opportunity scores in this workspace</p>
            </div>
          </div>
          <button className="textbutton" onClick={() => go("Opportunities")}>
            View all <ArrowRight size={14} />
          </button>
        </div>
        <ProductTable items={d.top || []} />
      </section>
      <div className="analytics bottom">
        <section className="panel">
          <div className="panelhead">
            <h2>Portfolio summary</h2>
            <Boxes size={17} />
          </div>
          <div className="summarygrid">
            {[
              ["Purchased", d.purchased],
              ["Realized profit · USD", money(d.realized_profit)],
              ["Mean projected profit", money(d.average_profit)],
              ["Scanned today", d.scanned_today],
            ].map(([k, v]) => (
              <div key={k}>
                <small>{k}</small>
                <b>{v ?? "—"}</b>
              </div>
            ))}
          </div>
        </section>
        <section className="panel">
          <div className="panelhead">
            <h2>Workspace status</h2>
            <Radio size={17} />
          </div>
          <div className="statrows">
            <p>
              Local vision{" "}
              <Badge tone={ai.ollama_running ? "green" : ""}>
                {ai.ollama_running ? "Ollama online" : "Offline"}
              </Badge>
            </p>
            <p>
              Automatic sources{" "}
              <b>
                {connections.filter((c) => c.active_search).length} configured
              </b>
            </p>
            <p>
              Data source{" "}
              <b>{space === "demo" ? "Synthetic demo" : "Personal records"}</b>
            </p>
          </div>
        </section>
      </div>
      <section className="panel">
        <div className="panelhead">
          <h2>Marketplace distribution</h2>
          <button
            className="textbutton"
            onClick={() => go("Marketplace Connections")}
          >
            Scan activity <ArrowRight size={14} />
          </button>
        </div>
        <div className="pills">
          {Object.entries(d.markets || {}).map(([k, v]) => (
            <Badge key={k}>
              {k} · {String(v)}
            </Badge>
          ))}
        </div>
        {d.scans?.length > 0 && (
          <div className="statrows">
            {d.scans.map((s: Row) => (
              <p key={s.id}>
                {day(s.created)} · {s.status}
                <b>{s.count} added</b>
              </p>
            ))}
          </div>
        )}
      </section>
    </>
  );
}

export function Opportunities({ name }: { name: string }) {
  const { open, go } = useDesk();
  const [search, setSearch] = useState("");
  const [view, setView] = useState("all");
  const [layout, setLayout] = useState("table");
  const [expanded, setExpanded] = useState(false);
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [sort, setSort] = useState("score");
  const [dir, setDir] = useState("desc");
  const [page, setPage] = useState(0);
  const mode =
    name === "Hidden Gems" ? "hidden" : name === "Auctions" ? "auctions" : view;
  const params = new URLSearchParams({
    ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v)),
    q: search,
    view: mode,
    sort,
    direction: dir,
    offset: String(page * 24),
    limit: "24",
  });
  const { data, error } = useData<Row>(
    "opportunities?" + params,
    {
      items: [],
      total: 0,
    },
    30000,
  );
  return (
    <>
      <Title
        title={name}
        sub={
          name === "Auctions"
            ? "Review current bids, closing times, and evidence-backed bid limits."
            : name === "Hidden Gems"
              ? "Explore vague titles, brand misspellings, and uncertain identities."
              : "Compare resale evidence, projected returns, and buying criteria."
        }
      >
        <button
          className="button primary"
          onClick={() => go("Manual Analyzer")}
        >
          <ClipboardPlus size={15} />
          Analyze an item
        </button>
      </Title>
      <section className="panel">
        <div className="toolbar">
          <input
            aria-label="Search opportunities"
            placeholder="Search titles, brands, models…"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(0);
            }}
          />
          <button className="button" onClick={() => setExpanded(!expanded)}>
            <SlidersHorizontal size={14} />
            Filters
          </button>
          <select
            aria-label="Opportunity layout"
            value={layout}
            onChange={(e) => setLayout(e.target.value)}
          >
            <option value="table">Table view</option>
            <option value="cards">Card view</option>
          </select>
        </div>
        {expanded && (
          <div className="formgrid padded">
            {[
              ["brand", "Brand"],
              ["marketplace", "Marketplace"],
              ["category", "Category"],
              ["size", "Size"],
              ["condition", "Condition"],
              ["risk", "Risk contains"],
              ["demand", "Demand"],
              ["max_price", "Maximum ask"],
              ["min_profit", "Minimum profit"],
              ["min_roi", "Minimum ROI (%)"],
              ["min_confidence", "Minimum confidence"],
              ["min_score", "Minimum score"],
              ["max_age", "Maximum age (days)"],
            ].map(([k, l], i) => (
              <Field name={l} key={k}>
                <input
                  type={i > 6 ? "number" : "text"}
                  value={filters[k] || ""}
                  onChange={(e) => {
                    setFilters({ ...filters, [k]: e.target.value });
                    setPage(0);
                  }}
                />
              </Field>
            ))}
          </div>
        )}
        <div className="toolbar subbar">
          {name === "Opportunities" && (
            <select
              aria-label="Opportunity group"
              value={view}
              onChange={(e) => {
                setView(e.target.value);
                setPage(0);
              }}
            >
              {["all", "qualified", "speculative", "saved", "dismissed"].map(
                (x) => (
                  <option key={x} value={x}>
                    {x[0].toUpperCase() + x.slice(1)}
                  </option>
                ),
              )}
            </select>
          )}
          <span>{data.total} items</span>
          <div className="spacer" />
          <select
            aria-label="Sort opportunities"
            value={sort}
            onChange={(e) => {
              setSort(e.target.value);
              setPage(0);
            }}
          >
            {[
              "score",
              "profit",
              "conservative_profit",
              "roi",
              "expected",
              "asking_price",
              "confidence",
              "discovered",
              "auction_end",
              "recent_sales",
              "acquisition",
            ].map((k) => (
              <option key={k} value={k}>
                Sort by {k.replaceAll("_", " ")}
              </option>
            ))}
          </select>
          <button
            className="icon"
            aria-label={"Sort " + (dir === "asc" ? "descending" : "ascending")}
            onClick={() => setDir(dir === "desc" ? "asc" : "desc")}
          >
            <ArrowDownUp size={16} />
          </button>
        </div>
        <Msg text={error} />
        {layout === "table" ? (
          <ProductTable items={data.items} />
        ) : (
          <div className="cards">
            {data.items.map((r: Row) => (
              <button className="card" key={r.id} onClick={() => open(r.id)}>
                <Photo r={r} />
                <div>
                  <div className="between">
                    <small>{r.marketplace}</small>
                    <Rank r={r} />
                  </div>
                  <h3>{r.title}</h3>
                  <p>
                    {r.condition} · {r.size ?? "Unknown size"}
                  </p>
                  {r.valuation_basis === "Active asking prices" && (
                    <small>Provisional · asking-price evidence</small>
                  )}
                  <div className="between">
                    <span>Ask {money(r.asking_price, r.currency)}</span>
                    <b className="positive">
                      {money(r.profit, r.currency)} net
                    </b>
                  </div>
                </div>
              </button>
            ))}
            {!data.items.length && <Empty>No matching items.</Empty>}
          </div>
        )}
        <div className="pager">
          <button disabled={page === 0} onClick={() => setPage(page - 1)}>
            Previous
          </button>
          <span>Page {page + 1}</span>
          <button
            disabled={(page + 1) * 24 >= data.total}
            onClick={() => setPage(page + 1)}
          >
            Next
          </button>
        </div>
      </section>
    </>
  );
}
