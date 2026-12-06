# vps/status

Nikflix status page (Gatus + Caddy) on the RackNerd VPS. Deployed with
`ansible/playbooks/status_vps.yml`. See `docs/services/status.md`.

| File | Use |
|---|---|
| `docker-compose.yml` | Gatus and Caddy |
| `Caddyfile` | HTTPS for `status.nikflix.ca` |
| `config.yaml` | Gatus checks, page and alerts |
| `gatus.sops.env` | `GOTIFY_TOKEN` (sops, age) |
