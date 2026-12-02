---
name: nsh-forms-navigation
description: Build native NSH navigation stacks, headers, unsaved-changes guards, Android back handling, dialogs, controlled forms, autofill, and keyboard-avoiding composers. Use when adding routes, back guards, modals, or forms.
---

# NSH forms and navigation

NSH maps `NavStack` to native stacks (`UINavigationController` on iOS, system toolbar + predictive back on Android) and `Input` to native fields (`UITextField`, `EditText`). Questions the OS asks synchronously—like "may this page pop?"—must be set ahead of time via props, not callbacks.

## Navigation Stack

In TSX, create `createNavStack` once at module or root level (`routes()`, `push`, `pop(count?)`, `popToRoot()`, `replace`, `setRoutes`, `remove`). In Rust, hold `Signal<Vec<Route>>` and pass `each(...)` to `nav_stack()`.

```tsx
// App.tsx
const nav = createNavStack<Route>([{ name: "inbox" }]);
function EditNote() {
  const text = signal("");
  const dirty = () => text().length > 0;
  const confirm = async () => {
    const { action } = await AlertDialog.show({
      title: "Discard your changes?",
      actions: [{ label: "Keep editing", role: "cancel", id: "keep" }, { label: "Discard", role: "destructive", id: "discard" }],
    });
    if (action === "discard") nav.pop();
  };
  return (
    <NavPage title="Edit" header={<Header title="Edit" />} popOnBack={!dirty()} onBackPress={() => dirty() && confirm()}>
      <Input value={text()} onChange={({ value }) => text.set(value)} placeholder="A note" />
    </NavPage>
  );
}
```

```rust
// Rust route cleanup: TSX pops routes automatically; Rust MUST truncate in on_dismiss.
each(move || routes.get(), |r: &Route| format!("{r:?}"), move |route, index| {
    let page = match route.get_untracked() { Route::Inbox => inbox(routes), Route::Edit => edit(routes) };
    page.on_dismiss(move || routes.update(|r| r.truncate(index.get_untracked())))
})
```

- **Two headers:** Mobile uses `title` / `headerRight`; desktop and web render the `header` slot. Set both or desktop has no back button.
- **Mount lifecycle:** Pages stay mounted while in the stack (`cleanup` runs on pop). Rust identifies pages by key.
- **`popOnBack` vs `popOnSwipe`:** `popOnBack={false}` (`pop_on_back`) blocks all back triggers (swipe, header back, Android back, Escape/browser back) while `nav.pop()` still works. `popOnSwipe={false}` disables only the swipe gesture. Treat `onBackPress` as notification only, never a veto.

## Android Back Order & Listeners

Android dispatches back presses in order: (1) top dialog (`onCancel`, closes if `closeOnEscape`), (2) `BackHandler` (`nsh/mobile`) / `on_back_press` listeners most-recent-first (returning `true` consumes), (3) top page (`onBackPress` / `popOnBack`), (4) exit app. Registered `BackHandler` listeners disable Android predictive back previews, so register inside `effect()` only while active. Because listeners run LIFO, re-registering inside reactive effects changes LIFO priority—keep registration stable (depend only on the active flag) and clean up deterministically:

```tsx
effect(() => {
  if (!selecting()) return;
  return BackHandler.on("press", () => { selecting.set(false); return true; });
});
```

## Dialogs & Overlays

Use `nsh/base` components for focus, dismissal, and a11y instead of raw overlay views:
- `AlertDialog.show({ .. })` / `alert_dialog()` — system alert or action sheet
- `Dialog` / `dialog()` — custom modal (`closeOnEscape`, `closeOnBackdropPress`, `closeOnSwipe` default `true`; safe-area insets inside are the dialog's own)
- `Sheet` — edge panel; `Popover` — anchored floating panel; `Menu` — action list

## Forms & Keyboard Avoidance

Wrap forms in `<Scroll keyboardDismissMode="on-drag" keyboardShouldPersistTaps="handled">` (`keyboard_dismiss_mode`, `keyboard_taps`). Without `keyboardShouldPersistTaps="handled"`, tapping Submit while the keyboard is open only dismisses the keyboard.

```tsx
// Chaining inputs without blurring (keeps keyboard open)
<Input
  value={email()} onChange={({ value }) => email.set(value)}
  keyboardType="email-address" autoCapitalize="none" autoCorrect={false} autoComplete="email"
  returnKeyType="next" submitBehavior="submit" onSubmit={() => passwordInput.focus()}
/>
<Input ref={passwordInput} masked autoComplete="password" returnKeyType="go" onSubmit={submit} />
```

- **Keyboards & autofill:** Use `number-pad` for PINs, `decimal-pad` for amounts, `numbers-and-punctuation` for negatives on iOS. `autoComplete` supports `email`, `password`, `new-password`, `one-time-code`.
- **IME:** Return keys that commit CJK compositions do not fire `onSubmit`; test with `onCompositionChange`.
- **Rust note:** `input` lives in `nsh_base` (not prelude); `AutoFill` is in `nsh_core::element::AutoFill`. Add `log` to `Cargo.toml` before calling `log::info!`.
- **Bottom-pinned composers:** Inside `Scroll`/`List`, keyboard avoidance is automatic. Outside a scroll view (e.g., chat composer), pad the root by `"env(keyboard-inset-height)"` (Rust: `.pb_keyboard()` or `.mb_keyboard()`), and zero out bottom safe-area padding when `keyboardFrame().height > 0`. On Android, leave `windowSoftInputMode` unset or `adjustResize` (never `adjustPan`).
- **Auto-growing multiline:** Feed `onContentSizeChange` into clamped height + vertical padding manually.

## Testing & Review Checklist

Headless `app.back()` triggers `popOnBack` guards; `app.onDialog((d) => "Discard")` answers `AlertDialog.show`. Selectors only match the top stack page and top modal. Always verify real keyboard behavior on a device.

- [ ] Every page sets both mobile `title` and desktop/web `header` slot with a back control.
- [ ] Rust routes are truncated in `on_dismiss`; dirty pages guard with `popOnBack`.
- [ ] `BackHandler` listeners are registered inside `effect()` only while active.
- [ ] Forms sit in `Scroll` with `keyboardShouldPersistTaps="handled"` and `keyboardDismissMode`.
- [ ] Bottom-pinned composers pad by `env(keyboard-inset-height)` (`.pb_keyboard()` in Rust).
