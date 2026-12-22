# ATool User Guide

Generate a document-family Technical Design from **Model → Generate Technical Design…**.
Choose a profile, Comms resource cache and output file, then select Markdown,
DOCX and/or PDF. The standalone app includes the generator dependencies; PDF
requires LibreOffice. See [the TD guide](tools/td_generator/README.md) for setup.

> ## UNSUPPORTED — NOT AN ORACLE PRODUCT
>
> This is an independent open-source utility. It is not an Oracle product and
> is not supported, endorsed, maintained, or warranted by Oracle. Use it at
> your own risk; obtain support for Oracle products through Oracle's official
> support channels.
>
> ATool is licensed under the [GNU General Public License, version 3](LICENSE).

ATool (Assembly Template Tool) is a cross-platform Python desktop app for working with Oracle Communications Cloud Service (OCCS) Packages and Assembly Templates.

## Staying Informed About ATool Releases

ATool checks GitHub at startup for a newer published release. When an update is
available, ATool shows an alert and adds an up-arrow icon to the status bar.
Hover over the icon to see the available version or click it to open
[GitHub Releases](https://github.com/calittle/ATool/releases).
Use **File → Check for Updates…** to check manually and see the result.
For GitHub notifications, select **Watch → Custom → Releases → Apply** on the
ATool repository.


## Native application downloads

| Download | Computer | Launch |
| --- | --- | --- |
| `ATool-macos-arm64.zip` | Apple Silicon Mac | `ATool.app` |
| `ATool-macos-x86_64.zip` | Intel Mac | `ATool.app` |
| `ATool-windows-x86_64.zip` | 64-bit Windows | `ATool/ATool.exe` |

Get the ZIP matching your computer from
[GitHub Releases](https://github.com/calittle/ATool/releases).
Extract the ZIP, then double-click the application. On macOS you can move
`ATool.app` to Applications; on Windows keep `ATool.exe` with its `_internal`
folder.

Use **File → New Window** to work with separate package copies side by side,
including an edit copy and a testing copy of the same package. Each window can
map its own data. ATool blocks opening the same working folder in two windows,
including when opened through its manifest, template, or a folder shortcut.
Shared package edit locks still apply.

These downloads include Python, Qt/PySide6, Qt WebEngine, Node.js, OCCS CLI and
its npm dependencies. No Python/Node installation, virtual environment,
dependency installation, or terminal launcher is needed. 

The native apps are not currently Authenticode signed on Windows. Standard operating-system trust checks may 
apply to downloaded builds. SHA-256 checksum files accompany the ZIPs.

### Using the bundled OCCS CLI directly

You can run OCCS CLI from a native ATool download without installing a separate
Node.js or OCCS CLI. The bundle includes the CLI's JavaScript dependencies.

## Optional External Programs
Some optional CLI commands also need external programs, which you install
separately:

| External tool | Required for |
| --- | --- |
| Graphviz (`dot`) | Generating SVG graphs with `graph` |
| Poppler (`pdftoppm`, `pdfinfo`) | PDF smoke-test thumbnails, page counts, and rasterizing PDF pages for visual comparisons |
| ImageMagick (`identify`, `compare`) | Visual comparisons of PDF or HTML outputs in two-tenancy smoke tests |
| Chrome or Chromium | HTML smoke-test thumbnails and HTML visual comparisons |
| Chrome, Edge or Chromium | Browser SSO sign-in (OCCS CLI 1.4.0+) |

Follow the [OCCS CLI prerequisite installation instructions](https://github.com/calittle/OCCS-CLI#prerequisites)
for your operating system. When using ATool's bundled CLI, skip the separate
Node.js/npm installation and the CLI's `npm install`/`npm link` steps; those
runtime dependencies are already included. Install only the external tools
needed by your commands. Add the
folders containing the Graphviz, Poppler and ImageMagick executables to the
terminal's `PATH`. The CLI invokes the names listed above directly; an
ImageMagick installation providing only `magick` does not provide the
`identify` and `compare` commands it expects. Verify the tools you installed:

```text
dot -V
pdftoppm -v
pdfinfo -v
identify -version
compare -version
```

The CLI checks common Chrome/Chromium installation locations. For a browser in
another location, set `OCCS_SMOKE_BROWSER` to its executable's full path, as in
the examples below. ATool's embedded Qt WebEngine includes Chromium for the
editor, but does not supply the standalone browser executable these CLI
commands need. SSO has its own optional browser setting: `OCCS_SSO_BROWSER`
for direct CLI use, or **User Settings → Comms → SSO Browser Executable** in
ATool. `OCCS_SMOKE_BROWSER` controls smoke-test screenshots only.

For smoke tests in ATool, set **User Settings → Smoke Tests → Suite JSON Folder**
to the directory containing your suite JSON files. **Package → Run Smoke Tests…**
reads that folder and lets you choose a suite by its JSON `name` field. Each suite
needs a non-empty `tests` list; unrelated or malformed JSON files are skipped.
Use **Refresh** after adding or changing suites. Relative input paths are resolved
from the selected suite’s folder. Existing single-file settings migrate to their
containing folder.

**macOS — Terminal**

Set this up once if you want to run OCCS CLI commands directly, for example to
generate graphs, run smoke tests or automate work outside ATool's interface.
Using ATool's normal buttons and menus does not require this setup.

The setup gives you an `occs` command in every new Terminal window. It runs
ATool's bundled CLI with its bundled Node.js, so you do not need a separate
CLI or Node.js installation.

1. Open the **Terminal** app. For the standard macOS zsh shell, enter:

   ```bash
   nano ~/.zshrc
   ```

   This opens your shell startup file, creating it if it does not exist.
2. Add the following at the end of that file, below any existing settings.
   Adjust the first path if ATool is installed somewhere other than Applications.
   These lines belong in `~/.zshrc`, not in an ATool file:

   ```bash
   ATOOL_RUNTIME="/Applications/ATool.app/Contents/Frameworks/runtime"
   occs() {
     "$ATOOL_RUNTIME/node/node" "$ATOOL_RUNTIME/occs-cli/bin/occs.js" "$@"
   }
   ```

3. If the CLI needs an explicit browser location for HTML smoke tests, add this
   line to the **same file**, using the path to your installed browser:

   ```bash
   export OCCS_SMOKE_BROWSER="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
   ```

4. In nano, press **Control+O**, then **Return** to save, and **Control+X** to exit.
   Open a new Terminal window and run `occs --help` to check the setup.

You only edit `~/.zshrc` once. From then on, enter `occs` commands in Terminal.
Work from a writable folder so generated files are saved outside the application.
For example, run the following **in Terminal**, not in `~/.zshrc`:

```bash
mkdir -p "$HOME/Documents/occs-cli-work"
cd "$HOME/Documents/occs-cli-work"
occs graph --help
occs smoke --help
```

**Windows — PowerShell**

For direct CLI use on Windows, save the command in your PowerShell profile once.
PowerShell loads this file when you open a new window, making `occs` available
without repeating the setup. ATool's normal buttons and menus do not need it.

For external PDF and comparison tools, follow the
[Poppler installation steps](https://github.com/calittle/OCCS-CLI#poppler-on-windows)
and [ImageMagick installation steps](https://github.com/calittle/OCCS-CLI#imagemagick-on-windows).
Poppler's executables are in its extracted `Library\bin` folder. ImageMagick
must provide `identify.exe` and `compare.exe`; enable its legacy utilities
option if offered. The instructions include user `PATH` setup and verification
commands. Open a new PowerShell window after changing `PATH`.

1. Open **PowerShell** and run these commands to open your profile in Notepad,
   creating it if necessary:

   ```powershell
   New-Item -ItemType Directory -Force (Split-Path -Parent $PROFILE) | Out-Null
   if (!(Test-Path -LiteralPath $PROFILE)) {
     New-Item -ItemType File -Path $PROFILE | Out-Null
   }
   notepad $PROFILE
   ```

2. Add the following to the end of the profile file. Replace the example path
   with the extracted folder containing `ATool.exe`:

   ```powershell
   $AToolRuntime = "C:\path\to\ATool\_internal\runtime"
   function occs {
     & "$AToolRuntime\node\node.exe" "$AToolRuntime\occs-cli\bin\occs.js" @args
   }
   ```

3. If the CLI needs an explicit browser location, add this to the **same profile
   file**, using your browser's executable path:

   ```powershell
   $env:OCCS_SMOKE_BROWSER = "C:\Program Files\Google\Chrome\Application\chrome.exe"
   ```

4. Save the file and close Notepad. Open a new window in the same PowerShell
   application and run `occs --help`. Windows PowerShell and PowerShell 7 have
   separate profiles; configure the one you intend to use.

Run your commands from a writable working folder. Enter the following **in
PowerShell**, not in the profile file:

```powershell
New-Item -ItemType Directory -Force "$HOME\Documents\occs-cli-work" | Out-Null
Set-Location "$HOME\Documents\occs-cli-work"
occs graph --help
occs smoke --help
```

Both setups persist across terminal sessions. If you move ATool, update its
runtime path in the startup/profile file. If you want to keep an existing
standalone `occs` command as well, name the function `atool-occs` instead and use
that name for the bundled CLI.

See the [OCCS CLI user guide](https://github.com/calittle/OCCS-CLI#readme) for additional details.

### Browser SSO sign-in

Choose **Settings → Sign In to Comms…**. Select an existing saved session
or enter a new alias, customer, region/environment and tenancy. The login method
follows the saved session; unknown aliases default to **Password (saved CLI credentials)**.
Password sign-in reuses saved CLI or environment credentials. For first-time
password setup, run `occs login` in a terminal. To use SSO, explicitly select
**Browser SSO**, then click **Sign In**. Complete your organisation's browser login, including QR code and
phone/passkey approval. After success, ATool uses that alias for normal Comms
operations. Passwords are not entered or saved in this dialog; OCCS CLI stores
the encrypted Comms session cookies.

Requires OCCS CLI **1.4.0 or later**, plus an installed Chrome, Edge or Chromium.
Native builds select the latest published stable OCCS CLI release at build time;
existing installed ATool bundles retain their bundled CLI. Until upgrading that
bundle, select an updated standalone CLI under **User Settings → Comms → CLI Path**.
For example, a source installation can select its `OCCS-CLI/bin/occs.js` file.
That path overrides the bundled CLI until you clear it. An older ATool app
can reuse an SSO session created with the updated CLI by setting its normal
Comms session alias to that saved alias.

In the updated app, the Comms tab also offers a separate **SSO Sign-In Timeout**
(five minutes by default) and optional **SSO Browser Executable**. The API
request timeout is independent.

The sign-in window stays responsive and can cancel the browser sign-in. Failures
and timeouts leave it available for another attempt. If the browser closes or
disconnects, the dialog shows retry guidance. **Show diagnostics** expands the
error details in a scrollable panel, with credential headers redacted. Login output and credentials
are omitted from Activity diagnostics. If a Comms session is missing or an SSO
session expires during work, ATool opens **Sign In to Comms…** with the
requested session alias and its saved login method selected. Click **Sign In**, then retry the
operation; ATool does not automatically reopen the browser or replay a write.
Saved password sessions retain their existing automatic login recovery.

JSON previews and previews with local XSD conversion can use SSO. Oracle-hosted
XML conversion and migration source tokens require username/password
authentication. ATool stores independent **SSO** and **Password** pathways per
environment. **Settings → Sign In to Comms…** lets you configure either pathway,
enter a password directly and remember it, without terminal setup. Adding SSO
preserves existing remembered password credentials; adding Password preserves
existing SSO sessions.

| Saved pathways | Normal Comms operations | Migration source token and Oracle XML conversion |
| --- | --- | --- |
| Password only | Password | Password |
| SSO only | SSO | Configure Password to enable these operations |
| SSO and Password | SSO | Password |

An expired SSO session prompts for SSO sign-in instead of silently switching
normal operations to Password. The migration target can use SSO or Password;
only its source access token requires Password. Local XSD conversion needs
neither pathway.

ATool provides **Password Login** controls for password-required operations,
with **Test Login**, **Remember password login**, and **Forget Saved Login**.
Configure it from the XML conversion dialog or either migration entry point;
the same environment's saved login is shared between them. An SSO migration
target is supported.

OCCS CLI stores one normal login record per customer/region/tenancy, so a second
alias for the same environment shares that record. ATool stores its separate
password login independently and isolates Oracle-hosted conversion from the
normal session store. Enter credentials through ATool without switching the
environment away from SSO or using a terminal.

## Moving an older ATool installation to the native app

Users of ATool 1.x or source-based 2.0.0 can move to the 2.0.2 native download
without setting up Python, a `.venv`, Node.js or a separate OCCS CLI. Existing
native-app users can use the same steps to replace an older native download.

1. Save your work and close ATool. Back up your packages, templates, input files,
   and user settings. Check for working files saved inside the old application
   or standalone CLI folder, including smoke suites, `.env` files and outputs.
2. Extract the native ZIP for your computer into a new location. Launch
   `ATool.app` on macOS or `ATool.exe` on Windows. Keep the old installation until
   you have verified the new one. Native downloads use these executables;
   source-download scripts such as `Run_ATool.command` and `Run_ATool.bat` still
   require their Python environment.
3. In **Settings → User Settings**, clear **CLI Path** and save to use the
   bundled OCCS CLI. An existing custom path overrides the bundle, even after
   upgrading. Keep a custom path only if you deliberately want a standalone CLI.
4. Verify your local package, shared storage, Comms cache and model folder paths.
   If any are inside the old installation folder, keep that folder or move the
   working files and update the settings before removing it. Remap input files
   if their saved locations change.
5. Reopen a package or session, map your input, and verify the operations you
   normally use, such as a resource download and Preview. Existing user-profile
   settings and saved CLI sessions are reused; log in again if the session has
   expired. Update desktop shortcuts, Dock/taskbar pins and scripts to launch
   the new native application.

### Optional cleanup after migration

| Old component | What to do |
| --- | --- |
| The old source installation's `.venv` | Remove it after validating the native app if you no longer need to run the old source or legacy interface. Native ATool does not use it. |
| An old source or native application folder | Remove it once you have moved or preserved any working files and updated shortcuts and configured paths. |
| A standalone OCCS CLI folder or global `occs` command | Keep it if other scripts, terminal commands or users need it. It can coexist with the bundled CLI. Remove it only after checking those dependencies and clearing ATool's custom CLI path. |
| System Python or Node.js | Native ATool does not need these installations, but other software may. Removing them is not required for migration. |
| Graphviz, Poppler, ImageMagick, Chrome/Chromium | Keep them if you use the bundled or standalone CLI's graph or smoke-test features. |

Keep the user-profile `.atool` directory and all configured package, cache,
model and shared-storage folders. Also retain `.occs-session.json` and the
`.occs-cli` directory in your user profile: the latter contains the key used
to read saved CLI password credentials and SSO session cookies. On macOS the user profile is your home folder;
on Windows it is `%USERPROFILE%`. These are user data, not disposable
application runtime files. ATool does not automatically delete old installations.

## Requirements for running from source

- Python 3.10–3.15 (required by the pinned PySide6 version)
- PySide6 (installed from `requirements.txt`)
- OCCS CLI access for OCCS package, preview, mapping, and conversion actions; version 1.4.0 or later for SSO
- An installed Chrome, Edge or Chromium browser when using SSO
- `tkinter` is needed only for the original application

**Qt is not included with standard Python.** ATool 1.x users may never have
installed it. Installing `requirements.txt` installs PySide6 (the Python Qt
bindings) and its Qt runtime automatically. You do not need to install the Qt
SDK or Qt Creator separately. Dependency installation requires internet access.

## Installation from source

Download the ATool application ZIP from the **Assets** section of the
[2.0.2 release](https://github.com/calittle/ATool/releases/tag/v2.0.2) and extract
it to a folder where you can write files. Keep the extracted files together.
If upgrading from 1.x, read [Upgrading from 1.x](#upgrading-from-1x) below first.

### macOS

1. Check that Python is version 3.10–3.15:

   ```bash
   python3 --version
   ```

2. If Python is missing or outside that range, install a supported version from
   [python.org](https://www.python.org/downloads/macos/). Reopen Terminal and
   check the version again.
3. Create ATool's environment and install its dependencies. Replace the example
   folder path with the folder you extracted:

   ```bash
   cd "/path/to/ATool"
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```
4. Verify PySide6 is available to ATool:

   ```bash
   .venv/bin/python -c "import PySide6; print(PySide6.__version__)"
   ```

   This should print `6.12.0`. Double-click `Run_ATool.command` to start ATool.

### Windows

1. In PowerShell, check that Python is version 3.10–3.15:

   ```powershell
   py -3 --version
   ```

2. If Python is missing or outside that range, install a supported version from
   [python.org](https://www.python.org/downloads/windows/). Enable
   **Add python.exe to PATH** and the Python launcher during installation.
   Reopen PowerShell and check the version again.
3. Create ATool's environment and install its dependencies. Replace the example
   folder path with the folder you extracted:

   ```powershell
   cd "C:\path\to\ATool"
   py -3 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. Verify PySide6 is available to ATool:

   ```powershell
   .venv\Scripts\python.exe -c "import PySide6; print(PySide6.__version__)"
   ```

   This should print `6.12.0`. Double-click `Run_ATool.bat` to start ATool.

If you have several Python versions installed, use the supported version
explicitly when creating the environment: for example, `python3.13 -m venv
.venv` on macOS or `py -3.13 -m venv .venv` on Windows, if Python 3.13 is installed.

## Upgrading from 1.x

For the native app, follow
[Moving an older ATool installation to the native app](#moving-an-older-atool-installation-to-the-native-app)
above. The steps below apply to the **source distribution**. Its main change
is the unified Qt workspace: copying source files alone is not enough; install
the updated dependencies before launching. The default source launchers now
start the Qt application.

1. Save your work and close ATool 1.x.
2. Keep your existing ATool folder as a fallback. Back up your packages and
   user settings, including any custom storage locations. Settings normally
   live in `~/.atool` on macOS or `%USERPROFILE%\.atool` on Windows. The default
   local package folder is `occs-bundles` inside that directory; shared storage
   may be elsewhere, such as OneDrive.
3. Download and extract the 2.0.2 application ZIP into a **separate folder**.
   Follow the macOS or Windows installation steps above in that new folder.
   Create a fresh `.venv`; do not copy the old environment into the new folder.
   This also handles 1.x installations that used an older Python version.
4. Launch using the **new folder's** `Run_ATool.command` (macOS) or
   `Run_ATool.bat` (Windows). Update shortcuts that still point to the old folder
   or directly to `ATool.py`.
5. Open **Settings → User Settings** and verify your OCCS CLI and storage paths.
   The existing `.atool/.settings.json` settings file is reused, including
   configured local, shared, cache and model folders. Keep those folders in
   place. If moving the application changes the location of your OCCS CLI,
   update its path here; the CLI is not installed by `requirements.txt`.
6. Use **File → Open Session** to reopen your previous package and mapped JSON
   file when their saved paths still exist. On first use, this can read the
   original application's saved bundle session. Alternatively, use
   **Package → Open Shared Package…** or open your existing template through
   the File menu. If the old data file has moved, map it again from its new location.

You do not need to download packages again or recreate your shared storage
just to upgrade ATool. Do not delete `.atool` during the upgrade. The Qt panel
layout is saved separately; the old application's window positions are not
imported.

### Updating an existing environment instead

If you replace the application files in an existing folder and its `.venv`
already uses Python 3.10–3.15, install the **new** requirements in that folder:

macOS:

```bash
.venv/bin/python -m pip install -r requirements.txt
```

Windows:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Run the PySide6 verification command from the installation section afterward.
If the environment uses an older Python, use the separate-folder installation
above with a supported Python version.

### Returning to the original interface

The 2.0 distribution also includes `Run_ATool_Legacy.command` for macOS and
`Run_ATool_Legacy.bat` for Windows. These start the original Tkinter interface
using the same installed environment. Tkinter must be available for those
launchers; it is not required for the Qt workspace.

## Run ATool

Complete the installation steps above before using a launcher.

### Windows

Double-click:

- `Run_ATool.bat`

Or run from PowerShell:

```powershell
.\Run_ATool.bat
```

### macOS

From Terminal:

```bash
cd /path/to/ATool
zsh Run_ATool.zsh
```

Optional one-time setup if you want to run it as an executable script:

```bash
chmod +x Run_ATool.zsh
./Run_ATool.zsh
```

For a Finder double-click launch, use the included `Run_ATool.command`.
The release ZIP preserves its executable permissions.

### Direct Python Command

If the launchers are unavailable, run the app directly from the ATool folder:

macOS:

```bash
.venv/bin/python ATool_Qt.py
```

Windows:

```powershell
.venv\Scripts\python.exe ATool_Qt.py
```

### Original Application

Use `Run_ATool_Legacy.command` on macOS or `Run_ATool_Legacy.bat` on Windows
to launch the original Tkinter application. Its source remains `ATool.py`.
The Tkinter troubleshooting below applies to that legacy application.

### Workspace Controls

Drag panel titles to dock, tab, detach or rearrange the managers. Use
**View → Panels** to show hidden panels and **View → Reset Layout** to restore
the default arrangement. Clause Manager, Data Manager and Favorites Manager
initially share tabs with Field Manager.

Use the **Favorite** checkboxes in Field Manager and Clause Manager to build a
personal transaction summary in **Favorites Manager**. Favorites are saved by
package name in your local `~/.atool/.settings.json`, without changing package
metadata. The default **Pass / Mapped** filter shows passing clauses and fields
with values. **Fail / Unmapped** shows failing clauses and fields without values;
**All** shows every favorite, including clause errors. Empty strings, nulls and
empty containers count as unmapped; zero and false are values. Before mapping,
all favorite names show “No data loaded.” Click a favorite to open its field or
clause in the corresponding manager. Favorites for missing items are ignored.

Every grid supports column resizing and header-click sorting. Selected rows use
a lavender background and purple outline; PASS/mapped values are blue and
FAIL/unmapped values are red. An asterisk marks changed items. Field Manager
supports multi-field copy/paste with Cmd/Ctrl+C and Cmd/Ctrl+V.

### Find Field Usage

Choose **Find Field Usage** in Field Manager's toolbar or context menu. A single
selected field supplies the initial name; you can also enter any field name.
The dialog uses the **Comms Cache Folder** from User Settings, with a folder
override and browse button.

- **Use Latest Version** is checked by default. It uses the highest cached version
  identifier of each resource (1.10 follows 1.9) for both matches and dependency
  tracing, regardless of Active status or effective date. Uncheck it to include
  historical versions. Unversioned layouts remain included.
- **Find Usage** scans the existing cache without contacting Comms.
- **Refresh Cache and Find** downloads packages and their Assembly Templates,
  documents, layouts and content blobs using the configured Comms connection,
  then scans the refreshed cache. Downloads are staged before replacement;
  failed or incomplete downloads preserve the previous cache. Other resource
  folders are retained.
- **Matches** shows declarations, mappings, output references, conditions and
  iteration references with resource/version, source location and full evidence.
- **Potential Impact** lists referenced resources and their affected parents,
  including nested content dependencies. **Full Report** includes relationship
  evidence, coverage warnings and cache refresh/environment details. Copy or save
  the report as Markdown.

This requires an OCCS CLI build with `field-usage` support. It inspects the **latest cached version** by default, with an option to include
all historical versions, and reports potential static
impact rather than effective-date or runtime reachability. Expressions are
matched conservatively by field name or AT mapping path. Missing cache evidence
is flagged; zero matches does not prove a field is unused. Unsaved ATool edits
are not included. Refresh after changes in Comms before making change decisions.


Right-click a manager row for actions on that item, or right-click inside a
multi-selection to keep the selection. Right-click empty grid space for manager
actions without targeting a previous row. Use Control-click on macOS, or the
Menu key / Shift+F10 with the grid focused. Menus offer full-value copying,
applicable editing and navigation commands, and favorites where supported.
Document menus distinguish removing an Assembly Template document from removing
its package association. Layout paste and move actions follow the destination
type and source order, including when the grid is sorted.

Right-click grid headers for sorting and sizing, panel titles or dock tabs for
panel controls, and status messages to copy their full details. Secondary dialog
grids expose their existing row actions and copy commands; existing confirmation
and lock checks still apply. Text boxes keep their standard editing menus and
add full-value copying. In Rich HTML, right-click a field, condition, or loop chip
to edit, copy its Comms markup, or remove it; right-click table cells for table
tools. Activity also offers **Copy All Activity**.

Expanded containers in Data Manager show child property names and array indices
without repeating the parent path. Standalone search results show compact paths
with ancestor context when needed to distinguish matches. The full path remains
above the grid, on hover, and in Copy Path.

Double-click a simple value in the Data Manager's **Value** column to edit it
in place for values up to 50 characters. Text needs no surrounding quotes;
numbers and booleans keep their types. Press Enter to apply or Escape to cancel.
Longer values, objects, and arrays open the JSON editor on double-click.
Compact icons with tooltips provide **Add…** and
**Remove** for mapped JSON. Select an object to add a named property or an array
to append an item; enter JSON values, objects (`{}`), or arrays (`[]`). **Copy**
and **Paste…** (Cmd/Ctrl+C and Cmd/Ctrl+V while the tree is focused) copy whole
branches as JSON and insert them into the selected object or array. Object
pastes ask for a new property name and never overwrite an existing property.
Edits refresh mapped fields and document matches and report the result in Activity.
**Save** (Cmd/Ctrl+S while the tree is focused) writes to the current data file;
if there is no current file, it opens Save As. **Undo** and **Redo** restore
data changes; mapping another file clears this history. **Save JSON As…** saves
the current data to a JSON file and makes that file the mapped data source for
subsequent previews and remapping. The displayed data filename updates to match.
Editing leaves the original input file unchanged
until you use Save or explicitly save over it; save a copy before mapping another file or
closing the app to keep your changes. These controls apply to the native Qt app.

### Download a named resource to cache

Right-click a Comms Package, Layout, Document, Content, Chart, Style, or Font
name and choose **Download to Cache**. The action is available on resource rows,
resource-name inputs, the package status label, package pickers, Config Objects,
resolution results, and technical-design package/document references. When a
design case names several documents, choose the document from its submenu.
Fields, clauses, and iterator names are not Comms resources.

Downloads use the Comms Cache Folder configured in User Settings and the
selected resource's Comms session, including the environment used by Config
Objects. Progress, errors, and cancellation use the existing resource-download
operation window. Select one resource row at a time.

### Search the Comms cache

Open **Resources → Search...** and enter a word or phrase. ATool
searches the downloaded JSON records and text blobs in your **Comms Cache
Folder**. Use **Browse…** to search a different export.

For example, to find Content bodies that contain `autopay`, choose **Content**,
enable **Whole words** and **Text bodies only**, and click **Search**. Enter
`*oval*` in **Item name** to limit the search to names containing “oval”.
The name filter ignores case and matches the full name. Use `*` for any
number of characters and `?` for one character. **Match case** controls how
the search matches the word or phrase inside each file. **Latest version only** is
on by default and uses the highest version identifier available for each
resource, so version 1.10 follows 1.9. Turn it off to include older versions.
That also includes chart attachments stored without a version identifier.

Select a result to see its cache path and the first five matching lines. ATool
reads the local export without signing in to Comms.

### Compare resource versions

Open **Resources → Compare Versions…**, use **Compare Versions…** in Content
Manager, or right-click a document, layout, content or style row. Package and
package-version pickers also provide the comparison action. Resource rows
preselect their type and short name; the Resources menu supports all seven
resource types without requiring an open package.

For Content, Document, Package or Chart, choose **Live Comms versions** or
**Versions in one cache**, then **Load Versions**, choose **Before** and **After**,
and click **Compare**. **Two cache snapshots** can compare versioned resources
from different downloads. Layout, Style and Font use two cache snapshots because
they have no explicit resource versions. Cache paths point to export roots such
as the folder containing `contents`, `layouts` and `documents`.

The **Report** tab describes named resources, placement, text, field bindings,
inclusion rules and formatting in context. **Markdown** contains its portable
source. **Include technical appendix** is off by default; enable it to append
exact identifiers, JSON paths and raw source evidence after the readable report. Use **Copy Markdown** or **Save Markdown…** to share it.
Incomplete comparisons display the available findings and missing evidence.
Changing sources or cancelling an operation prevents its late results from
replacing the current comparison. Reports compare saved resource versions and
exported snapshots; unsaved ATool edits are not included.

This workflow requires an OCCS CLI containing `compare`. Source checkouts can
use the updated sibling CLI; installed apps need an updated bundled CLI or a
custom CLI Path in User Settings. The previous `template-compare` command is
separate and is not used by this workflow.

### Inspect the complete cached document structure

With a **Comms Cache Folder** configured in User Settings, Layout Manager's
**Show cached structure** option includes the selected document's layouts,
nested layouts and associated content, even when they have no entry in the AT.
The **Source** column distinguishes **Cache · Read only**, **AT + Cache**, and
**AT · Editable** entries. Existing AT conditions, iterations and fields remain
editable; cached-only relationships cannot be edited, removed, reordered or
pasted into. Browsing does not add anything to the AT or contact Comms.

Choose an **Effective date** to inspect the corresponding active cached document
and content versions. The status identifies the cached document version and any
missing resources. **Refresh Cache View** rereads downloaded files; it does not
download resources. Use **Download Resource** from a row's context menu to obtain
missing resources, then refresh the view. Turn off **Show cached structure** for
the original AT-only hierarchy.

Select a row to inspect **Cached Resource** metadata. **Cached Content** shows
available cached text markup read-only; image content exposes metadata instead.
An **Always** relationship means included when its parent is included, rather
than a mapped PASS. Unknown cached trigger states remain visible with
**Matched Only** enabled, so incomplete cache information does not hide structure.

### Repeat a layout for each data row

In the Qt **Layout Manager**, select a Layout and choose **Add Iteration**.
Layout iterations use **Spliterator**. Set its name and collection Path (for
example, `$.chargeRows[*]`), then use **Add Field** to define row fields such as
`charge` with Path `$.charge`.

The saved assembly template places `Iteration` directly on the Layout, alongside
`Contents`. Comms repeats the entire layout and its content for each matching
row. These fields appear in the Content Manager's field picker for that layout's
content and use ordinary `<comms-data>` tags; no `<comms-loop>` is required.
Mapping data previews the layout fields and content conditions in each row's
context. An empty collection suppresses the layout in the mapping preview.

Select Content instead to add a Content iteration. **Iterator** repeats elements
inside Content using `<comms-loop>`; **Spliterator** repeats Content itself.
Each Layout or Content can have one iteration. Iterations and their fields support
copy/paste, removal, and undo/redo.

### Generate previews in multiple languages

In **Settings → User Settings → Language**, the **Package language mapping**
table associates each **Package Name** with a **Language Mapping (JSONPath)**.
Use the package short name shown in Preview; names must match exactly. Add a row
for each package whose language you want to change during preview.

The default package mapping is:

| Package Name | Language Mapping (JSONPath) |
| --- | --- |
| CLP_bills | `$.billPrint.billDetails.cmElements.billLanguagePreference` |

Use an absolute path with property names and array indices, such as
`$.bills[0].language`; wildcards, filters, and recursive searches are not supported.
Existing settings move the previous shared path into the `CLP_bills` row;
edit the package name if that path was intended for another package.

The separate **Language display mapping** table defines the available languages:

| Label | Data | Short Name |
| --- | --- | --- |
| English | ENGLISH | EN |
| Chinese | CHINESE | ZF |

Both tables support Add and Remove. Package names must be unique. Language Data
values and Short Names must also be unique; Short Names ignore case and allow
letters, numbers, underscores, and hyphens, starting with a letter or number.

**Package → Preview…** uses the current package's mapping to find the input
language, which is checked and marked with `*`. Select one or more languages to
generate each selected render type in those languages. Alternate languages use
temporary input copies with the package's mapped field changed to the configured
**Data** value; the source file stays unchanged. Output filenames include only
the language's **Short Name**, for example
`data-Bill-non-2026-10-24_10-30-00-ZF-a1b2c3d4.pdf`.

Select **DEBUG** to request a JSON debug preview from Comms. ATool saves the
request and response bodies alongside the preview, even when debug logging is
off. The request file includes the input data sent to Comms.

If no mapping exists for the package, or its mapped field is missing or does not
contain text, Preview explains the issue and disables language selection. An
unrecognized text value leaves languages unchecked but allows choosing a
replacement language. Leaving all languages unchecked previews the input unchanged.

The Layout Resolver displays a collapsible evidence tree with resolved values,
condition results and iteration rows. Expand or collapse branches to inspect
selected content; text reports and JSON evidence can still be saved.

## Troubleshooting Startup

### Python Command Not Found

Install Python from [python.org](https://www.python.org/downloads/), then reopen
Terminal or PowerShell and try again.

### PySide6 Missing or Dependency Installation Fails

`ModuleNotFoundError: No module named 'PySide6'` means the Python environment
running ATool does not have Qt installed. Run the dependency installation and
PySide6 verification commands above using **the `.venv` in your ATool folder**,
then use the provided launcher. Installing PySide6 into a different Python
environment will not fix the launcher.

If installation reports that no matching PySide6 distribution exists, check
the environment's Python version (`.venv/bin/python --version` on macOS or
`.venv\Scripts\python.exe --version` on Windows). It must be 3.10–3.15. Updating
Python on your computer does not change an existing `.venv`; create a new
environment with the supported interpreter as described above. Also check
the installation output for network or proxy errors.

### `tkinter` Missing

If ATool fails on startup with an error like:

- `ModuleNotFoundError: No module named '_tkinter'`
- `No module named tkinter`

Use the steps below.

### macOS

1. Confirm your active interpreter:
   ```bash
   which python3
   python3 --version
   ```
2. If you installed Python from Homebrew and `tkinter` is missing, install Tcl/Tk and relink Python:
   ```bash
   brew install python-tk
   ```
   If `python-tk` is unavailable in your Brew setup, install Python directly from
   [python.org](https://www.python.org/downloads/macos/).

### Windows

1. Re-run the official Python installer from [python.org](https://www.python.org/downloads/windows/).
2. Choose **Modify** your installed version.
3. Ensure **tcl/tk and IDLE** is selected.

### Linux (if applicable)

Install Tk package for your distro.

Examples:

```bash
# Debian/Ubuntu
sudo apt-get install python3-tk

# RHEL/CentOS/Fedora
sudo dnf install python3-tkinter
```

## Core Workflow

1. Open the authoritative shared package workflow:
   - `Package -> Open Shared Package...`
   - `Package -> Get Packages from Comms...`
   - macOS: `Cmd+O`
   - Windows/Linux: `Alt+O`
2. Review and edit:
   - Documents (main window)
   - Fields (separate Fields window)
   - Layouts/properties (main window right side)
3. Save changes:
   - `File -> Save`
   - macOS: `Cmd+S`
   - Windows/Linux: `Alt+S`
4. Optional mapping run:
   - `Data -> Map...`
   - macOS: `Cmd+M`
   - Windows/Linux: `Alt+M`

### Document styles

Set an open Config with **Config → Set…**, select a document in the
**Document Manager**, and open **Styles…**. To open a document by short name or
UUID, use **Resources → Edit Document Styles…**. Select the Comms version
you want to edit. Type in **Filter styles…** to narrow the available styles
by name, then select a style to **Add** or **Replace**. Select an assigned
style to **Remove**, move, or edit its class.
**Save to Comms** writes the complete ordered list under the active Config.
Select **Reload** to read the version again if its styles changed in Comms
while the editor was open.

This feature requires an OCCS CLI build with `document styles` and
`document set-styles` support. A source checkout can be selected in
**User Settings → Comms → CLI Path**.

In the **Layout Manager**, select a layout or content row and open **Styles…**.
This works for rows from the Assembly Template and rows shown from the Comms
cache. Layout styles apply to the layout. Content styles apply to the selected
content version. ATool reads the current associations from Comms and saves
under the active open Config. This requires OCCS CLI `resource-styles` support.
Under **Style class references**, choose or type a class name, then select
**Add Class**. Suggestions come from the nearest containing layout and the
selected document in Comms. The Layout Manager's effective date determines
which document version supplies suggestions. The content version references
the class by name.

ATool keeps the available style catalog in memory for the current Comms session.
Select **Refresh Styles** to fetch the latest catalog without discarding edits.

### Guided Migration

Open **Package → Guided Migration…** to follow the migration SOP in ATool.
Choose a test suite, source/target session aliases (normally `np` → `pp`), and
load and select the complete Config batch. Verify that the suite JSON's Standard
Test target is non-prod. The optional package sync defaults to `CLP_bills` →
`print_bulk`; select the latest appropriate target version when copying.

The guide runs a standard smoke test first and requires all previews to pass.
It then opens the existing copy/publish dialogs, restricting publish Configs to
the selected batch, or lets you confirm that no package sync is needed. A verified
publish (or a dry run confirming no changes) is recorded before continuing.
Config closure and migration retain explicit confirmation and shared lockout
checks. Before checking a migration batch, the guide refreshes both the target
and source sessions when using their normal logins. **Refresh Migration Sessions** also lets you renew them
without initiating movement. Migration commands are never automatically replayed
after authentication errors; a failed batch check can be retried, while a failed
initiation requires checking Comms for the outcome first. The migration dry run must show exactly the selected Config batch:
the OCCS movement API moves **all eligible Configs**, and `--config-id` only
verifies membership. Keep other migration activity paused during review and
initiation, since eligibility can change between those requests.

For an SSO source, configure the **Password pathway** at **Review and migrate**.
Enter the temporary non-prod username and password,
then choose **Test Login**. ATool obtains the source access token with this
account and uses your normal preprod session to submit movement. Config
preparation, smoke tests and other ATool work keep using your normal sessions;
no terminal sign-in is needed for the migration account.

**Config → Migrate** opens the same migration login controls before confirmation.
Both entry points share remembered logins and credentials entered during the
current ATool session. When the separate Password pathway is available, only the target
session is refreshed; the normal source SSO session remains available.

Select **Remember password login** to save it using the OCCS CLI's existing
encrypted credential mechanism. The login is stored separately in
`~/.occs-cli/atool-migration-logins.json`, keyed by the source environment,
using the CLI's existing credential key. It does not replace an SSO session in
`.occs-session.json`. Credentials are remembered after a successful login test
or migration source authentication. Leave Remember unchecked to keep an entered
password only until ATool closes. **Forget Saved Login** removes the remembered
Password credentials, including any saved native password credentials for that
environment, and clears their in-memory entry. You can replace the login by
entering new credentials and testing again. Passwords and tokens are excluded
from ATool settings, settings backups, activity logs and migration reports;
the migration report records the separate source username used.

The same password login is available from **Password Login…** in **Convert XML**
and **Convert and Map**, for the environment selected in the conversion dialog.
Remembered logins are reused automatically; SSO users without a configured
password login are prompted to enter one in ATool. The existing credential file
name is retained so saved migration logins continue to work. Oracle-hosted
conversion runs in a disposable private session, preserving normal SSO sessions
and retaining the CLI's Bill ID extraction, rerooting and output behavior.
Older encrypted CLI password logins are imported into this pathway automatically;
other CLI environment credentials do not override the selected Password login.
Conversion errors distinguish a failed password login from a converter request
rejected after successful authentication.
The private session is removed after success, failure or cancellation. Local
XSD conversion continues to work without a password login.

In **Data → Convert…**, use **Browse…** for a single XML file or
**Select Folder…** to convert XML files in a folder and its subfolders.
Folder conversion writes JSON alongside the source XML files and disables
Bill ID selection. **Convert and Map…** takes one XML file.

The CLI reports migration initiation rather than waiting for completion.
Verify successful completion in Comms before the guide runs the post-migration
comparison. If a Config is already in the target, a previous attempt had an
uncertain outcome, or migration was performed outside ATool, use **I Verified
Migration in Target…** at the migration step. Confirm each selected Config and
enter a verification note. The guide records the Configs, source/target aliases,
time, and previous attempt state, then continues to comparison testing without
submitting another migration. This option also supports an SSO source that
cannot use CLI migration. An empty eligible list does not prove completion;
verify the Config identity and successful migration in the target first. Failed previews in either environment block handoff. Inspect the
comparison report and explicitly accept visual differences, with an explanation
when review is required. Open `smoke-email.eml`, review it, and send it manually
to the SOP recipients shown in the guide. Email is never sent automatically.

Progress, Config IDs, operation receipts, reports, and snapshots of the suite and
its input files are saved together in a unique subfolder of **Migration records
folder**, selectable during guide setup. Set a default in **User Settings →
Smoke Tests → Migration Records Folder**; blank uses `migrations` in **Local
Package Folder**. The setup Browse button overrides that default for a new
migration, including all smoke outputs. Existing records stay in their original
locations when the default changes.

Use **New / Resume…** to reopen a saved migration. The list checks the selected,
configured, original default, and most recently used records folders. Use
**Open Saved Migration Record…** to select `migration.json` in another location. Both smoke runs use the saved
suite and inputs; changes to the original suite or input files do not change an
existing migration record. An interrupted migration with no completion receipt
requires an explicit outcome check before retrying. Fix rejected differences in
non-prod under a new Config and start a new migration record.

### Migration Reports And Operator Attribution

The guide writes **migration-report.md** beside **migration.json**, refreshing
it whenever progress is saved. **Open Migration Report** in the guide opens the
current Markdown report. It includes the operator, Configs, source/target,
package publish, pre/post test results and report links, manual completion
verification, comparison acceptance, handoff, action history, and snapshot
hashes. Incomplete and uncertain outcomes remain visible in the report.

**Current operator** is prefilled from **User Settings → Comms → User Name**,
falling back to the local login. Confirm or edit it when starting or resuming.
New actions record this name and the local login; verification, comparison
acceptance, and email handoff retain their user attribution. Resuming as another
operator preserves the original creator and earlier users. For older records,
use **Record Migration Operator…** to explicitly name the person who performed
the migration. Missing historical action users remain **Not recorded**.

The JSON-to-Markdown routine can also export an existing record without opening
ATool or changing the saved JSON:

```sh
python3 tools/migration_report.py /path/to/migration.json
python3 tools/migration_report.py /path/to/migration.json --output /path/to/report.md
```

The first command writes `migration-report.md` beside the JSON. The second writes
the specified file and adjusts evidence links relative to its location. Keep
the report with the JSON, suite/input snapshots, and smoke outputs when sharing
the complete evidence bundle.

### Package Access And Publishing

Use **Package → Copy To…** to copy the open package's AT JSON and document
associations to another package/version in the configured shared storage folder.
Choose **Target package**, then explicitly choose **Target version**, and confirm
replacement. Only that version is updated; other versions are left unchanged.
The selectors list versions already retrieved into shared storage. Document order and Always Trigger
settings are copied; the destination retains its package/version identity and
relationship IDs. Locked destinations (including your own locks) cannot receive
a copy. The operation saves pending source edits, updates the destination in
shared storage with the usual history and rollback protection, and keeps the
source open. The Copy To window advances from target selection to copy review,
then offers **Publish to Comms…** or **Done**. Publishing continues in the same
window through configuration selection, dry run, and review. Its temporary
publish lock is released when the operation completes, is cancelled, or fails.
Choose **Done** to leave the copy in shared storage for publishing later.

Comms and the shared package workspace are the authoritative package sources.
ATool may create local working copies for edit and test sessions, but these are
implementation storage rather than a normal package source.

The bottom-left status panel consolidates lock ownership, access, and change
state:

- `🔒 ✏️`: you hold the shared package lock and can edit it.
- `🔓 ✏️`: a local package is editable but has no shared lock.
- `🔓 👁`: a test/view session. You can preview, map, and test, but
  cannot save changes.
- `🟡`: unsaved AT changes.
- `⬆️`: unpublished package-association changes.
- `➡️`: the local edit copy differs from shared storage; update the shared
  package first.
- `☁️`: the shared package differs from its recorded Comms baseline; publish it
  to Comms.
- `➡️☁️`: update shared storage, then publish to Comms.

The mode tooltip describes only the indicators currently shown.
Before closing, releasing a lock, quitting, or switching packages, ATool warns
when the active edit copy differs from shared storage. This includes direct file
edits that ATool did not make itself.

## Undo And Redo

`Edit -> Undo` (`Cmd+Z` on macOS; `Ctrl+Z` elsewhere) and `Redo`
(`Shift+Cmd+Z` / `Ctrl+Shift+Z`) provide one-step, instant undo for field edits,
field additions, and field removals. Undo operates only on the affected Fields
list; it does not reload the package from disk.

Use `Package -> Publish Package to Comms...` only from a shared `edit` session.
Publishing pushes that edited package to Comms and retains the edit lock. It is
an action, not a separate package mode.

Rare recovery and maintenance actions remain available under `Package ->
Advanced`: `Open Local Package...`, `Open Raw AT...`, and `Clean Local
Packages...`.

## Config Objects

In `Config -> List`, check **Include closed configurations** to refresh the list
with closed configurations. The checkbox starts unchecked. Select an open or
closed configuration and click **View Objects** for a read-only preflight scan in
that list's Comms environment. Search the attached
objects, registry changes (including standalone fonts and styles), and
package/document/layout dependencies with their owning configurations.
Large scans can take several minutes; cancel the operation or close the viewer
to stop it. **Refresh** runs a new scan. Viewing objects is also available for
locked configurations.

This requires OCCS CLI preflight support for `--session` and `--json`. Viewing
closed configurations also requires `--include-closed` support in the CLI's
`list-configs` and `preflight` commands.

## Config Locks And Lockouts

ATool can protect configurations from being closed or migrated. This protection
is enforced by ATool only; OCCS CLI and Comms do not interpret it.

- Use `Config -> Lock` to lock the active configuration. The same command
  unlocks it after confirmation.
- In `Config -> List`, the Lock column shows a 🔒 for locked configurations;
  select one and use **Lock Configuration** or **Unlock Configuration** to
  change its state.
- Use `Config -> Lockouts...` to add or remove time-based lockout windows.
  A window has a calendar-selected date, 24-hour start time, IANA timezone,
  and duration. The dialog shows calculated start and end times in the local
  timezone; expired windows are grey.

During an active window, ATool blocks every Config close and migration. A
configuration lock blocks close and migration for that named configuration.
Before either operation runs, ATool rereads the shared lock record so another
user's synchronized change is respected.

The record is `config-lockouts.json` in the configured Shared Package Folder.
It contains internal OCCS identifiers for matching only; ATool displays Config
names in the UI. Shared-folder sync safeguards apply when creating, changing,
or removing a lock or lockout.

## What ATool Persists

ATool stores app/user metadata under:

- `~/.atool/`

Per-package metadata is saved as:

- `~/.atool/.<package_slug>.meta.json`

Example:

- `~/.atool/.clp_bills.meta.json`

Important keys:

- `clause_library`: shared reusable clauses for that package
- field true-path cache and other package metadata

## Clause Manager

Open from:

- `Window -> Show Clause Manager`
- Or click the `...` button beside a Document/Layout condition

### Composer Syntax

- `+` or `AND` = logical AND
- `OR`, `||`, or `|` = logical OR
- `(...)` = grouping
- `RAW{...}` = raw condition fragment
- `CLAUSE{clause name}` = explicit reference to clause names containing spaces/special chars

### Embedded Clauses

A clause expression can reference other clauses:

```json
{
  "name": "master_clause",
  "expression": "CLAUSE{sub clause 1} && CLAUSE{sub-clause-2}"
}
```

ATool resolves these recursively when composing/applying conditions.

Cycle detection is enabled (for example `A -> B -> A` is rejected).

## Condition Editing Behavior

- Clause Manager auto-loads the selected target condition.
- It attempts to auto-compose raw logic back into known clause names.
- Unmatched parts are kept as `RAW{...}` fragments.
- Applying composed output writes valid raw OCCS condition (`$[?(...)]`) to the selected target.

### Updating Triggers From a Clause

- Edit the clause expression, then click `Update Triggers`.
- ATool saves the clause and scans Document, Layout, and Content triggers for the old clause expansion.
- Review the current and proposed conditions in the results. Use the type filter to narrow the list and `Select Owner` to open the selected trigger's owner.
- Use `Apply Current` or `Skip` to review each proposal.
- Use `Apply All` to apply every pending exact, embedded, and dependent-clause proposal.
- Bulk apply skips triggers whose conditions changed or whose owners were removed after the preview.

## Best Practices for Clause Management

1. Keep clauses atomic where possible.
2. Use consistent naming.
   - Suggested pattern: `<subject>_<verb>_<suffix>`
   - Examples:
     - `billInfo_has`
     - `STAFF_isNot`
     - `Tariff_E-PLT_is`
3. Use `is` / `isNot` pairs for complements.
4. Use embedded clauses (`CLAUSE{...}`) for readable master logic.
5. Avoid very broad `$..` deep-search paths unless intentional.
6. Keep complex one-offs in `RAW{...}` only when reuse is unlikely.
7. Validate mapped behavior using `Data -> Map...` with representative data files.

## Mutual Exclusion Guidance

OCCS does not enforce mutual exclusivity automatically. If only one document should trigger, define explicit precedence/exclusion rules in conditions, for example:

- `Scenario_B = base_B && !Scenario_A`

In ATool terms, that means composing lower-priority document conditions with explicit `isNot`/negated gate clauses referencing higher-priority logic.

## Sharing Clause Libraries Across Users

ATool stores reusable clauses in package metadata (`clause_library`). Teams can share this safely.

### Recommended Team Model

1. Nominate one package metadata file as source of truth (per package).
2. Share only the `clause_library` section (or the full package meta if coordinated).
3. Version-control exported metadata in a team repo.
4. Review clause-name and logic changes via pull request.

### Simple Share Procedure

1. User A updates clauses in ATool and saves.
2. User A sends:
   - `~/.atool/.<package_slug>.meta.json`
3. User B backs up existing file.
4. User B replaces file and reopens AT in ATool.

### Safer Merge Procedure (Preferred)

Instead of replacing the full metadata file, merge only:

- `clause_library`
- `clause_library_updated_at` (optional)

This avoids overwriting local cache/preferences from other users.

## Save / Backup Behavior

On save, ATool:

1. Writes a timestamped backup file.
2. Overwrites the active AT file.
3. Updates package metadata in `~/.atool/`.
4. Shows a temporary status-bar message (no save success popup).

## Troubleshooting

### Invalid JSON on Open

- ATool attempts auto-correction for common trailing comma issues.
- Corrected file is saved with timestamped `_corrected_...` name.
- Open the corrected file and continue.

### Composer Token Errors

- If clause names include spaces/special chars, use `CLAUSE{exact name}`.
- For ad hoc fragments, use `RAW{...}`.

### Mapping Appears Slow

- Mapping runs in the background.
- Check status bar (`Mapping: Running/Idle`).
- Optional debug logging can be enabled in user settings.
- User Settings can route XML conversion through a selected local XSD instead of the OCCS XML conversion API. Enable **Use local XSD for XML conversion** and choose the XSD file; the setting is used by both Convert XML and Convert and Map.

## Identify and Rename Input Files

Choose **Data → Identify Files…** with or without an open package. Select JSON
and XML files together, or select a folder to include its immediate JSON and XML
files. **Convert XML…** converts the selected XML files using the configured
local XSD or Comms session. The generated files go into new **Converted JSON**
folders beside their sources, retain the XML files' modification dates, and
join the selection for **Scan / Preview**.

Open **Package Profiles… → Add Profile…** to configure identification. Each profile has its own name, package,
downloaded AT, recognition condition, and tariff/language/date identifiers. New
profiles start blank rather than assuming a bill or statement structure. Several
profiles can use the same package if their recognition conditions distinguish
their input files. Every input is checked against every configured profile; zero
or multiple matches are flagged and cannot be renamed. Existing profiles remain
available and can be changed with **Edit Profile…**.

Use **Browse / Locate AT…** to select a downloaded AT
(Assembly Template) JSON containing its clause library. The file picker starts in
**Comms Cache Folder** from User Settings when configured; otherwise it starts
beside the profile's selected AT, or in ATool's local package folder. Identification
uses that AT's positive `Scn_*` clauses and their dependencies, never the open
package or its unsaved edits. Selecting an AT fills in its package name; the
profile name can be different. The form also supports fixed tariff/scenario
labels, a scenario clause prefix, multiple-tariff policy, and optional E-FIT data
handling. A profile with a fixed scenario does not require an AT.
**Naming Rules…** edits the full profile, including scenario/language aliases.
Profiles are remembered in local Qt settings.

Click **Scan / Preview** to see detected packages, tariffs, scenarios, languages,
and proposed names. Select a row to inspect matching clauses, notes, rule-source
hash and date source. Names follow `<Tariff>_<Scenario(s)>_<Language>_DDMMYY.json`.
Repeated tariffs are collapsed; E-FIT data is included as a scenario even when the
stricter FIT clause does not match. Multiple base tariffs and unmatched scenarios
require review and start unchecked. Double-click a proposed filename to edit it,
then check reviewed rows to include them. Ambiguous package matches and evaluation
errors require profile/data corrections and another scan.

Dates default to file modification time in the computer's local timezone. A
configured generation timestamp uses its recorded date and time. Collisions gain
`_HHMMSS`, then a short content hash if needed. Identical bytes can be reduced to
one active file by moving extra copies into hidden `.atool-identify-*` backup
folders; disable that option to keep every copy. **Save Preview…** exports the
complete identification evidence before changes.

**Apply Selected Renames** confirms the selected operations, rechecks source
contents and modification times, and refuses existing or repeated destinations.
The operation preserves contents and modification times and writes a recovery
manifest with original/destination paths. Duplicates remain in the backup folders;
failed runs attempt to roll back completed moves and record any recovery errors.
No Comms login or server changes are required.

## Inspect a Cached Layout Resolution

With a package open, a data file mapped, and a document selected, choose
`Data -> Resolve...`. The dialog uses the configured Comms Cache Directory from
User Settings, or you can browse to another cache. Choose an effective date,
set `PackagePageNum` and `GRIDPAGENUMBER` (both default to `1`), and pick one of
the cached document's root layouts. Click **Resolve** to see the selected and
suppressed content and mapped field values. **Save...** exports the text trace
or JSON evidence.

Each click of **Resolve** captures the current open Assembly Template and mapped
data, including unsaved field and document condition edits made while the dialog
is open. The resolver combines that snapshot with active document and content
versions from the cache for the effective date. Edits made during a run take
effect on the next click of **Resolve**. It does not change Comms or the mapped data.

The same resolver can be run without the UI for automation:

```bash
python3 tools/resolve_layout.py \
  --cache /path/to/comms-cache \
  --package CLP_bills \
  --document BULK_BILL \
  --layout 'header: address' \
  --data /path/to/bill.json \
  --effective-date 2026-09-25
```

`PackagePageNum` and `GRIDPAGENUMBER` default to `1`. Override them with
`--system-field PackagePageNum=2` and `--system-field GRIDPAGENUMBER=2`. Use
`--format json` for a structured evidence tree, and
`--output /path/to/report.txt` to save the result. If the cache has multiple
Assembly Template versions, select one with `--at-version`.

This pass supports direct data fields, `concat` and `length` field paths,
conditional text/content includes, package-wide Assembly Template conditions
for non-always layout/content relationships, iterator paths and their row fields,
`empty false`/`not empty` conditions, and Comms' one-based `substring` transform.
It marks unsupported transforms, unknown fields, unresolved iterator markers,
and cached relationships with missing or conflicting Assembly Template
conditions in the report. The text is a content facsimile; page layout, fonts,
and barcode drawing still require a Comms render.
## JSONPath preflight

ATool supports `[0:]` (all array elements from index zero to the end) in field,
iterator, and condition paths, including local mapping and Data Manager searches.
`[*]` remains valid. Both selectors return every array element, but `[*]` also
selects object property values; `[0:]` returns no matches for objects. Field paths
using either selector retain the existing `concat` or `length` requirement.

The Activity panel records advisory selector warnings. A red exclamation mark
beside the status icons indicates current validation issues; click it to open
Activity. Messages identify the manager and named document, layout, content,
iterator, or field, followed by the authored expression and the affected path
segment (for example, `premList[*]`). Findings for the same expression are
grouped together. Unnamed or duplicate items include their position under the
named parent so they can still be located.
With a mapped data file, ATool inspects each selector's target: it recommends `[0:]` for arrays
to avoid the intermittent preview omissions reported by Product, recommends
keeping `[*]` for objects, and flags mixed or unresolved targets for review.
The guidance also covers paths in iterator row scope. Recommendations apply
only to the mapped sample; other input files may have different structures.
Without mapped data, the warning explains the distinction without assuming a
target type. ATool never automatically replaces selectors or blocks an edit
because of this advice.

To silence the `[0:]` versus `[*]` recommendations, open **User Settings →
Advanced** and uncheck **Recommend [0:] versus [*] in JSONPaths**. This takes
effect immediately for Activity, Data Manager searches, and JSONPath audit
reports, and clears the indicator when no other issues remain. Existing Activity
history is retained. JSONPath syntax checks and the separate `length()` checks
are unaffected, and both selectors remain supported. Recommendations are on by
default.

Bare JSONPath clauses require at least one matching value by default, as if
`empty false` were appended. For example,
`@.accountChars[?(@.acctCharacteristicType == 'CM-RSEXP' && @.acctCharacteristicValue == 'Y')]`
fails when there is no matching account characteristic.

**User Settings → Advanced → Treat bare path clauses as empty false** is on by
default, including when upgrading settings that do not yet contain this option.
It applies to local document, layout, content, clause, Favorites, Data Manager
condition, and Resolve evaluations. Turn it off to restore the previous existence
rules, where an empty result from a bare filtered or wildcard path can pass.
Saving the setting refreshes the current mapping and Match Details. Explicit
comparisons and `empty true` / `empty false` checks retain their existing behavior.
The option does not rewrite package conditions or change output generated by Comms.

> **Helpful hint — Checking for missing values in Comms**
>
> This condition checks whether `billDate` is empty.
>
> ```text
> @.billPrint.billDetails.cmElements.suppressedBillsInfo.billInfo.billDate empty true
> ```
>
> If `suppressedBillsInfo` is missing, Comms cannot reach `billDate`, so the
> `empty true` check fails.
>
> To make the condition pass when the path is missing, negate the
> `empty false` check.
>
> ```text
> !(@.billPrint.billDetails.cmElements.suppressedBillsInfo.billInfo.billDate empty false)
> ```
>
> When the parent is missing, the inner `empty false` check returns `false`.
> The outer `!` flips that result to `true`, so the condition passes.

The **User Settings → Comms → Check length() JSONPaths (experimental)** option
is **off by default** while PD's restriction is being clarified. When enabled,
saving an AT, updating a shared package, and publishing to Comms check for
`length()` used with relative paths (`@.items`, `items`) or recursive searches
(`$..items`, `$.root..items`). Both `path.length()` and `$.length(path)` forms
are checked in field/iteration Paths, Conditions, and saved clause expressions.
Use an explicit absolute path without recursive descent, and verify that it
counts the intended nodes. Normal `@` predicates within an absolute path's
filter remain allowed, for example `$.items[?(@.active == true)].length()`.

In installed releases, use **Package → Audit JSONPaths…** to review the open
template, including unsaved edits and the current clause library. The report
shows owner names, JSON locations, and expressions, with Copy Report and Save
Report controls. It also includes data-aware selector recommendations for paths,
conditions, and saved clauses. This manual audit works even with automatic preflight off and
in read-only package sessions. Findings are review candidates while PD's
restriction is being clarified.

From a source checkout, you can also audit files without opening them:

```sh
python3 tools/audit_jsonpath_length.py /path/to/assembly-template.json --output /tmp/length-audit.json
```

The audit also accepts multiple files, bundle directories, or bundle manifests.
This explicit command always runs the audit, independently of User Settings.
It reports each affected expression with its JSON location and owner names.
Exit status is 0 for a clean audit, 1 for findings, and 2 for unreadable inputs.
