# Node: orient

Phase 1 of the framework — run audit-specific tooling into `$AUDIT_DIR/tooling-raw/` and build a brief orientation note. **Apple App Store Review has Phase 1 tooling but no emergency-exit gate** — App Review rejection is not a "now" event the way a leaked credential is.

## Inputs

- `$AUDIT_DIR`, `$PROJECT_CWD` from walker state
- The scope's source tree (read-only)

```bash
AUDIT_DIR=$(scripts/walk.sh get --state "$STATE" --key audit_dir)
PROJECT_CWD=$(scripts/walk.sh get --state "$STATE" --key project_cwd)
TO=$(bash ~/.claude/lib/audit-runner.sh timeout-bin)
[ -z "$TO" ] && echo "⚠️ no timeout command available; install via 'brew install coreutils' for tool timeouts" \
  >> "$AUDIT_DIR/tooling-raw/STATUS.md"
```

## Steps

### 0. Detect target Apple platforms

The iOS App Store and Mac App Store apply somewhat different guideline subsections (App Sandbox requirement, ATT applicability, IAP rules for non-consumable Mac software). Record detected platforms so reviewers can tag each finding with the platform(s) it applies to.

```bash
PLATFORMS=""
for kind in IPHONEOS MACOSX WATCHOS TVOS XROS; do
  if grep -rqE "^[[:space:]]*${kind}_DEPLOYMENT_TARGET" "$PROJECT_CWD" --include='*.pbxproj' --include='*.xcconfig' 2>/dev/null; then
    case "$kind" in
      IPHONEOS) PLATFORMS="$PLATFORMS iOS";;
      MACOSX)   PLATFORMS="$PLATFORMS macOS";;
      WATCHOS)  PLATFORMS="$PLATFORMS watchOS";;
      TVOS)     PLATFORMS="$PLATFORMS tvOS";;
      XROS)     PLATFORMS="$PLATFORMS visionOS";;
    esac
  fi
done
if [ -f "$PROJECT_CWD/Package.swift" ]; then
  for p in iOS macOS watchOS tvOS visionOS macCatalyst; do
    grep -qE "\.${p}\(" "$PROJECT_CWD/Package.swift" && PLATFORMS="$PLATFORMS $p"
  done
fi
PLATFORMS=$(echo "$PLATFORMS" | tr ' ' '\n' | sort -u | tr '\n' ',' | sed 's/^,//;s/,$//')
scripts/walk.sh set --state "$STATE" --key target_platforms --value "${PLATFORMS:-unknown}"
echo "Detected target platforms: ${PLATFORMS:-unknown}" >> "$AUDIT_DIR/tooling-raw/STATUS.md"
```

### 1. Run Phase 1 tooling

App Store Review tooling is grep/plist-based — surface IAP usage, push usage, Sign in with Apple presence, third-party sign-in, and placeholder content for the reviewers. **Never block on a missing tool.**

