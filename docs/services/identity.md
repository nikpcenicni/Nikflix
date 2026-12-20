# Identity (authentik)

<p class="lead">authentik is the one Nikflix account: single sign-on for the
lab apps, the public services, and Jellyfin. This page is for admins: the
blueprint, who may sign in to what, Kubernetes sign-in, Jellyfin LDAP, and
the admin account.</p>

| | |
|---|---|
| Addresses | `https://auth.nikflix.ca` (public, users), `https://auth.lab.pcenicni.dev` (LAN, lab apps and the admin interface) |
| Application | `argocd/dev/apps/authentik.yaml`, values and blueprints in `argocd/dev/values/authentik-values.yaml` |
| Outposts | Media stack forward-auth (`authentik-outpost`), Jellyfin LDAP. See [Sign-in: authentik forward-auth](media-stack-deployment.md#sign-in-authentik-forward-auth) and [Jellyfin LDAP](#jellyfin-ldap) |
| Branding | `authentik-branding` ConfigMap (`argocd/dev/manifests/authentik-branding/`) |
| User guides | Help Desk articles *Signing in to your account*, *Signing in with a passkey* and *Changing or resetting your password* |

## Blueprint and groups

`authentik-blueprints` (in `argocd/dev/values/authentik-values.yaml`) declaratively
creates, for each of Grafana, ArgoCD, and Headlamp: an OAuth2/OIDC provider
and application in authentik, plus one or more RBAC groups. Group
*membership* is not managed by GitOps - after authentik first syncs, assign
real users to the `Grafana Admins`/`Editors`/`Viewers`, `ArgoCD
Admins`/`Viewers`, and `Headlamp Admins` groups by hand in the authentik UI.
The bootstrap `akadmin` superuser is seeded into each app's admin group
automatically, so it has working admin access to every app from the start.

## Login page

The default brand uses `nikflix-authentication-flow` (blueprint
`login-flow.yaml` in `argocd/dev/values/authentik-values.yaml`): username (or
email) and password on **one page**, so password managers fill both at
once. Then the usual MFA check (if the user has a device) and login. It
reuses authentik's default password, MFA and login stages. authentik's
own two-page `default-authentication-flow` is left untouched as a
fallback: `https://auth.lab.pcenicni.dev/if/flow/default-authentication-flow/`.
To go back, set the brand's authentication flow to it (*System → Brands*)
and remove the brand entry from `login-flow.yaml`.

### Passkey sign-in

Since 2026-12-20, a user with a passkey can sign in with only the
passkey: no username, no password, no MFA step. Password sign-in stays
available. The user steps are in the Help Desk article *Signing in with a
passkey*.

How it works (all in `login-flow.yaml`):

| Part | What it does |
|---|---|
| Stage `nikflix-passkey-login` | Validates the passkey. WebAuthn only, user verification `required` (fingerprint, face or device PIN), so one passkey is two factors |
| `webauthn_stage` on `nikflix-authentication-identification` | Points to the stage above. The browser offers the passkeys from the username field (WebAuthn conditional mediation). There is no separate passkey button. Both brands use this identification stage |
| Policy `nikflix-skip-mfa-after-passkey` | Bound to the MFA step of both login flows. It skips the step when `auth_method` is `auth_webauthn_pwl` (the value authentik sets for a passkey sign-in). The bindings use `re_evaluate_policies: true`, so the policy sees the flow plan context |
| Stage `default-authenticator-webauthn-setup` | The blueprint sets only `resident_key_requirement: required` and `user_verification: required`. Every new device is then a discoverable passkey. The built-in WebAuthn setup blueprint does not set these two fields, so it does not change them back |

Users add a passkey at *Settings → MFA Devices → Enroll → WebAuthn
device* (the built-in name of the setup stage).

Limits:

- **One passkey for each domain.** authentik uses the request host as the
  WebAuthn relying party ID (`get_rp_id`). A passkey added on
  `auth.nikflix.ca` does not work on `auth.lab.pcenicni.dev`, and the
  other way round. Household users use only `auth.nikflix.ca`. Admins
  who sign in to the lab apps must add a second passkey on
  `auth.lab.pcenicni.dev`.
- **No passkeys through LDAP.** Jellyfin and `fedora-laptop` bind
  through the LDAP outpost (`nikflix-ldap-bind-flow`: username and
  password only). Seerr signs in with the Jellyfin account. So every
  user who uses these still needs a password. Passwordless-only accounts
  are not possible.
- **A passkey is also an MFA device.** After a user adds a passkey, a
  password sign-in asks for the passkey (or another MFA device) as the
  second step. A user who loses the only passkey needs another MFA
  device, or an admin removes the user's MFA devices (Help Desk request
  *Remove my two-factor sign-in*).
