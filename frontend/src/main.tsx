import type { LucideIcon } from "lucide-react";
import {
  Bell,
  BookOpen,
  Boxes,
  Check,
  ChevronRight,
  ClipboardList,
  Compass,
  Cpu,
  Gavel,
  Gem,
  History,
  Layers3,
  LayoutDashboard,
  ListFilter,
  Menu,
  Monitor,
  Plug,
  Settings2,
  Target,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Analyzer, Detail } from "./Analysis";
import { api, day, money, Row, Space } from "./api";
import { Connections, Performance, Preferences } from "./Configuration";
import { Opportunities, Overview } from "./Dashboard";
import { Ledger, Research, Watchlists } from "./Records";
import { Scanner } from "./Scanner";
import "./styles.css";
import { Badge, Empty, Modal, Workspace } from "./ui";

const groups: [string, [string, LucideIcon][]][] = [
  [
    "Workspace",
    [
      ["Overview", LayoutDashboard],
      ["Opportunities", Target],
      ["Hidden Gems", Gem],
      ["Auctions", Gavel],
      ["Watchlists", ListFilter],
    ],
  ],
  [
    "Research & portfolio",
    [
      ["Market Research", BookOpen],
      ["Manual Analyzer", ClipboardList],
      ["Inventory", Boxes],
      ["Sales History", History],
    ],
  ],
  [
    "System",
    [
      ["Marketplace Scanner", Compass],
      ["Marketplace Connections", Plug],
      ["AI Performance", Cpu],
      ["Settings", Settings2],
    ],
  ],
];
const names = groups.flatMap((g) => g[1].map((x) => x[0]));
function current() {
  const s = decodeURIComponent(location.hash.slice(1));
  return names.includes(s) ? s : "Overview";
}
function App() {
  const [screen, setScreen] = useState(current),
    [space, setSpace] = useState<Space>(
      localStorage.getItem("ff-space") === "personal" ? "personal" : "demo",
    );
  const [theme, setThemeState] = useState(
      localStorage.getItem("ff-theme") || "Dark",
    ),
    [menu, setMenu] = useState(false);
  const [version, setVersion] = useState(0),
    [detail, setDetail] = useState<number | null>(null),
    [alert, setAlert] = useState(""),
    [toast, setToast] = useState("");
  const [notices, setNotices] = useState<Row[]>([]),
    [center, setCenter] = useState(false);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);
  function go(p: string) {
    location.hash = encodeURIComponent(p);
    setScreen(p);
    setMenu(false);
    setDetail(null);
    window.scrollTo(0, 0);
  }
  useEffect(() => {
    const change = () => {
      setScreen(current());
      setDetail(null);
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = theme.toLowerCase();
    localStorage.setItem("ff-theme", theme);
  }, [theme]);
  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => setToast(""), 3500);
      return () => clearTimeout(t);
    }
  }, [toast]);
  useEffect(() => {
    let live = true;
    async function poll() {
      try {
        const ns: Row[] = await api("notifications", space);
        if (!live) return;
        setNotices(ns);
        if (
          space === "personal" &&
          "Notification" in window &&
          Notification.permission === "granted" &&
          ns.some((n) => !n.read)
        ) {
          const p = await api("settings", space);
          if (!live || !p.desktop) return;
          for (const n of ns.filter((n) => !n.read)) {
            const k = "notice-" + n.id + "-" + n.created;
            if (localStorage.getItem(k)) continue;
            new Notification("FlipFinder · " + n.title, {
              body:
                n.message ||
                "Projected net profit " +
                  money(n.profit, n.currency) +
                  " · Review evidence before purchase",
            });
            localStorage.setItem(k, "1");
          }
        }
      } catch {
        /* Pages display their own connection errors. */
      }
    }
    poll();
    const t = setInterval(poll, 30000);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, [space, version]);
  async function act(fn: () => Promise<any>, message?: string) {
    try {
      const result = await fn();
      refresh();
      if (message) setToast(message);
      return result;
    } catch (e) {
      setAlert(e instanceof Error ? e.message : "Action failed");
      return null;
    }
  }
  const changeSpace = (s: Space) => {
    localStorage.setItem("ff-space", s);
    setSpace(s);
    setDetail(null);
    setNotices([]);
    setCenter(false);
    setMenu(false);
  };
  return (
    <Workspace.Provider
      value={{
        space,
        go,
        open: setDetail,
        refresh,
        version,
        notify: setToast,
        act,
      }}
    >
      <div className="shell">
        {menu && (
          <button
            className="veil"
            aria-label="Close navigation"
            onClick={() => setMenu(false)}
          />
        )}
        <aside className={menu ? "sidebar shown" : "sidebar"}>
          <a className="brand" href="#Overview" onClick={() => go("Overview")}>
            <span className="logomark">
              <Layers3 size={23} strokeWidth={2.5} />
            </span>
            <span>
              FlipFinder <em>AI</em>
            </span>
          </a>
          <nav>
            {groups.map(([label, items]) => (
              <div className="navgroup" key={label}>
                <h2>{label}</h2>
                {items.map(([name, Icon]) => (
                  <button
                    key={name}
                    className={screen === name ? "active" : ""}
                    aria-current={screen === name ? "page" : undefined}
                    onClick={() => go(name)}
                  >
                    <Icon size={17} strokeWidth={1.65} />
                    <span>{name}</span>
                    {screen === name && <i />}
                  </button>
                ))}
              </div>
            ))}
          </nav>
          <div className="local">
            <span className="localicon">
              <Monitor size={18} />
            </span>
            <span>
              <b>Local workspace</b>
              <small>
                <i /> On this device
              </small>
            </span>
          </div>
        </aside>
        <div className="maincol">
          <header>
            <button
              className="icon menu"
              onClick={() => setMenu(true)}
              aria-label="Open navigation"
            >
              <Menu size={20} />
            </button>
            <div className="crumb">
              <Compass size={15} />
              Workspace <ChevronRight size={13} />
              <b>{screen}</b>
            </div>
            <div className="headeractions">
              <span className="spaceSelect">
                <span className={"dot " + (space === "demo" ? "gold" : "")} />
                <select
                  aria-label="Data workspace"
                  value={space}
                  onChange={(e) => changeSpace(e.target.value as Space)}
                >
                  <option value="demo">Demo workspace</option>
                  <option value="personal">Personal workspace</option>
                </select>
              </span>
              <button
                className="icon bell"
                aria-label="Notifications"
                onClick={() => setCenter(true)}
              >
                <Bell size={17} />
                {notices.some((n) => !n.read) && <i />}
              </button>
            </div>
          </header>
          <main key={space + screen}>
            {screen === "Overview" ? (
              <Overview />
            ) : ["Opportunities", "Hidden Gems", "Auctions"].includes(
                screen,
              ) ? (
              <Opportunities name={screen} />
            ) : screen === "Manual Analyzer" ? (
              <Analyzer />
            ) : screen === "Watchlists" ? (
              <Watchlists />
            ) : screen === "Market Research" ? (
              <Research />
            ) : screen === "Marketplace Scanner" ? (
              <Scanner />
            ) : screen === "Marketplace Connections" ? (
              <Connections />
            ) : screen === "AI Performance" ? (
              <Performance />
            ) : screen === "Settings" ? (
              <Preferences theme={theme} setTheme={setThemeState} />
            ) : (
              <Ledger sold={screen === "Sales History"} />
            )}
          </main>
          <footer>
            <span>
              <Layers3 size={13} /> FlipFinder AI
            </span>
            {space === "demo"
              ? "Synthetic demo listings, imagery and sales"
              : "Private, local workspace"}
          </footer>
        </div>
      </div>
      {detail !== null && (
        <Detail key={detail} id={detail} close={() => setDetail(null)} />
      )}
      {center && (
        <Modal title="Notification center" close={() => setCenter(false)}>
          {notices.length ? (
            notices.map((n) => (
              <div key={n.id} className="notice">
                {n.score != null && <Badge tone="green">Score {n.score}</Badge>}
                <h3>{n.title}</h3>
                <p>
                  {n.message ||
                    money(n.profit, n.currency) + " projected profit"}{" "}
                  · {day(n.created)}
                </p>
                <small>{n.risks.join(" · ")}</small>
                <button
                  onClick={() => {
                    act(() =>
                      api("notifications/" + n.id + "/read", space, "POST"),
                    );
                    setCenter(false);
                    if (n.listing_id) setDetail(n.listing_id);
                    else go("Marketplace Scanner");
                  }}
                >
                  {n.listing_id ? "Review opportunity" : "View scanner"}
                </button>
              </div>
            ))
          ) : (
            <Empty>
              {space === "demo"
                ? "Synthetic records do not generate purchase alerts."
                : "New qualifying opportunities will appear here."}
            </Empty>
          )}
        </Modal>
      )}
      {alert && (
        <Modal title="Action needs attention" close={() => setAlert("")}>
          <p role="alert">{alert}</p>
          <button onClick={() => setAlert("")}>Close message</button>
        </Modal>
      )}
      {toast && (
        <div role="status" className="toast">
          <Check size={16} />
          {toast}
        </div>
      )}
    </Workspace.Provider>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
