# Installation

These notes assume an Ubuntu/Debian-style server and an install path of:

```bash
/opt/ldap_admin_flask
```

Adjust paths and service user/group for your site.

## 1. Install system packages

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip git
```

## 2. Clone the repository

Choose a dedicated non-root account to own the checkout and run Gunicorn.
The following example uses an existing account named `ldapadmin`; substitute
your own application account (for example, `lorien` at Lorien).

```bash
sudo install -d -m 750 -o ldapadmin -g ldapadmin /opt/ldap_admin_flask
sudo -u ldapadmin git clone https://github.com/ChrisMcGowanAu/ldap_admin_flask.git /opt/ldap_admin_flask
sudo -u ldapadmin -H bash
cd /opt/ldap_admin_flask
```

For an existing installation, use the existing checkout and its owner instead
of cloning again. Stop the service during dependency upgrades to avoid changing
packages while the running application is using them.

## 3. Create local configuration

`config.py` is not tracked by git because it contains site-specific settings
and secrets. As the application service account, run the interactive wizard:

```bash
python3 tools/configure.py
```

It requires Python 3.10 or newer, but no installed application dependencies.
The wizard asks for the LDAP server and DNs, bind credentials, administrators,
class/group and home-directory policy, and provisioning exports. Password entry
is hidden; a Flask secret is generated and TEST MODE remains enabled. The
wizard shows a sanity-check report and asks before saving. It creates only a
new owner-owned configuration file with mode 600; it never replaces an
existing file or creates LDAP accounts/other files.

For existing installations or custom Python configurations, use:

```bash
python3 tools/configure.py --check
```

To try the wizard without changing the live configuration, specify a separate
destination outside the checkout, e.g.:

```bash
python3 tools/configure.py --config "$HOME/ldap-admin-trial.py"
python3 tools/configure.py --check --config "$HOME/ldap-admin-trial.py"
```

Do not use real credentials in a disposable trial unless needed, and protect
or discard the trial file safely. For manual installation the examples remain
available: only if no `config.py` exists, copy `config_example.py` (or
`config_school.py`) with mode 600 and edit it before running the checker.

The configuration is trusted executable Python; run the checker only on a
configuration that you own and trust. The terminal wizard supports Linux
(including WSL on a Linux filesystem) and SSH from Windows PowerShell.
Native Windows file ACLs are not supported. The actual application and
filesystem operations target a Unix/Linux server.

Check permissions as the owner:

```bash
stat -c '%U %G %a %n' config.py
chmod 600 config.py
```

Gunicorn's systemd `User=` must match the configuration owner. Remove any old
`__pycache__/config.*.pyc` files if older installations created bytecode
before the file was protected. Keep external configuration backups equally
restricted.

## 4. Install dependencies

Run the installer from the checkout as the application account:

```bash
./install.sh
```

The installer runs the same static configuration checker (with
`--fix-permissions`) before installing dependencies. It stops for missing,
linked, non-owner-owned, invalid or placeholder-secret configuration files
and for failed setting checks. Warnings identify items to review before LIVE
use, such as export directories not yet created. It protects the file with
mode 600 before reading it, then installs the pinned runtime dependencies and
runs smoke import checks. It does not clone, replace the checkout, copy
configuration elsewhere, or start/restart Gunicorn or systemd.

For development or testing installations, additionally install the QA tools
pinned in `requirements-dev.txt` and run all checks:

```bash
./install.sh --dev
```

## 5. Review installation checks

The installer runs `pip check` and the module import checks; `--dev` also
runs `tools/qa.sh`. These do not establish that your LDAP credentials or
network connection work. To optionally test the service bind and user/group
base-DN reads (no LDAP modifications), use:

```bash
venv/bin/python tools/configure.py --check --test-ldap
```

The network check verifies LDAPS certificates. For a deliberately unencrypted
LDAP connection on a trusted private network, the explicit
`--allow-plaintext-ldap` option is required. Ordinary static checks and the
installer are offline. Check the application in TEST MODE before LIVE use.

## 6. Run manually for a first test

```bash
venv/bin/gunicorn --bind 127.0.0.1:5000 app:app
```

For temporary direct LAN testing only:

```bash
venv/bin/gunicorn --bind 0.0.0.0:5000 app:app
```

Then open:

```text
http://server-name-or-ip:5000/
```

## 7. Install the systemd service

Create the destination directory if needed:

```bash
sudo mkdir -p /etc/systemd/system
```

Copy the example service:

```bash
sudo cp systemd/ldap-admin.service.example /etc/systemd/system/ldap-admin.service
```

Edit paths and set User and Group to the chosen application account. The service user must own config.py (mode 600). Do not change it to root just to bypass permissions:

```bash
sudo nano /etc/systemd/system/ldap-admin.service
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now ldap-admin.service
sudo systemctl status ldap-admin.service --no-pager
```

View logs:

```bash
sudo journalctl -u ldap-admin.service -f
```

## 8. Reverse proxy notes

For production, consider placing nginx or Apache in front of Gunicorn and leaving Gunicorn bound to:

```text
127.0.0.1:5000
```

Use HTTPS if the tool is accessed across a network.

## 9. Safety notes

Before using LIVE mode:

- Confirm `TEST_MODE` behaviour.
- Confirm `ADMIN_UID_ALLOWLIST`.
- Confirm your LDAP bind account has only the permissions it needs.
- Confirm each `EXPORT_*_ENABLED` flag matches your provisioning needs.
- Create `EXPORT_BASE_DIR` with mode 700 and ownership matching the Gunicorn service account (see README). CSVs are mode 600 and Zimbra scripts mode 700.
- Existing configs retain legacy paths; check the README upgrade notes before moving or enabling exports.

## 10. Troubleshooting

If the app fails with `Missing config.py`, create one from an example:

```bash
install -m 600 config_example.py config.py
vim config.py
```

If systemd starts but the web page does not load:

```bash
sudo systemctl status ldap-admin.service --no-pager
sudo journalctl -u ldap-admin.service -n 100 --no-pager
```
