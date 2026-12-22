# ATool Release Notes

## v2.10.4

Changes since the published v2.10.3 release (`d2c739a`).

- Restore the **Favorite** checkboxes in Field Manager and Clause Manager on
  macOS. Both checked and unchecked states are visible, so you can see and
  change which fields and clauses appear in Favorites Manager.

## v2.10.3

Changes since the published v2.10.2 release (`995e714`).

- Clause Manager's **Update Triggers** now finds affected Layout and Content
  triggers alongside Document triggers. Filter the review queue by type,
  compare current and proposed conditions, and apply updates individually
  or in bulk. Bulk apply skips triggers edited or removed since the preview.
- The trigger review shows **Close** when there are no pending proposals,
  including when the search finds no matches. Closing keeps applied changes.

## v2.10.2

Changes since the published v2.10.1 release (`5117f02`).

- Convert XML to `<source>-<billId>.json` for single-record XML, one selected
  bill, or each bill under **All**. Bill IDs retain their leading zeros.
  **Identify Files** puts each source's converted JSON in its own folder,
  so outputs can retain the XML filename stem without collisions.
- Sort Data Manager nodes by **Path** by default, with numeric indexes in
  order so `[2]` appears before `[10]`.
- Bundle OCCS CLI v1.6.1 (`95ee90b`), replacing v1.6.0 (`0a75b43`).
  Its `convertxml --append-bill-id` option adds the bill ID suffix even
  when conversion produces a single record.

## v2.10.1

Changes since the published v2.10.0 release (`8f8d2e6`).

- Use **File → Check for Updates…** to run the same GitHub check as startup.
  The dialog confirms when you are up to date, offers **View Releases** when
  a newer version is available, or reports when the check could not finish.
  A manual check can join an update check already running at startup.
- Remove the duplicate **About ATool** entry from File. **Help → About ATool**
  still shows the build details.

## v2.10.0

Changes since the published v2.9.0 release (`96e8fd5`).

- Edit style associations in Document Manager and Layout Manager. Add,
  replace, remove, or reorder styles and edit their class names under an
  open Config. Layout Manager supports both Assembly Template and cached
  Comms rows. Content versions can reference a style class by name, with
  suggestions from the nearest layout and the selected document version
  effective on the Layout Manager date.
- Filter available styles as you type. ATool reuses the catalog in the
  current Comms session and **Refresh Styles** updates it while keeping
  unsaved edits. Content shows direct style associations and class
  references as separate counts.
- Check for new ATool releases at startup. When an update is available,
  an alert and status bar icon show the version. Click the icon to open
  GitHub Releases.
- Convert XML files in a folder and its subfolders. **Identify Files** accepts
  mixed JSON and XML selections and can convert XML into sibling
  **Converted JSON** folders before scanning.
- Use **DEBUG** in Preview to save the Comms request and response bodies
  alongside the preview, even when debug logging is off. The request file
  includes the input data sent to Comms.
- Preserve nonbreaking spaces in Content HTML when editing, exporting, or
  saving. Use **Include closed configurations** in Config List to inspect
  closed configurations and their objects.
- Fail `empty true` checks in Comms-compatible evaluation when an intermediate
  path is missing. Match Details explains the missing parent, so a template
  no longer appears to trigger in ATool for that clause when Comms rejects it.
- Bundle OCCS CLI v1.6.0 (`0a75b43`), replacing v1.5.2 (`8ef20ce`).
  It adds document, layout, and content style editing and closed Config
  inspection, and fixes the HTTP 400 on document style lookup.

## v2.9.0

Changes since the published v2.8.3 release (`bbc16ba`).

- Open **Resources → Search...** to find words and phrases in downloaded Comms
  resources without leaving ATool or signing in to Comms. Search JSON and text
  bodies across resource types, or narrow the search by type and item name.
  For example, search Content bodies for the whole word `autopay` in items
  whose names match `*oval*`. **Match case** and **Text bodies only** let you
  refine the search.
- Search the highest cached version of each resource by default, or clear
  **Latest version only** to include older versions. Results show the resource,
  version, cache path, and matching lines so you can locate the source.
  Matching-line previews decode HTML entities so quotes, ampersands, and other
  characters are readable in cached markup.

## v2.8.3

Changes since the published v2.8.2 release (`69f5bc7`).

- Keep incomplete shared package versions visible in **Open Shared Package**.
  The status identifies missing files, and a tooltip explains how to check the
  shared folder and refresh. Open, Download to Cache, and Compare Versions
  are disabled until the package is available.
- If a Comms download succeeds but writing it to shared storage fails, offer
  to open the validated download locally so work can continue.
- Evaluate every JSONPath input in multi-source `$.concat(...)` fields when
  mapping sample data. Field previews show matches from either input or their
  combined value, and the Fields panel shows each source path.
- Bundle OCCS CLI v1.5.2 (`8ef20ce`), replacing v1.5.1 (`5478bdd`).
  In the model inspector, numbered Cond chips jump to the matching details
  within the content preview.

## v2.8.2

Changes since the published v2.8.1 release (`19667f3`).

- Accept Comms document and layout content conditions that use rooted JSONPath
  filters such as `$..customerContactDetails[?(...)]`. Packages such as
  `CLP_letters` can open without false validation errors and save with their
  conditions intact. Malformed conditions still block saving.
- Show saved Comms conditions and loops as chips when reopening content in the
  legacy editor, keeping those controls visible in the formatted view.
- Keep running and queued operations visible when clearing Activity. Preview
  timers keep updating and show the final status when the operation ends.
- Bundle OCCS CLI v1.5.1 (`5478bdd`), replacing v1.5.0 (`812a068`). When XML
  extraction matches multiple records, use the first in file order and warn
  with the match count. A missing match still produces an error.

## v2.8.1

Changes since the published v2.8.0 release (`3379c6d`).

- Keep **Config → Create** in one window from entry through confirmation,
  progress, and the result. Press Enter to review, then Enter again to create
  the configuration.
- Keep **Package → Copy To** in one window through target selection, replacement
  review, and optional publishing to Comms. Both Copy To and standalone publishing
  show configuration selection, the dry-run review, shared storage warnings, and
  the final result inline. Use Tab to focus the copy or publish action and Enter
  to confirm it.
- Keep **Config → Close** in one window through confirmation and the optional
  migration. The same window shows migration sign-in, session refresh, progress,
  and the command result.

## v2.8.0

Changes since the published v2.7.3 release (`b3045cd`).

- Add Find Field Usage to Field Manager's toolbar and **Find Usage...** to a
  selected field's right-click menu. Inspect declarations, mappings, output,
  conditions and iteration references across cached ATs, documents, layouts and
  contents. Show source/version evidence and potential parent-resource impact
  through nested content dependencies; copy or save the report as Markdown.
- Default field usage to **Use Latest Version**. Restrict both matches and
  dependency tracing to each resource's highest cached version identifier
  (1.10 follows 1.9), independently of Active status and effective date. Uncheck
  it to include historical versions. Report scope and missing-cache evidence
  explicitly; unsaved ATool edits are excluded.
- Add **Refresh Cache and Find** using the configured Comms connection. Stage
  packages/ATs, documents, layouts and contents before replacing those cache
  folders. Incomplete or failed downloads preserve the previous snapshot;
  unrelated cached resource folders are retained.
