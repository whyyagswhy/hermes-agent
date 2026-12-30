export type WindowAcceleratorAction =
  'close-tab' | 'reload' | 'zoom-in' | 'zoom-out' | 'zoom-reset' | 'toggle-fullscreen' | 'swallow' | 'ignore'

/**
 * How long after the window gains focus a Close Tab / Reload keyDown is
 * treated as belonging to the app that just lost focus (#105498).
 */
export const FOCUS_GRACE_MS = 200

export interface WindowAcceleratorInput {
  alt?: boolean
  control?: boolean
  isAutoRepeat?: boolean
  key?: string
  meta?: boolean
  shift?: boolean
  type?: string
}

/**
 * Windows and Linux have no application menu, so nothing else offers
 * fullscreen there: plain F11 is the platform action. macOS keeps Ctrl+Cmd+F
 * (the View menu's togglefullscreen item) — F11 never maps to fullscreen
 * there. Auto-repeats are claimed ('swallow') but not acted on, the same
 * hold-safe policy as Close Tab.
 *
 * `rendererOwned` is the F11 shortcut-ownership bridge: when the caller's
 * window renderer owns the key (a saved binding, keybind recording, or the
 * focused integrated terminal) neither the keydown nor its auto-repeats are
 * claimed, so the renderer's own handler receives them. Preview guests leave
 * it false and decide host ownership themselves.
 */
export function f11FullscreenAction(
  input: WindowAcceleratorInput,
  isMac: boolean,
  rendererOwned = false
): 'toggle-fullscreen' | 'swallow' | null {
  if (isMac || input.key !== 'F11' || input.control || input.alt || input.meta || input.shift) {
    return null
  }

  if (rendererOwned) {
    return null
  }

  return input.isAutoRepeat ? 'swallow' : 'toggle-fullscreen'
}

/**
 * macOS System Dictation activates as an input method on plain F5 while the
 * keypress still reaches the window; Chromium would also treat F5 as reload,
 * reloading the app under the dictation session (#179712). Claim the key so
 * only the system input method acts on it. When the renderer owns F5 (a saved
 * binding, keybind recording, or the focused terminal) it is left alone.
 */
export function f5DictationAction(
  input: WindowAcceleratorInput,
  isMac: boolean,
  rendererOwned = false
): 'swallow' | null {
  if (!isMac || rendererOwned || input.key !== 'F5' || input.control || input.alt || input.meta || input.shift) {
    return null
  }

  return 'swallow'
}

/** The subset of a BrowserWindow the `toggle-fullscreen` action needs. */
export interface FullscreenWindow {
  isDestroyed(): boolean
  isFullScreen(): boolean
  isFullScreenable(): boolean
  setFullScreen(fullscreen: boolean): void
}

/** Act on a `toggle-fullscreen` classification for its own window. */
export function toggleWindowFullscreen(window: FullscreenWindow | null | undefined): void {
  if (window && !window.isDestroyed() && window.isFullScreenable()) {
    window.setFullScreen(!window.isFullScreen())
  }
}

/**
 * Classify a main-process before-input-event for Close Tab, Reload, zoom, and
 * fullscreen.
 *
 * `before-input-event` fires for keydown and keyup. A keyup that arrives after
 * Windows transfers focus (Ctrl+W started in another app) is not a chord this
 * window owns, so only `keyDown` is an accelerator.
 *
 * Close Tab and Reload are destructive, so two more keyDowns are claimed but
 * not acted on ('swallow'): auto-repeats (W held through a browser's own
 * Ctrl+W keeps repeating once this window is foreground) and anything within
 * FOCUS_GRACE_MS of focus arriving (a keydown synthesized on activation).
 * They are still claimed so the renderer's `mod+w` keybind can't act on them.
 *
 * `f11RendererOwned` only affects F11: when the renderer reported it owns the
 * key, F11 (and its repeats) is 'ignore'd — no preventDefault — and Close Tab
 * / Reload claiming is unchanged. `f5RendererOwned` does the same for the
 * macOS F5 dictation swallow.
 */
export function windowAcceleratorAction(
  input: WindowAcceleratorInput,
  isMac: boolean,
  msSinceFocus = Number.POSITIVE_INFINITY,
  f11RendererOwned = false,
  f5RendererOwned = false
): WindowAcceleratorAction {
  if (input.type !== 'keyDown') {
    return 'ignore'
  }

  const fullscreen = f11FullscreenAction(input, isMac, f11RendererOwned)

  if (fullscreen !== null) {
    return fullscreen
  }

  const dictation = f5DictationAction(input, isMac, f5RendererOwned)

  if (dictation !== null) {
    return dictation
  }

  const key = String(input.key || '')
  const folded = key.toLowerCase()
  const accel = Boolean((isMac ? input.meta : input.control) && !input.alt)

  if (!accel) {
    return 'ignore'
  }

  if ((folded === 'w' || folded === 'r') && !input.shift) {
    if (input.isAutoRepeat || msSinceFocus < FOCUS_GRACE_MS) {
      return 'swallow'
    }

    return folded === 'w' ? 'close-tab' : 'reload'
  }

  if (key === '0') {
    // Ctrl/Cmd+Shift+0 is not a zoom chord.
    return input.shift ? 'ignore' : 'zoom-reset'
  }

  if (key === '=' || key === '+') {
    // Zoom-in accepts Shift: on US layouts Plus is physically Shift+=, so
    // Cmd+Plus arrives as Cmd+Shift+'+' or '=' (#43517).
    return 'zoom-in'
  }

  if (key === '-' && !input.shift) {
    // Shift+'-' is '_' on most layouts, not zoom-out.
    return 'zoom-out'
  }

  return 'ignore'
}
