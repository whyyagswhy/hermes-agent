import type { PluginManifest } from "@/plugins";

/** Map each built-in route path to the plugin that replaces it (`tab.override`). The first plugin
 *  to claim a path wins; later claims are ignored with a dev-mode warning. */
export function collectTabRouteOverrides(manifests: PluginManifest[]): Map<string, PluginManifest> {
  const byOverride = new Map<string, PluginManifest>();

  for (const m of manifests) {
    if (!m.tab.override) continue;
    const existing = byOverride.get(m.tab.override);
    if (existing) {
      if (import.meta.env.DEV) {
        console.warn(
          `[dashboard] plugin "${m.name}" tab.override "${m.tab.override}" ignored: already claimed by "${existing.name}"`,
        );
      }
      continue;
    }
    byOverride.set(m.tab.override, m);
  }

  return byOverride;
}
