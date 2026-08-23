# -*- coding: utf-8 -*-
"""基于前导码的 FSK 解调基线校准块。

本文件需要放在 grc 目录下，便于 GNU Radio Companion 的 Python Block 直接导入：
_source_code: 'from block_preamble_dc_corrector import blk'
"""

from __future__ import annotations

from collections import deque
import math

import numpy as np
from gnuradio import gr


class blk(gr.sync_block):
    """使用平衡前导码估计解调基线，并从 float 判决波形中减去该基线。

    输入数据应为 FSK/FM 解调后的 float 波形，输出为扣除基线后的 float 波形。
    模块会在符号抽样点上做粗判决，并用已知前导码相关峰更新 baseline。
    """

    def __init__(
        self,
        access_code_hex="2F6F4C74B914492E",
        sps=52,
        sample_offset=-1,
        min_match_ratio=0.82,
        baseline_alpha=0.25,
        max_baseline_step=0.15,
        hold_symbols=512,
        initial_baseline=0.0,
    ):
        """初始化前导码 DC 校准块。

        参数:
            access_code_hex: 前导码字节串，按空口发送顺序填写十六进制文本。
            sps: 每符号采样点数；若放在 Symbol Sync 后，可设为 1。
            sample_offset: 符号内抽样点位置；负数表示自动使用 sps // 2。
            min_match_ratio: 前导码粗判决匹配比例阈值。
            baseline_alpha: 新 baseline 融合系数。
            max_baseline_step: 单次 baseline 最大变化量，防止误锁导致突跳。
            hold_symbols: 前导码失锁后保持 baseline 的符号数量。
            initial_baseline: 初始基线值。
        """
        gr.sync_block.__init__(
            self,
            name="preamble_dc_corrector",
            in_sig=[np.float32],
            out_sig=[np.float32],
        )

        # 参数归一化，保证 GRC 传入字符串或浮点时也能稳定工作。
        self.sps = max(1, int(sps))
        self.sample_offset = self.sps // 2 if int(sample_offset) < 0 else int(sample_offset) % self.sps
        self.min_match_ratio = min(1.0, max(0.0, float(min_match_ratio)))
        self.baseline_alpha = min(1.0, max(0.0, float(baseline_alpha)))
        self.max_baseline_step = max(0.0, float(max_baseline_step))
        self.hold_symbols = max(0, int(hold_symbols))
        self.baseline = float(initial_baseline)

        # 前导码 bit 按 MSB-first 展开，与工程内 packed byte 展开语义保持一致。
        self.access_bits = self._hex_to_msb_bits(str(access_code_hex))
        if not self.access_bits:
            raise ValueError("access_code_hex must contain at least one byte")

        # 环形窗口保存最近一段符号抽样值，用于前导码命中后估计 0/1 电平。
        self.symbol_samples: deque[float] = deque(maxlen=len(self.access_bits))
        self.symbol_bits: deque[int] = deque(maxlen=len(self.access_bits))

        # 运行状态变量：样本计数用于符号抽样，保持计数用于失锁后基线保持。
        self.sample_index = 0
        self.symbols_since_lock = self.hold_symbols + 1
        self.last_match_ratio = 0.0

    def work(self, input_items, output_items):
        """处理一段输入样本，并输出扣除 baseline 后的样本。"""
        in0 = input_items[0]
        out0 = output_items[0]

        for index, sample in enumerate(in0):
            sample_value = float(sample)

            # 在当前 baseline 下先输出修正值，保证数据流实时通过。
            out0[index] = np.float32(sample_value - self.baseline)

            # 只在符号抽样点更新前导码检测窗口，避免逐采样相关造成过大开销。
            if self.sample_index % self.sps == self.sample_offset:
                self._process_symbol_sample(sample_value)

            self.sample_index += 1

        return len(out0)

    def _process_symbol_sample(self, sample_value: float) -> None:
        """处理一个符号抽样点，尝试检测前导码并更新基线。"""
        decided_bit = 1 if sample_value >= self.baseline else 0
        self.symbol_samples.append(sample_value)
        self.symbol_bits.append(decided_bit)
        self.symbols_since_lock += 1

        if len(self.symbol_bits) < len(self.access_bits):
            return

        match_count = sum(
            1 for got_bit, ref_bit in zip(self.symbol_bits, self.access_bits)
            if got_bit == ref_bit
        )
        self.last_match_ratio = match_count / len(self.access_bits)
        if self.last_match_ratio < self.min_match_ratio:
            return

        estimated_baseline = self._estimate_preamble_baseline()
        if estimated_baseline is None:
            return

        self._update_baseline(estimated_baseline)
        self.symbols_since_lock = 0

    def _estimate_preamble_baseline(self) -> float | None:
        """使用已知前导码中 0/1 的抽样电平估计判决中心线。"""
        one_levels = []
        zero_levels = []

        for sample_value, ref_bit in zip(self.symbol_samples, self.access_bits):
            if ref_bit:
                one_levels.append(sample_value)
            else:
                zero_levels.append(sample_value)

        if not one_levels or not zero_levels:
            return None

        # 使用中位数抗单点尖峰；baseline 为 0/1 两个中心电平的中点。
        one_center = float(np.median(np.asarray(one_levels, dtype=np.float32)))
        zero_center = float(np.median(np.asarray(zero_levels, dtype=np.float32)))
        estimated = 0.5 * (one_center + zero_center)

        if not math.isfinite(estimated):
            return None
        return estimated

    def _update_baseline(self, estimated_baseline: float) -> None:
        """融合新的 baseline 估计值，并限制单次变化幅度。"""
        target = (
            (1.0 - self.baseline_alpha) * self.baseline
            + self.baseline_alpha * estimated_baseline
        )
        delta = target - self.baseline

        if self.max_baseline_step > 0.0:
            delta = max(-self.max_baseline_step, min(self.max_baseline_step, delta))

        self.baseline += delta

    @staticmethod
    def _hex_to_msb_bits(access_code_hex: str) -> list[int]:
        """把十六进制前导码按每字节 MSB-first 展开为 bit 列表。"""
        cleaned = "".join(ch for ch in access_code_hex if ch not in " _:-")
        access_bytes = bytes.fromhex(cleaned)
        return [
            (byte_value >> bit_index) & 0x01
            for byte_value in access_bytes
            for bit_index in range(7, -1, -1)
        ]