```bash
# Snapshot Info.plist (full)
find "$PROJECT_CWD" -name "Info.plist" -not -path '*/.*' -not -path '*/Pods/*' \
  -exec sh -c 'echo "=== $1 ==="; /usr/libexec/PlistBuddy -c "Print" "$1" 2>/dev/null' _ {} \; \
  > "$AUDIT_DIR/tooling-raw/info-plist-full.txt" 2>&1

# Privacy Manifest snapshot
find "$PROJECT_CWD" -name "PrivacyInfo.xcprivacy" -not -path '*/.*' \
  -exec sh -c 'echo "=== $1 ==="; cat "$1"' _ {} \; \
  > "$AUDIT_DIR/tooling-raw/privacy-manifests.txt" 2>&1

# Detect IAP / StoreKit
{
  echo "=== StoreKit usage ===";
  grep -rn "StoreKit\|SKProduct\|SKPaymentQueue\|Product.products\|Transaction\." \
    --include="*.swift" "$PROJECT_CWD" 2>/dev/null | head -50;
  echo;
  echo "=== Subscription terminology ===";
  grep -rn -i "subscription\|auto-renew\|free trial\|introductory" \
    --include="*.swift" "$PROJECT_CWD" 2>/dev/null | head -30;
} > "$AUDIT_DIR/tooling-raw/storekit-usage.txt"

# Detect SiriKit / Push / Sign in with Apple
{
  echo "=== Push notifications ===";
  grep -rn "UNUserNotificationCenter\|registerForRemoteNotifications" \
    --include="*.swift" "$PROJECT_CWD" 2>/dev/null | head -30;
  echo;
  echo "=== Sign in with Apple ===";
  grep -rn "ASAuthorizationAppleID\|AuthenticationServices" \
    --include="*.swift" "$PROJECT_CWD" 2>/dev/null | head -20;
  echo;
  echo "=== Third-party sign-in ===";
  grep -rn -i "GoogleSignIn\|FacebookLogin\|TwitterKit\|FBSDKLoginManager" \
    --include="*.swift" "$PROJECT_CWD" 2>/dev/null | head -20;
} > "$AUDIT_DIR/tooling-raw/auth-and-push.txt"

# Detect placeholder content
{
  echo "=== Placeholder text ===";
  grep -rn -i "lorem ipsum\|todo:\|fixme:\|placeholder\|coming soon\|test123\|example.com" \
    --include="*.swift" --include="*.json" "$PROJECT_CWD" 2>/dev/null | head -50;
} > "$AUDIT_DIR/tooling-raw/placeholder-content.txt"
```

#### Guideline 2.5.1 — system libraries with no public SDK header

A library that ships in `/usr/lib` and has a `.tbd` stub in the SDK still counts as **non-public API** when the SDK has no header for it. `liblzma` is the canonical case: `-llzma` / `.linkedLibrary("lzma")` links cleanly, a project vendors `lzma.h` so `#include <lzma.h>` resolves (often for libarchive), and App Review rejects the binary under 2.5.1 for undefined `_lzma_*` symbols bound to the system dylib. The fix is compiling the library from source as a static target, not linking the system copy. Capture every linked system library, whether the SDK has a header for it, and — when a built `.app` exists — what each Mach-O in the bundle (app **and** every `.appex`) actually imports.

