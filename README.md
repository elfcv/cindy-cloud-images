<p align="center">
  <a href="https://cindy.app"><img src=".github/assets/hero-en.webp" width="100%" alt="CINDY Cloud Images — Cindy's OS, ready out of the box. Ubuntu 24.04 image recipes for Cindy cloud computers."></a>
</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue.svg" alt="License" /></a>
  <a href="https://github.com/makecindy/cindy-cloud-images/actions/workflows/check.yml"><img src="https://github.com/makecindy/cindy-cloud-images/actions/workflows/check.yml/badge.svg" alt="Image recipe checks" /></a>
  <img src="https://img.shields.io/badge/Ubuntu-24.04-E95420.svg?logo=ubuntu&logoColor=white" alt="Ubuntu 24.04" />
  <img src="https://img.shields.io/badge/arch-x64%20%7C%20arm64-555.svg" alt="x64 and arm64" />
</p>

<p align="center">
  <a href="https://github.com/makecindy/cindy">Cindy</a> &nbsp;·&nbsp; <a href="https://cindy.app">Website</a> &nbsp;·&nbsp; <a href="docs/cindy-readiness.md">Readiness checklist</a> &nbsp;·&nbsp; <a href="docs/builder-maintenance.md">Builder maintenance</a>
</p>

# Cindy Cloud Images

