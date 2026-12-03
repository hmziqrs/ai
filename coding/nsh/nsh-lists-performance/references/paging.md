# Cursor paging with refresh

Use one controller per feed instance. The view supplies the request and display functions. A chat with separate older/newer paging can use independent direction tickets under the same feed generation.

```ts
type Row = { id: string };
type Page<T extends Row> = { rows: readonly T[]; next: string | null };

export function createPager<T extends Row>(
  fetchPage: (cursor: string | null) => Promise<Page<T>>,
  display: (rows: readonly T[]) => void,
  showError: (error: unknown) => void,
) {
  let rows: readonly T[] = [];
  let next: string | null = null;
  let inFlight: object | undefined;

  async function refresh() {
    const ticket = {};
    inFlight = ticket;
    try {
      const page = await fetchPage(null);
      if (inFlight !== ticket) return;
      rows = [...new Map(page.rows.map((row) => [row.id, row])).values()];
      next = page.next;
      display(rows);
    } catch (error) {
      if (inFlight === ticket) showError(error);
    } finally {
      if (inFlight === ticket) inFlight = undefined;
    }
  }

  async function loadMore() {
    const cursor = next;
    if (inFlight || cursor === null) return;
    const ticket = {};
    inFlight = ticket;
    try {
      const page = await fetchPage(cursor);
      if (inFlight !== ticket) return;
      const unique = new Map(rows.map((row) => [row.id, row]));
      for (const row of page.rows) {
        if (!unique.has(row.id)) unique.set(row.id, row);
      }
      rows = [...unique.values()];
      next = page.next === cursor ? null : page.next;
      display(rows);
      if (page.next === cursor) showError(new Error("Paging cursor did not advance"));
    } catch (error) {
      if (inFlight === ticket) showError(error);
    } finally {
      if (inFlight === ticket) inFlight = undefined;
    }
  }

  function dispose() {
    inFlight = undefined;
    next = null;
  }

  return { refresh, loadMore, dispose };
}
```

Call `refresh()` for the initial page or replacement data, wire `loadMore` to the appropriate list edge and register `dispose` with component cleanup. An ordinary request failure preserves its cursor for retry. If the server can return a cycle longer than one cursor, remember completed cursors for the current feed and stop on a repeat. When the transport supports cancellation, abort invalidated requests to free work and retain the ticket check for completions already queued.
