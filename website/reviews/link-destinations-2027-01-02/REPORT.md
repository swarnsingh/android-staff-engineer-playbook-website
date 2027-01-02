# Links lead where their label says

Until now the local checks proved only that a link's target exists. With every internal ANR link pointed at the Compose Stability chapter, `check_links.py` and `check_navigation.mjs` both passed. This change compares each internal link with a reviewed destination, in every build and in Chrome. The built site is byte-identical to the one on `main` (666 files), so readers see no change.

## How it works

- `website/content/link-destinations.json` holds 16 topics, their phases, 283 chapters with titles, and the meaning of link texts that are not a title or file name. Titles and reading order come from the chapter sources. Labels were read in their sentence. Nothing was copied from the built links.
- `website/scripts/check_destinations.py` works out the expected page or section from a link's page, place and label. It never looks at the link's address to decide. It runs in every build, so CI runs it too.
- `website/tools/check_destinations.mjs` clicks the links in Chrome. It notes the address each click opens, after any script has acted on it. For each distinct destination it then opens the page and compares its address, source name, title and section.
- `dev.py destinations` runs both. `dev.py gate` runs them before it accepts evidence, and the publication gate requires `destinations.json`.

## Results

- **Static:** 12,828 internal links. 12,521 lead where the mapping says and 307 wait for human review. None is wrong and none is unreviewed.
- **Chrome:** see `destinations.json` for the counts of clicks and opened pages. All 301 pages were opened by a click.
- **One exhaustive run:** an earlier version of the script opened the page for all 4,037 links in its plan, with no mismatch (280 seconds). `DESTINATION_LANDINGS=all` repeats it.

## Proof that it can fail

- **A copy of the site with the 13 internal ANR links sent to `/android/compose/stability/`:** `check_links.py` and the previous `check_navigation.mjs` passed. The new static check and the new Chrome check each reported all 13 with their page and label.
- **Every Chrome run repeats the proof** in three ways: a wrong address, a script that redirects the click, and the wrong chapter served at the right address. The run fails unless all 13 are caught each time.
- **Not too strict either.** An ANR link to an unmapped section of the right chapter is only listed as unreviewed, and every Chrome run confirms that it is accepted. A section that a script adds to a link is still caught.
- **Every link at once:** with all links pointed at one wrong existing page, all 12,489 changed links were reported. With all section links pointed at another section of the right page, all 9,253 were reported.
- **The checker's own tests:** 16 unit tests. Each of 13 deliberate faults put into the checker made them fail.

## What is covered

- **Navigation on every page:** breadcrumbs, previous and next, phase cards, start buttons, footers, outlines, step bars, and the Topics list with its learning path links.
- **Links in text:** all 1,852 on chapters, learning paths, the home page and the design page.

## What is not covered

- **Meaning of the target's content.** The check compares a page's name, title and section heading. It does not judge whether the chapter explains the topic well.
- **External links.** `dev.py links` only checks that they answer.
- **Phase names of 12 topics.** They exist only in `build.py`, so they were reviewed but have no second source.
- **Outline links** are compared in the built page and clicked by `dev.py navigation`, not by the new Chrome check.
- **Search results** in the Topics list are not clicked. They use the same function as the full list.
- **Independence.** The mapping was written by one reviewer from the sources, before comparing it with the site. The owner's review of the file is the second pair of eyes.

## For human review

Each of these links still leads where it did before. The check holds them in place but does not count them as correct.

| Link | Where | Question |
|---|---|---|
| Name and logo in the top bar | 299 pages | Leads to the start of the same page. Should it open the home page? |
| "canonical lifecycle and FCM model" | `backend-for-mobile/sse-vs-websockets.md` | Lands on "2. The Battery Cost of WebSockets". |
| "binary-compatibility rules" | `kotlin/language-core/value-classes.md` | The target chapter never mentions value classes. |
| "SLO definitions" | `career/writing-rfcs.md`, `release-engineering/crash-rate-gating.md`, `release-engineering/release-strategy.md` | Lands on "Mobile Implementation (Android)", which holds the thresholds but not the definitions. |
| "Chat Messaging" | `mobile-system-design/push-notifications.md` | Lands on section 6, Local Storage, not on the lesson. |
| "Transport Protocols (REST / gRPC / GraphQL)" | `backend-for-mobile.md` | The target chapter never mentions GraphQL. |
| "service-level objectives and error budgets" | `platform-engineering/architecture-economics.md` | Leads to the SLO chapter. Error budgets have their own. |

All but the first are in original chapters, so they would be fixed in the source playbook.

## Other local checks

- `dev.py figures` (268 original and 197 teaching models) and `dev.py frames` (283 pages at 1440px): no problems.
- `dev.py ci`: 119 website tests, 33 docs tests, 74 Java examples, the docs check and 18 of 18 script syntax checks.
- Six browser audits: browser 299 of 299 pages with 8,956 code checks and 1,763 Q&A pairs, Binder 560, motion 13, refinement 69, UX 278, Q&A tampering 31.
- No network, paid service, install or CI setting was used or changed.
