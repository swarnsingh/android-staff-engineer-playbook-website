# Reader navigation, tab bar, icon, links and formulas

## Scope

Starts from website main `b417f74`. Original chapters and `source-snapshot.json` are unchanged.

| Problem on the live site | Fix |
|---|---|
| 22 phase cards on 7 learning paths did nothing | A card jumps to its phase heading when the page has one, and otherwise opens the phase's first chapter |
| The tab bar's background stuck out past the page card | The wide mask appears only while a bar is stuck, and lines up with the card |
| No site icon on any page | SVG, 32px and 180px icons drawn from the brand mark |
| 299 chapter-source links opened a private repository (404 for readers) | They open this repository's public copy and say so |
| 12 dead links in the design-system gallery | The sample step list opens the real lesson |
| 1 missing page, 1 removed paper and 4 wrong section names in website-authored sources | Replaced with the current official address |
| 97 formulas on 8 pages, such as `$O(N^2)$`, showed as raw text | Rendered as HTML when the site is built |

All 299 public copies were compared with the private file at the linked commit: every one is byte-identical. `check_review_data.py` keeps checking the recorded hashes on each build.

## Why the earlier checks missed these

- The UX audit tested phase-card targets, but only on a fixed list of two paths, Kotlin and Android.
- The docs check reads Markdown links, not built pages. The refinement audit tested links on the home page and gallery only, and ignored the section part.
- Layout checks looked for overflow inside the reading column. None compared the bar with the card.
- No audit looked for an icon, and two scripts ignored the `favicon.ico` error.
- The external link check skipped the private repository and read Markdown only, not website-authored sources.
- The preservation checks compare each page with its Markdown. Raw formulas were in both, so they matched.

## New checks, run on the old and new builds

| Check | Main `b417f74` | This branch |
|---|---|---|
| Real clicks on phase cards that lead nowhere | 22 | 0 |
| Tab-bar and step-bar cases that do not match the card (at rest, stuck) | 20, 20 | 0, 0 |
| Pages without a site icon | 301 | 0 |
| Links to a missing section | 34 | 0 |
| Links to the private repository | 299 | 0 |
| Formulas shown as raw text | 97 | 0 |

`dev.py navigation` covers all 301 pages at 1280px, and 32 of them at 375px. It tests every rendered link for a reachable click point, follows 4,873 in-page links, makes 163 mouse clicks and takes 726 colour samples around the bars (seven widths, plus dark, sepia and contrast at 1280px).

It also switches Focus on and off at 1280, 1440 and 1920px without resizing the window, and compares the stuck bars' mask with the card.

- **Today Focus does not change the card's width.** The card is capped at 880px and its narrowest desktop column is 971px, so readers never saw a stale mask. A sweep of 219 window widths on two lessons found no change.
- **The mask still depended on a window resize.** With the cap lifted to 1,300px, Focus resized the card to 1,230px and the mask stayed at 880px. The mask now follows the card itself.
- The check includes that wider case, and reports 9 faults on the earlier commit `fe13b8c`.

The gate runs this check before it refreshes, and rejects evidence that failed, is incomplete or is missing.

## Formulas

`math_text.py` turns the chapters' formulas into plain HTML: powers, fractions and the eight TeX commands in use. It adds no library, font or script. The original TeX stays on each formula, and screen readers get a plain reading such as "O(N^2)".

- An unsupported command stops the build instead of showing something wrong.
- Every build compares each page's formulas with its chapter, and fails on a raw, lost, repeated or changed one.
- `dev.py navigation` measures all 97 at 1280px and 375px: visible, powers raised, fractions stacked, inside the text column. With deliberately broken styles it reports 18 faults.
- Prices, code and escaped dollar signs are left alone, and tests cover them.

## Local validation

- Build: 36,494 original units preserved across 299 pages; 301 source hashes verified; 22 tampering cases detected.
- Six browser audits: 299 pages, 8,924 code checks, 1,760 question-and-answer pairs, Binder 560, Motion 13, Refinement 69, UX 278, Q&A tampering 31.
- Desktop and 375px layout checks on 283 lessons, 465 figure models, 103 website tests, 33 docs tests, 74 Java examples, the docs check and 16 script syntax checks.

## External links

Run on 2027-01-01 at 15:30 UTC: 4,203 links to 1,628 addresses.

- 1,618 work, and 2 more redirect to the project's new official site.
- 2 open the right page but miss the section. Both are in original chapters, so they belong in the source playbook: `rendering.md` (`#adaptive-refresh-rate` is now `#arr`) and `localization-and-internationalization.md` (`#rtl`).
- 5 refuse automated requests and 1 did not answer, so 6 are not verified. None is confirmed broken.
- A page counts as missing only after two 404 or 410 answers. One such answer after a timeout, 429 or 503 is now retried instead of being reported as missing.

## Limits

The formula renderer covers only what the chapters use today. Square roots, subscripts and sums are not supported and would stop the build.

Screen-reader labels were checked as text, not with a screen reader. Chrome only; Safari, Firefox and real phones were not tested. External results describe that run, not future availability.
