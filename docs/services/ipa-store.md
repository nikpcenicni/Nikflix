# iPhone apps (IPA Store)

<p class="lead">How the IPA Store (<code>ipa.nikflix.ca</code>) runs, how to
set it up, and what to do after you approve devices. The IPA Store
installs Ad Hoc signed iOS apps on registered iPhones. For admins.</p>

Source: [nikpcenicni/ipa-store](https://github.com/nikpcenicni/ipa-store).
Its `docs/install/` folder has the full application guides.

## Overview

| Item | Value |
|---|---|
| Address | `ipa.nikflix.ca` (public, through Nginx Proxy Manager) |
| Application | `argocd/dev/apps/ipa-store.yaml`. The Helm chart comes from the `ipa-store` repository (`deploy/helm/ipa-store`), pinned to a release tag (`v0.1.0`) |
| Values | `argocd/dev/values/ipa-store-values.yaml` |
| Namespace | `ipa-store` |
| Images | `ghcr.io/nikpcenicni/ipa-store-backend` and `-frontend`. The tag is the chart's `appVersion` (for example `0.1.0`) |
| Data | `ipa-store-data` (1 GiB: SQLite and the generated signing files in `/data/signing`), `ipa-store-storage` (20 GiB: IPAs), `local-path` |
| Secrets | `argocd/dev/manifests/secrets/ipa-store.yaml`: `authentik-ipa-store` (OAuth2 client for the blueprint), `ipa-store-secrets` (session, OAuth2 client, `.p12` password) |
| Apple API key | Secret `ipa-store/ipa-store-certs`, key `AuthKey.p8`. **Not in git**, not even encrypted. `scripts/ipa-store/set-apple-key.sh` makes it with `kubectl`. The other copy is in the password manager |
| App sync | MDM push certificate in the same Secret, keys `mdm-push.pem` and `mdm-push.key`. **Not in git**. `scripts/ipa-store/set-mdm-cert.sh` adds them. The other copy is in the password manager. Expires 2027-12-22 |
| Sign-in | authentik OIDC only. Members of **IPA Store Users** and **IPA Store Admins**. **IPA Store Admins** are store admins |
| Network | `argocd/dev/manifests/network-policies/ipa-store.yaml`. In: Traefik only. Out (backend): `auth.nikflix.ca` through NPM, and HTTPS on the internet (Apple, GitHub) |

The backend uses SQLite. It always runs as one replica with the
`Recreate` strategy.

Apple signing uses the App Store Connect API (`config.asc.enabled`). After
each device approval, the store registers the device with Apple, makes a
new Ad Hoc profile and signs all apps again. You do not use the Apple
Developer portal for each approval.

## Set up

Do these steps one time.

1. **Images.** Make the GHCR packages `ipa-store-backend` and
   `ipa-store-frontend` public (GitHub → Packages → Package settings →
   Change visibility). The cluster has no pull secret for them.
2. **Wildcard App ID.** In the Apple Developer portal, go to
   **Identifiers** → **+** → **App IDs** → **App**. Set the description
   to `ipa-store wildcard` and the Bundle ID to **Wildcard** `*`.
3. **App Store Connect API key.** In App Store Connect, go to **Users and
   Access** → **Integrations** → **App Store Connect API** → **Team
   Keys** → **Generate API Key**. Set the name to `ipa-store` and the
   access to **Admin**. Record the **Issuer ID**. Download
   `AuthKey_<KEYID>.p8` (you can download it one time only) and keep a
   copy in the password manager.
4. **Put the key in the cluster.** From the repository root:

    ```bash
    scripts/ipa-store/set-apple-key.sh ~/Downloads/AuthKey_<KEYID>.p8 <issuer-id>
    ```

    The script makes the Secret `ipa-store-certs` with `kubectl` (the key
    does not go into git) and sets `keyId` and `issuerId` in the values
    file. These two are identifiers, not credentials. Commit and push the
    values file. Then delete the `.p8` from `~/Downloads`.
5. **Public name.** In Nginx Proxy Manager, add a proxy host for
   `ipa.nikflix.ca` to `http://192.168.10.240:80` with Force SSL, HSTS
   and a Let's Encrypt certificate. In the **Advanced** tab, add
   `client_max_body_size 0;` and `proxy_request_buffering off;` so large
   IPA uploads go through. In Pi-hole, add a local record
   `ipa.nikflix.ca` → `192.168.60.20`. The Cloudflare wildcard
   `*.nikflix.ca` already covers the name.
6. **Distribution certificate.** Sign in at `https://ipa.nikflix.ca` as a
   member of **IPA Store Admins**. Go to **Admin** → **Devices** →
   **Generate distribution certificate**. The store keeps the
   certificate in `/data/signing/dist.p12`, encrypted with
   `P12_PASSWORD`. If the Apple team already has two or three
   distribution certificates, revoke an old one in the portal first.
7. **First device.** Register your own iPhone at **Register**, then
   approve it in **Admin** → **Devices**. The store registers it with
   Apple, makes the Ad Hoc profile and signs the apps.
8. **Apps.** Add AltStore sources (hosts in `sourceAllowedHosts` only) or
   upload IPAs in **Admin** → **Sources**.

## Give a user access

Add the user to **IPA Store Users** in authentik, or let them ask in Help
Desk (**Access to an app** → **iPhone apps**). n8n adds them to the group.
Each approved iPhone uses one of the 100 Apple device slots for the
membership year. Disabled devices also use a slot.

## Update the store

1. Make a release in the `ipa-store` repository (tag `vX.Y.Z`). Make sure
   that its `release` workflow pushed the `X.Y.Z` images.
2. Set `targetRevision` in `argocd/dev/apps/ipa-store.yaml` to `vX.Y.Z`.
   The images follow the chart's `appVersion`.
3. Open a pull request (`main` is protected) and merge it.

## Replace the Apple key

Run `scripts/ipa-store/set-apple-key.sh` again with the new `.p8` file. If
the key ID changed, commit and push the values file. Revoke the old key in
App Store Connect.

## App sync

App sync is on (`config.mdm.enabled`). Users can install a management
profile that lets the store read which versions of the store's apps are on
the device. The profile can only read installed apps. It cannot see other
apps or change the device. A user installs it in Safari on an approved
device: **My devices** → **App sync** → **Get the app sync profile**, then
**Settings** → **Profile Downloaded** → **Install**. A device that already
has a management profile (for example, from work or school) cannot use it.
The application guide is `docs/install/11-app-sync.md` in the `ipa-store`
repository.

The push certificate comes from <https://identity.apple.com/pushcert/>.
The request is signed by <https://mdmcert.download/>. To put the files in
the cluster:

```bash
scripts/ipa-store/set-mdm-cert.sh ~/Downloads/mdm-push.pem ~/Downloads/mdm-push.key
```

The script checks that the certificate is an MDM certificate and that it
agrees with the key. Then it adds the two files to `ipa-store-certs` and
restarts the backend. Keep a copy of the two files in the password
manager. Then delete them from `~/Downloads`.

## After a cluster rebuild

The Apple API key and the MDM push certificate are not in git, so ArgoCD
cannot restore them. The backend stays in `ContainerCreating` until the
Secret exists. Get the `.p8` and the two MDM files from the password
manager. Run `scripts/ipa-store/set-apple-key.sh` first, then
`scripts/ipa-store/set-mdm-cert.sh`.

## Yearly renewals

The distribution certificate expires after one year. The Ad Hoc profile
expires with it. Generate a new certificate in **Admin** → **Devices**
before the old one expires. Apple resets the device slots at the start of
each membership year.

The MDM push certificate expires on 2027-12-22. Before then, make a new
signed request at mdmcert.download. At identity.apple.com, select **Renew**
next to the existing certificate. Use the same Apple Account. Do not
select **Create a Certificate**: a new certificate has a different
identity, and each user must then remove the profile and install it
again. Run `scripts/ipa-store/set-mdm-cert.sh` with the renewed file.
