/** Regression test for #177966: the documented theme `bg` asset
 *  (`--theme-asset-bg`) was emitted on the root but no default backdrop layer
 *  consumed it, so a theme background never rendered without a plugin. */
import { describe, it, expect, afterEach } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { registerSlot, unregisterPluginSlots } from "@/plugins/slots";
import { ThemeBackdrop } from "@/components/ThemeBackdrop";

afterEach(() => {
  unregisterPluginSlots("test-plugin");
});

describe("ThemeBackdrop", () => {
  it("wires the theme bg asset into the default backdrop layer", () => {
    const html = renderToStaticMarkup(React.createElement(ThemeBackdrop));
    expect(html).toContain("var(--theme-asset-bg");
  });

  it("keeps plugin backdrop content in the same layer", () => {
    registerSlot("test-plugin", "backdrop", () =>
      React.createElement("span", null, "PLUGIN-BACKDROP"),
    );
    const html = renderToStaticMarkup(React.createElement(ThemeBackdrop));
    expect(html).toContain("PLUGIN-BACKDROP");
    expect(html).toContain("var(--theme-asset-bg");
  });
});
