"""Regression checks for the HostConfig.Devices eligibility criterion."""

import unittest

from snapshot import container_maps_device, device_number


class DeviceMappingTest(unittest.TestCase):
    def setUp(self):
        self.card = "/dev/null"
        self.number = device_number(self.card)

    def test_privileged_without_explicit_mapping_does_not_cover_card(self):
        self.assertFalse(container_maps_device(
            {"privileged": True, "devices": []}, self.card, self.number
        ))

    def test_other_explicit_device_does_not_cover_card(self):
        self.assertFalse(container_maps_device(
            {"privileged": True, "devices": [{"PathOnHost": "/dev/zero"}]},
            self.card, self.number,
        ))

    def test_explicit_mapping_covers_card_even_without_privileged_mode(self):
        self.assertTrue(container_maps_device(
            {"privileged": False, "devices": [{"PathOnHost": self.card}]},
            self.card, self.number,
        ))


if __name__ == "__main__":
    unittest.main()
