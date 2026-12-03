---
name: nsh-forms-navigation
description: Build native NSH navigation stacks, headers, unsaved-changes guards, Android back handling, dialogs, controlled forms, autofill, and keyboard-avoiding composers. Use when adding routes, back guards, modals, or forms.
---

# NSH forms and navigation

NSH maps `NavStack` to native stacks (`UINavigationController` on iOS, system toolbar + predictive back on Android) and `Input` to native fields (`UITextField`, `EditText`). Questions the OS asks synchronously—like "may this page pop?"—must be set ahead of time via props, not callbacks.

## Navigation Stack

In TSX, create `createNavStack` once at module or root level (`routes()`, `push`, `pop(count?)`, `popToRoot()`, `replace`, `setRoutes`, `remove`). Give `NavStack` bounded space, e.g. `class="flex-1"` when it fills the root. In Rust, hold `Signal<Vec<Route>>` and pass `each(...)` to `nav_stack()`.

```tsx
import { signal, Text, View } from "nsh";
import { AlertDialog, Button, createNavStack, Input, NavPage } from "nsh/base";

type Route = { id: string; name: "inbox" | "edit" };
const nav = createNavStack<Route>([{ id: "inbox", name: "inbox" }]);

function EditorHeader(props: { title: string; onBack: () => void }) {
  return (
    <View class="min-h-11 flex-row items-center gap-3 px-3">
      <Button onPress={props.onBack}><Text>Back</Text></Button>
      <Text role="header">{props.title}</Text>
    </View>
  );
}

function EditNote(props: { route: Route; savedText: string }) {
  const text = signal(props.savedText);
  const dirty = () => text() !== props.savedText;
  const isTop = () => nav.routes().at(-1) === props.route;
  let prompting = false;

  const confirm = async () => {
    if (prompting || !dirty() || !isTop()) return;
    prompting = true;
    try {
      const { action } = await AlertDialog.show({
        title: "Discard your changes?",
        closeOnEscape: true,
        actions: [
          { label: "Keep editing", role: "cancel", id: "keep" },
          { label: "Discard", role: "destructive", id: "discard" },
        ],
      });
      if (action === "discard" && dirty() && isTop()) nav.pop();
    } finally {
      prompting = false;
    }
  };

  const customBack = () => {
    if (!isTop()) return;
    if (dirty()) return confirm();
    nav.pop();
  };

  return (
    <NavPage title="Edit" popOnBack={!dirty()} onBackPress={confirm}
      header={<EditorHeader title="Edit" onBack={customBack} />}>
      <Input accessibilityLabel="Note" value={text()} onChange={({ value }) => text.set(value)} />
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

- **Two headers:** Mobile uses `title` / `headerRight`. Set the desktop and web `header` slot to your app's header component, including a back control for pushed pages. The pinned 0.8 SDK does not export a generic `Header` component from `nsh/base`. [NSH navigation guide](https://nsh.dev/docs/navigation/)
- **Mount lifecycle:** Pages stay mounted while in the stack (`cleanup` runs on pop). Rust identifies pages by key.
- **`popOnBack` vs `popOnSwipe`:** `popOnBack={false}` (`pop_on_back`) blocks user back while `nav.pop()` still works. `popOnSwipe={false}` disables only the swipe gesture. `onBackPress` is a notification. In the clean path the stack already pops, so leave it alone in the callback. Route a custom header button through the same app decision because its programmatic pop bypasses the native guard. Use fresh route objects for separate pushes and keep a confirmation tied to its original page.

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
- **Field flow:** Use a single-line field for ordinary address fields, with `autoComplete="address-line1"` or `"postal-code"` as appropriate. Use a text keyboard for alphanumeric postal codes. Set `returnKeyType="next"` and `submitBehavior="submit"` only where the handler focuses a real successor. Use `returnKeyType="done"` or `"go"` and choose `"submit"` or `"blurAndSubmit"` on the last field. A genuinely multiline field should normally use `submitBehavior="newline"` with no form submit on Return.
- **Save flow:** Bind the final field and Save button to the same function with an in-flight guard. Clear dirty state only after persistence succeeds. Preserve the draft and allow retry after failure. If Save should navigate away, check the original route is still top and pop it once only after success.
- **IME:** Return keys that commit CJK compositions do not fire `onSubmit`; test with `onCompositionChange`.
- **Rust note:** `input` lives in `nsh_base` (not prelude); `AutoFill` is in `nsh_core::element::AutoFill`. Add `log` to `Cargo.toml` before calling `log::info!`.
- **Bottom-pinned controls:** Keep inputs inside `Scroll`/`List` so native scrolling brings the focused field into view. A save bar or composer outside the scroll needs keyboard avoidance of its own. Use bottom padding/margin with `"env(keyboard-inset-height)"` (Rust: `.pb_keyboard()` or `.mb_keyboard()`) and avoid adding bottom safe-area padding again while the keyboard overlaps. NSH versions exposing `KeyboardAvoidingView` can provide the same outer inset. On Android, leave `windowSoftInputMode` unset or use `adjustResize`. [NSH keyboard guide](https://nsh.dev/docs/forms-and-keyboard/)
- **Auto-growing multiline:** Feed `onContentSizeChange` into clamped height + vertical padding manually.

Render a pinned Save bar as a sibling of the bounded scroll. Read `safeAreaInsets()` in the page body so it uses the page's insets. The outer keyboard padding handles overlap. The bar adds the bottom safe area only while the keyboard is closed.

```tsx
import { keyboardFrame, safeAreaInsets, Scroll, Text, View, type JSX } from "nsh";
import { Button } from "nsh/base";

