# NetBird (remote access)

<p class="lead">How the NetBird server runs in the lab: its parts, the
sign-in through authentik, the settings that are only in the NetBird
dashboard, the first-time setup, and the steps outside this repository.
For admins.</p>

NetBird is a mesh Virtual Private Network (VPN) that uses WireGuard. The
lab runs the NetBird server (the control plane). Each device that joins
the mesh runs the NetBird client and is a *peer*. Peers connect to each
other directly when they can, and through the relay when they cannot.

The lab uses NetBird for one job: remote maintenance of the family NAS,
a TrueNAS SCALE system at an offsite house. The NAS is the offsite
backup target for the lab, the camera recorder (NVR), and the Time
Machine target for the Macs there. Admins connect to it with SSH and
the TrueNAS web UI. Nobody changes the router at that house.

The NAS is a plain peer, **not a routing peer**. Thus the mesh reaches
only the NAS itself. The cameras, the Macs and the other devices on the
LAN at that house are not in the mesh. To add the NAS or another device,
see [Add a machine to NetBird](../tutorials/add-a-machine-to-netbird.md).

!!! warning "Not yet verified at runtime"
    The repository is complete, but nobody has tested these items on
    the running cluster yet:

    - The declared authentik connector (`StaticConnectors`). NetBird's
      code reads it, but the NetBird docs do not describe it. See
      [Sign-in](#sign-in).
    - That the local owner account closes the first-run setup page
      (`/setup`), so nobody on the internet can use it. See
      [First-time setup](#first-time-setup).
    - That the dashboard shows the real client IP addresses (the
      reverse-proxy trust settings). See [Addresses and ports](#addresses-and-ports).

    Remove an item from this list after you check it.

## Architecture

```mermaid
flowchart LR
  A["Admin peer<br/>(laptop)"] --> I["Internet"]
  N["Family NAS peer<br/>(TrueNAS, client only)"] --> I
  I -->|"WAN TCP 443"| NPM["Nginx Proxy Manager<br/>192.168.60.20<br/>TLS for netbird.nikflix.ca"]
  NPM -->|"HTTP, WebSocket, h2c"| T["Traefik web<br/>192.168.10.240:80"]
  T --> D["dashboard"]
  T --> M["management<br/>API, gRPC, embedded IdP"]
  T --> S["signal"]
  T --> R["relay"]
  I -->|"WAN UDP 3478"| U["UniFi port forward"]
  U --> LB["MetalLB 192.168.10.242<br/>netbird-relay-stun"]
  LB -->|"STUN"| R
  M -->|"OIDC connector"| AK["authentik<br/>auth.nikflix.ca"]
  A -.->|"WireGuard: direct or through the relay"| N
```

- **One public name:** `netbird.nikflix.ca`. All TCP traffic comes in
  through Nginx Proxy Manager (NPM) on WAN port 443. NPM holds the
  certificate and sends plain HTTP, WebSocket and cleartext HTTP/2
  (h2c) to the Traefik `web` entrypoint.
- **STUN** (Session Traversal Utilities for NAT, UDP 3478) does not
  go through NPM. A UniFi port forward
  sends it to the `netbird-relay-stun` LoadBalancer Service on
  `192.168.10.242`. STUN tells each peer its public address, so that
  two peers can connect directly.
- **Peer traffic** (WireGuard) goes between the peers. It does not go
  through the lab, except when the peers use the relay.
- **Sign-in:** management contains an embedded identity provider (IdP).
  The embedded IdP sends users to authentik. See [Sign-in](#sign-in).

## Components

ArgoCD deploys the official `netbird` Helm chart in split mode, in the
`netbird` namespace. The Application is `argocd/dev/apps/netbird.yaml`.
Its header comment lists the routes and the steps outside the
repository. The values are in `argocd/dev/values/netbird-values.yaml`.

| Component | Job | Image |
|---|---|---|
| management | API, peer configuration, the embedded IdP (Dex) at `/oauth2` | `netbirdio/management:0.85.2` |
| signal | Exchanges the connection data that two peers need to connect | `netbirdio/signal:0.85.2` |
| relay | Relays traffic when two peers cannot connect directly. Also answers STUN on UDP 3478 | `netbirdio/relay:0.85.2` |
| dashboard | The web UI | `netbirdio/dashboard:v2.103.0` |

- **Chart:** `netbird` 2.0.1 from `https://netbirdio.github.io/helms`.
  The chart supports backend versions 0.74.0 to 0.85.2. Keep
  management, signal and relay on the same version, in that range.
- **Storage:** management keeps its SQLite database on a `local-path`
  PersistentVolumeClaim (PVC) of 1 GiB at `/var/lib/netbird`. It has one
  replica and the `Recreate` strategy.
- **Default policy:** `DisableDefaultPolicy: true`. NetBird does not
  create the `Default` (All to All) policy on a new account. Peers can
  connect only where a policy in the dashboard allows it.
- **Usage reports:** off (`--disable-anonymous-metrics=true`).
- **Pod Security:** the cluster baseline is enough. The server does not
  need `NET_ADMIN` or the host network.
- **NetworkPolicy:** `argocd/dev/manifests/network-policies/netbird.yaml`.
  It denies all traffic, then allows Traefik to the four components,
  STUN from any source to the relay, the SLA probe and Homepage, DNS,
  and HTTPS from management to NPM (for authentik) and to the internet
  (for the GeoLite database download from `pkgs.netbird.io`).
- **Monitoring:** the SLA probe `netbird` in
  `argocd/dev/values/blackbox-exporter-values.yaml` reads the OpenID
  discovery document of the embedded IdP. The Homepage tile checks the
  dashboard.

## Routing

All paths are on the host `netbird.nikflix.ca`, on the Traefik `web`
entrypoint. The chart creates the Ingresses.

| Path | Protocol | Service and port |
|---|---|---|
| `/` | HTTP | `netbird-dashboard:80` |
| `/api`, `/oauth2`, `/ws-proxy/management` | HTTP, WebSocket | `netbird-management-http:80` |
| `/management.ManagementService`, `/management.ProxyService` | gRPC (h2c) | `netbird-management-grpc:80` |
| `/signalexchange.SignalExchange` | gRPC (h2c) | `netbird-signal-grpc:80` |
| `/ws-proxy/signal` | WebSocket | `netbird-signal-http:80` |
| `/relay` | WebSocket | `netbird-relay:33080` |

The two gRPC Services have the annotation
`traefik.ingress.kubernetes.io/service.serversscheme: h2c`. Without it,
Traefik sends HTTP/1.1 to the gRPC Services, and the client gRPC streams
fail.

Only a NetBird reverse-proxy server uses `/management.ProxyService`.
The lab does not run one, so the NPM configuration below does not send
that path as gRPC.

## Addresses and ports

| Item | Value |
|---|---|
| Public name | `netbird.nikflix.ca` |
| Dashboard and API | `https://netbird.nikflix.ca` |
| Embedded IdP issuer | `https://netbird.nikflix.ca/oauth2` |
| Signal address given to clients | `https://netbird.nikflix.ca:443` |
| Relay address given to clients | `rels://netbird.nikflix.ca:443` (WebSocket at `/relay`) |
| STUN address given to clients | `stun:netbird.nikflix.ca:3478` |
| STUN LoadBalancer | `192.168.10.242` UDP 3478, `externalTrafficPolicy: Local` |
| Container ports | dashboard, management and signal: 80; relay: 33080 (TCP) and 3478 (UDP) |

`externalTrafficPolicy: Local` keeps the source address of each STUN
request. Without it, the node changes the source address (SNAT), and
STUN gives the peer a wrong public address.

Reverse-proxy trust (`reverseProxy` in the values): management accepts
`X-Forwarded-For` only from pods (`10.244.0.0/16`, Traefik). It skips the
NPM address (`192.168.60.20/32`) in that header. Thus management logs
the address of the client. After setup, check the addresses on the
**Peers** page. Then remove that item from the warning at the top of
this page.

## Secrets

The SopsSecret `argocd/dev/manifests/secrets/netbird.yaml` becomes the
Secret `netbird-secrets` in the `netbird` namespace. The values file
refers to each key. No secret value is in the values file.

| Key | Used by | Note |
|---|---|---|
| `datastore-encryption-key` | management | Encrypts fields in the database. **Never change it**: management cannot read the database with a new key |
| `idp-session-cookie-encryption-key` | management (embedded IdP) | Session cookie key |
| `relay-auth-secret` | management and relay | Shared secret for relay tokens |
| `authentik-client-id`, `authentik-client-secret` | management (authentik connector) | Must be equal to `NETBIRD_OAUTH_CLIENT_ID` and `NETBIRD_OAUTH_CLIENT_SECRET` in `argocd/dev/manifests/secrets/authentik-oauth-clients.yaml` |
| `owner-password-hash` | management (owner account) | bcrypt hash of the owner password |
| `owner-password` | Nothing | The same password in plain text, kept only for recovery. Change both keys together |

To read the owner password:

```sh
SOPS_AGE_KEY_FILE=$HOME/.config/sops/age/keys.txt \
  sops -d argocd/dev/manifests/secrets/netbird.yaml | grep owner-password:
```

Do not copy a secret value into a document, a ticket or a chat.

## Sign-in

NetBird uses its **embedded IdP** (Dex, issuer
`https://netbird.nikflix.ca/oauth2`). The dashboard and the clients sign
in there. The embedded IdP has two ways to sign in:

- **Local accounts.** The values create one local account, the owner
  (`owner@netbird.nikflix.ca`, name *NetBird owner*). It is a login name,
  not a mailbox. Its password comes from `owner-password-hash`
  (`owner.passwordRef`). The chart does not hash a password at each
  render, so ArgoCD does not show a diff.
- **authentik.** An upstream connector with the ID `authentik` sends
  the user to authentik. The values declare the connector in
  `embeddedIdp.StaticConnectors`, with the type `authentik` (Dex OIDC
  with the `groups` claim on). Management creates or updates the
  connector at each start.

The authentik side is in `argocd/dev/values/authentik-values.yaml`:

| Item | Value |
|---|---|
| OAuth2 provider | *NetBird*, confidential client |
| Application | *NetBird*, slug `netbird`, launch URL `https://netbird.nikflix.ca`, group *Apps* |
| Issuer | `https://auth.nikflix.ca/application/o/netbird/` |
| Redirect URIs (strict) | `https://netbird.nikflix.ca/oauth2/callback`, `https://netbird.nikflix.ca/oauth2/logout/callback` |
| Scopes | `openid`, `email`, `profile` (the `profile` scope sends the `groups` claim) |
| Claims in the ID token | On |
| Client ID and secret | `!Env NETBIRD_OAUTH_CLIENT_ID`, `!Env NETBIRD_OAUTH_CLIENT_SECRET` |
| Access policy | `nikflix-access-netbird`: *authentik Admins*, *NetBird Admins*, *NetBird Users* |

The access policy has no `nikflix.ca` host check, unlike the other
access policies. The sign-in runs on `auth.nikflix.ca`, so a host check
blocks every NetBird sign-in. *authentik Admins* stays in the list, as
in every access policy, so that `akadmin` always has access.

The authentik environment variables for the client have
`optional: true`. Thus authentik starts before the keys exist.

**Why not the standalone model:** NetBird also documents a
"Standalone (Advanced)" model, with authentik as the only IdP. That
model needs an authentik service account in the *authentik Admins*
group (full IdP admin), with an app password in the cluster. The risk
from a stolen password is too large. The embedded IdP with an authentik
connector is also the model that NetBird recommends now. As a result,
authentik has no public dashboard client, no device-code flow and no
service account for NetBird. The CLI sign-in also goes through the embedded
IdP (redirect to `http://localhost:53000/`), which sends the user to
authentik.

!!! note "Connector not tested yet"
    The `{{ .AK_CLIENT_ID }}` and `{{ .AK_CLIENT_SECRET }}` placeholders
    come from `envFromSecret`. Management fills them in when it starts.
    A missing variable becomes the text `<no value>`, with no error. If
    the **authentik** button does not work, read the management log and
    use the [UI fallback](#add-the-authentik-connector-in-the-ui).

## Who can sign in

Two authentik groups control access. The blueprint creates the groups,
but it does not manage their members.

| authentik group | NetBird effect |
|---|---|
| **NetBird Users** | Can sign in to NetBird and connect devices. No access to the NAS |
| **NetBird Admins** | Can sign in. The policy *NetBird Admins -> family-nas* lets their devices reach the NAS on TCP 22, 80 and 443 |

NetBird reads the `groups` claim in the JSON Web Token (JWT) from
authentik. This is the *JWT group sync*. It makes a NetBird
group with the same name, and puts the group on the user's devices.

The *NetBird Admins* group does not give the **Admin role** in the
NetBird dashboard. To give a user that role, change the role in
**Users** in the dashboard.

### Grant access to a person

1. Sign in to authentik as an admin.
2. Open **Directory → Groups**.
3. Open **NetBird Users** or **NetBird Admins**.
4. Add the user to the group.
5. Tell the user to sign in once at `https://netbird.nikflix.ca` with
   the **authentik** button.

    NOTE: NetBird holds each new user until an owner or an admin
    approves the user. A new NetBird account has this setting on (from
    the NetBird code). The user sees **Waiting for Approval**.

6. Sign in to the NetBird dashboard as the owner or as an admin.
7. Open **Users**.
8. Click **Approve** for the user.
9. Tell the user to click **Refresh**.

The user can now connect devices. See
[Add a machine to NetBird](../tutorials/add-a-machine-to-netbird.md).

To remove access, remove the user from the authentik group. Then delete
the user's peers in **Peers**, and delete the user in **Users**.

## NetBird settings (not in git)

These settings are in the NetBird database. No value or environment
variable sets them. Use the dashboard or the API.

| Setting | Value |
|---|---|
| JWT group sync | On, JWT claim `groups` |
| JWT allow groups | `NetBird Users`, `NetBird Admins` |
| Peer group | `family-nas` (only the NAS) |
| Policy | *NetBird Admins -> family-nas*: TCP 22, 80, 443, one direction (only the source starts connections) |
| `Default` policy | None (`DisableDefaultPolicy`). If one exists, delete it |

### Use the dashboard

To set the JWT group sync:

1. Open **Settings → Groups**.
2. Turn on **Enable JWT group sync**.
3. Set **JWT claim** to `groups`.
4. Add `NetBird Users` and `NetBird Admins` to **JWT allow groups**.
5. Click **Save Changes**.

    CAUTION: With an allow list, a user with no allowed group cannot use
    NetBird. The dashboard asks you to confirm. In NetBird 0.85.2 the
    code does not apply the allow list to local accounts (the owner) or
    to access tokens. Sign in as the owner again after you save, to
    check this.

To make the group and the policy for the NAS:

1. Open **Groups**.
2. Click **Create Group**.
3. Enter the name `family-nas`.

    NOTE: The group *NetBird Admins* appears in NetBird when a member
    of that authentik group signs in while JWT group sync is on.

4. Open **Networking → Access Control → Policies**.
5. If a policy with the name `Default` is in the table, delete it.
6. Click **Add policy**.
7. Set **Source** to `NetBird Admins`.
8. Set **Destination** to `family-nas`.
9. Set **Protocol** to TCP.
10. Enter the ports `22`, `80` and `443` in **Ports**.
11. Set **Direction** to one direction, from the source to the destination.
12. Enter the name `NetBird Admins -> family-nas`.
13. Click **Add Policy**.

### Use the API

The API needs a personal access token (PAT). To make one, open
**Users**, open your own user, then **Access Tokens**, then
**Create Access Token**. Give it a short expiry. Delete it after you use
it.

These commands need `curl` and `jq`. `read -rs` keeps the token out of
the shell history.

```sh
read -rs TOKEN        # paste the PAT, then press Enter
API=https://netbird.nikflix.ca/api
H="Authorization: Token $TOKEN"
```

JWT group sync. The `PUT` request replaces all the account settings, so
the commands read the settings first and change only three fields:

```sh
ACCOUNT=$(curl -fsS -H "$H" "$API/accounts" | jq -r '.[0].id')
curl -fsS -H "$H" "$API/accounts" \
  | jq '.[0] | {settings: (.settings + {
      jwt_groups_enabled: true,
      jwt_groups_claim_name: "groups",
      jwt_allow_groups: ["NetBird Users", "NetBird Admins"]})}' \
  | curl -fsS -X PUT -H "$H" -H "Content-Type: application/json" \
      --data @- "$API/accounts/$ACCOUNT"
```

The `Default` policy. The list must not contain it:

```sh
curl -fsS -H "$H" "$API/policies" | jq -r '.[] | "\(.id) \(.name)"'
curl -fsS -X DELETE -H "$H" "$API/policies/<id of Default>"   # only if it is in the list
```

The group and the policy:

```sh
NAS=$(curl -fsS -X POST -H "$H" -H "Content-Type: application/json" \
  --data '{"name": "family-nas"}' "$API/groups" | jq -r .id)
ADMINS=$(curl -fsS -H "$H" "$API/groups" \
  | jq -r '.[] | select(.name == "NetBird Admins") | .id')
echo "family-nas=$NAS NetBird Admins=$ADMINS"   # both must have a value

jq -n --arg src "$ADMINS" --arg dst "$NAS" '{
  name: "NetBird Admins -> family-nas", enabled: true,
  rules: [{name: "NetBird Admins -> family-nas", enabled: true,
    action: "accept", bidirectional: false, protocol: "tcp",
    ports: ["22", "80", "443"], sources: [$src], destinations: [$dst]}]}' \
  | curl -fsS -X POST -H "$H" -H "Content-Type: application/json" \
      --data @- "$API/policies"
```

## First-time setup

Do these steps in this order, one time.

1. Do the [steps outside the repository](#steps-outside-the-repository).
2. Sync the `secrets` Application in ArgoCD. It creates the `netbird`
   namespace first. See [Sync order](#sync-order).
3. Sync the `netbird` Application.

4. Check that the four pods run:
   `kubectl -n netbird get pods`.
5. Check that authentik has applied its blueprint: the application
   *NetBird* is in **Applications** in the authentik admin UI.
6. Get the owner password with `sops -d` (see [Secrets](#secrets)).
7. Open `https://netbird.nikflix.ca`.

    WARNING: The dashboard must show the sign-in page, not the first-run
    setup page (`/setup`). Nobody has tested this yet. If the setup page
    opens, complete it yourself at once, so that nobody else can. Then
    read the management log to find why the owner account is missing.

8. Sign in as `owner@netbird.nikflix.ca` with the owner password.
9. Sign out.
10. Check that the sign-in page shows the **authentik** button.

    NOTE: If the button is missing, do
    [Add the authentik connector in the UI](#add-the-authentik-connector-in-the-ui).

11. In authentik, add your own user to **NetBird Admins**.
12. Sign in to NetBird with the **authentik** button.

    NOTE: NetBird shows **Waiting for Approval**.

13. Sign out.
14. Sign in as the owner.
15. In **Users**, approve your authentik user.
16. Set the role of your authentik user to **Admin**.
17. Set the JWT group sync and the JWT allow groups (see
    [NetBird settings](#netbird-settings-not-in-git)).
18. Sign out.
19. Sign in as the owner, to check that the owner can still sign in.
20. Sign out.
21. Sign in with the **authentik** button, to check that your
    authentik user can sign in.

    NOTE: The group *NetBird Admins* is now in **Groups**.

22. Make the `family-nas` group and the policy (see
    [NetBird settings](#netbird-settings-not-in-git)).
23. Add the NAS (see
    [Add a machine to NetBird](../tutorials/add-a-machine-to-netbird.md#truenas-scale)).
24. On the **Peers** page, check the IP addresses of the peers. They
    must be public client addresses, not `192.168.60.20` or a pod
    address.

### Add the authentik connector in the UI

Use this fallback only if the declared connector does not work. Do not
add a second connector when the **authentik** button works.

1. Get the client ID and the secret:

    ```sh
    SOPS_AGE_KEY_FILE=$HOME/.config/sops/age/keys.txt \
      sops -d argocd/dev/manifests/secrets/netbird.yaml \
      | grep -E 'authentik-client-(id|secret):'
    ```

2. Sign in to the NetBird dashboard as the owner.
3. Open **Settings → Identity Providers**.
4. Click **Add Identity Provider**.
5. Set **Type** to **Generic OIDC**.
6. Set **Name** to `authentik`.
7. Enter the **Client ID** and the **Client Secret**.
8. Set **Issuer** to `https://auth.nikflix.ca/application/o/netbird/`.
9. Check that the redirect URL that NetBird shows is
   `https://netbird.nikflix.ca/oauth2/callback`.

    NOTE: The blueprint allows only that redirect URL (strict). If
    NetBird shows a different URL, change the provider in
    `authentik-values.yaml`.

10. Click **Add Provider**.

Then record in this page which connector you use.

## Steps outside the repository

### DNS (Cloudflare)

Peers must resolve `netbird.nikflix.ca` to the WAN IP address. STUN
uses the same name, so the record must be **DNS only** (Cloudflare's
proxy does not carry UDP).

The Application header says that the `*.nikflix.ca` wildcard covers
this name. But [Networking](../reference/networking.md#public-cluster-apps-on-nikflixca)
says that the wildcard is gone since 2026-12-06, and that each name
needs its own `CNAME`. Check the public answer:

```sh
dig +short netbird.nikflix.ca @1.1.1.1
```

If the answer is empty, add a `CNAME` record `netbird` to `nikflix.ca`,
DNS only.

### Nginx Proxy Manager

Add a proxy host:

| Field | Value |
|---|---|
| Domain name | `netbird.nikflix.ca` |
| Forward to | `http://192.168.10.240:80` |
| Websockets Support | On |
| SSL certificate | A new Let's Encrypt certificate |
| Force SSL | On |
| HTTP/2 Support | On (gRPC needs it) |
| HSTS | On |

Put this text in the **Advanced** tab:

```nginx
client_header_timeout 1d;
client_body_timeout 1d;

location ~ ^/(signalexchange\.SignalExchange|management\.ManagementService)/ {
    grpc_pass grpc://192.168.10.240:80;
    grpc_set_header Host $host;
    grpc_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    grpc_set_header X-Forwarded-Proto https;
    grpc_read_timeout 1d;
    grpc_send_timeout 1d;
    grpc_socket_keepalive on;
}

location ~ ^/(relay|ws-proxy/) {
    proxy_pass http://192.168.10.240:80;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "Upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto https;
    proxy_read_timeout 1d;
}
```

- `grpc_pass grpc://` sends cleartext HTTP/2 (h2c) to Traefik.
- The `Host` header must be `netbird.nikflix.ca`, so that Traefik finds
  the Ingress.
- The long timeouts keep the gRPC and WebSocket streams open. The
  clients keep these streams open for hours.

### Pi-hole

Add the local record `netbird.nikflix.ca` → `192.168.60.20`, as for the
other public names. Then check it:

```sh
dig @192.168.1.127 netbird.nikflix.ca +short   # must be only 192.168.60.20
```

### UniFi

Add a port forward:

| Field | Value |
|---|---|
| Name | `NetBird STUN` |
| Protocol | UDP |
| WAN port | 3478 |
| Forward to | `192.168.10.242`, port 3478 |

## Traefik `web` read timeout

`argocd/dev/values/traefik-values.yaml` sets
`ports.web.transport.respondingTimeouts.readTimeout: "0s"`. Traefik 3
has a default of 60 seconds. With that default, Traefik closes each
gRPC stream after one minute, and the clients log "disconnected from
Signal" again and again. The NetBird docs ask for a read timeout of 0.

!!! warning "This change applies to every app on `web`"
    All the public `*.nikflix.ca` names use the `web` entrypoint. Thus
    Traefik does not close any slow request body on `web` now, for every
    app. NPM in front of Traefik keeps its own timeouts.

## Sync order

The `secrets` Application creates the `netbird` namespace
(`argocd/dev/manifests/secrets/netbird-namespace.yaml`, sync wave -1).
Thus `netbird-secrets` always has a namespace, and the `secrets` sync
does not fail before the `netbird` Application syncs. The `netbird`
Application also has `CreateNamespace=true`. When the namespace exists,
this option does nothing.

The namespace has `Prune=false` and `Delete=false`. ArgoCD does not
delete the namespace when you remove the file or the Application. This
keeps the management PVC (peers, users and policies).

The pods do not start without `netbird-secrets`. The authentik sign-in
fails until the authentik blueprint has created the provider. The owner
sign-in works without authentik.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| The dashboard works, but `netbird up` does not connect. `netbird status` shows `Management: Disconnected` | NPM does not send gRPC as HTTP/2 | Turn on **HTTP/2 Support** in the NPM proxy host. Check the `grpc_pass` location in the **Advanced** tab |
| The client logs "disconnected from Signal" approximately every 60 seconds | A read timeout closes the gRPC stream | Check `readTimeout: "0s"` on the Traefik `web` entrypoint. Check the `1d` timeouts in NPM |
| Peers always connect through the relay, never directly. `netbird status -d` shows no direct connections | STUN is not reachable | Check the UniFi port forward (UDP 3478 to `192.168.10.242`). Check `kubectl -n netbird get svc netbird-relay-stun`: the external IP must be `192.168.10.242` |
| The **authentik** button is missing, or authentik returns an error | The connector did not load, or the client values are wrong | Read `kubectl -n netbird logs deploy/netbird-management`. Look for `<no value>`. Compare the client keys in both SopsSecrets. Use the [UI fallback](#add-the-authentik-connector-in-the-ui) |
| authentik says that the user cannot use the application | The user is not in an allowed group | Add the user to *NetBird Users* or *NetBird Admins* |
| The user sees **Waiting for Approval** | User approval is on | Approve the user in **Users** |
| NetBird says that the user does not belong to an allowed group | JWT allow groups | Add the user to an authentik group in the allow list. Then the user signs in again |
| An admin peer cannot reach the NAS | Policy or group | Check that the admin peer has the group *NetBird Admins*, that the NAS peer has `family-nas`, and that the policy is on |
| The NAS peer is connected, but SSH or the TrueNAS web UI does not answer on its NetBird IP | The client does not use the network of the NAS, or the TrueNAS service listens only on one LAN address | Check `network_mode: host` and `/dev/net/tun` in the app YAML. On the NAS, `netbird status` must show `Interface type: Kernel`. Check the addresses that the TrueNAS SSH service and web UI listen on |

## When the lab is down

The NetBird server runs only in the lab. When the lab, its internet
connection or NPM is down, peers cannot sign in or get new connection
data. Remote access to the NAS stops.

The NAS does not need the lab for its own work. The backups to the NAS,
the camera recorder and Time Machine continue to run at that house.

## Optional hardening: turn off local sign-in

When an authentik user has the **Owner** role, you can turn off the
local accounts. Then only authentik can sign in.

1. Sign in with your authentik user, and approve it if necessary.
2. Sign out. Then sign in as the local owner.
3. Open **Users**.
4. Open your authentik user.
5. Set the role to **Owner**, and confirm the transfer.
6. Sign out. Then sign in with the **authentik** button.
7. Check that your authentik user has full owner access.
8. In `argocd/dev/values/netbird-values.yaml`, set
   `embeddedIdp.localAuthDisabled` to `true`.
9. Merge the change, and let ArgoCD sync it.

!!! warning "Do the steps in order"
    If you turn off local sign-in before an authentik user is the
    owner, you lose admin access. NetBird does not turn off local
    sign-in when no external connector exists. The local accounts stay
    in the database, so you can turn local sign-in on again.
