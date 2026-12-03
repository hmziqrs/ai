---
name: antislop-copy
description: Cut human-facing copy to what its reader needs, in plain language, without adding facts; use when shortening, rewriting, or de-slopping websites, READMEs, or product prose.
---

# Antislop Copy

Give the reader the shortest plain version that lets them understand, choose, or use the product. Cut whole sections before polishing sentences.

## When to Use

Websites, READMEs, product descriptions, FAQs, release notes, and similar prose the user supplies or asks you to edit. Explicit requests apply even to technical prose. The user's audience, scope, tone, and deliverable override these defaults. Edit only the copy in scope. Do not add design, routing, or publishing work.

## Write for the Reader

Identify who reads the copy and why they came. The agent editing the copy is not the reader. Keep only the answers that reader needs: What is it? Is it for me? What does it cost? Why should I believe it? How do I start?

Always keep conditions that affect a decision: compatibility, requirements, pricing, limits, data handling, and cancellation. Keep qualifiers such as "beta," "macOS only," and sample sizes.

## Cut First

1. Delete sections that repeat another section, answer no reader question, or only fill a layout slot.
2. Delete any sentence the reader does not need to understand, decide, or act.
3. Join what remains into plain sentences. Headings name the section's actual subject.
4. Stop when the facts end. Do not add a closing line.

## Remove Filler

- Self-praise and unmeasured adjectives: seamless, powerful, robust, intuitive, world-class, blazing-fast.
- Slogans and rhetoric: "not just X, it's Y", rhetorical questions, "Ready to get started?", "Explore below".
- Mission statements, founder legends, and invented scenarios.
- Colon reveals ("The result:") and decorative numbered headings.
- Repeated benefits and redundant links.
- Internal detail the reader does not need: agent workflows, repository layout, contributor steps, flags.

Keep a setup command or working example when the reader needs it to act.
For setup instructions, put supported environments and prerequisites before the steps. Put copyable commands on their own lines in a fenced block in execution order, keeping arguments and flags intact. Put the stated effect or safety limit next to the command it describes.

## Protect Facts

- Add no facts, numbers, names, quotes, customers, or claims.
- Keep attribution and scope. "Most of the 40 customers we interviewed" stays attributed. Never turn it into a general claim.
- Preserve prices, legal text, quotations, links, code, and identifiers exactly when they belong in the result. Omit internal identifiers from public copy.
- Update counts when the list changes. "Three reasons" becomes "Two reasons" if one is removed.
- If sources conflict, keep the uncontested facts in the publishable copy and list both conflicting values separately for review. Leave the disputed claim out of publishable copy. If the author explicitly asks for a marked-up draft, mark the gap without suggesting an unconfirmed value.
- Flag unsupported competitor, certification, or security claims. Do not strengthen them.

## Style

- Default to keeping articles and connectors (avoiding fragment runs like "Fast. Simple. Secure.") and avoiding em dashes in authored prose; yield to explicit brand or author voice when appropriate. Contractions are fine.
- Keep the author's voice: "I" for a solo author, "we" for a company, "you" for the reader.
- Do not start every sentence with the product name.
- Each page must stand alone for a visitor arriving from search. Repeat a brief product definition where needed.

## Examples

- **Keep it useful:** "Shelf reads EPUB files on Linux. Download the AppImage and open it. Development uses three review agents." becomes "Shelf reads EPUB files on Linux. Download the AppImage and open it."
- **Keep attribution:** "Most of the 40 freelancers we interviewed lose a day monthly chasing payments. Tallyfox sends automatic reminders." keeps the attribution, or drops the claim to "Tallyfox sends automatic payment reminders."
- **Keep real changes:** "We've reimagined recurring invoices and squashed pesky bugs" becomes "This release adds custom schedules for recurring invoices, plus bug fixes."

## Deliver

Check each retained claim against the supplied source. Recheck counts, qualifiers, and cross-page facts. Deliver publishable copy with a brief separate note for decisions the author still needs to make, naming the conflicting facts and their sources when supplied.

Before handing over public status or release copy, recheck every status label, recovery claim, and identifier against the supplied public facts. Leave internal ticket IDs and unsupported labels out of the copy, even if a note elsewhere flags them.