**Cindy's operating system environment, ready out of the box.** These are the
Ubuntu 24.04 image recipes behind Cindy cloud computers. A machine made from
them boots with [Cindy](https://github.com/makecindy/cindy) installed and
running, so its owner can hand it work from their own Cindy account right away.

| Image | What it runs | Where to customize it |
| --- | --- | --- |
| **Desktop** | Cindy with XFCE, an authenticated X11 display, Chrome by default and Firefox | [Desktop installer and first-boot settings](desktop/install-desktop.sh) |
| **Host** | Cindy Host as a systemd user service, with a per-instance credential store | [Host installer](host/prepare-host-image.py) and [keyring setup](host/host-keyring.sh) |

## What's in the box

| | Desktop image | Host image |
| --- | --- | --- |
| **Starts by itself** | XFCE starts Cindy at boot | A systemd user service enrolls the machine, then starts Cindy Host |
| **A computer Cindy can operate** | Its own X11 session with XTest input, clipboard tools, AT-SPI and a user D-Bus | Terminal and background tasks |
| **Browser** | Chrome Stable handles web links, Firefox is available | Installed by the task that needs one |
| **Files and development** | Thunar, Mousepad, a PDF viewer, an archive manager, Git, ripgrep, rsync, curl and jq | A Node runtime ships with the Host release |
| **Language and display** | Ten interface languages, CJK and emoji fonts, 1600 × 1000 or 1920 × 1080 | The Ubuntu base environment |
| **Region** | One image serves CN and international machines; first boot keeps the provisioned region's Cindy | The provisioned region's release starts |
| **Cindy updates** | The newest official Cindy on first boot, then updates install while idle | The release baked into the image |
| **Look** | The Cindy Whisper wallpaper, dark window chrome and a bottom panel with Cindy, Chrome, Files and Terminal | — |

Every machine starts as its own. Sealing removes builder identities, SSH host
keys and cloud-init state, and refuses an image that still carries enrollment
files, keyring state or browser profiles. SSH accepts only the owner's device
keys, which Cindy on the machine maintains.

## From a clean Ubuntu to a ready machine

```mermaid
flowchart LR
  base["Fresh Ubuntu 24.04"] --> recipe["Run the Desktop<br>or Host recipe"]
  recipe --> seal["Power off and<br>seal offline"]
  seal --> verify["Validate<br>disposable clones"]
  verify --> publish["Publish<br>the image"]
  publish --> boot["New machine:<br>first boot"]
  boot --> ready["Owner connects<br>from their Cindy"]
```

Both recipes assume a fresh Ubuntu image with an `ubuntu` user and systemd. Each image carries the trusted Cindy Linux releases of **both** regions, China (`cn`) and international (`global`), which must support cloud enrollment and match the architecture and service environment of the intended guests. Obtain each release's SHA-256 digest from its approved release record. The image repository contains build instructions and tests. The deployment service owns image IDs, billing and single-use guest enrollment, and tells each machine its region.

## Region file

One image serves both CN and international deployments. The deployment chooses the region per machine by writing `/etc/cindy-cloud/region` before activation (Desktop) or before enabling the Host service:

| | |
| --- | --- |
| Path | `/etc/cindy-cloud/region`, a regular file (not a symbolic link) in a directory that is not a link |
| Owner and mode | `root:root`, `0444` |
| Content | exactly `cn` or `global`, optionally followed by one newline. The deployment writes non-CN machines with `(umask 222;printf global>/etc/cindy-cloud/region)` |
| Missing file | `cn`, so CN deployments that do not write the file keep working |
| Anything else | Cindy does not start, and a message names the problem. The other region is never used instead |

Both images read the file with the same reader, [`common/region.sh`](common/region.sh), installed as `/usr/local/lib/cindy-cloud/region`. The file comes only from provisioning: sealing refuses an image that contains it.

For the shared monthly builder, renewal checks and regional image publication, see [builder maintenance](docs/builder-maintenance.md).

## Prepare a Desktop image

Run the following **on a fresh Ubuntu 24.04 build system**. Set `CN_DEB` and `GLOBAL_DEB` to the official `.deb` of each region, and `CN_SHA256` and `GLOBAL_SHA256` to their approved digests. Image preparation changes SSH configuration and installs system packages. Use an out-of-band builder management channel.

```sh
sudo bash desktop/install-desktop.sh --prepare-image "$CN_SHA256" "$GLOBAL_SHA256" "$CN_DEB" "$GLOBAL_DEB"
```

Without the two package paths, the installer downloads each region's current release from its CDN (`hotfix.cindy.com.cn` and `hotfix.cindy.app`, `manifest-linux-<arch>.json`) and refuses one whose digest differs from the given digest. Each package is checked against its digest and its packaged build identity, then installed **as the `ubuntu` user** with the release's own `install-user.sh`, into `~ubuntu/.local/opt/cindy-cn` and `~ubuntu/.local/opt/cindy-global`. This is Cindy's per-user layout, which updates itself without `pkexec`; no Cindy system package is installed. The libraries the packages declare come from APT, and an AppArmor profile lets Cindy under those two prefixes create the user namespace its Electron sandbox needs on Ubuntu 24.04.

Development (`cindydev`) builds are not accepted by the user installer. `--prepare-dev-image DEV_SHA256 DEV_DEB` keeps the previous single system-package flow for them, including `pkexec` and the polkit rule its updater needs. Such an image ignores the region file and installs no update at first boot.

The installer prepares XFCE, the credential store, Ubuntu desktop language packs (`en-US`, `zh-CN`, `zh-TW`, `ja-JP`, `ko-KR`, `de-DE`, `fr-FR`, `es-ES`, `pt-BR`, `pt-PT`) and the Cindy autostart entry. It installs Google Chrome Stable from Google's signed APT repository and sets the system default for web links. Firefox remains available, alongside a text editor, PDF viewer, archive manager and basic command-line tools. Shut down the builder after installation and mount its system disk on a separate Linux machine.

On each provisioned guest:

- **Activation.** The deployment bootstrap writes the region file, then calls `/usr/local/lib/cindy-cloud-desktop/activate` with the desired language, display size and timezone, for example `en-US 1920x1080 America/Los_Angeles`, writing session defaults and `/etc/default/locale` offline.
- **Region.** Activation keeps the provisioned region's installation and deletes the other one, which this machine never launches. It registers the kept installation's menu entry and `cindy://` links, and points the XFCE autostart entry and panel launcher at it. For an invalid region file it starts neither Cindy nor the desktop session, and exits with status 1.
- **Unattended updates.** Activation also turns on Cindy's install-updates-while-idle setting unless the guest user already chose otherwise (`~/.config/Cindy` for `cn`, `~/.config/CindyGlobal` for `global`). User installations update themselves without a password prompt.
- **First boot.** After selecting the region, activation starts `cindy-cloud-desktop-update.service`. It installs the newest official Cindy of that region, from that region's CDN, through the kept installation's `install-user.sh`, before the desktop session starts Cindy. When the installed release is current it installs nothing. It keeps the baked release if the download or any check fails.
- **Session.** The desktop session uses the guest user's systemd session bus.

Run the installer from a checkout so it can read [the XFCE defaults and wallpaper](desktop/appearance/README.md). New desktop profiles open with Cindy Whisper, dark window chrome and a bottom panel with Cindy, Chrome, Files and Terminal. Users can customize the appearance from XFCE Settings.

## Prepare a Host image

Install `dbus-user-session`, `gnome-keyring`, `libsecret-tools`, `openssl` and `util-linux` in the clean base image. Shut down the builder and mount its system disk on a separate Linux machine. Set `IMAGE_ROOT` to that mount, `CN_RELEASE` and `GLOBAL_RELEASE` to the unpacked release directory of each edition, and `CN_INVENTORY_SHA256` and `GLOBAL_INVENTORY_SHA256` to the digest of each one's `SHA256SUMS.json`. Both releases must match the architecture (`x64` or `arm64`).

```sh
sudo python3 host/prepare-host-image.py --root "$IMAGE_ROOT" --arch x64 \
  --cn-release "$CN_RELEASE" --cn-inventory-sha256 "$CN_INVENTORY_SHA256" \
  --global-release "$GLOBAL_RELEASE" --global-inventory-sha256 "$GLOBAL_INVENTORY_SHA256"
```

The installer verifies each inventory and every listed file, and each release's edition and architecture, before installing both side by side under `/opt/cindy-cloud-host/<digest>`. The service runs `/usr/local/lib/cindy-cloud-host/run`, a root-owned script that records which release belongs to which region. At each start it reads the region file and runs that release's `cindy-host login --cloud-guest --region=<region>`, then `cindy-host serve`. With an invalid region file it exits non-zero, so the unit fails. Selection installs nothing at boot. Running the installer from a copy outside the repository needs `ssh_access_gate.py` and `region.sh` beside it. The deployment bootstrap writes the region file and enables `cindy-cloud-host.service` for the guest after provisioning its enrollment material.

The provisioner passes the name chosen when the machine was created to the deployment bootstrap. **Before enabling the Host user service** on the new machine, run:

```sh
sudo /usr/local/lib/cindy-cloud-host/set-device-name --name="$PROVISIONED_DEVICE_NAME"
```

The writer removes control characters, limits the name to the 64 code units accepted by Agent-Net enrollment, and atomically writes `/etc/cindy-cloud-host/device-name.env` using systemd EnvironmentFile syntax. The user unit reads this optional file. An empty name creates no file, leaving Host's existing `CINDY_HOST_DEVICE_NAME` or `hostname · Cindy Host` fallback. A name the owner set manually in device settings takes precedence over the Host-reported default. The per-machine file must never be sealed into a golden image; sealing rejects it. Existing guests are not renamed by a new image and require a separate per-machine change if their name should change.

This recipe does not fetch cloud metadata. On a tested lightweight cloud instance, the instance-name metadata endpoint returned a machine-generated identifier rather than the name chosen at provisioning. Metadata could become an optional source for a provider that demonstrably preserves the chosen name. Cindy Host itself does not call metadata endpoints.

## Seal and verify

For either image, seal the **powered-off image** on the separate machine. Use a fresh build disk exclusively for this operation.

```sh
sudo python3 common/seal-offline-image.py --offline-root "$IMAGE_ROOT"
```

Both images restrict sshd to `~ubuntu/.ssh/cindy-owner-authorized-keys`, which Cindy on the machine maintains for the owner's devices, and install a boot gate (`common/ssh_access_gate.py`) that holds a Cindy-written key list until Cindy has rechecked the device list. Sealing rejects known Cindy enrollment files, keyring state, browser profiles, Snap credentials and a region file. A Desktop image must contain both user installations (`cindy-cn` and `cindy-global`) with matching markers and build identities, holding nothing but release files, and no registered Cindy menu entry. A Host image's service must choose between a `cn` and a `global` release. Sealing clears builder identities, SSH host keys and cloud-init state so each new instance starts with its own identity. Unmount the sealed volume before snapshotting it. Use the [Cindy readiness checklist](docs/cindy-readiness.md) to validate disposable clones and record the release evidence.

## Repository layout

```text
desktop/   Desktop image: installer, first-boot activation and update, XFCE appearance
host/      Host image: release installer and per-instance keyring setup
common/    Shared by both images: offline sealing, the SSH access gate and the region reader
docs/      Readiness checklist and builder maintenance
```

Each directory keeps its tests beside the code they cover (`test_*.py`).

## Local checks

Run `make test` with Bash, Make and Python 3.9+ on a development machine. The tests use temporary directories and require no cloud credentials. GitHub Actions runs the same checks on Ubuntu. Full installation and guest startup are separate image acceptance steps.

## Documentation

- [Cindy readiness checklist](docs/cindy-readiness.md) (Chinese): what each image prepares, who grants which permission, and the first-boot acceptance steps.
- [Builder maintenance](docs/builder-maintenance.md) (Chinese): the shared image builder, its identity, renewal checks and regional publication.
- [Desktop appearance](desktop/appearance/README.md): the wallpaper, theme and panel defaults.

## Publication

Keep credentials, tenant configuration, private image identifiers, guest data, binary packages and disk images in their respective release or deployment systems. Review the distribution terms for any artifacts planned for publication.

## License

Except as otherwise noted, the source code in this repository is licensed under the [Apache License, Version 2.0](LICENSE). Individual source files do not carry per-file license headers; the repository-root `LICENSE` governs. See [`NOTICE`](NOTICE) for this project's copyright information.

The Cindy name, logo and wordmark, the [Cindy Whisper wallpaper](desktop/appearance/cindy-whisper.jpg) and the images under [`.github/assets/`](.github/assets/) are brand assets. They are not covered by the repository-level Apache-2.0 grant. Software that the recipes install, such as Ubuntu packages, Google Chrome and Firefox, keeps its own copyright and license terms.