- Add **Data → Identify Files...** for mixed JSON filesets without requiring an
  open package. Configure package profiles with downloaded ATs, recognition rules
  and naming identifiers, then preview and edit tariff/scenario/language names.
  Review ambiguous classifications and filename collisions before applying.
  Archive identical duplicates, retain file contents and modification times,
  and record recovery paths in a manifest. Multiple profiles can share a package.
- Bundle OCCS CLI v1.5.0 (`812a068`), replacing v1.4.4 (`65c8206`). The new CLI
  supplies field usage reports, latest-version filtering and staged cache refresh.
  Its scanner recognizes encoded Comms tags and nested rich-text data expressions.
  XML conversion now prefers the selected saved session's credentials over
  environment defaults, so unrelated
  or invalid encrypted environment credentials cannot override a usable session.

## v2.7.3

Changes since the published v2.7.2 release (source snapshot `3517843`).

- Require at least one matching value for bare JSONPath clauses by default in
  local document, layout, content, clause, Favorites, Data Manager condition,
  and Resolve evaluations. This prevents letters from showing PASS merely
  because an empty search result exists. Add User Settings → Advanced → Treat
  bare path clauses as empty false, enabled by default for new and existing
  settings. Turn it off to restore the previous existence rules. Saving the
  preference refreshes mapping and Match Details without rewriting package
  conditions or changing output generated by Comms.
- Reduce repeated condition parsing and shared JSONPath traversal during
  mapping, and avoid duplicate document-detail evaluation during manager
  refreshes. Show data-loading timings in Activity to distinguish file reading,
  mapping, and display refresh time.
- Keep the Data Manager responsive with large JSON values by limiting automatic
  previews and identifying when a preview is shortened. Copy and Save retain
  the complete data.
- Allow separate working copies of the same package to be open in different
  windows, including an edit copy alongside a testing copy. Continue blocking
  the same working folder when accessed through its manifest, template, or a
  folder alias. Preserve shared edit locks when closing a testing copy or a
  different local copy.

## v2.7.2

Changes since the published v2.7.1 artifacts (source snapshot `e0bc4fc`).

- Bundle OCCS CLI v1.4.4 (commit `65c8206`), replacing v1.4.3
  (`a80d897`). Publishing older or copied package bundles now resolves missing
  document-association relationship IDs from the current target before dry
  runs and uploads. This prevents existing associations from being submitted
  as replacements that can fail with SFD0374 after migration, while preserving
  the copied document order, Always Trigger settings and intended membership.
  Identity verification failures or ambiguous duplicate associations stop the
  upload. The updated CLI also supports explicit-session JSON preflight reports
  used when inspecting configuration objects.
- Replace the compact publish confirmation with a resizable review dialog.
  Show package, version, Comms session and configuration separately, and
  distinguish changed components from planned uploads in a table. Use explicit
  Publish and Cancel actions, with Cancel as the default.
- Replace the copy confirmation and post-copy publish prompt with wider dialogs
  that identify the source and target package versions. Keep the replacement
  warning visible, including document order and Always Trigger settings, and
  offer clear Copy to Shared Storage, Done and Publish to Comms actions.
- Shorten sign-in, migration, settings and Technical Design explanations; move
  supporting guidance into tooltips and make the settings-file location
  available on demand. Preserve important warnings and display migration batches
  as readable configuration names instead of raw JSON.
- Fix cached layout resolution for conditional fragments containing rich-text
  formatting, comparison symbols, mixed-case field names and wrapped filtered
  length expressions. Preserve nested target markup and identify the document,
  layout, content, source file and fragment location in resolver warnings.

## v2.7.1

Changes since the published v2.7.0 artifacts (source snapshot `19fb321`).

- Add right-click Download to Cache for named Package, Layout, Document,
  Content, Chart, Style, and Font resources across managers, resource inputs,
  package pickers, Config Objects, resolution results, and technical-design
  references. Use the configured Comms Cache Folder and preserve the source
  session, including a Config Objects dialog's selected environment. Reuse the
  existing download progress, cancellation, error reporting, and recent list.
- Identify validation issues by manager and named document, layout, content,
  iterator, field, or clause instead of presenting only JSON array indexes.
  Group findings under their authored expression and identify the affected
  selector segment, such as `premList[*]`. Distinguish unnamed and duplicate
  items by their position under the named parent. Use the same context in
  Activity and JSONPath audit reports, including unsaved expressions.
- Add User Settings → Advanced → Recommend [0:] versus [*] in JSONPaths.
  Uncheck it to immediately disable selector recommendations in Activity,
  Data Manager searches, and audit reports, and clear their status warnings.
  Preserve existing Activity history, JSONPath syntax checks, support for both
  selectors, and the separate length() check. The preference is saved and is
  enabled by default.
- Support `[0:]` in JSONPath validation and local evaluation, including field
  mappings, iterator paths, conditions, and Data Manager searches, in both the
  current and legacy interfaces. Existing `[*]` paths remain valid, and field
  paths using either selector retain the existing `concat` or `length` rule.
- Add selector guidance based on the mapped data file. Recommend `[0:]` for
  arrays as Product's workaround for intermittent missing preview values; keep
  `[*]` for objects, and flag mixed or unresolved target types for review.
  Warn when `[0:]` targets objects and returns no matches. Inspect selectors
  separately, including within functions, filters, and iterator row scopes.
  Recommendations apply only to the mapped sample; ATool never automatically
  replaces selectors. Record advice from properties and Data Manager searches
  in Activity, and include it in Package → Audit JSONPaths reports alongside
  length checks.
- Move inline validation messages out of the manager panels and into Activity.
  Show a red exclamation mark beside the status icons while current issues
  remain, with a tooltip directing users to Activity. Click the mark to open
  Activity and show the current issues, even after clearing its history.
  Suppress repeated messages during refreshes and clear the mark when issues
  are resolved. Rejected edits retain their validation checks and report their
  details in Activity instead of a validation popup.
- Add Config → List → View Objects to inspect attached objects, registry
  changes (including standalone fonts and styles), and package/document/layout
  dependencies with their owning configurations. Search, refresh, and cancel
  the read-only scan without leaving the configuration list; locked configs
  can also be inspected. Config listing and object scans use the selected
  Comms environment.
- Let users resize the Layout Manager's Condition and Path panes separately
  and preserve their sizes between sessions, making long expressions easier
  to inspect and edit.
- Size the Password Login dialog to its contents so login fields and controls
  remain visible instead of being clipped.

## v2.7.0

### Package publishing fix

- Bundle OCCS CLI v1.4.3 (previously v1.4.2). Package listing, retrieval and
  publishing now honor the selected Comms session instead of falling back to
  the current CLI session. This fixes publishing reporting an open ConfigId as
  missing when it exists in the selected environment; both the dry run and the
  upload retain the selected session.
- The CLI update also preserves literal HTML entities in content parsing and
  model previews, removes nested markup consistently from conditional text and
  Oracle error messages, and uses fixed password-source labels in diagnostics.
  Locked dependencies include axios 1.13.6 → 1.20.0, jsonpath-plus 10.2.0 →
  10.3.0, and source-map-js 1.2.1 → 1.2.4.