```bash
SDK=$(xcrun --show-sdk-path 2>/dev/null)
{
  echo "=== Linked libraries (Package.swift linkedLibrary / OTHER_LDFLAGS -l / pbxproj .tbd) ===";
  grep -rnoE '\.linkedLibrary\("[A-Za-z0-9_+.-]+"' --include='Package.swift' "$PROJECT_CWD" 2>/dev/null;
  grep -rnoE '(^|[[:space:]"])-l[A-Za-z0-9_+.-]+' --include='*.xcconfig' --include='*.pbxproj' "$PROJECT_CWD" 2>/dev/null;
  grep -rnoE 'lib[A-Za-z0-9_+.-]+\.tbd' --include='*.pbxproj' "$PROJECT_CWD" 2>/dev/null | sort -u;
  echo;
  echo "=== SDK header check per linked library (SDK: ${SDK:-not found}) ===";
  # Libraries whose public header name doesn't match the lib name; these are public.
  KNOWN_PUBLIC="z bz2 c++ c sqlite3 xml2 xslt iconv compression objc System resolv swiftCore"
  { grep -rhoE '\.linkedLibrary\("[A-Za-z0-9_+.-]+"' --include='Package.swift' "$PROJECT_CWD" 2>/dev/null | sed -E 's/.*\("//;s/"$//';
    grep -rhoE '(^|[[:space:]"])-l[A-Za-z0-9_+.-]+' --include='*.xcconfig' --include='*.pbxproj' "$PROJECT_CWD" 2>/dev/null | sed -E 's/.*-l//';
    grep -rhoE 'lib[A-Za-z0-9_+.-]+\.tbd' --include='*.pbxproj' "$PROJECT_CWD" 2>/dev/null | sed -E 's/^lib//;s/\.tbd$//';
  } | sort -u | while read -r lib; do
    [ -z "$lib" ] && continue
    case " $KNOWN_PUBLIC " in *" $lib "*) echo "$lib: public (known header)"; continue;; esac
    if [ -n "$SDK" ] && { [ -f "$SDK/usr/include/$lib.h" ] || [ -d "$SDK/usr/include/$lib" ] || [ -f "$SDK/usr/include/lib$lib.h" ]; }; then
      echo "$lib: public header found in SDK"
    elif [ -n "$SDK" ] && [ -f "$SDK/usr/lib/lib$lib.tbd" ]; then
      echo "$lib: SDK has lib$lib.tbd but NO header — non-public (2.5.1 risk; e.g. lzma, archive)"
    else
      echo "$lib: not an SDK library (vendored/third-party) or SDK not found"
    fi
  done;
  echo;
  echo "=== Vendored copies of headers the SDK does not ship (lzma.h, archive.h) ===";
  find "$PROJECT_CWD" \( -name 'lzma.h' -o -name 'archive.h' -o -name 'archive_entry.h' \) \
    -not -path '*/.build/*' -not -path '*/DerivedData/*' 2>/dev/null;
} > "$AUDIT_DIR/tooling-raw/non-public-libs.txt" 2>&1

# Built-binary imports. Set BUILT_APP=/path/to/MyApp.app to point at a Release
# build; otherwise look in the project's own build/ and DerivedData/ only.
APPS=()
if [ -n "${BUILT_APP:-}" ] && [ -d "$BUILT_APP" ]; then
  APPS+=("$BUILT_APP")
else
  for d in "$PROJECT_CWD/build" "$PROJECT_CWD/DerivedData"; do
    [ -d "$d" ] && while IFS= read -r p; do APPS+=("$p"); done < \
      <(find "$d" -maxdepth 6 -name "*.app" -type d -not -path '*/PlugIns/*' 2>/dev/null | head -5)
  done
fi
{
  for a in "${APPS[@]}"; do
    # Every Mach-O in the bundle: main executable plus each .appex (separately scanned by App Review).
    find "$a" -type f -perm -u+x -not -name '*.dylib' \
      -not -path '*/Frameworks/*' -not -path '*/_CodeSignature/*' 2>/dev/null \
      | while read -r bin; do
        otool -h "$bin" >/dev/null 2>&1 || continue
        echo "=== $bin ==="
        echo "--- /usr/lib dylibs loaded (otool -L) ---"
        otool -L "$bin" 2>/dev/null | grep '/usr/lib/' | grep -vE 'libSystem|libobjc|libc\+\+|libswift|libz\.|libbz2|libsqlite3|libxml2|libiconv|libcompression|libresolv'
        echo "--- undefined lzma/archive symbols (nm -u) ---"
        nm -u "$bin" 2>/dev/null | grep -E '^_(lzma|archive)_' | head -20
      done
  done
} > "$AUDIT_DIR/tooling-raw/binary-imports.txt" 2>&1
[ ${#APPS[@]} -eq 0 ] && echo "no built *.app found (set BUILT_APP=...); binary-imports.txt is source-only — run nm -u / otool -L on the Release build to verify 2.5.1 findings" \
  >> "$AUDIT_DIR/tooling-raw/STATUS.md"
```

#### Guideline 2.4.5(i) (Mac App Store) — user output left in the app container

In a sandboxed Mac app, `FileManager.default.temporaryDirectory`, `NSTemporaryDirectory()`, Application Support, and Caches all resolve **inside the app's container**. App Review rejects under 2.4.5(i) when the app saves user-facing output there — the real case was App Intents / Shortcuts actions returning `IntentFile(fileURL:)` pointing at a sandbox temp folder (the file outlives `perform()` and sits where the user can't manage it). It also flags UI that sends users into the container (e.g. a "Reveal in Finder" button on a preferences file path). The fix is returning `IntentFile(data:filename:)` and deleting the working copy before `perform()` returns, or writing only to a user-chosen location (`NSSavePanel`, a downstream Save File action).

