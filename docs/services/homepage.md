# Homepage

<p class="lead">The admin dashboard at <code>dash.lab.pcenicni.dev</code>:
how it is deployed, its config files and theme, and the credentials its
live tiles use.</p>

`homepage` deploys [gethomepage/homepage](https://gethomepage.dev), an
admin overview dashboard for this cluster - `dash.lab.pcenicni.dev` (not
the bare `lab.pcenicni.dev` apex - because it collided with the Pangolin `*.pcenicni.dev` wildcard in the
public Cloudflare zone. Pangolin is now removed). Same
two-source `bjw-s/app-template` shape as the media stack (Homepage has no
Helm chart of its own), values in `argocd/dev/values/homepage-values.yaml`. Sits
behind `media-authentik-forward-auth` - the same domain-level SSO
Middleware the media stack uses (see [SSO: authentik forward-auth (domain
level)](media-stack-deployment.md#sign-in-authentik-forward-auth)), referenced
cross-namespace from the `homepage` namespace. Unlike `seerr`, this
dashboard is deliberately gated: it surfaces status and, for some tiles,
live counts/metadata for every other admin tool in the cluster. Depends on
`authentik-outpost` having synced first, for that Middleware's outpost
endpoint to exist.

## Config files

Homepage has no database - its entire configuration is four YAML files
plus `custom.css`, read from `/app/config/`. `argocd/dev/values/homepage-values.yaml` defines all
of them inline, under `configMaps.homepage-config.data`, and mounts each one
individually via a `subPath` volumeMount instead of mounting the whole
ConfigMap over `/app/config` - this keeps the rest of that directory part
of the container's own writable filesystem layer, matching how Homepage
expects to run:

- **`settings.yaml`** - title, card/block styles, and the `layout` block
  that defines each section (group) shown on the dashboard and its column
  count. No fixed `theme`: it follows the viewer's light/dark preference.
- **`services.yaml`** - one entry per section: Media Requests, Arr Stack,
  Downloads, Apps, Monitoring, Platform. Every tile's `href` is the app's public
  `*.lab.pcenicni.dev` hostname (what a human clicks), but every tile's
  `widget`/`siteMonitor` check target is the app's **in-cluster Service
  address** instead (what the Homepage pod itself queries) - the
  `coredns` Application (see [Identity](identity.md#oidc-apps-grafana-argocd-headlamp))
  only patches in-cluster resolution for `auth`/`argocd`/`grafana`/
  `headlamp`, so every other `*.lab.pcenicni.dev` host doesn't
  resolve from inside the cluster at all, only from the pi-hole wildcard
  on the LAN.
- **`widgets.yaml`** - the header: a `~/nikflix` greeting styled as a
  terminal prompt, date/time, and search - no credentials.
- **`bookmarks.yaml`** - static links that aren't cluster Applications:
  this repository, the docs site, the three Proxmox web UIs, and
  pcenicni.dev.
- **`custom.css`** - the theme (see below). The favicon
  (`/images/favicon.svg`) is the same mark as pcenicni.dev, mounted from
  the same ConfigMap.

## Theme

Styled after [pcenicni.dev](https://pcenicni.dev): the same CSS tokens as
its `style.css` (GitHub-dark `#0d1117`/`#161b22`/`#30363d`, accent
`#36bcf7`, and its light palette), Fira Code for names and headings, Inter
for body text, `# group` headings with the hash in the accent colour, and
cards whose border turns accent and lift 2px on hover. `custom.css` keys
both palettes on the `html.dark`/`html.light` class Homepage sets. It
targets Homepage's semantic classes (`service-name`, `service-group-name`,
`service-block`, `bookmark-icon`, ...), so check them after a Homepage
major upgrade.

## Live status widgets and their credentials

`homepage-widget-tokens` (`argocd/dev/manifests/secrets/homepage-widget-tokens.yaml`,
SOPS-encrypted - see [Secrets management](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#secrets-management)) holds one
`HOMEPAGE_VAR_*` key per app with a real, working Homepage widget type,
loaded into the pod's environment via `envFrom` and referenced from
`services.yaml` through Homepage's own `{{HOMEPAGE_VAR_*}}` templated-variable
substitution (https://gethomepage.dev/configs/service-widgets/) - never a
literal key in the ConfigMap. Values.yaml has to double-escape these as
`{{ "{{HOMEPAGE_VAR_X}}" }}` in the source, since the surrounding
`configMaps.*.data` content is itself passed through Helm's own `tpl`
function first - without the escape, Helm tries to evaluate
`{{HOMEPAGE_VAR_X}}` as a template function call and fails the render.

Sonarr, Radarr, Prowlarr, Bazarr, SABnzbd, and Seerr (via Homepage's
`overseerr` widget type - Seerr is a rename of the Overseerr-API-compatible
jellyseerr project) use each app's own API key,
read directly out of its running config (`config.xml`'s `<ApiKey>`,
`sabnzbd.ini`'s `api_key`, `settings.json`'s `main.apiKey`). Grafana and
authentik use a token minted specifically for this dashboard instead of an
existing credential:

- **Grafana** - a new Grafana service account (`homepage`, Viewer role)
  and token, created through Grafana's own HTTP API using the existing
  `grafana-admin-credentials` Secret (`kube-prometheus-stack`'s
  `admin.existingSecret`). The tile no longer uses it: the grafana
  widget's stats call (`/api/admin/stats`) needs Grafana *server* admin,
  which no service account can hold, so it always returned 401/403. The
  Grafana tile is now a `siteMonitor`, and the **Cluster** tile shows
  nodes ready, CPU, memory and firing alerts straight from Prometheus
  (`prometheusmetric` widget, no credential).
- **authentik** - a new internal service-account user (`homepage`, no
  staff/superuser access) and API token, created through `ak shell` the
  same way [SSO: authentik forward-auth (domain
  level)](media-stack-deployment.md#sign-in-authentik-forward-auth)'s "Bootstrapping the
  outpost token" creates the media outpost's token. If the authentik
  tile's data looks limited because of this account's permission level,
  grant it more access by hand in the authentik UI (Directory -> Users ->
  `homepage`) instead of re-running this step.
- **Prometheus** - no credential at all; `kube-prometheus-stack`'s
  Prometheus has no auth in front of its in-cluster Service.

Two tiles have no real widget, and fall back to Homepage's `siteMonitor`
field (a generic reachability check, so the tile still shows a live
online/offline indicator) - see `homepage-values.yaml`'s comments on each
for the exact steps to upgrade them once a human supplies the missing
credential:

- **ArgoCD** - no known password for the local `admin` account (login here
  is OIDC-only via authentik, see [SSO / authentik](identity.md)).
  Generate a token by hand with `argocd account generate-token` from an
  authenticated `argocd` CLI session, then add it as
  `HOMEPAGE_VAR_ARGOCD_API_KEY`.
- **qBittorrent** - its widget needs the WebUI username/password (not an
  API key), and its WebUI password was already changed from the chart
  default at some point - not recoverable from the PBKDF2 hash stored in
  its config. Set a known password by hand through qBittorrent's WebUI,
  then add `HOMEPAGE_VAR_QBITTORRENT_USERNAME`/
  `HOMEPAGE_VAR_QBITTORRENT_PASSWORD`.

Profilarr, Headlamp, Vikunja, openGym, Harbor and the WireGuard UI also use the `siteMonitor` fallback,
for a different reason: none of them have a Homepage widget type at all
(https://gethomepage.dev/widgets/) rather than a missing credential.