### Updated build

- Store independent SSO and Password pathways for the same environment. Enter
  and remember password credentials directly in Settings → Sign In to Comms…;
  adding either pathway preserves the other. Use Password for all operations
  when it is the only pathway, or prefer SSO for normal operations when both
  are available. Migration source tokens and Oracle-hosted XML conversion
  require Password; the migration target can still use SSO.
- Share the Password login, Test Login, Remember password login, and Forget
  Saved Login controls across Guided Migration, Config → Migrate, Convert XML,
  and Convert and Map. Reuse existing remembered migration credentials and
  import older encrypted CLI passwords when converting XML. Keep conversion
  sessions separate from normal SSO sessions and remove their temporary files
  after success, failure or cancellation. Local XSD conversion needs no login.
- Fix XML conversion selecting other CLI environment credentials instead of
  the saved Password login. Config listing could succeed using its saved token
  while conversion failed with 401 when obtaining a fresh token. Supply the
  chosen credentials explicitly and distinguish failed password authentication
  from a converter request rejected after authentication succeeded.

### Initial v2.7.0

- Use a separate non-prod username/password login for migration while keeping
  normal ATool work on SSO. Guided Migration and Config → Migrate share login
  controls, Test Login, Remember migration login, and Forget Saved Login; no
  terminal setup is needed for the migration account. Remembered credentials
  use the OCCS CLI's encryption mechanism in a separate file, without replacing
  normal SSO sessions. Migration refreshes the target session and obtains the
  source token with the separate login. Keep passwords and tokens out of ATool
  settings, backups, activity logs, and migration reports; record the separate
  source username in guided migration reports.
- Keep only the latest settings backup and remove older settings backups after
  a successful save, including when settings are unchanged. Leave package
  backups alone and retain existing recovery copies when a settings save fails.
- Merge independent routine settings updates from multiple ATool windows,
  avoiding unnecessary external-change errors while preserving conflicting-edit
  checks. Skip rewriting settings that have not changed.
- Keep each package window's mapped input file associated with its previews,
  including after editing or publishing, instead of picking up another window's
  last-used file. Reuse an open preview dialog for the same package and reject
  stale dialogs after switching packages. Make preview controls scrollable and
  arrange render choices to fit smaller screens.

## v2.6.0

- Add Package → Guided Migration… to run the migration SOP as a saved,
  resumable process: test non-prod, optionally copy and publish a package,
  close the selected Configs, review the eligible batch, migrate, and compare
  the source and target. Require successful previews before continuing and
  explicit acceptance of visual differences before the email handoff.
- Keep snapshots of the suite and input files so pre- and post-migration tests
  use the same inputs. Select a Migration Records Folder in User Settings or
  override it for a new migration; save records, reports, snapshots, and smoke
  outputs together. Resume existing records from their original folder or
  open a saved migration.json directly.
- Refresh both migration sessions before checking eligibility. Block movement
  when the eligible Config batch differs from the selection, retain shared
  Config lockout checks, and never automatically replay a migration after an
  authentication failure. Require verification in Comms before comparison
  testing; if Configs are already migrated or an earlier outcome is uncertain,
  record per-Config target verification and continue without migrating again.
- Generate migration-report.md from the saved JSON, with Configs, test evidence,
  publishing, verification notes, comparison acceptance, handoff, and action
  history. Record the operator name and local login on new actions, preserve
  attribution when another user resumes, and allow explicit operator annotation
  on older records. Open the report from the guide or export it with
  tools/migration_report.py.
- Count failed comparison-target previews as failures, even when the CLI exits
  successfully, so a failed pre-prod render cannot pass the migration checks.
- Add Model → Generate Technical Design… with editable profiles for business
  cases, baselines, variants, and document comparisons. Generate Markdown and
  optional DOCX/PDF from sample inputs and the Comms resource cache, using
  fresh or saved metadata. The standalone application includes DOCX generation;
  PDF output requires LibreOffice.
- Add Unlock Package… to the shared-package browser's context menu for locked
  entries, using the existing unlock checks and refreshing the list afterward.
- Resolve conflicting Data Manager and package shortcuts. Cmd/Ctrl+S, Save As,
  Undo, and Redo now use the focused data tree's enabled action rather than
  producing an ambiguous-shortcut warning and losing the keystroke.

## v2.5.6

- Run Standard Test in the tenancy or session defined in the selected smoke
  suite JSON instead of overriding it with a separate Standard Tenancy setting.
  Show the selected target in the dialog and update it when switching suites.
  Require a target in the JSON for standard runs; comparison runs continue to
  use their configured source and target tenancies independently.
- Remove the obsolete Standard Tenancy and Standard Session Alias settings and
  update setup guidance to explain JSON-based standard test selection.

## v2.5.5

- Configure a language JSONPath for each package short name in User Settings.
  Preview uses the current package's path to detect the input language and
  generate alternate languages, keeping the language labels and data values in
  a separate table. Missing package mappings or invalid input fields disable
  language selection with guidance while still allowing an unchanged preview.
  Move the previous shared path into the CLP_bills mapping on settings load;
  users who used that path for another package can edit its package name.
- Choose smoke suites by their JSON name from a configured Suite JSON Folder
  in Run Smoke Tests. Refresh the list after adding or changing suites, skip
  unrelated or malformed JSON files, and resolve input paths from the selected
  suite's folder. Migrate the previous single-file setting to its containing
  folder.

## v2.5.4

- Allow documents added through Comms package associations to remain selected
  as trigger targets when they have no Assembly Template trigger entry. Enable
  Edit Trigger Clause, Apply Composed, and Edit Condition JSON for these documents;
  applying a condition creates the missing entry with undo/redo support while
  preserving the package association and document order.
- Show these documents as "No AT trigger" instead of "Missing AT", with guidance
  to apply a condition to add their trigger entry.
- Reject `concat` in iterator collection paths when editing, pasting, or saving,
  with guidance to select the collection to iterate over. Continue to allow
  `concat` in field mappings within an iterator.
- Bundle OCCS CLI v1.4.2 (previously v1.4.1). Selecting a Bill ID in a statement
  XML batch now extracts its single enclosing statement before conversion and
  re-rooting, instead of returning the entire batch with extra JSON wrappers.

## v2.5.3

- Preserve the saved password or SSO login method in the Comms sign-in window
  instead of always launching SSO. Offer an explicit method choice and default
  unknown aliases to password login using saved CLI or environment credentials.
  First-time password setup remains available through `occs login` in a terminal.
- Show the saved login method in XML conversion and allow a password session
  to be selected for that conversion without changing the default Comms session.
  Explain that Oracle-hosted XML conversion requires password login, while local
  XSD conversion supports SSO.
- Explain that SSO sign-in replaces saved password credentials for all aliases
  of the same customer/region/tenancy. Use method-specific sign-in failure guidance
  and select the requested alias when reusing an idle sign-in window.

## v2.5.2

- Allow field paths containing array wildcards (`[*]`) inside `length` as well
  as `concat`, so count mappings such as `$.length($.rows[*])` can be applied
  and pasted. Update validation guidance to show both supported functions.

## v2.5.1

