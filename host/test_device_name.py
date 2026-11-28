"""The delivery writer stores one safe, readable name before Host starts."""

import importlib.util
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


spec = importlib.util.spec_from_file_location(
    "host_device_name", Path(__file__).with_name("set-device-name.py")
)
writer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)


class DeviceNameTest(unittest.TestCase):
    def test_command_line_accepts_names_starting_with_hyphen(self):
        args = writer.parse_args(["--name=-production"])
        self.assertEqual(args.name, "-production")

    def test_provisioned_name_is_written_and_replaced_atomically(self):
        with TemporaryDirectory() as work:
            file = Path(work) / "etc/cindy-cloud-host/device-name.env"
            self.assertTrue(writer.write_device_name("  My cloud · Cindy  ", file))
            self.assertEqual(file.read_text(), 'CINDY_HOST_DEVICE_NAME="My cloud · Cindy"\n')
            self.assertEqual(stat.S_IMODE(file.parent.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o644)
            self.assertTrue(writer.write_device_name("Second cloud", file))
            self.assertEqual(file.read_text(), 'CINDY_HOST_DEVICE_NAME="Second cloud"\n')
            self.assertEqual([path.name for path in file.parent.iterdir()], ["device-name.env"])

    def test_unicode_name_stays_within_agent_net_limit_without_splitting_a_character(self):
        with TemporaryDirectory() as work:
            file = Path(work) / "device-name.env"
            self.assertTrue(writer.write_device_name("云" * 63 + "🌍" + "尾", file))
            self.assertEqual(file.read_text(), 'CINDY_HOST_DEVICE_NAME="' + "云" * 63 + '"\n')
            self.assertTrue(writer.write_device_name("🌍" * 40, file))
            self.assertEqual(file.read_text(), 'CINDY_HOST_DEVICE_NAME="' + "🌍" * 32 + '"\n')

    def test_control_characters_and_environment_syntax_cannot_add_a_variable(self):
        with TemporaryDirectory() as work:
            file = Path(work) / "device-name.env"
            self.assertTrue(writer.write_device_name(' A\nINJECTED=yes\t"\\$x`\x1b\u202e\ufdd0 B ', file))
            self.assertEqual(file.read_text(), 'CINDY_HOST_DEVICE_NAME="A INJECTED=yes \\"\\\\\\$x` B"\n')
            self.assertEqual(file.read_text().count("\n"), 1)

    def test_empty_name_leaves_the_optional_file_absent(self):
        with TemporaryDirectory() as work:
            file = Path(work) / "missing/device-name.env"
            self.assertFalse(writer.write_device_name(" \r\n\t\x00\u202e ", file))
            self.assertFalse(file.parent.exists())


if __name__ == "__main__":
    unittest.main()
