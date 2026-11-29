import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "seal_image", Path(__file__).with_name("seal-offline-image.py")
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
spec = importlib.util.spec_from_file_location(
    "unselected_release", Path(__file__).with_name("unselected_release.py")
)
removal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(removal)


HOST_DIGESTS = {"cn": "c" * 64, "global": "9" * 64}
RELEASE = "0.1.146-" + "a" * 64


def write(root, name, data="fixture"):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)
    return path


def prepare_host(root):
    """The files host/prepare-host-image.py leaves for region selection."""
    write(root, "etc/systemd/user/cindy-cloud-host.service",
          "[Service]\nExecStartPre=/usr/local/lib/cindy-cloud-host/run login\n"
          "ExecStart=/usr/local/lib/cindy-cloud-host/run serve\n")
    write(root, "usr/local/lib/cindy-cloud/region", "#!/bin/bash\n")
    write(root, "usr/local/lib/cindy-cloud-host/run", "".join(
        f"  {region}) release=/opt/cindy-cloud-host/{digest} ;;\n" for region, digest in HOST_DIGESTS.items()
    ))
    for region, digest in HOST_DIGESTS.items():
        write(root, f"opt/cindy-cloud-host/{digest}/release.json", json.dumps({"region": region}))
    removal.install(root, "root", *(f"/opt/cindy-cloud-host/{HOST_DIGESTS[r]}" for r in ("cn", "global")))


def prepare_desktop(root):
    """The files desktop/install-desktop.sh leaves: both regions installed as Cindy's user installer does."""
    write(root, "etc/systemd/user/cindy-cloud-desktop.service")
    write(root, "usr/local/lib/cindy-cloud/region", "#!/bin/bash\n")
    prefixes = {}
    for region in ("cn", "global"):
        prefix = root / "home/ubuntu/.local/opt" / ("cindy-" + region)
        write(root, str(prefix.relative_to(root) / ".cindy-user-install"), f"cindy-user-install-v1:{region}\n")
        write(root, str(prefix.relative_to(root) / ".install.lock"), "")
        write(root, str(prefix.relative_to(root) / "launch"), "#!/bin/sh\n")
        write(root, str(prefix.relative_to(root) / f"releases/{RELEASE}/resources/linux-build-info"),
              f"cindy-linux-v1\n0.1.146\nx64\n{region}\nCindy\n")
        (prefix / "current").symlink_to("releases/" + RELEASE)
        prefixes[region] = prefix
    removal.install(root, "ubuntu", "/home/ubuntu/.local/opt/cindy-cn", "/home/ubuntu/.local/opt/cindy-global")
    return prefixes


def damage_removal(root, releases):
    """Ways an image could lose the removal of the unused region's release, or aim it elsewhere."""
    service = root / "etc/systemd/system/cindy-cloud-remove-unselected.service"
    return {
        "no removal script": lambda: (root / "usr/local/lib/cindy-cloud/remove-unselected").unlink(),
        "timer not enabled": lambda: (root / "etc/systemd/system/timers.target.wants/cindy-cloud-remove-unselected.timer").unlink(),
        "no timer": lambda: (root / "etc/systemd/system/cindy-cloud-remove-unselected.timer").unlink(),
        "other releases": lambda: service.write_text(service.read_text().replace(releases[1], releases[0] + "-old")),
    }


