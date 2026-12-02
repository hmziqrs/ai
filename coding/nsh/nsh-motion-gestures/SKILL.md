---
name: nsh-motion-gestures
description: "Choose and write UI-thread NSH animations and touch handling: transitions, motions, layout animations, animated values, bound pan/pinch/rotation gestures, responder claims, and reduced motion. Use when adding motion, drags, or fixing stutter."
---

# NSH motion and gestures

NSH runs animations and bound gestures on the UI thread with zero per-frame engine calls. Never animate by writing a `signal` on a timer or `requestAnimationFrame`. Read `nsh-design-guides` Motion rules before deciding when to animate.

## Pick the Highest-Level Tool

| Need | Tool | TSX | Rust | UI thread? |
|---|---|---|---|---|
| Style change animates | Transition | `transition duration-150`, `transitionProperty` | `.transition().duration(150.0)` | Yes |
| Spinner / pulse | Keyframes | `animate-spin`, `animate-pulse` | `.animate_spin()`, `.animate_pulse()` | Yes |
| Enter / exit / shake | Motion | `createMotion({ enter: "fadeInUp" })` | `motion().entering(MotionPreset::FadeInUp)` | Yes |
| Insert / remove / reorder | Layout anim | `LayoutAnimation.easeInEaseOut()` | `animate_layout(LayoutAnimation::EASE_IN_EASE_OUT)` | Yes |
| Spring / driven value | Animated value | `createAnimatedValue(0)` | `animated_value(0.0)` | Yes |
| Multi-step | Composite | `Animated.sequence([...])` | `Animation::sequence([...])` | Yes |
| Follow scroll | `scrollValue` | `scrollValue={y}` | `.scroll_value(&y)` | Yes |
| Follow finger | Bound gesture | `pan={{ x, y }}` | `.pan_values(Some(&x), Some(&y))` | Yes |
| Custom touch sequence | Responder | `onStartShouldSetResponder` | `.claim_touches(TouchClaim::on_start())` | Engine thread |

## Transitions & Motions

Controls have no built-in press feedback—add `active:` + `transition`:
`<View onPress={props.onPress} role="button" class="group rounded-(--radius) bg-primary px-5 py-3 transition duration-150 active:scale-95">` (Rust: `.transition().duration(150.0).active(|s| s.scale(0.95))`).

Create `createMotion` inside the owning component (`If` and `Each` are globals in TSX; do not import them):

```tsx
const row = createMotion({ enter: "fadeInUp", delay: Math.min(props.index, 10) * 60 });
let removing = false;
const remove = async () => {
  if (removing) return;
  removing = true;
  const { finished } = await row.play("fadeOutLeft"); // guard re-entry across rapid toggles
  if (!finished) { removing = false; return; }
  LayoutAnimation.easeInEaseOut();
  props.onRemove();
};
return <View style={row.style} onPress={remove} />;
```

- Presets (TSX / `MotionPreset::*`): Enter (`fadeIn`, `fadeInUp`, `fadeInDown`, `zoomIn`, `popIn`, `slideInUp`, `flipInX`), Exit (`fadeOut`, `fadeOutLeft`, `zoomOut`, `popOut`, `slideOutDown`), Attention (`shake`, `headShake`, `pulse`, `heartbeat`, `wiggle`, `tada`), Loop (`spin`, `float`, `breathe`, `sway`, `bob`, `glow`).
- Motions animate `opacity` and `transform` only (use `transform: m.transform` to keep custom opacity). They respect reduced motion automatically.
- For `Animated.stagger`, get unstarted animations via `m.animation("fadeInUp")` with hidden `initial`.
- **Layout animations & sibling coordination:** `LayoutAnimation.configureNext(...)` / `easeInEaseOut()` applies to the **next commit batch**—call it right before the state update. Sibling coordination is a separate pattern: use Rust `ElementRef::animate_layout(transition)` to scope layout to one element and its pushed siblings, or drive siblings explicitly with shared/staggered `Animated` values in TSX.

## Animated Values & Bound Gestures

```tsx
const x = createAnimatedValue(0);
const color = x.interpolate({ inputRange: [0, 240], outputRange: ["#0969da", "#8250df"] });
await x.timing(240, { duration: 600, easing: Easing.out(Easing.cubic) });
x.spring(0, { stiffness: 180, damping: 8 }); // defaults: stiffness 170, damping 26, mass 1
```

- Interpolations clamp by default (`extrapolate: "extend"` / `Extrapolate::Extend` to continue).
- Reading a value is async (`await x.getValue()` / `x.value().await`). Create values in the owning component (unmounted components stop running loops). New animations interrupt smoothly (`finished: false`). Velocities are points/sec.

Bind `pan={{ x }}`, `pinch={{ scale }}`, or `rotation={{ angle }}` (degrees) to move views on the UI thread:

```tsx
<View
  pan={{ x }}
  onPanEnd={(e) => {
    const projected = (e.value?.x ?? 0) + e.velocity.x * 0.2;
    x.spring(projected < -48 ? -96 : 0, { velocity: e.velocity.x });
  }}
  style={{ translate: [x, 0] }}
/>
```

Binding one axis (`x` only) lets a parent vertical `Scroll` handle vertical drags natively. Grabbing a value mid-spring stops the spring at the current position.

## Responder, Scroll Conflicts & Reduced Motion

- **Responder & scroll conflicts:** Use `panActivation={{ activeOffsetX: 10, failOffsetY: 10 }}` so the platform resolves horizontal-vs-vertical scroll conflicts before your responder runs:

```rust
// Rust responder with PanActivation
view()
    .claim_touches(TouchClaim::on_pan(PanActivation::horizontal(px(10.0), px(10.0))))
    .on_responder_grant(move |e: &ResponderEvent| at.set(Some(e.location.x)))
    .on_responder_move(move |e: &ResponderEvent| at.set(Some(e.location.x)))
    .on_responder_release(move |_: &ResponderEvent| at.set(None))
```
- Only the innermost pressable responds (130 ms delay inside scroll views). Hit slop stays within parent bounds. `pointerEvents: "box-none"` passes empty-space touches through. Returning `true` from `onResponderGrant` blocks native scroll views in TSX (Rust blocks by default).
- **Reduced motion:** Motions auto-adapt; for other animations check `reduceMotion()` (`reduce_motion()` in Rust) or `motion-safe:`/`motion-reduce:` classes (`ignoreReduceMotion: true` only for essential progress). Test with `open("./App.tsx", { reducedMotion: true, clock: {} })` and inspect real `--target` runs visually.

## Review Checklist

- [ ] Zero signals written per frame or from `requestAnimationFrame` / `onScroll` for animation.
- [ ] Highest-level tool chosen (transition -> motion -> layout -> animated value -> responder).
- [ ] Interactive controls define `active:` press feedback; exits `await row.play(...)` before unmounting.
- [ ] Animated values are created inside their owning component; extrapolations are explicit if unclamped.
- [ ] Horizontal drags inside vertical scrolls bind one axis or set `panActivation`.
- [ ] Non-motion animations provide a `reduceMotion()` path tested with `reducedMotion: true`.
