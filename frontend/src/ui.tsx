import { ArrowUpRight, ChevronRight, SearchX, Shirt, X } from "lucide-react";
import {
  createContext,
  ReactNode,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { api, money, photo, Row, Space } from "./api";
export type Context = {
  space: Space;
  go: (p: string) => void;
  open: (id: number) => void;
  refresh: () => void;
  version: number;
  notify: (s: string) => void;
  act: (f: () => Promise<any>, message?: string) => Promise<any>;
};
export const Workspace = createContext<Context>(null!);
export const useDesk = () => useContext(Workspace);
export function useData<T = any>(path: string, initial: T, pollMs?: number) {
  const { space, version } = useDesk();
  const [state, set] = useState<{ data: T; error: string; loading: boolean }>({
    data: initial,
    error: "",
    loading: true,
  });
  useEffect(() => {
    let live = true;
    set((s) => ({ ...s, loading: true, error: "" }));
    let timer: ReturnType<typeof setTimeout> | undefined;
    function fetchData() {
      api(path, space)
        .then((data) => live && set({ data, error: "", loading: false }))
        .catch(
          (e) =>
            live && set({ data: initial, error: e.message, loading: false }),
        )
        .finally(() => {
          if (live && pollMs) timer = setTimeout(fetchData, pollMs);
        });
    }
    fetchData();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [path, space, version, pollMs]);
  return state;
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
    const node = ref.current;
    return () => node?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
      aria-label={title}
    >
      <div className="modalhead">
        <h2>{title}</h2>
        <button className="icon" onClick={close} aria-label="Close">
          <X size={18} />
        </button>
      </div>
      <div className="modalbody">{children}</div>
    </dialog>
  );
}
export function Photo({ r }: { r: Row }) {
  const { space } = useDesk();
  const src = photo(r, space);
  return src ? (
    <img
      className="photo"
      loading="lazy"
      referrerPolicy="no-referrer"
      src={src}
      alt={space === "demo" ? "Synthetic garment illustration" : r.title}
    />
  ) : (
    <div className="photo noimage">
      <Shirt />
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <SearchX size={24} />
      <p>{children}</p>
    </div>
  );
}
export function Msg({ text }: { text?: string }) {
  return text ? (
    <p role="alert" className="error">
      {text}
    </p>
  ) : null;
}
export function Field({
  name,
  children,
}: {
  name: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span>{name}</span>
      {children}
    </label>
  );
}
export function Title({
  title,
  sub,
  children,
}: {
  title: string;
  sub?: string;
  children?: ReactNode;
}) {
  return (
    <div className="pagehead">
      <div>
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      <div className="actions">{children}</div>
    </div>
  );
}
export function Badge({
  children,
  tone = "",
}: {
  children: ReactNode;
  tone?: string;
}) {
  return <span className={"badge " + tone}>{children}</span>;
}
export function Rank({ r }: { r: Row }) {
  return (
    <span className={"rank " + (r.high_confidence ? "strong" : "")}>
      {r.score}
      <small>/100</small>
    </span>
  );
}
export function ProductTable({ items }: { items: Row[] }) {
  const { open } = useDesk();
  return !items.length ? (
    <Empty>No opportunities match this view.</Empty>
  ) : (
    <div className="tablewrap">
      <table>
        <thead>
          <tr>
            <th>Item / source</th>
            <th>Ask</th>
            <th>Est. resale</th>
            <th>Net profit</th>
            <th>ROI</th>
            <th>Score</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {items.map((r) => (
            <tr key={r.id}>
              <td>
                <button className="productname" onClick={() => open(r.id)}>
                  <Photo r={r} />
                  <span>
                    <b>{r.title}</b>
                    <small>
                      {r.marketplace} · {r.condition || "Unknown condition"}
                    </small>
                  </span>
                </button>
              </td>
              <td>{money(r.asking_price, r.currency)}</td>
              <td>
                {money(r.expected, r.currency)}
                {r.valuation_basis === "Active asking prices" && (
                  <small className="hint">Provisional · asking prices</small>
                )}
              </td>
              <td className={Number(r.profit) > 0 ? "positive" : ""}>
                {money(r.profit, r.currency)}
              </td>
              <td>{r.roi == null ? "—" : Math.round(r.roi) + "%"}</td>
              <td>
                <Rank r={r} />
              </td>
              <td>
                <button
                  className="icon"
                  aria-label={"Inspect " + r.title}
                  onClick={() => open(r.id)}
                >
                  <ChevronRight size={15} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function LinkOut({ href }: { href?: string }) {
  return href ? (
    <a className="button" href={href} target="_blank" rel="noreferrer">
      Original listing <ArrowUpRight size={14} />
    </a>
  ) : null;
}