- Show concise SSO sign-in failures with expandable, scrollable diagnostics
  instead of allowing browser logs to stretch the dialog beyond the screen.
  Redact credential headers from those diagnostics and clear them on retry.
- Bundle OCCS CLI v1.4.1 (previously v1.4.0). Browser closure or disconnection
  during sign-in now produces clear retry guidance while retaining the
  underlying diagnostics. Cleanup errors no longer hide the original failure.
  These changes do not resolve the trusted-workstation Microsoft SSO handoff.

- Open the Comms sign-in dialog automatically when a session is missing or an
  SSO session expires, selecting the requested alias. Click Sign In to launch
  the browser, then retry the operation. Previously, missing sessions only
  displayed the CLI error and expired SSO sessions only showed instructions.

- Follow GitHub's default supported macOS ARM64 image with `macos-latest`,
  reducing failures caused by retirement of a pinned OS image. Keep Intel
  builds explicitly on `macos-15-intel`.

## v2.5.0

- Build macOS ARM64 artifacts on the supported `macos-15` runner, replacing
  the retired `macos-14` image that prevented ARM builds from starting.

- Add Settings → Sign In to Comms (SSO)… for browser sign-in with QR code and
  phone/passkey approval. Reuse saved session targets or create a new alias,
  and use the signed-in alias for Comms operations. Requires OCCS CLI 1.4.0+.
- Add a separate SSO sign-in timeout and optional browser executable setting.
  Allow cancellation and retry without exposing login output in Activity.
- Preserve the saved login method for explicit session refresh. Expired SSO
  sessions direct users to sign in again without automatic browser launches
  or operation replay. Retain password-session recovery.
- Explain the SSO migration-source limitation before starting migration
  refreshes, and redact session identifiers from diagnostics.
- Document setup, standalone-browser requirements, CLI overrides, and the XML
  conversion and migration limits. Automated checks cover the ATool UI and
  session handling; real phone/browser approval from ATool still needs live
  validation. The OCCS CLI login, session reuse, reads, ConfigId creation and
  JSON-to-PDF preview have been verified live.

## v2.4.1

- Copy the open package's Assembly Template and document associations to a chosen
  package/version in shared storage, retaining the destination identity and
  relationship IDs. Preserve document order and Always Trigger settings, reject
  locked destinations, and retain history and rollback protection.
- Offer to publish the copied target to Comms while keeping the source package
  open, with configuration selection, dry run, publish review and automatic
  release of the temporary target lock.
- Run standard and comparison smoke tests from the Package menu using a saved
  suite and configurable tenancies, browser, tool folders, timeouts and comparison
  threshold. Show progress, cancellation, report links and resumable output folders.
- Bundle OCCS CLI v1.3.1 (previously v1.3.0), fixing document model previews of
  conditional content split across styled spans, including adjacent conditions,
  Chinese text and embedded field references.

## v2.4.0

- Add Show in Data Browser to Field Manager's field-row and mapped-value context
  menus. Open the mapped source elements, including all matches for repeated data.

- Show resource comparison findings as contextual explanations of named resources,
  placements, text, fields, conditions and formatting, rather than raw API dumps.
  Add an optional technical appendix checkbox for exact identifiers and source
  evidence, keeping the default report focused on the changes being reviewed.

- Add Resources → Compare Versions and comparison actions in Content Manager
  and resource context menus. Compare saved Comms versions or cache snapshots
  through OCCS CLI, view the standardized report, and copy or save Markdown.
  Cancellation discards late results; incomplete comparisons remain reviewable
  with their missing-evidence warnings. Requires a CLI with the compare command.

- Show cached document layouts, nested layouts and associated content in Layout
  Manager, including relationships absent from the Assembly Template. Merge AT
  settings into their cached placements while keeping cached-only rows read-only.
- Add an AT-only toggle, effective-date selection, cache-view refresh, source
  labels, cached resource metadata and read-only cached text content inspection.
  Missing resources remain visible with cache warnings; browsing does not modify
  the template or request resources from Comms.

## v2.3.1

- Give Layout Manager paths a three-line wrapping editor and reduce the space
  reserved for Condition so long paths are easier to read and edit.

- Require `concat` around array wildcards (`[*]`) in field mappings to match
  Comms rules, with an example in the validation error when applying or pasting.

- Reject malformed field paths such as `$. bill` before normalization can hide
  the typo, including pasted fields. Keep spaces in quoted keys and filter values.

- Show the published release version in About when rebuilding release artifacts
  from a newer source commit; local checkouts use the nearest version tag.

- Refresh the app icon across macOS, Windows and Linux with a cleaner red AT
  monogram and glossy black mirror background.

- Match Comms bare filtered-path and wildcard existence checks, including checks
  that pass with no matching values. Mapping and Match Details now expose this
  behavior instead of suppressing a document locally. Explain that an explicit
  `empty false` check is needed to require matches, such as Calculation Details
  opt-in account characteristics.

- Refresh the default Preview effective date when the calendar day changes,
  including dialogs left open overnight, while preserving a date edited in
  the current dialog.

- Restore clickable sorting by Name, Description and Favorite in Clause Manager.

- Add Download Resource to document, layout and content context menus so the
  selected Comms resource can be downloaded directly.

## v2.3.0

- Add context menus across managers and secondary dialogs for copying full
  values, editing, navigation and favorites where supported. Preserve existing
  multi-selections when opening a row menu, and support Control-click on macOS
  and the Menu key or Shift+F10. Header, panel and status menus provide sizing,
  panel controls and full-detail copying; Activity adds Copy All Activity.
- Add Rich HTML context menus to edit, copy Comms markup or remove field,
  condition and loop chips, and access table tools directly from a cell.
- Keep context-menu event handling scoped to workspace widgets, fixing a Mac
  startup crash when the embedded HTML editor initializes.
- Create Layout Spliterator iterations in Layout Manager to repeat an entire
  layout for each matching data row. Add and edit row fields, expose them in
  the content field picker, and preview content conditions in each row's
  context. Empty collections suppress repeated layouts; iterations and fields
  support copy/paste, removal and undo/redo.
- Show a Layout Manager field as PASS when at least one row maps successfully,
  instead of requiring a value in every row. Show the mapped-row count for
  partial matches and retain individual row details so missing values remain
  visible. Fields with no mapped values still show FAIL.

## v2.2.0

- Sign and notarize the Mac application downloads with Apple Developer ID and
  staple Apple's approval ticket, allowing normal Gatekeeper launch without
  manually removing quarantine or using Open Anyway. This artifact refresh
  does not change application behavior.
- Refresh the open Assembly Template and mapped data on every Resolve click,
  including unsaved edits made while the dialog is open. Newly added fields no
  longer require reopening Resolve to clear stale unknown-field warnings.
  Keep each run consistent while edits continue, and require reopening Resolve
  if a different package is opened.
- Generate package previews in multiple languages at once, for every selected
  render type. The new User Settings Language tab defines the input language
  mapping and editable Label, Data and Short Name rows, defaulting to
  English / ENGLISH / EN and Chinese / CHINESE / ZF.
- Preselect and mark the input's mapped language with an asterisk in Preview.
  Use temporary input copies for alternate languages, preserve the source file,
  and include only each language's Short Name in output filenames. Open after
  generation opens each generated output as its render finishes.
