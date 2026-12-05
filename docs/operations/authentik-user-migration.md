# authentik user migration

<p class="lead">How the users and groups of the legacy authentik were copied
into the cluster's authentik on 2026-12-05, and how to do it again.</p>

| | Legacy authentik | New authentik |
|---|---|---|
| URL | `auth.pcenicni.ca` | `auth.lab.pcenicni.dev` |
| Version | 2026.8 | 2026.11.0 |
| Runs on | Docker Compose on `auth1` (`192.168.50.190`, VLAN 50) | Kubernetes, `authentik` namespace |
| Containers / pods | `authentik-server-1`, `authentik-worker-1`, `authentik-postgresql-1`, LDAP outposts | `deploy/authentik-server`, `deploy/authentik-worker` |

The legacy authentik still runs, but nothing should use it: since
2026-12-05 Jellyfin signs in through this authentik's LDAP outpost. Its
LDAPS port forward is still open (see [Networking: Known issues](../reference/networking.md#known-issues-unifi-scan-2026-12-05)).

## Result

| | Count | Notes |
|---|---|---|
| Users in the legacy export | 59 | All `internal`, all with `pbkdf2_sha256` password hashes, none with TOTP |
| Users imported | 51 | With their password hashes: they sign in with the same password |
| Skipped by choice | 3 | `akadmin` (the new authentik has its own), a test account, and one disabled account |
| Dropped as duplicate email | 5 | For each shared email, only the account with the most recent login was kept |
| Groups in the legacy export | 27 | |
| Groups created | 23 | With their parent groups (for example, *Gamers* is under the three `AMP__` groups) |
| Groups that already existed | 4 | `authentik Admins`, `authentik Read-only`, `authentik Agent-Users`, `Grafana Admins`. Only the memberships were added |
| New superusers | 1, later removed | `ldapservice` (the legacy LDAP bind account) came in through `authentik Admins`. It was removed from that group the same day |

Not copied:

- **Passkeys (WebAuthn).** A passkey is tied to the domain it was
  registered on (`auth.pcenicni.ca`). Users register passkeys again on
  `auth.lab.pcenicni.dev`.
- **Links to external login sources**, sessions, tokens, consent, and
  event history.
- **Applications, providers, flows and policies.** The new authentik
  defines these in its own blueprint (`argocd/dev/values/authentik-values.yaml`).
- **Changes after 2026-12-05.** Users created or changed on the legacy
  authentik later are not in the new one. To copy them, do the
  [procedure](#procedure) again: it skips usernames that already exist.

## Procedure

The scripts are in
[`scripts/authentik/`](https://github.com/nikpcenicni/Nikflix/tree/main/scripts/authentik):

- `legacy_export.py` runs inside the legacy authentik (`ak shell`) and
  prints one `AKEXPORT:<json>` line. It only reads.
- `build_import.py` turns an export into an `ak shell` program for the new
  authentik, with a dry-run mode.

!!! warning "The export holds password hashes"
    Keep the export and the generated import script in files that only
    you can read (`umask 077`). Delete them when you finish. Do not put
    them in the repository.

### 1. Export from the legacy authentik

The `auth` user on `auth1` needs `sudo` for Docker. Use **one** SSH
connection for the whole export (see [Problems](#problems-and-how-to-avoid-them)):

```sh
umask 077
SOCK=~/.ssh/ak-cm.sock                     # keep the path short (macOS limit)
ssh -o ControlMaster=yes -o ControlPath=$SOCK -o ControlPersist=300 -fN auth@192.168.50.190
R="ssh -o ControlPath=$SOCK auth@192.168.50.190"

$R 'umask 077; cat > /tmp/ak-export.py' < scripts/authentik/legacy_export.py
read -rs -p "sudo password for auth: " PASS; echo
printf '%s\n' "$PASS" | $R 'read -r P; echo "$P" | sudo -S -p "" -v \
  && sudo -n docker exec -i authentik-worker-1 ak shell < /tmp/ak-export.py 2>/dev/null \
  | sed -n "s/^AKEXPORT://p"; rm -f /tmp/ak-export.py' > ak-export.json
unset PASS
ssh -o ControlPath=$SOCK -O exit auth@192.168.50.190
```

The remote shell reads the password from the first input line and gives
it only to `sudo -S -v`, which unlocks `sudo`. Then `sudo -n` runs Docker
without asking again, and the script comes from the file. Over a
non-interactive SSH command, `sudo` has no terminal to ask on, so a plain
`sudo -v` fails.

Check the export before you go on:

```sh
python3 -c 'import json; d = json.load(open("ak-export.json")); print(len(d["users"]), "users,", len(d["groups"]), "groups")'
```

### 2. Dry run on the new authentik

```sh
python3 scripts/authentik/build_import.py ak-export.json --dry-run \
  --skip akadmin --skip <test-user> --skip <disabled-user> > import-dry.py
kubectl -n authentik exec -i deploy/authentik-worker -- ak shell < import-dry.py | sed -n 's/^IMP: //p'
```

The dry run reports the users that it skips, the duplicates it drops, the
groups it creates, and the users that become superusers. It changes
nothing.

### 3. Import

Build the script again without `--dry-run`, then run it the same way. The
import runs in one database transaction: if one step fails, nothing is
saved.

```sh
python3 scripts/authentik/build_import.py ak-export.json \
  --skip akadmin --skip <test-user> --skip <disabled-user> > import.py
kubectl -n authentik exec -i deploy/authentik-worker -- ak shell < import.py | sed -n 's/^IMP: //p'
```

### 4. Check and clean up

```sh
kubectl -n authentik exec deploy/authentik-worker -- ak shell -c "
from authentik.core.models import User
from authentik.stages.password.models import PasswordDevice
us = User.objects.filter(type__in=['internal', 'external']).exclude(username__in=['akadmin', 'AnonymousUser'])
print(us.count(), 'users,', PasswordDevice.objects.filter(user__in=us).count(), 'with a password,',
      [u.username for u in us if u.is_superuser], 'superusers')"
rm -f ak-export.json import-dry.py import.py
```

Then sign in on `auth.lab.pcenicni.dev` once with an imported account, to
make sure that its old password works.

## How passwords are stored

In authentik **2026.11**, a password is not a field on the user. It is a
`PasswordDevice` (`authentik.stages.password.models`), one for each user:

- `user.password` is a read-only property that reads the device.
  Assigning it fails with `property 'password' of 'User' object has no setter`.
- `user.set_password()` raises `NotImplementedError`.
- `PasswordDevice.set_password(user, raw)` hashes a plain-text password.
- `PasswordDevice._store(user, hash)` stores an existing hash. The import
  uses this, then sets `password_change_date` to the legacy value.

The legacy authentik (2026.8) still kept the hash on the user. Both use
Django's `pbkdf2_sha256`, so a hash copied from one works in the other.

## Problems and how to avoid them

| What happened | Cause | Avoid it |
|---|---|---|
| The first export was empty | `echo "$P" \| sudo -S docker exec -i … < script`: the `< script` redirect replaced the pipe, so `sudo` read the script lines as passwords | Unlock `sudo` first (`sudo -v`), then run `sudo -n` with the script on standard input |
| SSH to `auth1` timed out for some minutes. Other ports and hosts still worked | UniFi IPS blocked SSH from the workstation (VLAN 20) to `auth1` (VLAN 50) after about eight quick connections | Use one SSH connection (`ControlMaster`). If it happens, unblock or allow the flow in UniFi Threat Management |
| "Permission denied" with the correct password | `sshpass` sent the wrong text when the script was also piped into `ssh` | Log in once with nothing on standard input, then send data over the `ControlMaster` connection |
| The first import stopped with an `AttributeError` | Passwords moved to `PasswordDevice` in 2026.11 (see above) | Use `PasswordDevice._store`. The transaction rolled the failed run back, so nothing was half-imported |

`auth1` has no fail2ban, CrowdSec or UFW, and `faillock` showed no
lockouts. The SSH log on `auth1` (`journalctl -u ssh`) shows each attempt.

## After the migration

- Done 2026-12-05: `ldapservice` is no longer in `authentik Admins`; the
  copied groups are under a `Legacy` parent group (empty, duplicate and
  typo groups deleted); every application now has access bindings. See
  [Who may sign in to what](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#who-may-sign-in-to-what-application-access).
- Done 2026-12-05: Jellyfin signs in through the
  [Jellyfin LDAP outpost](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#jellyfin-ldap-outpost-for-jellyfins-ldap-plugin)
  on this authentik. After one to two weeks without problems, retire the
  legacy authentik and remove its LDAPS port forward.
- Tell users that passkeys must be registered again.
