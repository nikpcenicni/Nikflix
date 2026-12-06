# vps/status

Nikflix status page (Gatus + Caddy) on the RackNerd VPS. Deployed with
`ansible/playbooks/status_vps.yml`. See `docs/services/status.md`.

| File | Use |
|---|---|
| `docker-compose.yml` | Gatus and Caddy |
| `Caddyfile` | HTTPS for `status.nikflix.ca` |
| `config.yaml` | Gatus checks, page and alerts (`/opt/status/config/`) |
| `announcements.yaml.j2` | Planned maintenance from `../../maintenance.yaml`, as Gatus announcements |
| `gatus.sops.env` | `GOTIFY_TOKEN` (sops, age) |

Planned maintenance: edit `maintenance.yaml` at the repository root,
merge, and run the playbook. Run it again after a window ends.
