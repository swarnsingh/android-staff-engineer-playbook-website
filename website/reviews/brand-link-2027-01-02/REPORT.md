# The site name leads to the home page

## Scope

Starts from website main `1f7f43e`. Chapters, lessons, diagrams, styles and `source-snapshot.json` are unchanged.

The logo and name in the top bar of 299 pages led to the start of the same page. They now open the home page, as readers expect. The owner chose this on 2027-01-02.

- `reader.html` links to the site's base address instead of `#problem`.
- `app.js` no longer treats the name as a jump within the page.
- The destination check expects the home page for this link by rule. Its entry under `review` is removed, so 8 links in 8 entries still wait for the owner.
- The home page and the design-system page have no such link and are unchanged.

One test of the push check failed when the tests ran in the background, because a shell makes background commands ignore the interrupt that the test sends. The test now sets this itself. The push check is unchanged.

## Validation

- Figures: 268 original and 197 teaching models, no problems.
- Frames: 283 pages at 1440 px and 375 px, no problems.
- Six browser audits: 299 pages, 8,964 code checks and 1,763 question-and-answer pairs; Binder 560, motion 13, refinement 69, UX 278 and tampering 31. All passed.
- Local CI: 135 website tests, 33 docs tests, 74 Java examples, the docs check and 18 script syntax checks passed.
- A new test confirms that a site name leading to a section or to another page is reported.
- `navigation.json` and `destinations.json` hold the results of the two link checks in Chrome.

## Compared with the published site

The build was compared file by file with the build of `1f7f43e`, leaving out the version number that every page adds to its script and style addresses. Of 666 files, 366 are the same. On 299 pages the only difference is the address of the site name. The remaining file is `app.js`. In Chrome, all 299 site-name links lead to the home page, and the check opens the home page for real from each topic.

## Links that still wait for the owner

| Label | On | Why a person must decide |
|---|---|---|
| canonical lifecycle and FCM model | SSE vs WebSockets | Opens a section about battery cost |
| binary-compatibility rules | Value classes | The target chapter never mentions value classes |
| SLO definitions | Writing RFCs, crash-rate gating, release strategy | Opens "Mobile Implementation (Android)", which holds the thresholds but not under that name |
| Chat Messaging | Push notifications design | Opens the lesson's section on local storage |
| Transport Protocols (REST / gRPC / GraphQL) | Backend for Mobile | The target chapter does not cover GraphQL |
| service-level objectives and error budgets | Architecture economics | Names two topics and opens one of them |

## Limits

Chrome only, without a manual phone review. External links were not checked.