export function PinnedForm(props: { children: JSX.Element; saving: boolean; onSave: () => void }) {
  const insets = safeAreaInsets();
  return (
    <View style={{ flex: 1, paddingBottom: "env(keyboard-inset-height)" }}>
      <Scroll style={{ flex: 1 }} keyboardDismissMode="on-drag" keyboardShouldPersistTaps="handled">
        {props.children}
      </Scroll>
      <View style={{ padding: 12, paddingBottom: 12 + (keyboardFrame().height > 0 ? 0 : insets().bottom) }}>
        <Button disabled={props.saving} onPress={props.onSave}><Text>Save</Text></Button>
      </View>
    </View>
  );
}
```

On an Android host that resizes its window, the outer keyboard environment inset is zero, so it does not shrink the window a second time. Use whichever adjustment supplies the remaining offset once at the bottom edge. [NSH pinned controls and keyboard behavior](https://nsh.dev/docs/forms-and-keyboard/)

## Testing & Review Checklist

Headless `app.back()` triggers `popOnBack` guards; `app.onDialog((d) => "Discard")` answers `AlertDialog.show`. Selectors only match the top stack page and top modal. Always verify real keyboard behavior on a device.

| Layer | Cases and observable result |
|---|---|
| Headless navigation | Back from a clean edit pops once. Type a draft, answer the dialog with the label `"Keep editing"` or `null`, and assert the page and draft remain. Then answer `"Discard"` and assert the prior page is shown. An overlapping back request must not open a second discard dialog. |
| Headless submit | Trigger Return on the final field and the visible Save control during one pending save. Assert one request, a retained draft on failure, and one post-save transition on success. A multiline Return adds a newline without invoking Save. |
| Target-native | Run the platform spec explicitly, e.g. `nsh test tests/.device/Editor.test.tsx --target android`. Check Next moves physical focus, the focused field and Save remain reachable above the IME/safe area, and IME composition does not submit prematurely. Exercise toolbar back and system back, including closing the confirmation on Android before any page pop. On iOS, cover the native swipe when enabled. |

- [ ] Every page sets both mobile `title` and desktop/web `header` slot with a back control.
- [ ] Rust routes are truncated in `on_dismiss`; dirty pages guard with `popOnBack`.
- [ ] `BackHandler` listeners are registered inside `effect()` only while active.
- [ ] Forms sit in `Scroll` with `keyboardShouldPersistTaps="handled"` and `keyboardDismissMode`.
- [ ] Bottom-pinned composers pad by `env(keyboard-inset-height)` (`.pb_keyboard()` in Rust).
