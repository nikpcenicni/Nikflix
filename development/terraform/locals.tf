locals {
  talos_iso_filename = "talos-${var.talos_version}-metal-amd64.iso"
  talos_iso_url      = "https://factory.talos.dev/image/${var.talos_schematic_id}/${var.talos_version}/metal-amd64.iso"

  # Interim/dev topology: same 1-controlplane-to-1-worker ratio as the
  # target state in docs/architecture/talos.md, but doubled up 2-per-node on
  # the three nodes that actually exist today (krypton/xenon/radon/oganesson are still
  # "planned" per docs/architecture/proxmox.md) instead of one role per node.
  # Sizing started at the exact spec proven out in ../../terraform's smoke
  # test (2 vCPU / 2GiB / 20GB+20GB) rather than the full target sizing -
  # this is meant to be a real, usable interim cluster while waiting on the
  # krypton/xenon/radon/oganesson hardware, not another one-off smoke test. Bumped to
  # 3 vCPU / 4GiB once ArgoCD's initial cluster-cache build (every CRD from
  # cert-manager/prometheus-operator/MetalLB/Traefik at once) pushed all
  # three control-plane nodes to <200MB available memory and the API server
  # started timing out on plain `list` calls. Each Proxmox host has 15.5GiB/
  # 6 cores with room to spare (checked via the Proxmox API before bumping).
  #
  # Bumped again to 4 -> 6GiB (+2GiB/VM) to make room for Eclipse Che
  # (che-operator + devworkspace-operator + dashboard/gateway, plus
  # per-workspace pods that typically want 1-2GiB+ each). Each host still
  # runs exactly 2 of these VMs (1 CP + 1 worker), so this raises per-host
  # VM-dedicated memory from 8GiB to 12GiB against the documented 15.5GiB
  # physical host total - about 3.5GiB nominally free afterward, comfortable
  # margin even once the Proxmox host OS's own overhead is counted.
  #
  # Rebalanced 2026-12-05: control planes 6 -> 4GiB, workers 6 -> 9GiB
  # (13GiB of VMs per host; hosts have 15.46GiB usable). Measured after the
  # change: each QEMU process uses its full VM size and Proxmox's own
  # overhead is ~1.3-1.8GiB, so only ~1-1.7GiB stays available per host.
  # Each host has 8GiB of swap and KSM (ksmtuned) behind that, so pressure
  # means swapping, not the host OOM-killing a VM - but watch it. Measured before the
  # change: control planes peaked at 2.9GiB (cp-argon), and restarting the
  # ArgoCD application controller with a hard refresh of every app added
  # only ~0.16GiB. A control-plane reboot shifts its API clients to the
  # other two, est. +0.3-0.5GiB each, so 4GiB leaves ~0.9GiB at the
  # measured peak. If kube-apiserver starts timing out or a control plane
  # drops below ~300MB available, go back to 5GiB (and workers to 8GiB).
  #
  # Worker boot disks grown 20 -> 40GB (2026-12-04): container images filled
  # the 17.8GiB Talos /var on two workers during a rolling reboot and kubelet
  # hit DiskPressure. Talos grows the EPHEMERAL (/var) partition on the next
  # boot. local-lvm is thin, ~117GiB free per host at the time.
  #
  # mgmt_ip is NOT applied by this config - see ../../terraform's
  # locals.tf for why (Talos ignores cloud-init; talosctl applies network
  # config afterward). Picked a distinct .121-.126 range purely so these
  # never get confused with the real target VMs' .101-.106 if both are ever
  # up at once.
  talos_vms = {
    talos-dev-cp-helium = {
      vmid             = 201
      node             = "helium"
      role             = "controlplane"
      vcpu             = 3
      memory_mib       = 4 * 1024
      boot_disk_gb     = 20
      longhorn_disk_gb = 20
      mgmt_ip          = "192.168.10.121"
      enabled          = true
    }
    talos-dev-worker-helium = {
      vmid             = 202
      node             = "helium"
      role             = "worker"
      vcpu             = 3
      memory_mib       = 9 * 1024
      boot_disk_gb     = 40
      longhorn_disk_gb = 20
      mgmt_ip          = "192.168.10.122"
      enabled          = true
    }
    talos-dev-cp-neon = {
      vmid             = 203
      node             = "neon"
      role             = "controlplane"
      vcpu             = 3
      memory_mib       = 4 * 1024
      boot_disk_gb     = 20
      longhorn_disk_gb = 20
      mgmt_ip          = "192.168.10.123"
      enabled          = true
    }
    talos-dev-worker-neon = {
      vmid             = 204
      node             = "neon"
      role             = "worker"
      vcpu             = 3
      memory_mib       = 9 * 1024
      boot_disk_gb     = 40
      longhorn_disk_gb = 20
      mgmt_ip          = "192.168.10.124"
      enabled          = true
    }
    talos-dev-cp-argon = {
      vmid             = 205
      node             = "argon"
      role             = "controlplane"
      vcpu             = 3
      memory_mib       = 4 * 1024
      boot_disk_gb     = 20
      longhorn_disk_gb = 20
      mgmt_ip          = "192.168.10.125"
      enabled          = true
    }
    talos-dev-worker-argon = {
      vmid             = 206
      node             = "argon"
      role             = "worker"
      vcpu             = 3
      memory_mib       = 9 * 1024
      boot_disk_gb     = 40
      longhorn_disk_gb = 20
      mgmt_ip          = "192.168.10.126"
      enabled          = true
    }
  }

  talos_vms_enabled = { for k, v in local.talos_vms : k => v if v.enabled }

  # ISO is downloaded once per distinct Proxmox node - all three dev nodes
  # host two VMs each, so this de-dupes to exactly 3 downloads, not 6.
  talos_iso_nodes = toset([for vm in local.talos_vms_enabled : vm.node])
}
