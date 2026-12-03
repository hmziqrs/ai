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
    "light": { "primary": "#4f46e5", "primary-foreground": "#ffffff", "dialog-action": "#075985", "dialog-action-foreground": "#ffffff" },
    "dark": { "primary": "#818cf8", "primary-foreground": "#1e1b4b", "dialog-action": "#7dd3fc", "dialog-action-foreground": "#082f49" }
  }
}
```

- `theme` applies to both modes; `light` / `dark` override one mode (light-only values apply to both).
- Custom tokens like `"up"` generate `bg-up`, `text-up/70`, `token("up")` (TSX), and `theme().color("up")` (Rust); `"radius-card": "14px"` gives `rounded-(--radius-card)` and `theme().number("radius-card")`.
- `.nsh/types/nsh/tokens.d.ts` regenerates automatically; `token("missing")` is a type error.
- **Appearance & tokens:** tokens already follow light/dark appearance, so `dark:` next to a token class is usually redundant (design convention); hard API requirement: never copy a token value into a signal, or it will not update on appearance change.
- Use `"theme"` for tokens read by both classes and Rust; `"tailwind"` extends Tailwind scales for classes only and overrides same-named tokens.
- Name tokens by role (`up`, `surface-raised`), not component. Default theme lacks `destructive-foreground`—add it when drawing text on `destructive`.
- For a local appearance, add a role pair such as `dialog-action` and `dialog-action-foreground` to both modes and select that pair through a typed prop only from the dialog subtree. Leave unrelated controls on the default `primary` pair. The app's token registry is shared. Keep scope in which variant each caller selects, and reserve host overrides for host branding.

## Wrapping Base Components

Keep TSX `props` whole (destructuring freezes snapshots and triggers bundler warnings). Use `min-h-*` and padding on text containers instead of fixed `h-*` so dynamic text scaling never clips.

```tsx
// ui/button.tsx
import { type JSX, Text, View } from "nsh";
import { Button as BaseButton } from "nsh/base";

const variants = {
  primary: { surface: "bg-primary active:bg-primary/90", foreground: "text-primary-foreground" },
  outline: { surface: "border border-border bg-background active:bg-accent", foreground: "text-foreground" },
  danger: { surface: "bg-destructive active:bg-destructive/90", foreground: "text-destructive-foreground" },
  dialogAction: { surface: "bg-dialog-action active:bg-dialog-action/90", foreground: "text-dialog-action-foreground" },
} as const;

export type ButtonVariant = keyof typeof variants;

export function Button(props: {
  label: string;
  variant?: ButtonVariant;
  disabled?: boolean;
  onPress?: () => void;
  renderIcon?: (foregroundClass: (typeof variants)[ButtonVariant]["foreground"]) => JSX.Element;
}) {
  const style = () => variants[props.variant ?? "primary"];
  return (
    <BaseButton disabled={props.disabled ?? false} onPress={props.onPress} accessibilityLabel={props.label}
      class={`min-h-9 flex-row items-center justify-center gap-2 rounded-(--radius) px-4 py-2 transition-colors disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-ring ${style().surface}`}>
      {props.renderIcon && (
        <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
          {props.renderIcon(style().foreground)}
        </View>
      )}
      <Text class={`text-sm font-medium ${style().foreground}`}>{props.label}</Text>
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

| Check | Evidence |
|---|---|
| Type and token contract | Run `nsh check` and `nsh build` on a consumer. An unsupported variant must fail type checking, and each referenced surface and foreground class must build with that app's tokens. Check build warnings for unknown classes or destructured props. |
| Name, state, and activation | Run `nsh test`. Inspect `app.accessibility("role:button[Delete]")` for one button named Delete and no decorative children. For the disabled control, assert `disabled: true`, a rejected press with `ERR_NSH_TEST_DISABLED`, and an unchanged action count. For the enabled control, assert one activation. |
| Scoped appearance | Place one dialog-variant and one default control side by side. Set explicit light and dark modes. Check that each uses its own expected token pair in each mode, then switch the dialog variant and confirm the default control keeps its palette. |
| Physical rendering and focus | Run a device spec, e.g. `nsh test tests/.device/Button.test.tsx --target macos`. Capture both modes and the enabled, disabled, and keyboard-focused states. Test Tab and Enter/Space on that target, inspect images for an unclipped focus ring and readable icon/label, and verify focus returns to the trigger when a dialog closes. Headless queries measure app state and style, while these captures measure native rendering. |
