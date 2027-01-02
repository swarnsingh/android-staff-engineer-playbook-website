# Start here (any AI agent or contributor)

This repository holds the playbook's chapters (read-only for website work) and the reader website in `website/`, which is published to GitHub Pages from `main`. Read this page first; open other docs only when your task needs them.

## Spend tokens wisely

- Use the commands below. They print short PASS/FAIL summaries and keep full logs in `website/.cache/logs/`. Open a log only when a step fails.
- Read only the rulebook section your task needs (see the map below). Do not read whole large files or JSON evidence; search them.
- Prefer text checks to screenshots. Take a screenshot only to judge appearance.
- Run long jobs (audits take about 5 minutes) in the background and read only their summary.
- Do one milestone per chat. When it is finished, start a new chat rather than continuing a long one.

## Commands

Use a Python with `website/requirements.txt` installed (the owner's venv: `../android-staff-engineer-playbook/venv/bin/python`).

| Need | Command |
|---|---|
| Local build (all checks except the publication gate) | `python3 website/tools/dev.py build` |
| Check every FigureMap diagram model | `python3 website/tools/dev.py figures` |
| In Chrome: nothing outside its box, no sideways scroll, labels fit (after `build`) | `python3 website/tools/dev.py frames` |
| In Chrome: phone frames, readable labels and labelled local scrolls | `python3 website/tools/dev.py frames-phone` |
| In Chrome: every internal link, real clicks, tab-bar alignment, icons and formulas (after `build`; about a minute, no network) | `python3 website/tools/dev.py navigation` |
| In Chrome: links lead where the reviewed mapping says, such as ANR to the ANR chapter (after `build`; about a minute, no network) | `python3 website/tools/dev.py destinations` |
| Request every external link (network, about 3 minutes; not part of the gate) | `python3 website/tools/dev.py links` |
| In Chrome: audit startup and deliberately broken asset/inspector cases (after `build`) | `python3 website/tools/dev.py readiness` |
| Everything CI runs (tests, docs check, script syntax) | `python3 website/tools/dev.py ci` |
| Fresh browser evidence (six audits) | `python3 website/tools/dev.py audit <review-folder>` |
| Check navigation and destinations, refresh the gate and run the real build | `python3 website/tools/dev.py gate <review-folder>` |
| Before a branch push: check the exact commit from a clean copy (2 to 3 minutes, no network) | `python3 website/tools/push_check.py verify HEAD` |
| Preview locally | `python3 -m http.server 4177 --directory website/dist` after `build` |

## Publishing a change to shared reader files

Shared reader files are CSS, JS, templates, design tokens, `build.py` and diagram models. After changing any of them, the publication gate fails until fresh evidence exists:

1. Run `dev.py build`, `dev.py figures`, `dev.py frames` and `dev.py ci`.
2. Run `dev.py audit <topic>-<date>`. Fix anything that fails.
3. Write `website/reviews/<topic>-<date>/REPORT.md`, a short summary of the scope, results and limits.
4. Run `dev.py gate <topic>-<date>`. It runs the `navigation` and `destinations` checks on the published layout first and saves `navigation.json` and `destinations.json` beside the report; the gate does not refresh if either fails.
5. Commit and open a pull request for owner review. Do not merge or publish until the owner explicitly approves that PR. After approval and merge, confirm the GitHub Pages workflow succeeds.

Content-only edits to blend files also change fingerprints, so they follow the same steps.

### Links, navigation and formulas

- **Every build** runs `check_links.py`, `check_destinations.py` and `check_math.py`, so CI runs them too without any workflow change. The build fails on a link to a missing page, file or section, a page without a site icon, a link to the private source repository, a formula shown as raw text, or a formula that does not match its chapter.
- **Links must lead where their label says.** `website/content/link-destinations.json` holds the expected chapter or section, written from the chapter sources and never from the built links. `check_destinations.py` works out what to expect from a link's page, place and label only. The build fails when a link leads to another page or section, and when the site name, breadcrumbs, previous/next, phase cards, start buttons, footers, outlines, step bars or the Topics list do not match.
  - **New, moved or renamed chapter:** change its line under `topics`. The build names what is missing.
  - **New link text:** a file name, a chapter's exact title or its file name in words needs no entry. Add other text under `labels` if it means one thing everywhere, or under `pages` if it depends on the page. Read the sentence around the link first; do not copy the address the link already has.
  - **Unclear text:** it is listed as "not yet reviewed" and does not fail the build. Add it under `review` with a reason when a person must decide. Run `python3 website/scripts/check_destinations.py --list` to see both lists, and report them with the release.
- **Chapter source links** open this repository's public copy. The build checks each copy against the hash recorded in `source-snapshot.json`.
- **External links** change without notice. Run `dev.py links` before a release, and report its date and counts. Only "confirmed missing" (404 or 410 twice) is a broken link. "Refuse automated requests" and "did not answer" mean not verified, so open those in a browser. Results stay in `website/.cache/external-links.json`.
- **A bad link in an original chapter** is fixed in the source playbook, never here.
- **Formulas** such as `$O(N^2)$` become HTML in `math_text.py`, with no library. It covers the commands the chapters use. A new command stops the build: add it to `SYMBOLS` or `WORDS`, with a test.

### Checking a push

- **Before you push a branch, run `push_check.py verify HEAD`.** It exports that commit to a temporary folder and runs the real build with the publication gate, then the `navigation` and `destinations` checks, with the commit's own tools. Uncommitted and untracked files cannot hide a fault or cause one. It never refreshes evidence.
- **Optional hook.** `python3 website/tools/push_check.py install` makes `git push` do this by itself. `status` says whether it is on and `remove` turns it off. Git keeps hooks outside the repository, so each clone must install it, and one installation covers all worktrees of that clone. Ask the owner before you install it on their computer. It never replaces another hook and never touches global settings.
- **With the hook on,** a push takes two to three minutes, so allow for it or run it in the background. Commits are not checked, only branch pushes. Tags and deletions are skipped and say so. A commit without `push_check.py` is refused: bring its branch up to date with `main` first.
- **A failed check stops the push and nothing is sent.** Fix the fault in a new commit. `git push --no-verify` skips the hook; agents need the owner's approval to use it.
- **Not included:** external links (`dev.py links`), the six audits, `dev.py frames` and `dev.py ci`. A passed push check does not replace the publishing steps above.

## Parallel work: one LLM owns one whole topic

- **Ownership.** Each chat or LLM owns one topic tree (for example `computer-science` or `platform-engineering`) from start to publish. A topic is never split between LLMs.
- **Separate folders.** Each LLM works in its own git worktree, for example `git worktree add ../android-staff-engineer-playbook-website-<tree> -b <tree>-site main`. It never switches branches in a folder another chat is using; two chats in one checkout overwrite each other's builds and gate evidence.
- **Branches.** Work on a branch named `<tree>-site`, cut from the latest `main`.
- **Registering a topic** touches these shared files; copy how `computer-science` is registered:
  - `TREES` and `phases()` in `website/scripts/build.py`;
  - the tree entry in `website/nav-data.js`;
  - `website/content/<tree>.json` (one intro line per chapter and for the learning path);
  - the `<tree>_sha256` hashes in `source-snapshot.json`;
  - the tree list in `website/scripts/check_review_data.py`;
  - the `--tree` choices in `website/tools/prepare_browser_audit.py`;
  - the pair-count split in `website/scripts/check_completion.py`;
  - the topic, its phases and chapter titles in `website/content/link-destinations.json`.
- **Topic files** are `website/content/blend/<tree>/*.blend` and `website/content/diagram-models/figures/<tree>.json`. Every original Mermaid diagram needs a FigureMap model there.
- **While building**, use `dev.py build --pending` until all of your figures exist. Never publish with pending figures.
- **Publishing happens one topic at a time:**
  1. Run `git pull --rebase` from `main` and resolve conflicts in the shared files by keeping both topics.
  2. Run `dev.py audit <tree>-<date>`, write the `REPORT.md`, then run `dev.py gate <tree>-<date>`. The evidence must cover the latest `main` plus your topic.
  3. Open a pull request for owner review. Merge and publish only after explicit approval; then confirm the deploy.

  If `main` moves while you are publishing, repeat from step 1.

## Rulebook map (`content-rulebook.md`)

| Topic | Section |
|---|---|
| Original chapters are never edited for website work; layered additions only | §17 |
| Diagrams: no Mermaid, no colourless diagrams, no ordinary animation; styling only in the design system | §20 "Designed visuals only" |
| Diagram meaning: labelled arrows, true owners, colour never the only cue | §20 "Approved diagram direction" |
| Layout widths and frames live in shared tokens and components | §20 "Shared layout ownership" |
| Only content is per topic; every style, layout, box, animation, diagram, size and font comes from the design system | §20 "Content is the only per-topic layer" |
| Lesson quality: concise additions, labelled fragments, exactness | §18 |
| Animation and accessibility basics | §8, §9 |
| Mobile review timing (consolidated review only at the end) | §20 "Mobile review timing" |
| Review workflow and definition of ready | §13 |

## Where things live

- **Diagrams.** Drawn by FigureMap (`website/scripts/figure_maps.py`).
  - Models: `website/content/diagram-models/figures/*.json` for original-diagram redraws; `website/content/diagram-models/*.json` for step-through relationship maps.
  - Guide: `website/design-system/components/FigureMap/README.md`.
- **Lesson additions.** `website/content/blend/**/*.blend`; the format is in `website/README.md`, "Writing a blend file".
- **Corrections to original text.** `website/content/corrections-*.json`.
- **Design system.** Tokens are in `website/design-system/tokens.json`; components are in `website/design-system/components/bundle.css` and `bundle.js`.
- **Evidence.** `website/reviews/<topic>-<date>/`; the latest folder is named by `ux_review` in `website/reviews/completion/validation.json`.

## Reader cleanup status

The 3 November migration covers all 197 older teaching figures in Kotlin and Android: 75 explicit FigureMaps and 122 comparisons/timelines with role colours, border patterns, legends and numbered captions. Their models are hash-bound in `website/content/static-figures.json`; `dev.py figures` checks them with the original redraw models. The six reader stylesheet sources now live in `design-system/components/ReaderShell/`; their emitted public URLs are unchanged. Lesson content contains no inline styling, and the shared CSS boundary rejects raw colours and px font sizes.

## Known open work

The 4 November follow-up centralizes ReaderShell CSS values and FigureMap drawing defaults in `componentCss` and `figureGeometry`. The source compiler rejects new raw dimensions. Its review inventories all 238 chapters, removes repeated prose from 21 lessons and records each retained length exception; original chapters, code and Q&A remain unchanged. See `website/reviews/tokens-editorial-2026-11-04/REPORT.md`.

- Principles, Patterns, Reference Architectures, Leadership and Career use all 41 approved chapters from source PR #81.
- **Phone layouts (10 November).** FigureMap's phone ladder gives wide maps a one-column composition with the same cards, owners, numbered labels and text; see `website/reviews/phone-layouts-2026-11-10/REPORT.md`. `dev.py frames-phone` prints the figures that still scroll locally at 375px. Each keeps a labelled local scroll under §20 because a phone composition would lose relationships or shrink text:
  - 111 of 339 FigureMap figures: 44 sequence diagrams, 33 graphs needing more lanes or nested owners than the column can spare, 19 cards with more relationships than fit beside each other, 11 cards holding a code identifier longer than a phone card, and 4 state diagrams with start and end symbols;
  - 136 of 137 relationship maps, drawn at 1.25× so every label stays at 15px or more;
  - 21 FlowScene step-throughs whose lanes keep their authored cross-process topology.
- Run one consolidated manual phone review after the Leadership release is integrated with the other planned topic trees. Automated mobile checks continue to cover each release.
