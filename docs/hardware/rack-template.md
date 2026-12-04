# Rack N: <Role>

<!-- Copy this file to rack-<number>-<role>.md. Remove the comments. -->

Rack N is the <role> rack. It holds <short list>. See
[README.md](README.md) for the other racks.

## Summary

| Item | Value |
| ---- | ----- |
| Frame | |
| Hosts | |
| Total RAM | |
| Raw storage | |
| Maximum power | |
| Cables | |

## Rack elevation

Front view. U1 is at the top.

```text
      +--------------------------------------+
 U1   |                                      |
 U2   |                                      |
      +--------------------------------------+
```

## Logical connectivity

<!-- One node per device. One edge per end-to-end link. Do not show the
     patch panels. Use a dashed edge (-.-) for a link that is not standard. -->

```mermaid
flowchart LR
    a["U1 · device"]
    b["U2 · device"]
    a ---|"port 1 · 10G"| b
```

## Components

| U | Component | Mount |
| - | --------- | ----- |

## Switch port maps

### U<n>: <switch model>

| Port | Destination | Path | Link speed |
| ---- | ----------- | ---- | ---------- |

## Patch panels

| Keystone | Front | Rear |
| -------- | ----- | ---- |

## Cable schedule

| # | Medium | From | To | Color | Length | Link speed |
| - | ------ | ---- | -- | ----- | ------ | ---------- |

## Known gaps and conflicts

1.
