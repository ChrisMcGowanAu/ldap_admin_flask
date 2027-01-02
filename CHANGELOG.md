# Changelog

## v0.9.1 (planned)

- Optional Microsoft 365 / Teams provisioning CSV pairs by staff and graduation-year class.
- Match the full 16-column user import template and separate `upn,newpassword` CSV.
- Protect exports with mode 700 directory and mode 600 files, preserve UTF-8 BOM and blank-field spaces, split at 249 users, and skip TEST MODE and failed LDAP creates.
- Add regression tests for CSV formatting, separation, permissions, rollover and creation integration.
- Consolidate provisioning configuration under `EXPORT_BASE_DIR`, explicit
  enable flags, derived paths and shared domains. Preserve old paths and
  enablement rules unless new settings are explicitly configured.
- Use shared file-locking, owner-only writes and account classification
  across all three exporters; preserve filenames and data formats.
- Report export failures separately from successful LDAP creation.
  Legacy service-owned output files are tightened before appending; existing
  directories are not changed or moved. A missing legacy Zimbra domain no
  longer falls back to a Lorien-specific domain.
- Derive LDAP DNs and school home-directory paths from base settings in the
  examples; retain existing configuration values.
- Add a standard-library terminal configuration wizard and reusable offline
  sanity checker, secret generation/hidden bind-password entry, atomic
  non-overwriting mode-600 creation, protected-file validation, and an
  opt-in read-only LDAP bind/base-DN test. The installer shares the checker.
- Fix UID-based user DN templates to use the final allocated username, and
  escape LDAP relative DN values during creation.

## v0.9.0 (planned)

Group membership browsing, student password usability, and safer installation and QA.

### Group management and reporting

- Correct group creation to check exact group names and GIDs. GID 27 no longer matches 2027. Failed uniqueness searches prevent creation, including in TEST MODE.
- Escape LDAP search filters and group distinguished names when creating groups.
- Rename **Manage User Groups** to **Group Membership** and **Users by Primary Group** to **Users in a Group**.
- Search for a group by exact name or numeric GID, with input suggestions.
- Choose **Primary** (default), **Secondary** or **Both**. Secondary means an explicit memberUid membership where the user's primary GID differs. Both includes each matching user once.
- Report unresolved memberUid entries and failed LDAP searches; preserve primary-only searches for GIDs without a group object.
- Export selected group members and membership types to Excel, with a selection summary and unresolved entries where applicable. The existing whole-directory export remains available.
- Add missing Create Group and Delete Group(s) dashboard tiles and align dashboard/menu labels.

### Password generation

- Replace the old default adjective+noun generator with passphrases from a curated 1,114-word list, using cryptographically secure random choices.
- Default to three short words, three digits and a fixed trailing question mark, e.g. `River-fox-leaf-482?`. The default provides approximately 40 bits of generation entropy; four words provide about 50 bits.
- Retain configurable word and digit counts and the legacy format for compatibility.
- Generate stronger adult passwords for staff bulk imports when no password is supplied. Existing passwords and explicitly supplied passwords are unaffected.

### Installation and security

- Require an existing, owner-owned, regular configuration file before installing dependencies. Reject unchanged examples and invalid Python syntax.
- Enforce mode 600 on config.py and document the requirement that the Gunicorn service account owns it.
- Install in place, without moving the checkout, copying credentials elsewhere or automatically starting the service.
- Use locked runtime requirements and optional pinned development tools (`./install.sh --dev`).
- Apply a restrictive umask in the installer and example systemd service; suppress configuration bytecode generation in those contexts.
- Update installation and configuration instructions.
- Runtime dependency updates since 0.8 include pyasn1 0.6.5 and Werkzeug 3.1.9.

### Quality assurance

- Separate explicit source formatting (`tools/format.sh`) from read-only QA checks (`tools/qa.sh`).
- Exclude virtual environments and local configuration from formatting and linting.
- Establish an explicit Ruff policy, improve exception logging and correct timezone handling.
- Pin direct QA tools in requirements-dev.txt and run the same QA script in GitHub Actions on branch pushes and pull requests to main.
- Add regression tests for password generation, group creation, membership lookup and export, dashboard coverage, and installer configuration checks.

### Upgrade notes

- Preserve and back up the existing config.py securely. Do not overwrite it with an example. Check older copies of the configuration, including /opt/config.py and configuration bytecode, for exposed credentials.
- Confirm that the configuration owner matches the account running Gunicorn before applying mode 600.
- Existing KID_PASSWORD_WORDS and KID_PASSWORD_DIGITS settings override the new defaults; use passphrase, 3 words and 3 digits for the new recommended student format.
- Stop the service during runtime dependency upgrades and restart it manually after checking the installation. See [INSTALL.md](INSTALL.md).
- Start in TEST MODE and verify behavior against your LDAP directory before LIVE use.

### Known limitations

- The application-level GID uniqueness check is not an atomic server-side uniqueness constraint; concurrent writers can still race.
- The fixed question mark is a shell wildcard: quote generated passwords when passing them to shell commands. It satisfies the symbol category but adds no entropy.
- ldap3 2.9.1 emits pyasn1 deprecation warnings during tests.
- Development tool versions are pinned, but transitive QA dependencies are not fully locked.
- The installer and regression tests do not verify live LDAP credentials or downstream password-policy acceptance.

## 0.8 (2026-06-17)

Home directory creation fix and tools directory additions. See the GitHub release history for older releases.
