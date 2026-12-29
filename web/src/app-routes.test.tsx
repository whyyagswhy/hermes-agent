/** Duplicate `tab.override` claims: the first plugin wins and the ignored one gets a dev warning. */
import { describe, it, expect, afterEach, vi } from "vitest";
import React from "react";

import { buildRoutes } from "@/App";
import type { PluginManifest } from "@/plugins";

const manifest = (name: string, override: string): PluginManifest => ({
  name,
  label: name,
  description: "",
  icon: "puzzle",
  version: "1.0.0",
  tab: { path: `/${name}`, override, hidden: false },
  entry: `${name}.js`,
  has_api: false,
  source: "test",
});

const BuiltinPage = () => React.createElement("div", null, "builtin");

afterEach(() => {
  vi.restoreAllMocks();
});

describe("buildRoutes duplicate tab.override", () => {
  it("keeps the first plugin on the overridden route and warns about the second", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const routes = buildRoutes(
      { "/sessions": BuiltinPage },
      [manifest("first", "/sessions"), manifest("second", "/sessions")],
    );
    const route = routes.find((r) => r.path === "/sessions");
    expect(route?.key).toBe("override:first");
    expect(warn).toHaveBeenCalledWith(expect.stringContaining("second"));
  });

  it("lets a single plugin replace the built-in page", () => {
    const routes = buildRoutes({ "/sessions": BuiltinPage }, [manifest("only", "/sessions")]);
    expect(routes.find((r) => r.path === "/sessions")?.key).toBe("override:only");
  });
});
