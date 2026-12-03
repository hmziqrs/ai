---
name: nsh-lists-performance
description: Build recycled NSH lists (List/virtual_list) and measure performance with --trace mount-item counts. Covers cell recycling rules, immutable updates, paging, scrollValue effects, and CI budgets. Use when writing lists or diagnosing slow NSH UI.
---

# NSH lists and performance

NSH virtualized lists recycle a small pool of native cells, and components run once—only bindings reading changed signals re-run. Performance is measured by deterministic native `mount items` counts via `--trace`, not guesswork.

## Pick the Right Container

| Data | TSX | Rust | Behavior |
|---|---|---|---|
| Unbounded/growing (feeds, chat) | `List` | `virtual_list` | Recycles cells; only near-screen rows exist |
| Small bounded set, needs kept rows | `Each` | `each` | All rows created, keyed |
| Static after first render | `.map()` | `dynamic` / `children` | Rebuilds entire subtree on any change |
| Long section inside scrolling page | `List viewport="parent"` in `Scroll` | `.viewport(ListViewport::Parent)` | Page scrolls as one while list still recycles |

## The Two Recycling Rules

Row builders run **once per cell**, not once per item. When a cell is recycled for another item:
1. **Read the item/index inside bindings**, never copy values at the top of the row function (copied values stay stuck on the first item).
2. **Keep per-item state in external data keyed by id**, never create a `signal` inside a row (row signals travel with the recycled cell to other items).

```tsx
import { List, Text, View } from "nsh";

// Reads post() inside JSX and stores likes keyed by id.
const toggle = (id: number) => liked.update((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
<List testID="feed" each={posts()} keyExtractor={(post) => String(post.id)} estimatedItemSize={64} class="flex-1">
  {(post) => (
    <View class="flex-row p-4" onPress={() => toggle(post().id)}>
      <Text class="flex-1">{post().title}</Text>
      <Text>{liked().has(post().id) ? "♥" : "♡"}</Text>
    </View>
  )}
</List>
```

```rust
// Rust: read at.index() inside computed() and set .keys(..) when mid-list items change
virtual_list(move || posts.with(Vec::len), move |at| {
    let post = computed(move || posts.with(|p| p[at.index()].clone()));
    view().flex_row().p_4().child(text(move || post.with(|p| p.title.clone())).flex_1())
})
.keys(move || posts.with(|p| p.iter().map(|p| p.id).collect::<Vec<_>>()))
.estimated_item_size(px(64.0)).flex_1()
```

Prove recycling with a test using `{ clock: {} }` that acts on row 2, scrolls several viewport heights past the initial pool to force cell recycling (asserting state is absent on new rows), and scrolls back.

## Data Updates & List Patterns

- **Immutable updates & keys in TSX:** pass a new array, replace changed objects, and reuse unchanged ones. `List` matches by object identity (`===`) by default. Supply a stable `keyExtractor` when refreshed objects represent the same rows. The supplied keys also label viewability tokens.
- **Sizing:** `List` is its own viewport—give it `flex-1` or explicit height, and set `estimatedItemSize` near typical row height (default 50).

| Pattern | TSX | Rust |
|---|---|---|
| Chat (item zero is newest, at bottom) | `inverted` | `.inverted(true)` |
| Chat (data in reading order, newest at bottom) | `alignment="bottom"` | `.alignment(ListAlignment::Bottom)` |
| Paging (older / newer) | `onLoadMore`, `loadMoreThreshold`, `onLoadMoreAtStart` | `.on_load_more(..)`, `.load_more_threshold(..)`, `.on_load_more_at_start(..)` |
| Grid / Section headers | `numColumns` / `stickyHeaderIndices` (1 col, non-inverted) | `.columns(n)` / `.sticky_header_indices(..)` |
| Follow end (non-inverted) | `maintainVisibleContentPosition={{ autoscrollToBottomThreshold: 40 }}` | `.follow_end(px(40.0))` |
| Initial / programmatic scroll | `initialScrollIndex`, `ref.scrollToIndex({ index, viewPosition })` | `.initial_scroll_index(i)`, `list.scroll_to_index(...)` |
| Viewability / Empty | `onViewableItemsChange`, `viewabilityConfig`, `empty` | `.on_viewable_items_change(..)`, `.viewability(..)`, `.empty(..)` |