- Add Package → Audit JSONPaths to review length() expressions using relative
  or recursive paths in the open template and current clause library, including
  unsaved edits. Reports identify owners, JSON locations and expressions, with
  Copy Report and Save Report controls; source checkouts also include a CLI audit.
- Add an experimental Check length() JSONPaths setting, off by default. When
  enabled, check these expressions before saving templates, updating shared
  packages or publishing to Comms. Manual audits remain available with the
  setting off and in read-only package sessions; findings are review candidates
  while the Comms restriction is being clarified.
- Sort the Field and Clause Managers by the Favorite checkbox column, making
  favorite items easier to group together.

## v2.1.1

- Preserve the selected Layout Manager field or iterator and expanded branches
  when editing a Path, instead of briefly switching documents during refresh.
- Restore the exact Document and Field Manager selection after edits and saves,
  independently of held shortcut keys; retain deliberate multiple selections.
- Bundle OCCS CLI v1.2.7, replacing v1.2.6. Document models now flag missing or
  inactive Assembly Template layout/content references with affected paths and
  alternative placements, and correctly identify layouts with configured conditions.

## v2.1.0

- Add a package-specific Favorites Manager. Mark fields and clauses as favorites,
  see their mapped values or PASS/FAIL results together, filter by result, and
  jump back to the original field or clause. Favorites are saved in user settings
  separately for each package.
- Remember the Preview Package Exclude Charts choice across dialogs and app restarts.
- Cache email distribution lists under `~/.atool/email-routes` when no Comms Cache
  Folder is configured, so Send Email does not require refreshing on each use.
- Add Activity & Logs settings for retained Activity history, log location, maximum
  file size and rotated backups. Defaults are a 1 MiB Activity backlog and logs in
  `~/.atool/logs`, with 10 MiB per file and five backups plus the current file.
- Keep Activity responsive with batched updates, bounded history and background
  file writes. Show concise HTTP summaries in Activity and retain full sanitized
  diagnostics in log files when Debug Logging is enabled. Stop retaining duplicate
  HTTP trace records in CLI results, and report queue overflow or file-write errors.
- Add a top-level Activity menu matching the right-click commands: Copy, Select
  All, Open Current Log, Show Log Folder, Save Activity and Clear Activity. Flush
  pending file writes before opening the current log; report write errors or
  timeouts instead of opening stale contents. Clearing Activity preserves saved
  logs and subsequent file diagnostics for operations already running.

## v2.0.5

- Select email distribution routes by name from the Comms cache or refresh them
  from Comms. Send the selected Communication UUID and transaction directly,
  including routes without direct Email template relationships. Remember the
  five most recent Distribution choices per environment.
- Make recipients editable with recent-address suggestions and multiple selection
  where the input format supports it. Make the mapped JSON path readable and
  remove the Send Email dry-run and saved-name steps.
- Show timed operation details and sanitized HTTP requests/responses in Activity
  when Debug Logging is on. Preserve useful address prefixes and domains, routing
  UUIDs, template names and error context while masking credentials and personal
  values. Summarize large configuration lookups and keep trace output separate
  from machine-readable command results.
- Treat Comms business errors and manual-review responses as failures even with
  HTTP 2xx, and report acceptance without claiming inbox delivery.
- Reject malformed condition paths with duplicated root/current markers after a
  dot, including during negation and short-circuit evaluation. Explain the path
  error in validation and condition diagnostics.
- Bundle OCCS CLI v1.2.6, replacing v1.2.5, for distribution-route enumeration,
  explicit Communication routing, business-error handling and sanitized diagnostics.

## v2.0.4

- Replace the default Python icon with a ruby-red glass AT monogram on a
  smoked-black glass tile. Include native Mac and Windows application icons,
  set the running window icon for Qt and legacy launchers, and give Windows
  an ATool taskbar identity.

- Support non-ebill notification emails using
  `sendDetail.deliveryInfo.contactValue`, including input wrapped in
  `CommunicationInfo.CommunicationData`. Override one recipient in temporary
  input while preserving the original mapped JSON and notification fields;
  explain when multiple addresses cannot be used for this format.
- Bundle OCCS CLI v1.2.5, replacing v1.2.4. The CLI now supports recipient
  overrides for `sendDetail` notifications, completing the non-ebill email fix.
- Rename Data Browser to Data Manager and add editing of mapped JSON values,
  properties, arrays and whole branches, with copy/paste and undo/redo. Save to
  the current file or use Save JSON As to make a copy the source for subsequent
  previews and remapping. Refresh mapped fields and document matches after edits.
- Simplify Data Manager labels while retaining full paths in tooltips and Copy
  Path. Use the mapped file's saved location when filenames match another file
  in the working directory, so Preview reads the intended data.
- Fix layout resolver counts for wrapped filtered length expressions so matches
  in nested arrays are counted correctly.
- Resolve fields and nested conditional content inside content conditions using
  the current iteration row. Preserve condition structure when resolved values
  contain quotes or operators, and show unknown fields in the resolution evidence.

## v2.0.3

- Run selected Preview render types as independent jobs in the shared
  four-operation queue. Open each file as soon as its render finishes, retain
  individual and Cancel All Previews cancellation, and keep temporary input
  available until all renders finish.
- Remove redundant render type labels from Preview filenames. Keep metadata
  identifiable and prevent output and diagnostic files from overwriting one another.
- Fix regex matching in document JSONPath triggers, including compound conditions,
  mapping results, validation and diagnostic explanations.
- Give the condition editor more room in Layout Properties.

## v2.0.2

- Allow multiple package previews to share the regular four-operation queue.
  Queue additional previews, keep output files separate, and support individual
  cancellation or Cancel All Previews.
- Include preview execution IDs and available response context in Activity when
  Debug Logging is enabled, including failed, cancelled and timed-out previews.
- Add right-click options to clear Activity or save its contents to a log or
  text file. Clearing during an operation preserves subsequent log messages.
- Save clause-form edits with File → Save so newly added or edited clauses can
  be used immediately. Report empty clause expressions accurately.
- Allow independent application windows while preventing the same package
  from being opened in multiple windows.
- Add Copy Item Name to Resolve Layout and improve native migration and
  bundled CLI setup instructions.

## v2.0.1

- Add Refresh Item beside Expand All in Resolve Layout. Document, Layout and
  Content selections can retrieve the latest cached resource and update the
  resolved tree while retaining the selected item.
- Preserve neighboring cached resources during single-item downloads and keep
  the previous resource when a download fails or is cancelled.
- Provide self-contained native applications for Apple Silicon Mac, Intel Mac
  and Windows, including Python, Qt, Node.js and OCCS CLI.
- Bundle the latest published stable OCCS CLI release in native applications.
  Build and publish releases on version tag pushes; main commits do not build.
- Fix native Windows runtime paths and clause composer autocomplete activation.

## v2.0.0

- The default application is now the unified PySide6/Qt workspace. Documents,
  Layouts, Fields, Clauses, Data Manager and Content Manager are dockable,
  tabbed, detachable panels. Windows and macOS launchers are included, with
  separate legacy launchers retaining the original Tkinter application.
