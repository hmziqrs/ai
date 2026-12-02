---
name: nsh-component-library
description: "Build and review app-owned styled NSH components on nsh/base and nsh_base: theme.json tokens, part styling, state styles, variants, and visual verification. Use when wrapping base controls, adding theme tokens, or debugging unstyled controls."
---

# NSH component library

`nsh/base` (`nsh_base` in Rust) provides behavior, focus, placement, dismissal, and accessibility with zero visual styling. **Design convention:** prefer wrapping base components in your app's `ui/` module (so screens import from `ui/` rather than `nsh/base` directly) and read `nsh-design-guides` before choosing how controls should look; `nsh/base` imposes no wrapper API requirement.

## Layers & Theme Setup

| Layer | TSX | Rust | Owns |
|---|---|---|---|
| Primitives | `nsh` | `nsh_core::prelude` | Views, text, signals, layout, typed styles |
| Base components | `nsh/base` | `nsh_base` | Behavior, state, focus, a11y; unstyled |
| App UI module | `ui/` | `ui` module | All visual tokens, parts, variants, labels |

Point `nsh.json` at `"theme": "theme.json"` (shadcn `cssVars` format, overrides default `neutral`):

```json
{
  "cssVars": {
    "theme": { "radius": "0.5rem", "destructive-foreground": "#ffffff" },
    "light": { "primary": "#4f46e5", "primary-foreground": "#ffffff", "up": "#16a34a" },
    "dark": { "primary": "#818cf8", "primary-foreground": "#1e1b4b", "up": "#4ade80" }
  }
}
```

- `theme` applies to both modes; `light` / `dark` override one mode (light-only values apply to both).
- Custom tokens like `"up"` generate `bg-up`, `text-up/70`, `token("up")` (TSX), and `theme().color("up")` (Rust); `"radius-card": "14px"` gives `rounded-(--radius-card)` and `theme().number("radius-card")`.
- `.nsh/types/nsh/tokens.d.ts` regenerates automatically; `token("missing")` is a type error.
- **Appearance & tokens:** tokens already follow light/dark appearance, so `dark:` next to a token class is usually redundant (design convention); hard API requirement: never copy a token value into a signal, or it will not update on appearance change.
- Use `"theme"` for tokens read by both classes and Rust; `"tailwind"` extends Tailwind scales for classes only and overrides same-named tokens.
- Name tokens by role (`up`, `surface-raised`), not component. Default theme lacks `destructive-foreground`—add it when drawing text on `destructive`.

## Wrapping Base Components

Keep TSX `props` whole (destructuring freezes snapshots and triggers bundler warnings). Use `min-h-*` and padding on text containers instead of fixed `h-*` so dynamic text scaling never clips.

```tsx
// ui/button.tsx
import { type JSX, Text } from "nsh";
import { Button as BaseButton } from "nsh/base";

const variants = {
  primary: "bg-primary active:bg-primary/90",
  outline: "border border-border bg-background active:bg-accent",
  danger: "bg-destructive active:bg-destructive/90",
};
const labels = { primary: "text-primary-foreground", outline: "text-foreground", danger: "text-destructive-foreground" };

export function Button(props: { label: string; variant?: keyof typeof variants; disabled?: boolean; onPress?: () => void; icon?: JSX.Element }) {
  const v = () => props.variant ?? "primary";
  return (
    <BaseButton disabled={props.disabled} onPress={props.onPress} class={`min-h-9 flex-row items-center justify-center gap-2 rounded-(--radius) px-4 py-2 transition-colors disabled:opacity-50 focus:outline-2 focus:outline-ring ${variants[v()]}`}>
      {props.icon}<Text class={`text-sm font-medium ${labels[v()]}`}>{props.label}</Text>
    </BaseButton>
  );
}
```

```rust
// src/ui.rs
pub fn app_button(label: &'static str, on_press: impl Fn() + 'static) -> impl IntoElement {
    nsh_base::button().on_press(on_press).min_h_9().px_4().py_2().items_center().justify_center()
        .rounded(move || theme().radius).bg(move || theme().primary).active(|s| s.opacity(0.85))
        .focus(|s| s.outline(px(2.0)).outline_color(move || theme().ring)).disabled_style(|s| s.opacity(0.5))
        .child(text(label).text_sm().text_color(move || theme().primary_foreground))
}
```

