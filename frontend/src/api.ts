export type Space = "demo" | "personal";
export type Row = Record<string, any>;
export const markets = [
  "eBay",
  "Depop",
  "Mercari",
  "Poshmark",
  "Grailed",
  "Vinted",
  "ShopGoodwill",
  "Facebook Marketplace",
  "OfferUp",
  "ThredUp",
  "StockX",
  "GOAT",
  "The RealReal",
  "Etsy",
  "Whatnot",
  "Craigslist",
];
const base = (import.meta as any).env?.VITE_API_URL || "";
export function url(path: string, space: Space) {
  return (
    base + "/api/" + path + (path.includes("?") ? "&" : "?") + "space=" + space
  );
}
export async function api(
  path: string,
  space: Space,
  method = "GET",
  body?: unknown,
  raw = false,
) {
  const res = await fetch(url(path, space), {
    method,
    headers:
      body === undefined
        ? {}
        : {
            "Content-Type": raw
              ? "application/octet-stream"
              : "application/json",
          },
    body:
      body === undefined
        ? undefined
        : raw
          ? (body as BodyInit)
          : JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      Array.isArray(err.detail)
        ? err.detail.map((v: Row) => v.loc?.join(".") + " " + v.msg).join(", ")
        : err.detail || "Request failed (" + res.status + ")",
    );
  }
  return res.json();
}
export function money(v: unknown, c = "USD", digits = 0) {
  if (v === null || v === undefined || v === "") return "—";
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: c,
      maximumFractionDigits: digits,
      minimumFractionDigits: digits,
    }).format(Number(v));
  } catch {
    return String(v) + " " + c;
  }
}
export const pct = (v: unknown) =>
  v == null ? "—" : Math.round(Number(v)) + "%";
export const day = (d: string) =>
  d
    ? new Date(d.length === 10 ? d + "T12:00:00" : d).toLocaleDateString(
        undefined,
        { month: "short", day: "numeric" },
      )
    : "—";
export function photo(r: Row, s: Space) {
  if (r.image_keys?.length) return url("images/" + r.image_keys[0], s);
  if (s === "demo" && r.demo_art != null)
    return "/demo/" + r.demo_art + ".webp";
  return r.image_urls?.find((value: string) => {
    try {
      const image = new URL(value);
      return image.protocol === "https:" && !image.username && !image.password;
    } catch {
      return false;
    }
  });
}
