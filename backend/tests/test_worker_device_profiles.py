import unittest

from app.worker.browser import device_context_options


class ResponsiveDeviceProfileTests(unittest.TestCase):
    def test_desktop_profile_uses_desktop_viewport_and_no_touch(self):
        profile = device_context_options("desktop")
        self.assertEqual(profile["viewport"], {"width": 1440, "height": 1000})
        self.assertFalse(profile["is_mobile"])
        self.assertFalse(profile["has_touch"])

    def test_mobile_profile_emulates_touch_mobile_viewport(self):
        profile = device_context_options("mobile")
        self.assertEqual(profile["viewport"], {"width": 390, "height": 844})
        self.assertEqual(profile["device_scale_factor"], 3)
        self.assertTrue(profile["is_mobile"])
        self.assertTrue(profile["has_touch"])
        self.assertIn("iPhone", profile["user_agent"])

    def test_unknown_device_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            device_context_options("tablet")


if __name__ == "__main__":
    unittest.main()
