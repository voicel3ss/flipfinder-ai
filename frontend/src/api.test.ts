import { describe, expect, it } from "vitest";
import { day, money, pct, photo, url } from "./api";
describe("workspace display", () => {
  it("preserves unknown amounts and explicit zero", () => {
    expect(money(null)).toBe("—");
    expect(money(0)).toBe("$0");
    expect(pct(null)).toBe("—");
    expect(pct(64)).toBe("64%");
  });
  it("scopes data URLs for both new and existing query strings", () => {
    expect(url("sales", "demo")).toBe("/api/sales?space=demo");
    expect(url("listings?q=x", "personal")).toContain("&space=personal");
  });
  it("uses synthetic illustrations only in the demo scope", () => {
    expect(photo({ demo_art: 0 }, "demo")).toBe("/demo/0.webp");
    expect(photo({ demo_art: 0 }, "personal")).toBeUndefined();
  });
  it("formats currency and dates", () => {
    expect(money("32.10", "USD", 2)).toBe("$32.10");
    expect(day("2025-01-10")).toMatch(/10/);
  });
  it("displays scraped photos and prefers local copies", () => {
    const image = "https://images.craigslist.org/item.jpg";
    expect(photo({ image_urls: [image] }, "personal")).toBe(image);
    expect(
      photo({ image_keys: ["local"], image_urls: [image] }, "personal"),
    ).toBe("/api/images/local?space=personal");
    expect(
      photo(
        { image_urls: ["javascript:alert(1)", "invalid", image] },
        "personal",
      ),
    ).toBe(image);
  });
});
