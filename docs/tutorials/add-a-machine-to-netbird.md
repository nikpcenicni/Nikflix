# Add a machine to NetBird

<p class="lead">Install the NetBird client on a machine and connect it to
the lab's NetBird server, with a setup key or with an authentik sign-in.
The last part adds the family NAS (TrueNAS SCALE) as a peer.</p>

How the server works, and the settings that this page uses (groups,
policy, approval), are on [NetBird](../services/netbird.md). Each machine
in the mesh is a *peer*.

| Item | Value |
|---|---|
| Management URL | `https://netbird.nikflix.ca` |
| Client version (TrueNAS) | `netbirdio/netbird:0.85.2` |
| Peer group for the NAS | `family-nas` |
| Who can reach the NAS | Peers of members of *NetBird Admins*, TCP 22, 80 and 443 |

## Choose how the machine enrolls

| Method | Use it for | Peer session |
|---|---|---|
| **Setup key** | Servers and machines with no user at them, for example the NAS | Does not expire. Peers from a setup key do not have login expiration |
| **SSO** (authentik) | Your own laptop or desktop | Expires. The user signs in again when the session expires |

For SSO, the user must be in the authentik group **NetBird Users** or
**NetBird Admins**, and an admin must approve the user in NetBird. See
[Grant access to a person](../services/netbird.md#grant-access-to-a-person).

## Create a setup key

Do this only for the setup-key method.

1. Sign in to `https://netbird.nikflix.ca` as the owner or as an admin.
2. Open **Settings → Setup Keys**.
3. Click **Create Setup Key**.
4. Enter a name that tells which machine uses the key.
5. Keep the key type **one-off**, not reusable.
6. Set a short expiry, for example 1 day.
7. Keep **Ephemeral Peers** off.

    NOTE: NetBird deletes an ephemeral peer when it is offline for some
    time. A server must not be ephemeral.

8. Add the auto-assigned groups for the machine, if it needs any.
9. Click **Create Setup Key**.
10. Copy the key.

    CAUTION: The key lets a machine join the mesh. Do not put it in
    this repository, in a ticket or in a chat. Delete the key after the
    machine joins.

## Install the client

=== "Linux"

    1. Install the client with the NetBird install script:

        ```sh
        curl -fsSL https://pkgs.netbird.io/install.sh | sh
        ```

    The script installs the client and starts its service.

=== "macOS"

    1. Install the client with Homebrew:

        ```sh
        brew install netbirdio/tap/netbird
        ```

    2. Install the service:

        ```sh
        sudo netbird service install
        ```

    3. Start the service:

        ```sh
        sudo netbird service start
        ```

    The NetBird install script for Linux also works on macOS.

## Connect the machine

=== "Setup key"

    1. Connect with the setup key:

        ```sh
        sudo netbird up --management-url https://netbird.nikflix.ca --setup-key <KEY>
        ```

    Then delete the setup key in **Settings → Setup Keys**.

=== "SSO (authentik)"

    1. Connect:

        ```sh
        netbird up --management-url https://netbird.nikflix.ca
        ```

    2. Open the sign-in link that the command shows, if the browser
       does not open by itself.
    3. Click the **authentik** button.
    4. Sign in with your Nikflix account.

    NOTE: On a server with no desktop, run the command with `sudo`.

You give `--management-url` only the first time. The client keeps it.

## Check the connection

1. Show the status:

    ```sh
    netbird status -d
    ```

2. Check that the output shows `Management: Connected` and
   `Signal: Connected`.
3. Check that all the relays show as available, for example
   `Relays: 2/2 Available`.
4. Note the `NetBird IP` of the machine.
5. In the dashboard, open **Peers**.
6. Check that the machine is in the list, with the groups that you
   expect.

## TrueNAS SCALE

This part adds the family NAS. The NAS runs only the NetBird client, as
a TrueNAS custom app from a Docker Compose YAML. It is a plain peer.

!!! warning "The NAS must not be a routing peer"
    Do not add a network route, a network or a network resource for
    the LAN at that house. Do not make the NAS a routing peer. Then the
    mesh reaches only the NAS, and the cameras, the Macs and the other
    devices on that LAN stay out of the mesh.

**Prerequisites:**

- You are an owner or an admin in NetBird.
- The group `family-nas` and the policy *NetBird Admins -> family-nas*
  exist (see [NetBird settings](../services/netbird.md#netbird-settings-not-in-git)).
- Your own laptop is a peer, and your user is in *NetBird Admins*.
- You have admin access to the TrueNAS web UI (on the LAN at that
  house, or through someone there).
- The SSH service on TrueNAS is on, if you need SSH.

### 1. Create the setup key for the NAS

Do the steps in [Create a setup key](#create-a-setup-key), with these
values:

| Field | Value |
|---|---|
| Name | `family-nas` |
| Type | One-off |
| Expires in | 1 day |
| Ephemeral Peers | Off |
| Auto-assigned groups | `family-nas` |

### 2. Create the dataset

The client keeps its state in `/var/lib/netbird`: the peer identity
(its WireGuard key) and its configuration. Keep that state on a
dataset, so that the peer stays the same after an update or a restart.

1. In TrueNAS, open **Datasets**.
2. Select the pool.
3. If the pool has no `apps` dataset, add a dataset with the name
   `apps`.
4. Select the `apps` dataset.
5. Add a dataset with the name `netbird`.

The path is now `/mnt/<pool>/apps/netbird`. Use your pool name for
`<pool>`.

### 3. Install the app

1. Open **Apps**.
2. Open **Discover Apps**.
3. Open the **Custom App** menu, then select **Install via YAML**.

    NOTE: The labels can change between TrueNAS versions.

4. Enter the name `netbird`.
5. Paste this YAML. Put the setup key in `NB_SETUP_KEY`. Put your pool
   name in the volume path.

    ```yaml
    services:
      netbird:
        image: netbirdio/netbird:0.85.2
        network_mode: host
        cap_add:
          - NET_ADMIN
          - SYS_ADMIN
          - SYS_RESOURCE
        devices:
          - /dev/net/tun:/dev/net/tun
        volumes:
          - /mnt/<pool>/apps/netbird:/var/lib/netbird
        environment:
          NB_SETUP_KEY: "<KEY>"
          NB_MANAGEMENT_URL: https://netbird.nikflix.ca
          NB_HOSTNAME: family-nas
          NB_LOG_LEVEL: info
        restart: unless-stopped
    ```

6. Click **Save**.
7. Check that the app shows **Running**.

| Setting | Why |
|---|---|
| `network_mode: host` | The client makes its WireGuard interface in the network of the NAS itself. Then SSH and the TrueNAS web UI on the NAS get the mesh traffic |
| `NET_ADMIN`, `/dev/net/tun` | The client makes the interface and sets its routes and firewall rules |
| `SYS_ADMIN`, `SYS_RESOURCE` | The client uses eBPF and raw sockets. The NetBird docs ask for these capabilities in Docker |
| `NB_HOSTNAME` | The peer name in the dashboard |

!!! note "Not the TrueNAS catalog app"
    The NetBird app in the TrueNAS catalog uses userspace networking by
    default. The NetBird docs say that, with that app, the NetBird IP
    reaches the container and not the NAS. The YAML above uses the host
    network instead. Nobody has tested this difference on the NAS yet.

### 4. Check the NAS peer

1. In the NetBird dashboard, open **Peers**.
2. Check that `family-nas` is in the list.
3. Check that the peer has the group `family-nas`.
4. Note the NetBird IP of the peer.
5. On your laptop, connect with SSH to that IP:

    ```sh
    ssh <user>@<netbird-ip>
    ```

6. In a browser on your laptop, open `https://<netbird-ip>`.
7. Check that the TrueNAS web UI opens.

    NOTE: The browser shows a certificate warning, because the TrueNAS
    certificate is not for the NetBird IP.

If SSH or the web UI does not open, see
[Troubleshooting](../services/netbird.md#troubleshooting).

### 5. Turn off session expiration for the peer

A peer from a setup key does not have login expiration. Check that the
setting agrees:

1. In **Peers**, open `family-nas`.
2. Check that **Session Expiration** is off. If it is on, turn it off.

To do the same with the API (see
[Use the API](../services/netbird.md#use-the-api) for `$H` and `$API`):

```sh
PEER=$(curl -fsS -H "$H" "$API/peers" | jq -r '.[] | select(.name == "family-nas") | .id')
curl -fsS -H "$H" "$API/peers/$PEER" \
  | jq '{name, ssh_enabled, login_expiration_enabled: false, inactivity_expiration_enabled: false}' \
  | curl -fsS -X PUT -H "$H" -H "Content-Type: application/json" \
      --data @- "$API/peers/$PEER"
```

### 6. Remove the setup key

The client keeps its state in the dataset. It does not need the key
again.

1. In TrueNAS, open **Apps**.
2. Select the `netbird` app, then click **Edit**.
3. Delete the line `NB_SETUP_KEY: "<KEY>"`.
4. Click **Save**.
5. Check that the app shows **Running** again.
6. Check that `family-nas` is still online in **Peers**, with the same
   NetBird IP.
7. In **Settings → Setup Keys**, delete the `family-nas` key.

    NOTE: A peer stays connected when you revoke or delete its key.

### 7. Check that the NAS is not a routing peer

1. Open **Networking** in the dashboard.
2. Check that no network, network resource or route uses `family-nas`
   or the LAN at that house.
3. On a peer that is not in *NetBird Admins*, check that the NAS NetBird
   IP does not answer on TCP 22.

To see the client status on the NAS, run this in the TrueNAS shell:

```sh
sudo docker ps --filter name=netbird          # find the container name
sudo docker exec <container> netbird status -d
```

## Remove a machine

=== "Linux or macOS"

    1. Disconnect the client:

        ```sh
        sudo netbird down
        ```

    2. Remove the peer from the server:

        ```sh
        sudo netbird deregister
        ```

    3. In the dashboard, open **Peers**.
    4. If the peer is still in the list, delete it.
    5. Remove the NetBird client with the package manager of the machine.

=== "TrueNAS SCALE"

    1. In the dashboard, open **Peers**.
    2. Delete the `family-nas` peer.
    3. In TrueNAS, open **Apps**.
    4. Stop the `netbird` app.
    5. Delete the `netbird` app.
    6. Delete the dataset `<pool>/apps/netbird`.

    CAUTION: The dataset holds the private WireGuard key of the peer.
    Delete the dataset, so that the key does not stay on the NAS.

To remove a person and not only a machine, see
[Grant access to a person](../services/netbird.md#grant-access-to-a-person).
