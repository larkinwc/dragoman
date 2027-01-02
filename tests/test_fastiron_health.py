"""Layouts from the FastIron 08.0.95 Command Reference (show cpu-utilization, show chassis) and Stacking
Configuration Guide (Displaying Stack Memory Information, Displaying Stack Chassis Information)."""

import unittest

import tests.util  # noqa: F401  (puts agent/ on the path)
from fastiron_health import health


class Health(unittest.TestCase):
    def test_five_second_average_across_cores(self):
        cpu = """cpu0:
1 percent busy, from 8213 sec ago
1   sec avg:  1 percent busy
5   sec avg:  3 percent busy
60  sec avg:  9 percent busy
300 sec avg:  7 percent busy
cpu1:
0 percent busy, from 7402 sec ago
1   sec avg: 0 percent busy
5   sec avg: 0 percent busy
60  sec avg: 0 percent busy
300 sec avg: 0 percent busy
"""
        self.assertEqual(health({"show cpu": cpu}), ({"cpu": "1.5"}, {}))
        self.assertEqual(health({"show cpu": "5 sec avg: 0 percent busy"}), ({"cpu": "0"}, {}))

    def test_dynamic_pool_bytes_not_dram_or_rounded_percent(self):
        memory = """Stack unit 1:
  Total DRAM: 1073741824 bytes
  Dynamic memory: 900000000 bytes total, 800000001 bytes free, 11% used
Stack unit 3:
  Total DRAM: 2147483648 bytes
  Dynamic memory: 1800000000 bytes total, 900000000 bytes free, 50% used
"""
        self.assertEqual(health({"show memory": memory}), ({"mem_total": 2700000000, "mem_used": 999999999}, {}))

    def test_bad_or_partial_load_does_not_spoil_other_readings(self):
        cpu = "cpu0:\n5 sec avg: 15 percent busy\ncpu1:\n5 sec avg: 101 percent busy"
        one = "Stack unit 1:\n  Dynamic memory: 200 bytes total, 100 bytes free, 50% used\n"
        for memory in (one + one, one + "Stack unit 2:\nTotal DRAM: 200 bytes",
                       "Dynamic memory: 0 bytes total, 0 bytes free, 0% used",
                       "Dynamic memory: 10 bytes total, 20 bytes free, 50% used"):
            with self.subTest(memory=memory):
                self.assertEqual(health({"show cpu": cpu, "show memory": memory, "show chassis": "Fan 1 failed"}),
                                 ({}, {"has_fan": True}))
        self.assertEqual(health({"show cpu": "cpu0:\n5 sec avg: 15 percent busy\ncpu1:\n", "show memory": one}),
                         ({"mem_total": 200, "mem_used": 100}, {}))

    def test_slot_sensors_and_fan_steps(self):
        chassis = """The stack unit 1 chassis info:
Fan 1 ok, speed (auto): [[1]]<->2
Fan controlled temperature: 55.0 deg-C
Fan speed switching temperature thresholds:
                Speed 2:       48<-----> 99 deg-C (shutdown)
Slot 1 Current Temperature: 53.0 deg-C (Sensor 1), 60.7 deg-C (Sensor 2)
Slot 2 Current Temperature: NA
        Warning level.......: 61.0 deg-C
        Shutdown level......: 99.0 deg-C
"""
        self.assertEqual(health({"show chassis": chassis}),
                         ({}, {"has_fan": True, "has_temperature": True, "general_temperature": 61, "overheating": False}))

    def test_thresholds_are_local_even_when_another_sensor_is_hotter(self):
        chassis = """The stack unit 1 chassis info:
CPU Temperature Readings:
        Current temperature : 82.0 deg-C
Back 40G module Temperature Readings:
        Current temperature : 44.5 deg-C
        Warning level.......: 70.0 deg-C
The stack unit 2 chassis info:
Slot 1 Current Temperature: 51.0 deg-C (Sensor 1)
        Warning level.......: 55.0 deg-C
"""
        self.assertEqual(health({"show chassis": chassis})[1],
                         {"has_temperature": True, "general_temperature": 82, "overheating": False})
        self.assertTrue(health({"show chassis": chassis.replace("44.5", "70.0")})[1]["overheating"])

    def test_unknown_and_absent_readings(self):
        self.assertEqual(health({}), ({}, {}))
        chassis = """Fan 1 not present
Fan speed switching temperature thresholds:
    Speed 2: 49<----->105 deg-C (shutdown)
Slot 1 Current Temperature: 255.0 deg-C (Sensor 1), 70.0 deg-F (Sensor 2)
Slot 2 Current Temperature: NA
    Warning level.......: 90.0 deg-C
"""
        self.assertEqual(health({"show cpu": "Invalid input", "show memory": "Total DRAM: 268435456 bytes",
                                 "show chassis": chassis}), ({}, {}))