- **Password reset** asks for MFA (see `recovery-flow.yaml`). A passkey
  passes that step.
- **Devices made before 2026-12-20** were made with `preferred`
  settings. They still work for passkey sign-in if the authenticator
  stored the key (all synced passkeys do, for example Apple Passwords).
  An older hardware key that did not store the key works only as a
  second step. Remove it and add it again.
- Passkeys from the legacy authentik (`auth.pcenicni.ca`) do not work.
  See [Users migrated from the legacy authentik](#users-migrated-from-the-legacy-authentik).

**Branding**, themed after `https://pcenicni.dev`: the brand entry in
`login-flow.yaml` sets the title `pcenicni.dev`, the logo (the site's
"p." mark plus the domain), the favicon, the login background and the
custom CSS (the site's GitHub-dark palette, `#36bcf7` accent, Inter and
Fira Code, terminal-style `$` heading, bordered card). It follows the
viewer's light/dark preference, like the site. The files are in the
`authentik-branding` ConfigMap (`argocd/dev/manifests/authentik-branding/`,
Application `authentik-branding`), mounted into the authentik server at
`/web/dist/assets/pcenicni` and served as
`/static/dist/assets/pcenicni/<file>`. The fonts are self-hosted (SIL
Open Font License), so the login page loads nothing from third parties.
authentik applies the custom CSS inside each component's shadow DOM,
where some browsers (Chrome) ignore `@font-face`; they then fall back to
the system font. The footer link to `pcenicni.dev` is a system setting
(*System → Settings → Footer links*), not in a blueprint.

## Who may sign in to what

Every application except Helpdesk is bound to **one** expression policy
in the blueprint (`nikflix-access-*`, at the end of `system-apps.yaml`).
The app is open only if the user is in one of the policy's groups **and**
the request is not on a `nikflix.ca` host. So the lab apps show on
`auth.lab.pcenicni.dev` and are hidden on the public `auth.nikflix.ca`
login, where only Helpdesk and Requests show. Forward-auth and OIDC sign-ins for the
lab apps run on `auth.lab.pcenicni.dev`, so they still work. (One policy
per app instead of a binding per group: in "any" mode several bindings
can only be OR-ed, not combined with the host check. The per-group
bindings were deleted on 2026-12-05.)

`AUTHENTIK_CACHE__TIMEOUT_APPLICATION_POLICIES` is `0`: authentik
otherwise caches each user's app list per user and client IP for 24
hours, regardless of host, so one login would decide the tiles on the
other.

App list groups: **Media** (arr apps, download clients, Profilarr,
Maintainerr, Seerr's proxy app, `media-stack`), **Admin** (ArgoCD,
Grafana, Harbor, Headlamp, `k8s-human-access`, WireGuard), **Apps**
(Homepage, Vikunja, Helpdesk, Requests, NetBird). Set in the blueprint
(application `group`). *Requests* is a link-only tile (no provider, no
binding) to the public Seerr at `https://request.nikflix.ca`, so every
user sees it, on both logins. *Media stack* and *Kubernetes Human Access*
are hidden from the list (`meta_hide`); they still work.

Who may sign in (on `auth.lab.pcenicni.dev`):

| Applications | Groups that may sign in | Role inside the app comes from |
|---|---|---|
| Sonarr, Radarr (and anime), Prowlarr, Bazarr (and anime), qBittorrent, SABnzbd, Profilarr, Maintainerr, Seerr's proxy app, `media-stack`, Homepage, WireGuard UI, Vikunja | `authentik Admins`, `Lab Admins` | The app itself (forward-auth apps have no roles) |
| ArgoCD | the above, plus `ArgoCD Admins`, `ArgoCD Viewers` | `argocd-rbac-cm` `policy.csv` (no default role) |
| Grafana | the above, plus `Grafana Admins`, `Grafana Editors`, `Grafana Viewers` | `role_attribute_path` (Viewer if none matches) |
| Harbor | the above, plus `Harbor Admins`, `Harbor Developers` | `Harbor Admins` is Harbor's admin group |
| Headlamp, `k8s-human-access` | the above, plus `Headlamp Admins`, `Kubernetes Admins` | Kubernetes RBAC (`argocd/dev/manifests/oidc-rbac/`) |
| Helpdesk | everyone (no binding, on purpose) | Helpdesk: new users are customers |
| NetBird (on `auth.nikflix.ca`, no host check) | `authentik Admins`, `NetBird Admins`, `NetBird Users` (not `Lab Admins`) | NetBird: JWT group sync and the dashboard **Users** page. See [NetBird](netbird.md#who-can-sign-in) |

- **`Lab Admins`** is the access group for the admin apps. Its members
  are managed by hand (UI), not in the blueprint: a blueprint sets a
  group's member list exactly on every apply (about hourly), which would
  remove hand-added members. Being in `Lab Admins` lets you sign in; it
  does not make you an admin inside ArgoCD, Grafana, Harbor or
  Kubernetes. For that, add the user to the app's role group too.
- **`authentik Admins`** (superuser) has only `akadmin`. It is on every
  binding, so `akadmin` can never be locked out.
- **`Legacy`** holds the groups copied from the legacy authentik (see
  [authentik user migration](../operations/authentik-user-migration.md)).
  They grant nothing here. On 2026-12-05 the empty, duplicate and typo
  groups were deleted (including `arrs`, which stored an arr password in
  its attributes) and `ldapservice` was removed from `authentik Admins`.
- To give someone access to an app: add them to `Lab Admins` (admin
  apps) and, where it applies, to the app's role group. To add a new app:
  bind it to the matching `nikflix-access-*` policy in the blueprint, and
  give it a `group`. An app that should also show on `auth.nikflix.ca`
  needs a policy without the host check (or no binding, like Helpdesk).

## OIDC apps (Grafana, ArgoCD, Headlamp)

Grafana and ArgoCD are fully wired: both read the `groups` claim authentik's
default `profile` scope mapping returns, from their own app-level OIDC
config (`grafana.ini`'s `auth.generic_oauth` and `argocd-cm`'s
`oidc.config`/`argocd-rbac-cm`'s `policy.csv` respectively) - no cluster-level
changes needed beyond the `coredns` Application (next paragraph).

Both the OAuth2 authorization code exchange (Grafana → authentik) and the
OIDC callback validation (ArgoCD → authentik) happen server-to-server,
*from inside the cluster*, not from the user's browser. Pods therefore need
`auth.lab.pcenicni.dev` (and the other three `*.lab.pcenicni.dev` hosts) to
resolve to Traefik's in-cluster LoadBalancer IP the same way a LAN client's
browser does via split-horizon DNS on the LAN's own resolver - the `coredns`
Application (`argocd/dev/manifests/coredns/`) makes the cluster self-sufficient for this
instead of depending on whatever DNS server the Talos node itself happens to
use. Without it, these hostnames fall through to public DNS from inside the
cluster and pods land on an unrelated host, which surfaces as a confusing
TLS certificate mismatch (Grafana) or a token/callback failure (ArgoCD), not
an obvious DNS error.

Headlamp is now fully wired too, the same way `k8s-human-access` is (see
[Cluster-wide OIDC / RBAC](#kubernetes-sign-in-oidc-and-rbac) below): its own OIDC
client config lives in `argocd/dev/values/headlamp-values.yaml`, pointed at the
`headlamp-oidc-secret` Secret that `argocd/dev/manifests/secrets/headlamp-oidc.yaml`
decrypts, and the Kubernetes API server trusts its issuer via the
`headlamp` `jwt[]` entry in `development/talos/patches/cp-*.yaml` (a Talos
machine config change, applied by hand per `development/talos/README.md` -
out of scope for this GitOps tree, but done). Headlamp forwards its OIDC
`id_token` straight to the Kubernetes API server as a Bearer token on every
request - confirmed against Headlamp's own docs before wiring any of this.

## Kubernetes sign-in (OIDC and RBAC)

`development/talos/patches/cp-{helium,argon,neon}.yaml` defines a Talos
`AuthenticationConfiguration` for this cluster - live on all three
control-plane nodes (applied by hand, one node at a time, each with the
reboot Talos required for the change; confirmed directly via `talosctl
read /var/lib/kube-apiserver/authentication-config.yaml` on all three
afterward). It has two JSON Web Token (JWT) authenticator entries that
trust this cluster's own authentik as the issuer - see the
comments in those patch files, and the "Kubernetes human access" blueprint
entry in `argocd/dev/values/authentik-values.yaml`, for the authentik-side
OAuth2Provider/Application config. `oidc-rbac` (raw manifests in
`argocd/dev/manifests/oidc-rbac/`) is the RBAC half. Without `oidc-rbac`, a valid
token from that issuer authenticates but grants zero permissions.

- **`k8s-human-access`** - direct human and CLI `kubectl` access (public
  client with Proof Key for Code Exchange (PKCE), kubelogin-style). The
  `sub`/`groups` claims carry no prefix, so the authentik group
  `Kubernetes Admins` becomes the literal Kubernetes group
  `Kubernetes Admins`. This entry binds to `cluster-admin`. This binding
  gives the repo owner no new access. The repo owner already has
  `cluster-admin`-equivalent access today, through the X.509 admin
  kubeconfig (`development/talos/kubeconfig`). This binding is only a
  second front door onto that same access level. Revisit this binding if
  `Kubernetes Admins` ever gains a member who is not the repo owner.

- **`headlamp`** - the Headlamp web dashboard's own OIDC login (see [SSO /
  authentik](#blueprint-and-groups)). Same `claimMappings` shape as
  `k8s-human-access` (`sub`/`groups`, no prefix). This identity space
  needs a real, generic `oidc-rbac` binding - `headlamp-oidc-cluster-admin`, bound to
  `cluster-admin` for the same reason `k8s-human-access` is (the repo
  owner already has that access today through the X.509 admin
  kubeconfig; this is a second front door onto the same level, not an
  expansion of it). Verified before this entry was added: Headlamp's
  own docs confirm it forwards its OIDC `id_token` straight to the
  Kubernetes API server as a Bearer token on every request, before this
  entry was added, not after a live failure.

Both `jwt[]` entries' OIDC discovery depends on `kube-apiserver` being
able to reach `auth.lab.pcenicni.dev` with a certificate it actually
trusts - not automatic on this cluster, and worth understanding since it
failed live twice for two different reasons before working:

- `kube-apiserver`'s static pod runs `hostNetwork: true`, so it uses this
  Talos node's own DNS resolver, not the cluster's pi-hole split-horizon
  DNS that pod-network components get through the `coredns` Application.
  That resolver answers `auth.lab.pcenicni.dev` with a public IP, not
  Traefik's in-cluster LoadBalancer IP (`192.168.10.240`). Each
  control-plane patch carries a `StaticHostConfig` document mapping that
  hostname straight to the LoadBalancer IP, bypassing the resolver
  entirely for just this one name.
- That alone was not enough: `StaticHostConfig` only edits the Talos
  **host's** own `/etc/hosts`, and `hostNetwork: true` only shares the
  network namespace, not the filesystem - `kube-apiserver`'s own
  container still has its own separate, kubelet/containerd-generated
  `/etc/hosts` that never inherits the host's. Each patch also bind-mounts
  the host's real `/etc/hosts` straight over the container's own, through
  `cluster.apiServer.extraVolumes` (the same mechanism the
  `AuthenticationConfiguration` file itself uses) - confirmed there is no
  `hostAliases` field or equivalent in Talos's own generated static pod
  manifest to hook into instead.

Group *membership* for `Kubernetes Admins` works the same way as every
other authentik group on this page - see [Grant app access to
other users](#grant-app-access-to-other-users).

## Jellyfin LDAP

Jellyfin (Mac mini, `192.168.50.155`, published at `nikflix.ca`) signs
users in with its LDAP plugin. This authentik serves that through the
**Jellyfin LDAP outpost** (added and switched over 2026-12-05):

```
Jellyfin LDAP plugin --ldaps://ldap.lab.pcenicni.dev:636--> Traefik (192.168.10.240,
  "ldaps" TCP entrypoint, IP allow-list) --TLS passthrough--> authentik-outpost-jellyfin-ldap
  --> bind flow nikflix-ldap-bind-flow + access check (app "Jellyfin")
```

| Part | Where |
|---|---|
| Provider "Jellyfin LDAP", app "Jellyfin", group "Jellyfin Users", bind flow, `jellyfin-ldap` account | Blueprint (`argocd/dev/values/authentik-values.yaml`, "Jellyfin LDAP" entries) |
| Bind account's app password | `argocd/dev/manifests/secrets/authentik-jellyfin-ldap.yaml` (worker env `JELLYFIN_LDAP_BIND_PASSWORD`, set as the token key by the blueprint) |
| Outpost Deployment, Service, `IngressRouteTCP`, `MiddlewareTCP` allow-list, certificate | `argocd/dev/manifests/authentik-outpost/jellyfin-ldap.yaml` |
| Outpost token | `argocd/dev/manifests/secrets/authentik-outpost-jellyfin-ldap-token.yaml` |
| `ldaps` entrypoint (container 6636, Service 636) | `argocd/dev/values/traefik-values.yaml` |

- **Name and certificate.** The `*.lab.pcenicni.dev` wildcard already
  points to Traefik, so no DNS record is needed. cert-manager issues
  `ldap.lab.pcenicni.dev`. The secret is mounted into the worker at
  `/certs/ldap.lab.pcenicni.dev`, and certificate discovery imports it as
  the keypair the provider serves (renewals update it).
- **Who may connect:** only `192.168.50.155` (and `127.0.0.1`, which is
  reachable only through `kubectl port-forward`). Add an address to the
  `MiddlewareTCP` to allow another host.
- **Who may sign in:** members of `Jellyfin Users`. Its members live in
  the database, not in git; at creation it got all 51 migrated users. To
  remove someone's Jellyfin access, remove them from the group.
- **Bind flow.** The outpost runs the provider's `authorization_flow`
  (the UI calls it "Bind flow") for every bind. It is
  `nikflix-ldap-bind-flow`: identification, password, login, and no MFA
  step (TV and phone apps cannot answer one). The bind account binds with
  an app password, and has a user binding on the app (it is not in
  `Jellyfin Users`, so Jellyfin's search does not list it) and
  `search_full_directory` on the provider.
- **Modes:** bind `direct` (each bind runs the flow: password changes and
  group removals apply at once); search `cached` (new users show up in
  searches after the outpost's next refresh, a few minutes).
- **Test** without the Mac mini:
  `kubectl -n traefik port-forward <traefik pod> 16636:6636`, then bind
  to `127.0.0.1:16636` with TLS server name `ldap.lab.pcenicni.dev`.

Jellyfin plugin settings (Dashboard -> Plugins -> LDAP-Auth):

| Setting | Value |
|---|---|
| LDAP Server | `ldap.lab.pcenicni.dev` |
| LDAP Port | `636` |
| Secure LDAP | on; StartTLS off; Skip SSL/TLS verification off |
| LDAP Bind User | `cn=jellyfin-ldap,ou=users,dc=ldap,dc=nikflix,dc=ca` (no spaces after the commas: the outpost matches the DN exactly, and a space gives "insufficient access") |
| LDAP Bind User Password | `JELLYFIN_LDAP_BIND_PASSWORD` from the secret above |
| LDAP Base DN for searches | `dc=ldap,dc=nikflix,dc=ca` |
| LDAP Search Filter | `(&(objectClass=user)(memberOf=cn=Jellyfin Users,ou=groups,dc=ldap,dc=nikflix,dc=ca))` |
| LDAP Search Attributes | `cn, mail, displayName` |
| LDAP Uid Attribute | `cn` (in authentik, `uid` is a hash, not the username) |
| LDAP Admin Filter | `(memberOf=cn=Lab Admins,ou=groups,dc=ldap,dc=nikflix,dc=ca)` or empty |
| Allow password change | off (authentik's LDAP is read-only) |

## Users migrated from the legacy authentik

On 2026-12-05 the users and groups of the legacy authentik
(`auth.pcenicni.ca`, authentik 2026.8 in Docker on `auth1`,
`192.168.50.190`) were copied into this one. They are data in authentik's
database, not in git.

- **51 users**, each with their existing password hash, so they sign in
  with the same password. Nobody had TOTP. Passkeys (WebAuthn) cannot
  move, because they are tied to the old domain: users register them
  again here.
- **Not copied:** `akadmin` (this authentik has its own), a test
  account, and one disabled account. Where several accounts shared one email, only the
  account with the most recent login was copied (five accounts were left
  out).
- **Groups:** 23 new groups with their parents. Members of the legacy
  `authentik Admins` and `Grafana Admins` groups were added to the
  existing groups of the same name. `ldapservice` (the legacy LDAP bind
  account) came in through `authentik Admins`; it was removed from that
  group the same day, so it is not a superuser.
- In authentik 2026.11 a password is a `PasswordDevice`
  (`authentik.stages.password.models`), not a field on the user. To copy
  a hash, use `PasswordDevice._store(user, hash)`.
- Since 2026-12-05 Jellyfin signs in through the
  [Jellyfin LDAP outpost](#jellyfin-ldap)
  here. The legacy authentik still runs, unused, until it is retired;
  accounts created or changed there after 2026-12-05 are not copied.
- The full procedure, the scripts (`scripts/authentik/`) and the problems
  met on the way are in
  [authentik user migration](../operations/authentik-user-migration.md).

## The authentik admin account

### First login

Go to `https://auth.lab.pcenicni.dev/` and sign in as `akadmin` - the
`AUTHENTIK_BOOTSTRAP_PASSWORD` env var (see
`argocd/dev/values/authentik-values.yaml`) already created this account on first
boot, so there's no setup wizard to click through. Get the password by
decrypting `argocd/dev/manifests/secrets/authentik-config.yaml`:

```sh
sops -d dev/manifests/secrets/authentik-config.yaml | grep AUTHENTIK_BOOTSTRAP_PASSWORD
```

(see [Secrets management](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#secrets-management) for `SOPS_AGE_KEY_FILE`
setup). This value only creates `akadmin` the *first* time authentik starts
against an empty database - changing it in git afterward does nothing to the
already-created account. Rotate the account's actual password from inside
authentik instead (next section), not by editing this file.

### Secure the account after the first login

Do these two things immediately after the first login, before creating or
inviting any other users:

1. **Change the `akadmin` password.** User menu (top right) → **Settings** →
   set a new password. This replaces the bootstrap password from git with
   one that exists only in authentik's database.
2. **Enable MFA (TOTP) on `akadmin`.** Same **Settings** page → **Add TOTP
   Authenticator**. `akadmin` is a superuser with unrestricted access to
   every app this cluster's SSO covers (see [SSO /
   authentik](#blueprint-and-groups)) and to authentik's own admin interface, so
   treat it like a root account, not a day-to-day login.

### Day-to-day admin access

Prefer creating a personal admin user over sharing `akadmin` for regular
use. In authentik's admin interface: **Directory → Users → Create**, then
**Directory → Groups → authentik Admins → members** to add that user - this
is the same built-in superuser group `akadmin` belongs to, created
automatically by authentik itself (not by this repo's blueprint).

### Grant app access to other users

The `Grafana Admins`/`Editors`/`Viewers`, `ArgoCD Admins`/`Viewers`, and
`Headlamp Admins` groups the `authentik-blueprints` ConfigMap creates (see
[SSO / authentik](#blueprint-and-groups)) start with no members except `akadmin`.
To give someone access to Grafana or ArgoCD: **Directory → Users → Create**
for them, then **Directory → Groups → <group name> → members** to add them
to the group matching the access level they need. Membership takes effect
on their next login - no sync or cluster change required, since this is
authentik-internal state, not something GitOps tracks.