- **Inverted chat:** keep the array newest-first. Prepend new messages and append older pages via `onLoadMore` (the older edge at the visual top). The list starts at the newest item and preserves distance from that end across updates. If opened at an older message, `onLoadMoreAtStart` can fill in newer messages. Use stable keys and verify the visible anchor on the target.
- **Bottom-aligned chat:** keep the array oldest-first and append new messages. `onLoadMoreAtStart` prepends older pages while keeping the viewed rows in place. The view follows new content while at the newest end and stays anchored while the user reads above it. Where the pinned SDK lacks `alignment="bottom"`, use `inverted` or the non-inverted follow-end option from the table. [NSH list anchoring guide](https://nsh.dev/docs/lists/)
- **Pagination:** reserve one request per paging direction before awaiting and snapshot its cursor and feed generation. Skip duplicate, refresh-pending, and exhausted calls. Commit rows and advance the cursor only for the live ticket. On refresh or thread switch, invalidate old tickets and reload the cursors. Deduplicate incoming rows by id. Keep errors retryable, stop non-advancing cursor loops, and make stale cleanup check ticket identity so it cannot clear a newer in-flight request. See [Paging controller](references/paging.md) for a concrete pattern.

For scroll-linked UI (e.g. hiding headers), bind `scrollValue={scroll}` instead of `onScroll`—it runs on the UI thread with zero JS per frame:

```tsx
const scroll = createAnimatedValue(0);
const offset = scroll.diffClamp(0, 56, { snap: true });
<View class="flex-1">
  <List each={props.items} scrollValue={scroll} estimatedItemSize={48} class="flex-1" contentStyle={{ paddingTop: 56 }}>{...}</List>
  <View class="absolute top-0 right-0 left-0 h-14 bg-background px-4" style={{ translate: [0, offset.mul(-1)] }}><Text>Inbox</Text></View>
</View>
```

## Execution Model & `--trace`

App code runs on the engine thread; each handler turn batches into **one commit** (no manual write coalescing needed, use `batch` only for effects). QuickJS has no JIT—cache heavy per-keystroke work in `computed` or move to Rust.

```bash
echo 'await app.press("text:Post 2")' | nsh test App.tsx --trace
```

- `ops`: queued JS operations; `mount items`: native view ops (should match what visibly changed); `list js` / `event js`: JS time; `nodes`: live node count (should stay flat while scrolling).
- High `mount items` or `Create`/`Delete` on a small tap indicates `.map()`/`dynamic` instead of `Each`/`List`, ternary branch rebuilds instead of `<If>`/`when`, or per-frame signals instead of animated values/`scrollValue`.
- On devices: `nsh run --target android --trace --release` or `--target macos --fps --release`. In Rust tests: `config.trace = true` + `app.observe(..)`.
- **CI budget:** Gate on deterministic `mount items` counts (not wall-clock timings on shared runners). Because `--trace` text formatting can vary across CLI versions, extract the action's `mount items` count resiliently (matching `mount items` / `items` on the action line) or assert counts directly via Rust `app.observe(..)`.

| Scenario | Evidence |
|---|---|
| First frame and anchoring | Open a long fixed-height fixture and assert the newest item is visible. Scroll away from it, record a stable visible row and its `app.layout(selector)?.y`, then insert at the opposite edge. Assert the same row remains at the same coordinate within the fixture's layout tolerance. Verify following at the newest edge separately. |
| Cell reuse and refresh | Toggle a visible row, scroll several viewports with `app.scroll("id:feed", distance)`, and check a known different visible row has default state. Scroll back, replace the items with freshly allocated objects with the same ids, and assert the marked row still owns the mark. Use row ids and scoped selectors. |
| Overlapping pages | Hold one request with a controlled promise. Trigger the edge twice and assert one request for that cursor. Refresh before resolving it, start a request for the new cursor, then release the stale response. Assert that stale rows/cursor/error are ignored and that stale cleanup does not permit a duplicate new-cursor request. |

Run the fixture with `nsh test List.test.tsx --trace`. Compare trace actions after initial layout completes and check native scroll behavior separately when the platform backend matters.

## Review Checklist

- [ ] No value read from `item()` or `at.index()` outside a binding; no `signal` created inside a row.
- [ ] TSX list updates create new arrays and new item objects; Rust mid-list edits set `.keys(..)`.
- [ ] `List` has explicit height or `flex-1` and `estimatedItemSize` near typical row height.
- [ ] `onLoadMore` guards against overlapping fires; scroll effects use `scrollValue`.
- [ ] Tests scroll past the first screen and back (`{ clock: {} }`); `--trace` `mount items` matches visible changes.
