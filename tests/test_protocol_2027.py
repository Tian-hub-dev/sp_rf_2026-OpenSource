import struct
import unittest
from collections import Counter

from rmuc.coder import BusinessDecoder, SerialFrame, SerialFrameBuilder, SerialFrameDecoder, pack_air_frame
from rmuc.constants import AIR_PAYLOAD_BYTES_PER_CYCLE, AIR_PAYLOAD_LEN, WaveType
from rmuc.node import SoftwareProtocolNode


def decode_payload(command, payload):
    return BusinessDecoder.decode(SerialFrame(command, payload, 0, b""))


class Protocol2027Tests(unittest.TestCase):
    def test_reserved_robot_slots_are_skipped(self):
        cases = (
            (0x0A01, struct.pack("<12h", 1, 2, 91, 92, 3, 4, 5, 6, 93, 94, 7, 8),
             "positions", {"x": 7, "y": 8}),
            (0x0A02, struct.pack("<6H", 1, 91, 3, 4, 92, 5), "hp", 5),
            (0x0A03, struct.pack("<5H", 1, 3, 4, 91, 5), "ammo", 5),
        )
        for command, payload, key, sentry in cases:
            with self.subTest(command=command):
                decoded = decode_payload(command, payload)
                self.assertTrue(decoded["length_valid"])
                self.assertEqual(set(decoded[key]), {"heavy", "inf3", "inf4", "sentry"})
                first = {"x": 1, "y": 2} if key == "positions" else 1
                self.assertEqual(decoded[key]["heavy"], first)
                self.assertEqual(decoded[key]["sentry"], sentry)

        builder = SerialFrameBuilder()
        frames = (
            (builder.robot_position_0x0A01([(1, 2), (3, 4), (5, 6), (7, 8)]), ((4, 8), (16, 20))),
            (builder.robot_hp_0x0A02([1, 3, 4, 5]), ((2, 4), (8, 10))),
            (builder.robot_ammo_0x0A03([1, 3, 4, 5]), ((6, 8),)),
        )
        for raw, reserved_ranges in frames:
            payload = SerialFrameDecoder().feed_events(raw)[0].frame.payload
            for start, end in reserved_ranges:
                self.assertEqual(payload[start:end], bytes(end - start))

    def test_field_and_armor_offsets(self):
        activation = 1 | (4 << 1) | (3 << 14)
        terrain = (1 << 21) | (2 << 22) | (1 << 28)
        field = decode_payload(0x0A04, struct.pack("<HHII", 100, 400, activation, terrain))["field"]
        self.assertEqual(field["activation_flags"], activation)
        self.assertEqual(field["terrain_control_flags"], terrain)
        self.assertEqual(field["status_items"]["activation_flags"][1]["text"], "未下发激活状态")
        self.assertEqual(field["status_items"]["terrain_control_flags"][22]["text"], "对方未控制")

        payload = bytearray(47)
        payload[7:14] = bytes([99] * 7)
        payload[35:41] = bytes([6, 1, 99, 3, 0, 2])
        struct.pack_into("<HHH", payload, 41, 120, 80, 25)
        decoded = decode_payload(0x0A05, payload)
        self.assertTrue(decoded["length_valid"])
        self.assertNotIn("eng", decoded["buffs"])
        self.assertEqual(decoded["sentry_posture"], 6)
        self.assertEqual(decoded["robot_statuses"], {"heavy": 1, "inf3": 3, "inf4": 0, "sentry": 2})
        self.assertEqual(decoded["armor_reinforcement_mm"], [120, 80, 25])

    def test_old_length_does_not_replace_last_valid_rx(self):
        node = SoftwareProtocolNode()
        node.update_rx_selection({"interference_forced": "red-3"})
        worker = node.rx_worker
        calls = []
        node.add_rx_decoded_callback(lambda command, data: calls.append(command))
        builder = SerialFrameBuilder()
        valid = builder.pack(0x0A04, struct.pack("<HHII", 100, 200, 1, 2))
        invalid = builder.pack(0x0A04, struct.pack("<HHI", 0, 0, 0))
        for raw in (valid, invalid):
            for index in range(0, len(raw), AIR_PAYLOAD_LEN):
                payload = raw[index:index + AIR_PAYLOAD_LEN].ljust(AIR_PAYLOAD_LEN, bytes(1))
                node.sdr_link.send_bytes(WaveType.INFO, pack_air_frame(WaveType.INFO, payload))
                chunk = node.sdr_link.recv_unpacked_bytes()
                worker.feed_unpacked_bytes(chunk.wave_type, chunk.unpacked_bytes)
        self.assertEqual(calls, ["0x0A04"])
        self.assertEqual(node.state.rx["field"]["remain_coins"], 100)
        self.assertFalse(node.state.packets_by_cmd["0x0A04"]["length_valid"])

    def test_information_scheduler_bounds_tail_across_65_seconds(self):
        node = SoftwareProtocolNode()
        worker = node.tx_worker
        parser = SerialFrameDecoder()
        counts = Counter()
        for _ in range(650):
            payload, _ = worker._build_info_payload_cycle()
            self.assertEqual(len(payload), AIR_PAYLOAD_BYTES_PER_CYCLE)
            self.assertLessEqual(len(worker._info_frame_tail), 55)
            for event in parser.feed_events(payload):
                self.assertEqual(event.kind, "frame")
                self.assertTrue(BusinessDecoder.decode(event.frame)["length_valid"])
                counts[event.frame.cmd_id] += 1
        self.assertEqual(set(counts), set(range(0x0A01, 0x0A06)))
        self.assertEqual(set(counts.values()), {585})


if __name__ == "__main__":
    unittest.main()
