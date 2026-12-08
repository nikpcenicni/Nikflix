# Status page (Gatus)

<p class="lead">The public Nikflix status page at
<code>status.nikflix.ca</code>: Gatus on a small VPS outside the home
network, configured from git. For admins.</p>

Users' guide: the Help Desk article *Is Nikflix down? Checking the status page* (Help Desk knowledge base, signed-in users only).


## Architecture

```mermaid
flowchart LR
  subgraph VPS ["RackNerd VPS 104.129.28.176"]
    C["Caddy :443<br/>Let's Encrypt"] --> G["Gatus"]
  end
  G -->|"every 60 s, HTTPS"| PUB["public nikflix.ca names<br/>(NPM -> Traefik -> apps)"]
  G -->|"down / resolved"| GO["Gotify (notify.nikflix.ca)<br/>lab app 'Status'"]
  GO --> LA["admins' Lab alerts"]
  U["Users"] --> C
```

- **Where:** a RackNerd VPS (`104.129.28.176`, Debian 12, 1 vCPU,
  2 GB). It is outside the home network, so it sees an outage the way
  users do, and the page stays up when home is down.
- **What:** Docker Compose project `/opt/status`: Gatus
  (`ghcr.io/twin/gatus`) behind Caddy, which gets and renews the
  certificate for `status.nikflix.ca`. Other names and the bare IP get 404.
- **Config:** `vps/status/` in this repository. There is no admin UI.
  Gatus keeps only its check history (SQLite, Docker volume `gatus-data`).
- **Old name:** `status.pcenicni.ca` is an NPM redirection host (302) to
  `https://status.nikflix.ca`.

## Checks

Each check runs every 60 seconds against the public address, through the
same path as users. A check fails on a wrong status code, a wrong health
body, or a certificate that expires in less than 7 days.

| Group | Service | URL |
|---|---|---|
| Watch | Nikflix (Jellyfin) | `https://nikflix.ca/health` (body `Healthy`) |
| Watch | Requests | `https://request.nikflix.ca/api/v1/status` |
| Watch | Rewind | `https://rewind.nikflix.ca/` |
| Read | Books | `https://books.nikflix.ca/api/v1/health` (`status` = `ok`) |
| Travel | AdventureLog | `https://adventure.nikflix.ca/health` (`ok` = `true`) |
| Games | Switch shop | `https://shop.nikflix.ca/login` |
| Home | Recipes | `https://recipes.nikflix.ca/api/app/about` (`production` = `true`) |
| Home | Budget | `https://budget.nikflix.ca/health` (`status` = `UP`) |
| Home | AI chat | `https://ai.nikflix.ca/health` (`status` = `true`) |
| Home | Gym | `https://gym.nikflix.ca/api/health` (`ok` = `true`) |
| Account and help | Nikflix account (sign-in) | `https://auth.nikflix.ca/-/health/live/` |
| Account and help | Help Desk | `https://help.nikflix.ca/api/method/ping` |
| Account and help | Notifications | `https://notify.nikflix.ca/health` (`health` = `green`) |
| Account and help | Newsletter | `https://news.nikflix.ca/health` |

Admin-only and LAN services are not on the page. The cluster's Grafana
**Uptime & SLA** dashboard covers those.

## Planned maintenance

The planned maintenance windows show as announcements at the top of the
page. The list is `maintenance.yaml` at the repository root, the same list
as the [dashboard panel](dashboard.md#planned-maintenance).

- The playbook renders `vps/status/announcements.yaml.j2` into
  `/opt/status/config/announcements.yaml`. Gatus reads every file in
  `/opt/status/config` (`GATUS_CONFIG_PATH=/config`) and merges them.
- Before a window starts, its announcement is blue (*information*).
  During the window, it is yellow (*warning*). After the end, it moves to
  *Past announcements*.
- The playbook sets these states when it runs. Run it after you change the
  list, and again after a window ends.
- Gatus `maintenance` (repeated daily or weekly windows that stop alerts)
  is not used: it cannot hold one date range. During a window, expect
  down alerts in Lab alerts.

## Alerts

After 3 failed checks in a row, Gatus sends an alert (priority 8) to the
Gotify application **Status** of the user `lab`. The gotify-bridge forwards
it to every admin's **Lab alerts**. After 2 good checks, it sends
"resolved". The token is `GOTIFY_TOKEN` in `vps/status/gatus.sops.env`.

If the whole home network is down, Gotify is down too, and no alert
arrives. Then the status page is the signal.

## Change the checks

1. Edit `vps/status/config.yaml` (see the
   [Gatus configuration](https://github.com/TwiN/gatus#configuration)).
2. Merge the change, then run:

    ```bash
    cd ansible
    SOPS_AGE_KEY_FILE=$HOME/.config/sops/age/keys.txt \
      ansible-playbook playbooks/status_vps.yml
    ```

The playbook copies the files, writes `.env` from the sops file, and
restarts only what changed. SSH: `root@104.129.28.176` with
`~/.ssh/id_ed25519` (inventory group `vps`).

## Set up again

On a new VPS with Docker: add the host to the `vps` group in
`ansible/inventory/hosts.yml`, point the `status.nikflix.ca` record at it,
and run the playbook. To make a new Gotify token, create the application
**Status** for the user `lab` (password `GOTIFY_DEFAULTUSER_PASS` in
`argocd/dev/manifests/secrets/gotify.yaml`) and put its token in
`gatus.sops.env` (`sops vps/status/gatus.sops.env`).

Then harden it: `ansible-playbook playbooks/harden_vps.yml -e vps_reboot=true`.

## Access and hardening

| Item | Value |
|---|---|
| SSH | `root`, keys only. Passwords are off |
| Keys | The admin Mac's `~/.ssh/id_ed25519` (Ansible), and `nikflix-vps-1` to `nikflix-vps-3`. Their public keys are in `ansible/inventory/group_vars/vps.yml`; the user keeps the private keys |
| Firewall | `ufw`: inbound 22/tcp, 80/tcp, 443/tcp and 443/udp only. Docker-published ports bypass `ufw`, so keep Caddy's ports and the allow list the same |
| Updates | Unattended security upgrades. `harden_vps.yml` installs all pending updates |
| Other | `fail2ban` (sshd), `auditd`, sysctl hardening: the `hardening` role used on the Proxmox nodes |

To add a key, add its public key to `vps_authorized_keys` and run
`harden_vps.yml`. To remove one, delete it from the list **and** from
`/root/.ssh/authorized_keys` on the VPS.

## DNS

`status.nikflix.ca`: Cloudflare `A` record to `104.129.28.176`, **DNS
only**, set by hand. The other `nikflix.ca` names are CNAMEs to the apex
(the home WAN). There is no `*.nikflix.ca` wildcard.