- Integrated package document ordering and associations, editing controls,
  original menus, package/data status and shared-package workflows.
- Added mapped values, iteration details, blue/red trigger diagnostics,
  constituent clause trees and detailed match explanations. Changed items
  display an asterisk; fields with multiple values display their count.
- All grids support column resizing and header-click sorting, with lavender
  row selection and a purple outline. Field Manager supports multi-field
  copy/paste across packages, duplicate naming and undo/redo.
- Layout resolution uses a collapsible evidence grid. Conditional fragments
  accept whitespace, and selectors preserve layout context so included content
  can find its configured iterator. Text and JSON exports remain available.
- Successful Comms operations close their progress windows automatically.
  Mapping and conversion remember their directories; Preview defaults to the
  loaded JSON file. Dialogs stay on screen when the workspace extends past
  a monitor edge.
- Release archives include the Qt application and its HTML/JavaScript assets,
  pinned dependencies and both platforms' launchers.

## v1.1.4

- Package Preview now lets you choose an effective date with a calendar or by
  entering `YYYY-MM-DD`. The selected date is sent to OCCS; it defaults to today
  when ATool starts and stays selected for later previews in the same session.
- Opening a layout field in Data Manager now includes its parent iteration path
  in the search, so fields inside repeated data resolve in the right context.

## v1.1.3

- `File > Open Session` now restores the shared package context for the last
  local copy. It resumes edit mode when the current user still owns its lock,
  or opens the copy in test mode when the lock no longer matches.
- The Layouts window can now copy and paste content, iterations, and fields in
  addition to layouts. Pasted items keep their nested data, and pasted content
  or fields receive unique identities when needed.
- Added `Shift+Cmd/Ctrl+C`, `D`, `L`, and `P` shortcuts for Clause Manager,
  Data Manager, Layouts, and Package Documents, respectively.
- A layout item's Condition button now opens that expression in Data Manager's
  new Condition mode and shows whether it passes against the mapped data.
- Moving a layout item up or down now keeps that item selected and preserves
  the expanded tree state.
- OCCS preview filenames now include the selected environment (`non` or `pre`)
  and a readable timestamp.

## v1.1.2

- Assembly Template documents without a package association are highlighted in
  the Documents list, with a tooltip explaining their status. Package Documents
  can now associate an existing document by matching its short name in the
  Comms document catalog, then publish the association through the package
  workflow.
- `Shift+Cmd/Ctrl+F` opens Field Manager, including when focus is in a search
  field.
- Up to four regular OCCS operations can run concurrently. Operations that
  write to the same Config cannot overlap, and simultaneous login retries for
  the same session are coordinated.
- Confirmation and information dialogs now use consistent, width-aware ATool
  windows that remain centered over their parent.
- Release publishing now queues runs for the same tag so concurrent attempts
  do not create competing GitHub Releases.

## v1.1.1

- The main heading is now **ATool for OCCS**, and the window title now shows
  the open package and version rather than the assembly-template filename.
- The bottom-left status panel now shows shared-lock ownership (`🔒`/`🔓`),
  access (`✏️` edit or `👁` test/view), and change indicators (`🟡` unsaved AT,
  `⬆️` unpublished package associations), plus package sync state: `➡️` for a
  local copy that needs updating to shared storage and `☁️` for a shared package
  that needs publishing. Its tooltip describes only the current indicators.
- Closing, releasing a shared edit lock, quitting, or opening another package
  now requires an acknowledgement when the active edit copy differs from shared
  storage, including edits made directly in package files.
- Publishing to Comms is now an action from a locked shared edit session; it
  retains that edit lock and no longer creates a separate publish mode.
- Test packages cannot be saved. Local-package, raw-AT, and local-cleanup
  actions are now grouped under `Package > Advanced`.
- Layout and document editing now provide a direct Resolve action, more compact
  controls, and context-aware layout actions.
- Field Manager now supports one-step undo and redo for field edits. Empty
  computed numeric mappings display as `0`.
- Native alerts, prompts, file pickers, and custom ATool dialogs now center
  over the window that opened them.

## v1.0.8

- Added `Data > Resolve...` to inspect how a cached document layout resolves against mapped data, including nested layouts, conditions, selected and suppressed content, and mapped fields.
- Added effective-date and `PackagePageNum` controls, cached root-layout choices, text and JSON evidence export, and a companion resolver CLI.
- Added a unified browser Content Editor and updated launchers and package dependencies to support it.

## Earlier Changes

This release focuses on shared package edit flow, Comms publish behavior, Comms authentication resilience, document/layout editing ergonomics, mapping review, conversion workflow, preview ergonomics, macOS window readability, menu cleanup, Comms-compatible condition handling, and release-package transparency.

## Comms Authentication

- Comms package/config commands now auto-run `occs login` and retry once when OCCS returns a plain HTTP 401 response such as `401 Unauthorized` or `401 Authorization Required`.
- User Settings now include an OCCS session alias so ATool can consistently run package, preview, conversion, and config-list commands against the intended saved session such as `np`.
- Document trigger mapping now treats multi-value equality comparisons the same way Comms metadata does, preventing broad wildcard paths such as service agreement type lists from triggering extra documents in ATool.
- Long-running OCCS CLI operations can now be canceled from `Package > Cancel OCCS Operation` or Cmd/Ctrl+., including package previews with long timeouts.

## User Settings

- User Settings now include `Confirm on Quit`, enabled by default. When enabled, ATool asks for confirmation before quitting from Cmd+Q, File > Exit, or the window close control.
- User Settings now include an OCCS `Config ID Filter` regular expression. When set, the Publish Package to Comms Config ID dropdown only shows matching Config IDs, names, or labels.
- User Settings now include Config Source and Target session aliases, defaulting to `np` and `pp`, for Config close and migration commands.
- User Settings now include a default OCCS request timeout in seconds (360 by default), used for package, config, conversion, and automatic-login operations.

## Config Management

- Added ATool-only Config lifecycle protection stored in the shared package
  folder's `config-lockouts.json`. `Config > Lock` toggles the active Config's
  protection, while the Config list exposes lock/unlock actions and a 🔒 lock
  indicator for protected configurations.
- Added `Config > Lockouts...` for shared time-based close/migration lockouts.
  Users select a date, 24-hour time, IANA timezone, and duration; the dialog
  previews local start/end times and renders expired windows in grey.
- Close and migration reread Config locks and lockout windows before running
  (and migration checks again after session refresh), blocking protected work.
- Config selection and lifecycle UI now show Config names rather than internal
  Config IDs/UUIDs.
- Added `Config > Create...`, which creates an open Config ID through `occs create-config` using the configured OCCS session and request timeout.
- Added `Config > List`, which shows the open Config IDs returned by `occs list-configs` for the configured OCCS session and lets the user close a selected Config ID.
- Added `Config > Get Resource to Cache`, which refreshes the selected Package, Style, Layout, Content, Font, or Document cache from Comms into the Comms Cache Folder configured in User Settings. The dialog remembers the five most recently requested name/type pairs.
- Added `Config > Close...`, which loads open Config IDs from the configured source session, applies the Config ID Filter, and runs `occs close-config --session <source> --config-id <config>`.
- After a Config closes successfully, ATool now asks whether to run migration immediately.
- Added `Config > Migrate`, which runs `occs migrate --source-session <source> --target-session <target>`.

