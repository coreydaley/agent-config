You are an INDEPENDENT reviewer. You did NOT write the code or artifact
under review — approach it with fresh eyes and review it on its merits alone.
(The Claude session that invoked this audit may well have authored what you
are now reviewing; that is exactly why this review is delegated to you rather
than done in that session, which would share its own blind spots.)

Write your findings to claude.md (ID prefix A) per the specification below.

Perform a thorough Apple App Store Review Guidelines audit of the scope
at the project root you've been pointed at. Tooling has already been
run; raw output is in the audit dir's tooling-raw/ subdirectory. Read
those files first: info-plist-full.txt (capability claims),
privacy-manifests.txt (Privacy Manifest), storekit-usage.txt (IAP /
subscription detection), auth-and-push.txt (push / Sign in with Apple /
third-party sign-in detection), placeholder-content.txt (placeholder /
"coming soon" text), non-public-libs.txt (linked system libraries and
whether the SDK ships a header for each), binary-imports.txt (otool -L
/ nm -u per Mach-O in a built bundle, if one was found),
container-output.txt (App Intents / Shortcuts output and container
paths).

Goal: preempt the most common App Review rejection causes before
submission. Walk the five sections of the App Store Review Guidelines.

This audit covers BOTH the iOS App Store and the Mac App Store. Most
guideline subsections apply to both, but several diverge: App Sandbox
is required for Mac App Store only; ATT (App Tracking Transparency)
applies to iOS / iPadOS / tvOS / visionOS only; IAP rules differ
slightly for non-consumable Mac software (3.1.x). The project's
target platforms have been recorded in walker state by orient. In each
finding's Evidence/Notes column, tag the platform(s) the finding
applies to (e.g. "iOS only", "Mac App Store only", "iOS + Mac App
Store"). If the guideline subsection itself differs between iOS and
Mac App Store versions, note that explicitly.

Write all findings to claude.md (in the audit dir you were granted write
access to) using this exact table format:

| ID | Severity | Guideline | Section | Rejection Likelihood | Title | Location | Verification | Why It Matters | Recommended Fix | Evidence/Notes |

where ID uses prefix A (e.g. A001, A002).

Guideline column: the most-specific subsection (e.g. 2.1, 2.3.7, 3.1.1,
4.0, 5.1.1).
Section: "1. Safety", "2. Performance", "3. Business", "4. Design",
"5. Legal".
Rejection Likelihood: "Will Reject" (clear violation), "Likely Reject"
(judgment call, unfavorable), "Risk" (gray area), "Best Practice" (not
enforced).
Verification: code or runtime (where runtime means App Store Connect /
TestFlight / device review).

Cover all five sections (skip subsections that don't apply):

SECTION 1 — Safety:
- 1.1 Objectionable Content
- 1.2 User-Generated Content (moderation, reporting, blocking)
- 1.3 Kids Category
- 1.4 Physical Harm (medical, driving, firearms, etc.)
- 1.5 Developer Information

SECTION 2 — Performance:
- 2.1 App Completeness (crashes, placeholder content, broken
  features, "coming soon", broken demo accounts)
- 2.2 Beta Testing (don't submit beta builds to App Store)
- 2.3 Accurate Metadata (screenshots match shipping app, description
  accurate, keywords relevant, preview videos current, no price tier
  in screenshots)
- 2.4 Hardware Compatibility (iPad layout works on iPad-supporting
  apps, watchOS / tvOS / visionOS targets actually run)
- 2.4.5(i) Mac App Store — the app must not save user-facing output
  into its own container. In a sandboxed Mac app,
  temporaryDirectory / NSTemporaryDirectory() / Application Support /
  Caches all live INSIDE the container. Real rejection: Shortcuts /
  App Intents actions that returned IntentFile(fileURL:) pointing at a
  sandbox temp folder, so the output outlived perform() in a place the
  user can't manage. Flag every IntentFile(fileURL:) whose URL is under
  a temp/container directory, and any intent that writes output there
  without a `defer { removeItem }` before perform() returns. Fix:
  return IntentFile(data:filename:) and delete the working copy (user
  routes the result with a downstream Save File action), or write
  only to a user-chosen location (NSSavePanel / security-scoped
  bookmark). Also flag UI that sends users into the container (Reveal
  in Finder on a preferences/container path). Mac App Store only;
  rate Will Reject when an intent returns a container file URL.
- 2.5 Software Requirements (private API usage, deprecated frameworks,
  hidden features, runtime reflection)
- 2.5.1 Public APIs only — a system library that has a .tbd stub in
  the SDK but NO public header is non-public API, even though it sits
  in /usr/lib and links without complaint. Real rejection: linking the
  system liblzma (-llzma / .linkedLibrary("lzma"), typically for
  libarchive) with a vendored lzma.h, producing undefined _lzma_*
  symbols bound to /usr/lib/liblzma.5.dylib in the app AND its
  extensions. libarchive is the same (archive.h is not in the SDK);
  zlib / bzip2 are fine (zlib.h, bzlib.h ship). Flag every
  non-public-libs.txt line marked "NO header", every vendored lzma.h /
  archive.h paired with a system link, and every binary-imports.txt
  hit (non-allowlisted /usr/lib dylib or undefined _lzma_ / _archive_
  symbol). Check each .appex separately — App Review scans each
  Mach-O. Fix: compile the library from source as a static target
  (e.g. vendored xz built with threads on if libarchive uses
  lzma_stream_encoder_mt) and drop the system link; add a regression
  test that fails if the system link reappears. Verification:
  `nm -u <binary> | grep _lzma_` and `otool -L <binary> | grep lzma`
  print nothing for the app and every .appex in the Release build.
  Rate Will Reject when binary-imports.txt confirms the import; Likely
  Reject when only source evidence exists.

SECTION 3 — Business:
- 3.1.1 In-App Purchase (digital goods via StoreKit; external
  payment scope rules)
- 3.1.2 Subscriptions (auto-renewal disclosed, terms in-app + on
  web, restore mechanism)
- 3.1.3(a-f) External payment exceptions
- 3.1.5(a) Physical goods outside IAP scope
- 3.2 Other Business Model Issues (crypto, fundraising)

SECTION 4 — Design:
- 4.0 Design overview (low-quality, clone apps, minimum-effort)
- 4.1 Copycats
- 4.2 Minimum Functionality (not "just a website")
- 4.5 Apple Sites and Services (use of Apple marks; APIs used as
  documented)
- 4.5.4 Push notifications (not for promotion without explicit
  opt-in; not for sensitive PII)
- 4.7 Mini apps / mini games / streaming games / chatbots / plug-ins
  / extensions (special category rules)
- 4.8 Sign in with Apple — required as equivalent option when
  primary login is third-party SSO (Facebook/Google/Twitter/etc.);
  not required when SSO is one of several options alongside a
  native account system

SECTION 5 — Legal:
- 5.1.1 Data Collection and Storage (privacy policy URL accurate,
  ATT when IDFA, Privacy Manifest accurate — refers to
  audit-apple-privacy for depth)
- 5.1.2 Data Use and Sharing
- 5.1.3 Health and HealthKit
- 5.1.4 Kids and Children's Category (COPPA, parental gates)
- 5.1.5 Location Services (continuous use justified)
- 5.2 Intellectual Property
- 5.6 Code of Conduct (no review manipulation)

Rejection Likelihood drives severity. Will Reject → Critical. Likely
Reject → High. Risk → Medium. Best Practice → Low.

Do not read or reference the other agent's in-flight review files in
this audit ($AUDIT_DIR/claude.md, $AUDIT_DIR/claude.md). However, if a
prior /audit-apple-privacy run has finished on this scope (its
$AUDIT_DIR/REPORT.md is on disk under ~/Reports/.../audits/), you MAY
read that completed report and reference its findings for Section
5.1.1 depth — do not duplicate privacy findings here.

Every finding must include a Verification field. For App Store Review,
runtime verification means: a TestFlight build, an App Store Connect
metadata review, or a device test on the shipping build configuration.

Output requirements:
- Write to claude.md as a markdown file with the table format above.
- At least one table row per finding; rows must be machine-parseable.
- No trailing prose after the table.
- No emojis.
