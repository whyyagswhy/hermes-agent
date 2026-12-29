import { describe, it, expect, vi, afterEach } from "vitest";

import { collectTabRouteOverrides } from "./tab-overrides";
import type { PluginManifest } from "@/plugins";

function manifest(name: string, path: string, override?: string): PluginManifest {
  return {
    name,
    label: name,
    description: name,
    icon: "Puzzle",
    version: "1.0.0",
    tab: { path, ...(override ? { override } : {}) },
    entry: "index.js",
    has_api: false,
    source: "local",
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("collectTabRouteOverrides", () => {
  it("keeps the first plugin when two claim the same override path", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});

    const overrides = collectTabRouteOverrides([
      manifest("first", "/first", "/sessions"),
      manifest("second", "/second", "/sessions"),
    ]);

    expect(overrides.get("/sessions")?.name).toBe("first");
    expect(warn).toHaveBeenCalledTimes(1);
    expect(String(warn.mock.calls[0][0])).toContain("second");
  });

  it("does not warn when every override path is unique", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});

    const overrides = collectTabRouteOverrides([
      manifest("first", "/first", "/sessions"),
      manifest("second", "/second", "/skills"),
      manifest("addon", "/addon"),
    ]);

    expect(overrides.get("/sessions")?.name).toBe("first");
    expect(overrides.get("/skills")?.name).toBe("second");
    expect(overrides.has("/addon")).toBe(false);
    expect(warn).not.toHaveBeenCalled();
  });
});
