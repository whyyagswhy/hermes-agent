import { PluginSlot } from "@/plugins";

/** Full-viewport backdrop layer: the active theme's `bg` asset (emitted as
 *  `--theme-asset-bg`) below any plugin content registered for the
 *  `backdrop` slot. */
export function ThemeBackdrop() {
  return (
    <div
      aria-hidden
      data-testid="theme-backdrop"
      className="pointer-events-none fixed inset-0 z-0"
    >
      <div
        className="absolute inset-0 bg-center bg-cover bg-no-repeat"
        style={{ backgroundImage: "var(--theme-asset-bg, none)" }}
      />
      <PluginSlot name="backdrop" />
    </div>
  );
}