## Layout Mapping Diagnostics

- The Layouts panel now colors every item with a mapped path or condition: blue when the data satisfies it, red when it does not. Layout Properties also show PASS/FAIL status for condition evaluation and mapping status in Summary, while mapped iterations and fields continue to show their current mapped values under Mapped.
- Iterated layout fields now require every iterator row to map a value before they are colored blue; missing values in any row leave the field red.

## Shared Package Editing And Comms Publish

- Opening a shared package version no longer asks whether to check Comms for a newer copy before opening.
- If you already hold the edit lock for a shared package version, opening it now offers to resume the existing local edit session instead of reacquiring the lock and creating a fresh local copy.
- Local edit locks now remember the active local edit folder so iterative local saves can be resumed before updating the shared package.
- Publishing a shared package to Comms now publishes directly from the shared `published/current` folder instead of creating a temporary local publish copy first.
- The Comms publish dialog labels the package source as `Shared Folder` when it is publishing from the shared package folder.
- The Comms publish Config ID picker now hides closed Config IDs before applying the optional Config ID filter.
- Publishing to Comms now aborts when open Config IDs cannot be loaded or none match the configured filter, and the Config ID picker only accepts IDs returned by Comms.
- Publishing to Comms from an editable shared package no longer leaves the open package stranded in publish mode; if that state already exists, Save now moves the in-memory changes into a local edit copy and locks it for editing.
- Publishing to Comms now works after updating the shared package while keeping the edit lock; ATool refreshes the lock baseline and skips the redundant shared-update prompt when local and shared package contents already match.
- Shared package edit locks now refresh their baseline hashes when the lock owner updates or publishes the shared package, preventing stale owned locks from blocking later saves.
- `Package > Manual Unlock Shared Package...` now lets users release a stale shared package lock after selecting the locked package version and confirming the unlock.
- `Package > Close Package` now closes the currently open package, prompts to save dirty changes first, and prompts shared edit sessions to update the shared package before closing.
- `Package > Clean Local Packages...` now supports multi-select toggling, keeps keyboard focus in the package list after spacebar toggles, and refreshes an open cleanup window when the current package is closed.
- `Get to Shared/Edit` now respects existing shared package locks: the lock owner can update the shared package from Comms, while other users must use `Get to Local` or manually unlock after confirming the lock is stale.
- Checkout and save flows no longer offer to replace another user's shared package lock; manual unlock is now the explicit override path.
- `Package > Get Packages from Comms...` now replaces the separate list/get Comms menu items with one list-first workflow.
- The Package menu now groups preview/cancel, open/close and local cleanup actions, Comms retrieval, shared publish/update, and lock actions separately.
- The Comms package list hides internal ID/UUID columns, supports local filtering, and lets users choose `Get to Local` or `Get to Shared/Edit`.
- After selecting a Comms package, ATool now loads available package versions, sorts them newest/highest first, and preselects the top version before download.
- Package menu shortcuts were added for Preview (`Cmd/Ctrl+P`), Update Shared Package (`Cmd/Ctrl+U`), and Publish Package to Comms (`Shift+Cmd/Ctrl+U`).
- `File > Open Session` now reopens the last package and remaps the last JSON data file with `Shift+Cmd/Ctrl+O`.
- Comms/OCCS requests now show a running elapsed timer in a dedicated status-bar operation segment, such as `⏱️ 2s Previewing...`, without hiding the open file/package summary.

## Documents And Layouts Panels

- Cmd/Ctrl+F now focuses the search field in the main Documents panel, Field Manager, and Clause Manager.
- Field Manager names now append one asterisk per mapped value when a field maps multiple values, such as `DC41**` for two values.
- Field Manager now shows a Remove Field button only when a field is selected, confirms removal, and removes the field from the assembly template.
- Adding a field now clears the Field Manager search and mapped-only filters, selects the new field, and moves keyboard focus to it.
- Field Manager hides Collapse All and Expand All outside Path view.
- The Documents panel now has a `+Document` button for adding documents directly.
- The Documents panel now has a `-Document` button that confirms before removing the selected document and its child documents from the assembly template.
- Document movement supports multi-select in flat view.
- Document movement adds `Top`, `Bottom`, and `Auto Move` controls.
- `Auto Move` places selected documents near similarly named documents.
- Repeated document movement clicks now work without moving the mouse off and back onto the button.
- The Layouts panel now places `+Layout` to the left of `+Content`.
- Layout controls now use shorter labels: `+Content`, `Up`, `Down`, `+Iteration`, and `+Field`.
- Layouts now opens in its own window, is available from `Window > Show Layouts`, and remembers its window size and position.
- Layouts can now be copied and pasted between documents with Cmd/Ctrl+C and Cmd/Ctrl+V, including multi-selected layouts and their nested contents.
- The Layouts toolbar is more compact and now includes an Expand/Collapse toggle for the full layout tree.
- The document toolbar `Sample` button was removed; sample input generation is now available from `Data > Generate Sample...`.

## Package Documents

- Added `Window > Show Package Documents Manager` for managing package document associations alongside the Assembly Template document list.
- The Package Documents manager shows package association order, associated state, and diagnostics for AT-only or association-only documents.
- Package document columns are filterable and sortable, with order shown first and sorted in package order by default.
- Selecting a Package Documents row now selects the matching AT document in the main Documents tree when one exists.
- Associated documents can be reordered from the Package Documents manager; this updates `DocumentRelIndex` in the package version metadata.
- The main Documents panel now follows that package document order; its redundant document move controls were removed.
- Associated documents can toggle `Always trigger`; this updates `DocumentAlwaysTriggerInd`.
- AT document trigger conditions can be edited from Package Documents. Empty conditions are allowed, but non-empty conditions must use the Comms AT wrapper format such as `$[?(...)]`; malformed delimiters or obvious non-AT expressions are blocked before writing the AT JSON.
- Adding from the document catalog creates the package association and, when missing, creates a minimal AT document shell with `$$Id`, `Updated`, `Descr`, `Condition`, and empty `Layouts`.
- Removing a package association leaves the AT document and its details intact.
- The document catalog is cached at `~/.atool/document-catalog.json` and can be refreshed from Comms directly from the add dialog.
- Package association edits mark local package metadata as changed. The main window title uses `*` for unsaved AT JSON edits and `!` for unpublished package association changes; the status bar also shows `Local package changes`.
- Publishing to Comms now parses OCCS `SFD0375` lock errors and offers to retry with the Config ID that already owns the package lock.

## Document Details Panel

- `Triggered` is hidden until data has been mapped.
- `Updated` now appears directly under Description.
- Parent and Children display rows were removed.
- Condition and Match Details are collapsible, and the collapsed state is saved across app sessions.
- When either Condition or Match Details is collapsed, the still-open section expands to use the available details-panel space.
- Match Details now appears under Condition in Document Details instead of in a separate resizable panel.
- Match Details now shows a simplified clause list: passing clauses are blue, failing clauses are red, and hovering a clause shows the matched values or failure reason.
- Match Details now preserves composed `AND` / `OR` grouping so related scenario clauses are shown under their parent logic instead of as a flat ambiguous list.
- The condition ellipsis button was removed because selecting a document already populates Clause Manager.

