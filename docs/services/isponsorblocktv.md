# YouTube SponsorBlock (iSponsorBlockTV)

<p class="lead">How iSponsorBlockTV runs, how to pair a TV, and how to
change its settings. iSponsorBlockTV skips SponsorBlock segments and ads
in the YouTube app on the paired TVs. For admins.</p>

Source: [dmunozv04/iSponsorBlockTV](https://github.com/dmunozv04/iSponsorBlockTV).

## Overview

iSponsorBlockTV connects to the YouTube app on each paired TV through the
YouTube Lounge API. The YouTube Lounge API is a cloud service on HTTPS.
When a video plays, iSponsorBlockTV skips the SponsorBlock segments in the
skip categories. It also mutes and skips the native YouTube ads.

iSponsorBlockTV has no web UI, no Service, no Ingress and no single
sign-on (SSO). Users do nothing. On this page, "the app" is the
iSponsorBlockTV process in the pod.

| Item | Value |
|---|---|
| Application | `argocd/dev/apps/isponsorblocktv.yaml`. Helm chart `app-template` `5.4.0` from the bjw-s chart repository |
| Values | `argocd/dev/values/isponsorblocktv-values.yaml` |
| Namespace | `isponsorblocktv` |
| Image | `ghcr.io/dmunozv04/isponsorblocktv`, tag `v2.11.0`, pinned by digest |
| Data | `/app/data/config.json` on a 100Mi `local-path` PersistentVolumeClaim (PVC). **Not in git** |
| Security | Non-root (UID and GID `1000`), read-only root file system, `/tmp` on an `emptyDir` |
| Network | `argocd/dev/manifests/network-policies/isponsorblocktv.yaml`. Deny by default. In: none. Out: DNS to `kube-system`, and TCP 443 to the internet (RFC 1918 ranges excluded) |
| Upgrades | Renovate updates the image tag and digest, as for the other apps. See [Maintenance](../operations/maintenance.md#renovate-and-auto-merge) |

## The configuration file

`config.json` holds all the state of iSponsorBlockTV:

- The paired TVs (their screen IDs).
- The skip categories.
- The other options, for example `mute_ads` and `skip_ads`.

The setup wizard writes `config.json`. If the PVC is lost, you must pair
each TV again.

The app stops when `config.json` has no TVs. Thus, the container command
waits for `config.json` before it starts the app. Every 30 seconds, the
container command logs this line until the file exists:

```text
Waiting for /app/data/config.json - run the setup (see the values file)
```

The app reads `config.json` only when it starts.

## Current settings

| Setting | Value |
|---|---|
| Paired TVs | One TV, name `YouTube on TV` |
| Skip categories | `sponsor`, `selfpromo`, `exclusive_access`, `interaction`, `preview` |
| `mute_ads` | `true` |
| `skip_ads` | `true` |

## Pair a TV

Do this procedure for the first TV and for each new TV.

!!! warning "Use an interactive terminal"
    The setup wizard needs an interactive terminal (TTY). Use Terminal
    or iTerm. Do not use the `!` prefix in Claude Code. The command
    then fails with `Unable to use a TTY` and `Aborted.` at the first
    prompt.

1. On the TV, open YouTube.
2. Go to **Settings** → **Link with TV code**. Record the code.
3. On your workstation, go to the repository root.
4. Set the kubeconfig for the dev cluster:

    ```bash
    export KUBECONFIG=development/talos/kubeconfig
    ```

5. Start the setup wizard:

    ```bash
    kubectl -n isponsorblocktv exec -it deploy/isponsorblocktv -- python3 -u main.pyc --setup-cli
    ```

6. Answer the prompts:

    | Prompt | Answer |
    |---|---|
    | Proxy | No |
    | Add a device | `y`, then enter the TV code |
    | API key | Only for a channel whitelist. Otherwise, leave it empty |
    | Skip categories | The categories in [Current settings](#current-settings) |
    | Channel whitelist, minimum skip length, report skipped segments | Your choice |
    | Mute ads, skip ads | Yes |
    | Autoplay | Your choice |

7. For the first TV, do nothing more. The app starts when the wizard
   first saves `config.json`.
8. For a new TV, restart the app:

    ```bash
    kubectl -n isponsorblocktv rollout restart deploy/isponsorblocktv
    ```

NOTE: Auto-discovery of TVs on the LAN (DIAL and SSDP) does not work from
the pod network. Always pair with the TV code.

## Change the settings

1. Run the setup wizard as in [Pair a TV](#pair-a-tv), steps 3 to 5.
2. Change the answers.
3. Restart the app:

    ```bash
    kubectl -n isponsorblocktv rollout restart deploy/isponsorblocktv
    ```

## Check the service

Read the logs:

```bash
kubectl -n isponsorblocktv logs deploy/isponsorblocktv
```

A healthy app logs `Connected to device YouTube on TV`. During an ad, it
logs lines like `Ad has started, muting`.

!!! warning
    Do not paste lounge tokens into a ticket, a chat or the repository.

## Troubleshooting

| Problem | Cause | Fix |
|---|---|---|
| `Unable to use a TTY` and `Aborted.` at the first prompt | The wizard is not in an interactive terminal | Run the command in Terminal or iTerm |
| `dial tcp 192.168.50.230:6443: connect: network is unreachable` | `KUBECONFIG` points to an old cluster | Use `development/talos/kubeconfig` (API `192.168.10.160:6443`). See [Disaster recovery](../operations/disaster-recovery.md) for where the file lives |
| The wizard finds no TVs on the LAN | Auto-discovery does not work from the pod network | Pair with the TV code |
| The logs show `Waiting for /app/data/config.json` | No TV is paired, or the PVC is new | [Pair a TV](#pair-a-tv) |
| A new setting has no effect | The app reads `config.json` only when it starts | Restart the app with `kubectl rollout restart` |