```bash
{
  echo "=== IntentFile returned by file URL (output must outlive perform(); where does it live?) ===";
  grep -rn "IntentFile(fileURL:" --include="*.swift" "$PROJECT_CWD" 2>/dev/null | head -30;
  echo;
  echo "=== App Intents files writing to temp / container locations ===";
  grep -rlE "AppIntent|IntentFile" --include="*.swift" "$PROJECT_CWD" 2>/dev/null \
    | xargs grep -nE "temporaryDirectory|NSTemporaryDirectory|applicationSupportDirectory|cachesDirectory|containerURL" 2>/dev/null | head -40;
  echo;
  echo "=== Cleanup of working dirs in intents (defer removeItem) ===";
  grep -rlE "AppIntent|IntentFile" --include="*.swift" "$PROJECT_CWD" 2>/dev/null \
    | xargs grep -nE "removeItem\(at:" 2>/dev/null | head -20;
  echo;
  echo "=== UI pointing users into the container (Reveal in Finder / container paths) ===";
  grep -rnE "activateFileViewerSelecting|selectFile\(.*inFileViewerRootedAtPath|Library/Containers|Reveal in Finder|Show in Finder" \
    --include="*.swift" "$PROJECT_CWD" 2>/dev/null | head -20;
} > "$AUDIT_DIR/tooling-raw/container-output.txt" 2>&1
```

### 2. Emergency-exit check

**None for this audit.** App Review rejection is not a "now" event — it's a sprint blocker, surfaced via the Submission Blocker tier in the final report. The `orient → emergency_exit` edge in the graph stays for graph uniformity but is never taken here.

### 3. Survey

In conversational text (not a persisted file), note:

- Resolved scope (`$PROJECT_CWD`) and any obvious sub-paths (`*.xcodeproj/`, `Package.swift`, `Podfile`, `fastlane/metadata/`)
- IAP usage, push usage, Sign in with Apple presence, third-party sign-in presence, placeholder content (from `tooling-raw/`)
- Category-specific concerns: medical app? kids category? HealthKit? location-based? UGC?
- Linked system libraries the SDK has no header for (`non-public-libs.txt`) and whether a built binary was available to confirm imports (`binary-imports.txt`, or a STATUS.md note if not)
- App Intents / Shortcuts actions returning `IntentFile(fileURL:)` or writing to temp/container paths (`container-output.txt`) — Mac App Store targets only
- Any App Store Connect metadata checked into the repo (Fastlane metadata, descriptions, screenshots) — if present, audit it for accuracy
- App category and audience (kids? regulated? consumer? B2B?) — many guidelines are category-specific
- **If no Swift/Apple source found**: notify the user and bail; this audit doesn't apply

This is for the user's situational awareness, not a persisted artifact.

### 4. Persist any run-scoped state Phase 2 needs

```bash
scripts/walk.sh set --state "$STATE" --key emergency_exit --value "0"
```

## Outputs

- `$AUDIT_DIR/tooling-raw/` populated with whatever tools were available
- `$AUDIT_DIR/tooling-raw/STATUS.md` documents skipped tools
- `$AUDIT_DIR/tooling-raw/info-plist-full.txt`, `privacy-manifests.txt`, `storekit-usage.txt`, `auth-and-push.txt`, `placeholder-content.txt`, `non-public-libs.txt`, `binary-imports.txt`, `container-output.txt` exist (may be empty)
- Walker state has `emergency_exit=0`

## Outgoing edges

- **`proceed`** → `independent_reviews`. Always taken in this audit.
- **`emergency`** → `emergency_exit`. Never taken in this audit (kept for graph uniformity).

```bash
scripts/walk.sh transition --state "$STATE" --from orient --to independent_reviews --condition proceed
```

## Failure modes

- A tool times out → captured in its `.log` file; orient proceeds. Phase 2 reviewers see the partial output.
- All tooling fails / missing → `STATUS.md` documents the degradation; orient still proceeds. Phase 2 reviewers do more manual code reading.
- No Swift/Apple source in scope → this audit doesn't apply; notify the user and stop before Phase 2.