- **Parts:** `.bg(..)` in Rust styles the root only; style parts via `*_style(|s| ..)` or `*_class("..")` (`trackClass`/`thumbClass` in TSX).
- **Part states in Rust:** states on internal parts you don't build (e.g. `Select` items) require `.item_class("focus:bg-accent selected:font-medium")`.
- **Popups:** `Select`, `Menu`, `Popover`, `Sheet` paint nothing behind content—always style `popup` (bg, border, shadow) and `backdrop` (e.g. `bg-black/40` for mobile bottom sheets).

## Parts Map

In TSX each part is `<part>Class` / `<part>Style`; in Rust it is `<part>_class` / `<part>_style`. Unstyled parts are invisible. Check `.nsh/types/nsh/base.d.ts` for unlisted components.

| Component | Parts to style | Controlled by |
|---|---|---|
| `Switch` | `track`, `thumb` | `checked` |
| `Checkbox` | `indicator` | `checked` |
| `Progress` | `track`, `indicator` | `value` |
| `Slider` | `track`, `range`, `thumb`, `indicator` | `value` |
| `Tabs` | `indicator` | |
| `Select` | `popup`, `backdrop`, `list`, `item`, `group`, `search`, `clearButton` | `value`, `open` |
| `Combobox` | `popup`, `backdrop`, `input`, `list`, `item`, `group`, `footer`, `clearButton` | `value`, `open` |
| `Menu`, `ContextMenu` | `popup`, `backdrop`, `popupStarting`, `popupEnding` | `open` |
| `Popover`, `HoverCard` | `popup`, `popupStarting`, `popupEnding` | `open` |
| `Sheet` / `Dialog` | `popup`, `backdrop` / `backdrop` | `open` |
| `Tooltip`, `Toast` | `starting`, `ending` (`swiping` on `Toast`) | `open` (`Tooltip`) |
| `Command` / `Tree` | `search`, `searchBar`, `list`, `item`, `group`, `separator` / `list`, `item` | |
| `NumberInput` / `OtpInput` | `input`, `controls`, `incrementButton`, `decrementButton` / `group`, `cell`, `caret` | `value` |
| `Calendar` / `DatePicker` | `header`, `body`, `month`, `row`, `item` (+ `popup`, `backdrop`, `content`, `calendar`, `time`, `timeField`, `segment`, `separator`, `presets`, `preset`, `clearButton`) | `value` (`open`) |
| `Avatar` / `ResizablePanelGroup` | `image`, `fallback` / `handle`, `handleThumb` | |

## State Styles (Prefer Over Signals)

| State | TSX | Rust |
|---|---|---|
| Pressed / Hover / Focus | `active:`, `hover:`, `focus:` | `.active(\|s\| ..)`, `.hover(\|s\| ..)`, `.focus(\|s\| ..)` |
| Disabled / Selected / Checked | `disabled:`, `selected:`, `checked:` | `.disabled_style(..)`, `.selected_style(..)`, `.checked_style(..)` |
| Popup open / Parent state | `aria-expanded:`, `group-active:`, `group-checked:` | `.expanded_style(..)`, `.group_active(\|s\| ..)` |

Later states override earlier ones (`hover` < `focus` < `active`), and `disabled` overrides all. Controls have no built-in press feedback—always add `active:`. Avoid `overflow-hidden` on ancestors that would clip outward `focus:outline-2`.

## Verification

1. **Behavior:** `nsh test` verifies logic/a11y (`app.enabled("role:button[Delete]")`), not pixels.
2. **Static classes:** `nsh build` warns on unknown classes and destructured props—treat all warnings as failures.
3. **Visuals:** Headless tests do not draw; run `nsh test look.test.tsx --target macos` (or `ios`/`android`/`web`/`gpui`) with `app.screenshot(...)` in both `light` and `dark` color schemes and inspect the PNGs. Pair every background token with its own foreground token.