class SealImageTest(unittest.TestCase):
    def test_retains_user_data_and_only_seals_clean_offline_image(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()

            def write(name, data="fixture"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(data)
                return path

            prepare_host(root)
            user = write("home/ubuntu/.config/Cindy/session")
            host_key = write("etc/ssh/ssh_host_ed25519_key")
            with self.assertRaises(ValueError):
                module.seal(root)
            self.assertTrue(user.exists() and host_key.exists())
            user.unlink()
            user.parent.rmdir()
            for name in (
                ".config/CindyGlobal/auto-update-settings.json",
                ".config/CindyDev/auto-update-settings.json",
                ".config/google-chrome/Default/History",
                ".cache/google-chrome/Default/Cache_Data/index",
                ".pki/nssdb/cert9.db",
                ".mozilla/firefox/profiles.ini",
                "snap/firefox/common/.mozilla/firefox/profiles.ini",
                ".ssh/cindy-owner-authorized-keys.held",
            ):
                browser_state = write("home/ubuntu/" + name)
                with self.assertRaisesRegex(ValueError, "User or enrollment material"):
                    module.seal(root)
                self.assertTrue(browser_state.exists() and host_key.exists())
                browser_state.unlink()
                parent = browser_state.parent
                while parent != root / "home/ubuntu" and not any(parent.iterdir()):
                    parent.rmdir()
                    parent = parent.parent
            snap_state = write("var/lib/snapd/state.json", '{"data":{"auth":{"device":{"key-id":"builder"}}}}')
            with self.assertRaisesRegex(ValueError, "Snap account or device"):
                module.seal(root)
            snap_state.write_text('{"data":{"auth":{"device":{"brand":"generic"}}}}')
            snap_key = write("var/lib/snapd/device/private-keys-v1/fixture")
            with self.assertRaisesRegex(ValueError, "Snap device private keys"):
                module.seal(root)
            self.assertTrue(host_key.exists())
            snap_key.unlink()
            for name in ("instance-key.pem", ".instance-key.leftover", ".enroll.leftover"):
                identity = write("etc/cindy-cloud/" + name)
                with self.assertRaisesRegex(ValueError, "Guest enrollment"):
                    module.seal(root)
                self.assertTrue(identity.exists())
                identity.unlink()
            provisioned_name = write("etc/cindy-cloud-host/device-name.env", 'CINDY_HOST_DEVICE_NAME="builder"\n')
            with self.assertRaisesRegex(ValueError, "Per-machine Host device name"):
                module.seal(root)
            self.assertTrue(provisioned_name.exists() and host_key.exists())
            provisioned_name.unlink()
            staged_name = write(
                "etc/cindy-cloud-host/.device-name.orphan",
                'CINDY_HOST_DEVICE_NAME="builder"\n',
            )
            with self.assertRaisesRegex(ValueError, "Per-machine Host device name"):
                module.seal(root)
            self.assertTrue(staged_name.exists() and host_key.exists())
            staged_name.unlink()
            region = write("etc/cindy-cloud/region", "global\n")
            with self.assertRaisesRegex(ValueError, "Provisioned region is present"):
                module.seal(root)
            region.unlink()
            region.symlink_to(root / "elsewhere")
            with self.assertRaisesRegex(ValueError, "Unexpected image link"):
                module.seal(root)
            self.assertTrue(host_key.exists())
            region.unlink()
            cloud = write("var/lib/cloud/instances/test-id/user-data.txt")
            first_boot_update = write("var/lib/cindy-cloud-desktop/update.done")
            selected = write("var/lib/cindy-cloud-desktop/region.selected", "cn\n")
            removed = write("var/lib/cindy-cloud/unselected-removed", "cn\n")
            write("etc/machine-id")
            module.seal(root)
            self.assertEqual((root / "etc/machine-id").read_text(), "uninitialized\n")
            self.assertFalse(host_key.exists() or cloud.exists() or first_boot_update.exists() or selected.exists())
            self.assertFalse(removed.exists(), "Each clone removes its unused release after its own sign-in")

    def test_host_image_selects_between_both_regions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            prepare_host(root)
            write(root, "etc/machine-id")
            runner = root / "usr/local/lib/cindy-cloud-host/run"
            unit = root / "etc/systemd/user/cindy-cloud-host.service"
            sound = runner.read_text(), unit.read_text()
            cases = {
                "one region": lambda: runner.write_text(sound[0].splitlines(True)[0]),
                "same release twice": lambda: runner.write_text(sound[0].replace(HOST_DIGESTS["global"], HOST_DIGESTS["cn"])),
                "hardcoded unit": lambda: unit.write_text(
                    f"ExecStart=/opt/cindy-cloud-host/{HOST_DIGESTS['cn']}/cindy-host serve\n"
                ),
                "missing release": lambda: shutil.rmtree(root / "opt/cindy-cloud-host" / HOST_DIGESTS["global"]),
                "swapped release": lambda: (root / f"opt/cindy-cloud-host/{HOST_DIGESTS['global']}/release.json").write_text(
                    json.dumps({"region": "cn"})
                ),
                "no reader": lambda: (root / "usr/local/lib/cindy-cloud/region").unlink(),
                **damage_removal(root, [f"/opt/cindy-cloud-host/{HOST_DIGESTS[r]}" for r in ("cn", "global")]),
            }
            for name, damage in cases.items():
                with self.subTest(name):
                    damage()
                    with self.assertRaises(ValueError):
                        module.seal(root)
                    runner.write_text(sound[0])
                    unit.write_text(sound[1])
                    prepare_host(root)
            module.seal(root)
            for digest in HOST_DIGESTS.values():
                self.assertTrue((root / "opt/cindy-cloud-host" / digest / "release.json").is_file(),
                                "The sealed image keeps both releases")

    def test_desktop_image_carries_both_clean_user_installs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            write(root, "etc/machine-id")
            prefixes = prepare_desktop(root)
            home = root / "home/ubuntu"
            cases = {
                "missing region": (lambda: shutil.rmtree(prefixes["global"]), "global user installation missing"),
                "user data inside": (lambda: write(root, str(prefixes["cn"].relative_to(root) / "Local Storage/leveldb")),
                                     "holds more than releases: Local Storage"),
                "unfinished release": (lambda: (prefixes["cn"] / "releases/.stage.ABCDEFGH").mkdir(),
                                       "holds more than releases: releases/.stage.ABCDEFGH"),
                "file among releases": (lambda: write(root, str(prefixes["cn"].relative_to(root) / "releases/notes")),
                                        "holds more than releases"),
                "wrong marker": (lambda: (prefixes["cn"] / ".cindy-user-install").write_text("cindy-user-install-v1:global\n"),
                                 "no matching marker"),
                "pending marker": (lambda: (prefixes["cn"] / ".cindy-user-install").write_text("cindy-user-install-v1:pending\n"),
                                   "no matching marker"),
                "wrong build": (lambda: (prefixes["global"] / "current/resources/linux-build-info").write_text(
                    "cindy-linux-v1\n0.1.146\nx64\ncn\nCindy\n"), "is not a global release"),
                "current outside": (lambda: ((prefixes["cn"] / "current").unlink(), (prefixes["cn"] / "current").symlink_to(root)),
                                    "invalid current release"),
                "previous outside": (lambda: (prefixes["cn"] / "previous").symlink_to("/tmp"), "invalid previous release"),
                "no launcher": (lambda: (prefixes["global"] / "launch").unlink(), "is incomplete"),
                "another prefix": (lambda: (home / ".local/opt/cindy").mkdir(), "Unexpected Cindy installation: cindy"),
                "registered entry": (lambda: write(root, "home/ubuntu/.local/share/applications/com.xd.cindy.user.h0123456789abcdef.desktop"),
                                     "User or enrollment material"),
                "profile": (lambda: write(root, "home/ubuntu/.config/CindyBeta/Preferences"), "User or enrollment material"),
                "user state": (lambda: write(root, "home/ubuntu/.local/state/cindy-cloud-desktop/keyring-secret"),
                               "User or enrollment material"),
                "sign-in marker": (lambda: write(root, "home/ubuntu/.local/state/cindy-cloud/"
                                                 "0b7c6f9e-3d5a-4c1b-9e8f-2a6d4c8b1e07/signed-in", "membership"),
                                   "User or enrollment material"),
                **{
                    name: (damage, "removal is not installed")
                    for name, damage in damage_removal(
                        root, ["/home/ubuntu/.local/opt/cindy-cn", "/home/ubuntu/.local/opt/cindy-global"]
                    ).items()
                },
            }
            for name, (damage, message) in cases.items():
                with self.subTest(name):
                    damage()
                    with self.assertRaisesRegex(ValueError, message):
                        module.seal(root)
                    for path in (home / ".local", home / ".config"):
                        shutil.rmtree(path, ignore_errors=True)
                    prefixes = prepare_desktop(root)
            module.seal(root)
            self.assertTrue(all(prefix.is_dir() for prefix in prefixes.values()), "Sealing keeps the releases")

    def test_a_development_desktop_image_has_no_user_installs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            write(root, "etc/systemd/user/cindy-cloud-desktop.service")
            write(root, "usr/local/lib/cindy-cloud/region", "#!/bin/bash\n")
            write(root, "etc/machine-id")
            with self.assertRaisesRegex(ValueError, "user installations missing"):
                module.seal(root)
            write(root, "usr/local/lib/cindy-cloud-desktop/system-package", "cindydev\n")
            module.seal(root)