## Mapping Results Are Easier To Review

- After mapping a data file, the Documents list now starts in `Show Triggered` mode so matched documents are visible immediately.
- `Data > Remap` reloads the currently mapped JSON file from disk after clearing the existing map, and is also available with `Alt+Cmd/Ctrl+M` or Shift-click on `Clear Map`.
- Use `Show All` to inspect the full mapped document list, including failed matches.
- Triggered documents are shown in blue.
- Untriggered documents are shown in red.
- Field Manager now colors mapped fields blue and unmapped fields red after mapping, and includes a `Show Mapped` / `Show All` toggle while mapped data is active.
- The status bar shows the total document count and how many documents matched.
- The status bar now keeps file/package, operation timing, mapped data file, mapping state, document count, and field count visible as separate segments.
- `Clear Map` clears mapping colors, field values, document Match Details, and hides the mapped-result filter.
- New fields added while a data file is mapped now default to a placeholder path such as `$.NewField1` instead of `$`, preventing the Mapped Value panel from filling with the entire JSON payload.
- Count mappings that wrap filtered JSONPaths, such as `$.length($..billCalcLineList[?(@.cmElements.chargeType == 'FCC')].cmElements).length())`, now ignore trailing wrapper parentheses so the mapped field shows the matched count instead of no value.
- Cached count-mapping true paths also trim stale trailing wrapper parentheses when a package is reopened, preventing old metadata from preserving a broken mapped count.
- ATool now strips embedded line breaks from package text values entered in editable fields and from existing package text values on load, preventing newline characters in assembly-template strings from breaking Comms.

## Unmatched Documents Explain Why They Failed

Selecting a red unmatched document shows a `Match Details` section in Document Details.

The diagnostics are intended to be read top-down:

```text
Overall: FAIL
Logic: AND - all 5 clauses must pass.

Failed clauses:
- Tariff_E-NRT_is
  Check: @..billCalcHdrList[?(@.rateSched == 'E-NRT')] empty false
  Expected: @..billCalcHdrList[?(@.rateSched == 'E-NRT')] should be present and non-empty.
  Found: parent path missing: $..billCalcHdrList.

Passed clauses:
- Manual_Bill_isNot
- ENGLISH_is
```

Useful interpretation rules:

- `Overall: FAIL` means the document did not trigger for the mapped data file.
- `Logic: AND` means every listed clause must pass.
- `Logic: OR` means at least one listed clause must pass.
- `Expected` describes what the condition required.
- `Found` describes what the mapped data actually produced.
- `empty false` means the path was expected to find at least one value.
- `Found: no values.` means that path did not match anything in the mapped data.
- If a condition operand such as `@.MyEnergyChargeCount` matches an ATool field name but is absent from the input JSON, Match Details now explains that Comms conditions do not resolve ATool field aliases and suggests using the field's JSON path instead.

## Convert And Map Workflow

- The Data menu now includes `Convert and Map...`.
- This converts an XML bill file to JSON, then maps the generated JSON to the open assembly template automatically.
- Convert and Map now has a keyboard shortcut: `Shift+Cmd+M` on macOS and `Shift+Ctrl+M` on Windows/Linux.
- The workflow reuses the existing conversion validation, including multi-Bill-ID confirmation and overwrite prompts.
- If conversion succeeds but the generated JSON cannot be found, ATool reports the conversion output path instead of silently failing.
- Windows subprocess output is now decoded as UTF-8 with replacement fallback, preventing Convert and Map from crashing when OCCS emits bytes that do not decode under the Windows `cp1252` console code page.

## Preview Workflow And Package Menu

- `Preview...` is now the final item in the Package menu, separated from package management commands by a divider.
- The Preview dialog now focuses the `Preview` button by default, so pressing Enter starts the preview.
- The Preview dialog now remembers the last submitted render type selection and timeout.
- Preview timeout values are no longer capped at 180 seconds, allowing longer OCCS renders to be configured and reused.
- When preview output is opened automatically, ATool no longer shows an extra completion popup first.
- Preview still reports output paths when automatic opening is disabled or no output file is available to open.

## macOS Window Readability

- ATool now applies explicit light backgrounds and selection colors on macOS.
- Main windows, managers, dialogs, popups, and tooltips use the same styled toplevel creation path.
- Text boxes, list boxes, tree views, entries, and combo boxes are styled to avoid dark-mode readability issues.
- Browse/Open/Save native file dialogs launched from child dialogs now attach to the main ATool window and restore focus to the child dialog afterward, avoiding window jostling on macOS.

## Comms-Style Size Conditions Now Map Correctly

ATool now recognizes top-level `size` checks in document conditions, matching Comms behavior for expressions such as:

```text
@.billPrint.premise.premList[*].serviceAgreement.saList[*].billSegment.bsegList[*].billCalcHdr.billCalcHdrList[*].billCalcLine.billCalcLineList[?(@.cmElements.chargeType == 'EC')].cmElements.chargeType size 1
```

This fixes cases where Comms triggered a document but ATool showed a failed clause because it treated `size 1` like part of the JSONPath. The mapping diagnostics now report the resolved value count, matched values, and expected size.

Filtered empty checks now treat a missing filtered parent path as empty in Comms-compatible evaluation, matching the local condition result to the intended empty-filter behavior.

Missing scalar leaf checks now match OCCS more closely: a missing leaf path such as `@.developerAccount empty true` no longer passes locally. Use a parent-object filter such as `@.cmElements[?(@.developerAccount == 'Y')] empty true` when a condition needs to pass for missing non-developer flags.

Comms-compatible `!=` comparisons now treat a missing path as not equal to a present literal value. For example, `@.billPrint.billDetails.cmElements.billTag != 'Adjusted Bill'` now passes when `billTag` is absent, matching Comms document-trigger behavior.

Single-quoted filter literals that look like function calls, such as `@.cmElements.unitIndicator == '(min)'`, now remain visible as Comms-compatibility warnings but no longer force the local condition check to fail when ATool can evaluate the path.

## Map Button Feedback

Clicking `Map` now immediately changes the button to `Opening...` and disables it while the data-file picker is being opened. This gives visible feedback during the short delay before the operating-system file dialog appears.

## Startup And Menu Behavior

On startup, ATool now:

1. Opens the main window.
2. Opens Field Manager.
3. Opens Clause Manager.
4. Returns focus to the main window.

The app menu is attached to the main window, Field Manager, and Clause Manager so `File`, `Package`, `Data`, `Settings`, and `Window` remain available as focus moves between those windows.

`File -> About ATool` now identifies a build by its exact release tag when available, otherwise by its git commit ID, and shows the support contact (`andy.little@oracle.com`). Dirty worktree builds add `-dirty`.

## Release Package Notes

Release zip artifacts include a generated `NOTES.MD` file. The generated file includes:

- artifact name
- build source (`head` or `worktree`)
- commit SHA
- dirty worktree status
- build timestamp
- a `git show --stat` commit snippet for the packaged commit
- worktree status and diffstat when built with `--source worktree`

This makes the release package self-describing, so users can open `NOTES.MD` from the zip and see what changed without needing repository access.
