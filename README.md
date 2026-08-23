# RMUC2026-NC

RMUC2026-NC 是 RoboMaster 2026 雷达无线链路的软件协议栈与 NanoSDR/GNU Radio 调试工程。

Python 负责规则协议、串口包、空口帧、网页调试台、ZMQ 数据链路、XMLRPC 参数同步和纯软件虚拟 SDR；GNU Radio 负责 GFSK 调制/解调、NanoSDR 硬件访问、频谱/瀑布图显示、功率遥测和原始 IQ 录制。

当前工程保留网页 GUI 调试入口，同时提供 ROS2 包入口，支持纯软件回环、单 SDR 硬件回环、双 TX SDR 调试和 RX 部署测试。

## 目录结构

```text
RMUC2026-NC/
├── rmuc/
│   ├── constants.py        # 规则频点、带宽、调制参数、端口和 CRC 表
│   ├── coder.py            # CRC、串口帧、空口帧、业务包编码/解码
│   ├── state.py            # 运行状态、RF 参数计算、网页状态导出
│   ├── tx.py               # 发送线程、payload 生成、双源 TX 数据推送
│   ├── rx.py               # 接收线程、空口帧解码、业务包更新
│   ├── sdr_link.py         # 虚拟 SDR 与 GNU Radio ZMQ 数据面
│   ├── sdr_control.py      # GNU Radio XMLRPC 控制面与 RX gain 自适应
│   ├── flowgraph_runtime.py # GNU Radio 流图 Python 选择与能力探测
│   ├── node.py             # TX/RX/SDR/GUI 总控协调
│   ├── web_gui.py          # HTTP 服务与 API 路由
│   └── web/index.html      # 网页调试台
├── grc/
│   ├── RMUC2026_NanoSDR_TRX_SIC.grc  # 当前主力 GNU Radio 流图
│   ├── block_preamble_dc_corrector.py
│   └── block_rotating_file_sink.py
├── scripts/
│   ├── rmuc_node.py        # 非 ROS 软件节点启动入口
│   └── rmuc_ros2_node.py   # ROS2 软件节点启动入口
├── msg/                    # ROS2 自定义消息
├── package.xml             # ROS2 包声明
├── CMakeLists.txt          # ROS2 构建与安装配置
├── .gitignore
└── README.md
```

`grc/*.py` 是 GNU Radio Companion 生成的流图脚本，仓库默认忽略；`grc/block_*.py` 是手写自定义块，需要保留在仓库中，供 GRC Python Block 直接导入。

## 运行模式

软件节点由 [scripts/rmuc_node.py](scripts/rmuc_node.py) 启动，支持四种模式：

| 模式 | TX 线程 | RX 线程 | 数据面 | 控制面 | 用途 |
| --- | --- | --- | --- | --- | --- |
| `debug` | 启用 | 启用 | 内存虚拟 SDR | 关闭 | 纯软件协议回环 |
| `loopback` | 启用 | 启用 | GNU Radio ZMQ | XMLRPC | 单机硬件回环 |
| `tx` | 启用 | 关闭 | GNU Radio ZMQ | XMLRPC | 只发射 |
| `rx` | 关闭 | 启用 | GNU Radio ZMQ | XMLRPC | 只接收 |

常用启动方式：

```powershell
python .\scripts\rmuc_node.py --mode debug
python .\scripts\rmuc_node.py --mode loopback
python .\scripts\rmuc_node.py --mode tx
python .\scripts\rmuc_node.py --mode rx
```

非 `debug` 模式下，节点默认尝试守护 GNU Radio 生成脚本。可用以下参数控制：

```powershell
python .\scripts\rmuc_node.py --mode loopback --flowgraph-script grc\RMUC2026_NanoSDR_TRX_SIC.py
python .\scripts\rmuc_node.py --mode loopback --no-flowgraph-watchdog
python .\scripts\rmuc_node.py --mode loopback --flowgraph-python /home/welt/radioconda/bin/python3
```

流图脚本重启后，守护线程会强制同步一次 SDR 参数。
ROS2 或软件节点本体可以运行在系统 Python 中，GNU Radio 流图子进程使用独立的 Radioconda Python；二者通过 ZMQ 和 XMLRPC 通信，不共享 Python 运行时。未使用 `--flowgraph-python` 时，流图解释器固定为 `~/radioconda/bin/python3`，不会扫描其他 Conda 环境、系统 Python 或 `PATH`。

## ROS2 启动方式

ROS2 包名为：

```text
radar_parse_em_wave
```

该包面向外部 launch 或 `ros2 run` 调用，内部仍复用 `rmuc` Python 包的协议、网页 GUI、ZMQ 数据链路和 XMLRPC 控制逻辑。ROS2 启动入口暴露三个业务参数：

| 参数 | 含义 |
| --- | --- |
| `--mode {debug,loopback,tx,rx}` | 选择软件节点运行模式 |
| `--no-flowgraph-watchdog` | 不由本节点守护 GNU Radio 流图，适用于外部单独启动流图的场景 |
| `--flowgraph-python PATH` | 指定运行 GNU Radio 流图的 Python；未指定时使用 `~/radioconda/bin/python3` |

在 ROS2 工作空间中构建：

**注意：本仓库是包文件，需要自行补全工作空间的src目录结构**

**拉取本仓库后需要单独进入gnuradio生成新的流图脚本，再构建ros文件**

面对含有外部 Python 块的流图，需要在生成流图前把包内 `grc` 目录加入 `PYTHONPATH`。先进入当前电脑上的包根目录，再通过 `$PWD` 生成路径，可以避免写死用户名和工作空间位置：

```bash
cd /path/to/radar_parse_em_wave
export PYTHONPATH="$PWD/grc${PYTHONPATH:+:$PYTHONPATH}"
~/radioconda/bin/gnuradio-companion grc/RMUC2026_NanoSDR_TRX_SIC.grc
```

```bash
colcon build --packages-select radar_parse_em_wave
source install/setup.bash
```

直接启动：

```bash
ros2 run radar_parse_em_wave radar_parse_em_wave_node --mode debug
ros2 run radar_parse_em_wave radar_parse_em_wave_node --mode loopback
ros2 run radar_parse_em_wave radar_parse_em_wave_node --mode rx
```

如果流图由外部 launch 或手动方式单独启动，软件节点应关闭流图守护：

```bash
ros2 run radar_parse_em_wave radar_parse_em_wave_node --mode rx --no-flowgraph-watchdog
```

如果流图运行环境安装在 conda 中，可以显式指定：

```bash
ros2 run radar_parse_em_wave radar_parse_em_wave_node --mode loopback \
  --flowgraph-python /home/welt/radioconda/bin/python3
```

未显式指定时，节点只检查 `~/radioconda/bin/python3`。能力探测要求该 Python 能够导入 `gnuradio.gr`、`gnuradio.iio`、`gnuradio.zeromq` 和 `gnuradio.qtgui`；GNU Radio 版本号只写入日志，不参与通过判定。如果固定路径不存在或模块导入失败，节点会跳过流图守护并在网页日志中提示，此时应修复 Radioconda 环境、使用 `--flowgraph-python` 指定正确路径，或通过 `--no-flowgraph-watchdog` 单独启动流图。

### ROS2 话题

节点订阅一个解调参数配置话题：

| 话题 | 消息类型 | 含义 |
| --- | --- | --- |
| `/rmuc/demod_config` | `radar_parse_em_wave/msg/RadarParseEmWaveDemodConfig` | 下发阵营和干扰波等级 |

`RadarParseEmWaveDemodConfig` 字段：

```text
string team
uint8 interference_level
```

`team` 支持 `red`、`blue`、`r`、`b`、`0`、`1` 等常用写法；`interference_level` 会被限制到 `1 ~ 3`。网页 GUI 和 ROS2 会共同修改同一份 SDR 参数快照，其中 ROS2 下发的 RX 解调配置优先级高于网页 GUI：每次收到该话题都会更新网页显示状态，并短时忽略网页周期快照里的旧 RX 选择。若 ROS2 消息导致完整 SDR 快照发生变化，会立即强制同步 SDR；若快照不变，则 30 秒死区内不通知 SDR；超过 30 秒后会额外强制同步一次完整快照，用于防止 SDR 侧参数漂移或重启后状态不一致。没有 ROS2 消息时，网页 GUI 仍按原逻辑控制。

下发示例：

```bash
ros2 topic pub /rmuc/demod_config radar_parse_em_wave/msg/RadarParseEmWaveDemodConfig "{team: blue, interference_level: 2}" --once
```

节点发布六个解包结果话题。发布时机为对应串口包完成 CRC 校验并成功解码的瞬间，不做定时轮询。

| 话题 | 消息类型 | 对应串口包 |
| --- | --- | --- |
| `/rmuc/rx/packet_0x0a01` | `radar_parse_em_wave/msg/RadarParseEmWave0A01RobotPosition` | `0x0A01` 机器人位置 |
| `/rmuc/rx/packet_0x0a02` | `radar_parse_em_wave/msg/RadarParseEmWave0A02RobotHp` | `0x0A02` 机器人血量 |
| `/rmuc/rx/packet_0x0a03` | `radar_parse_em_wave/msg/RadarParseEmWave0A03RobotAmmo` | `0x0A03` 机器人弹量 |
| `/rmuc/rx/packet_0x0a04` | `radar_parse_em_wave/msg/RadarParseEmWave0A04FieldStatus` | `0x0A04` 场地状态 |
| `/rmuc/rx/packet_0x0a05` | `radar_parse_em_wave/msg/RadarParseEmWave0A05RobotBuff` | `0x0A05` 机器人增益与哨兵姿态 |
| `/rmuc/rx/packet_0x0a06` | `radar_parse_em_wave/msg/RadarParseEmWave0A06InterferenceKey` | `0x0A06` 干扰波密钥 |

### 外部 launch 写法

最小 launch 示例：

```python
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(
            package="radar_parse_em_wave",
            executable="radar_parse_em_wave_node",
            name="radar_parse_em_wave_node",
            output="screen",
            arguments=[
                "--mode", "rx",
                "--flowgraph-python", "/home/welt/radioconda/bin/python3",
            ],
        ),
    ])
```

如果外部 launch 同时负责启动 GNU Radio 流图，则建议软件节点使用：

```python
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(
            package="radar_parse_em_wave",
            executable="radar_parse_em_wave_node",
            name="radar_parse_em_wave_node",
            output="screen",
            arguments=["--mode", "rx", "--no-flowgraph-watchdog"],
        ),
    ])
```

外部节点可以直接导入自定义消息：

```python
from radar_parse_em_wave.msg import RadarParseEmWaveDemodConfig
from radar_parse_em_wave.msg import RadarParseEmWave0A01RobotPosition
```

## 端口约定

端口统一从 `53100` 开始递增，定义在 [rmuc/constants.py](rmuc/constants.py)。

| 端口 | 常量 | 方向 | 用途 |
| ---: | --- | --- | --- |
| 53100 | `GUI_DEFAULT_PORT` | 浏览器 -> Python | 网页 GUI |
| 53101 | `TX_DEFAULT_PORT` | Python PUB -> GRC SUB | 主 TX 源 packed bytes |
| 53102 | `TX_SECOND_DEFAULT_PORT` | Python PUB -> GRC SUB | 第二 TX 源 packed bytes |
| 53103 | `RX_INFO_DEFAULT_PORT` | GRC PUB -> Python SUB | 信息波 unpacked bits |
| 53104 | `RX_INTERFERE_DEFAULT_PORT` | GRC PUB -> Python SUB | 干扰波 unpacked bits |
| 53105 | `RX_POWER_TELEMETRY_DEFAULT_PORT` | GRC PUB -> Python SUB | RX 三通道功率 float32 |
| 53106 | `XMLRPC_DEFAULT_PORT` | Python -> GRC | SDR 参数 setter |

主机地址统一为 `127.0.0.1`。如果需要在同一台电脑运行多组节点，可以通过启动参数改端口，但必须同步修改对应流图端口。

## 规则与空口参数

固定调制参数：

| 参数 | 当前值 |
| --- | ---: |
| 调制方式 | 2-GFSK |
| 采样率 | 1,000,000 Hz |
| Samples per symbol | 52 |
| 码率 | 19,230.769 Hz |
| BT | 0.35 |
| Gaussian span | 4 |
| bit 顺序 | MSB-first |

空口帧结构：

```text
8 字节 Access Code
4 字节 Header：00 0F 00 0F
15 字节 Payload
```

Access Code：

| 波形 | Access Code |
| --- | --- |
| 信息波 | `2F 6F 4C 74 B9 14 49 2E` |
| 干扰波 | `16 E8 D3 77 15 1C 71 2D` |

发送线程每个周期生成 9 个空口帧，即 `9 * 27 = 243 B` packed 空口帧数据。默认 `10 Hz` 发送时，单个 TX 源约为 `2430 B/s`；双 TX 源启用后，主源和第二源分别保持约 `2430 B/s`。

## 业务包

信息波承载：

| 命令 ID | 含义 |
| --- | --- |
| `0x0A01` | 机器人位置 |
| `0x0A02` | 机器人血量 |
| `0x0A03` | 机器人弹量 |
| `0x0A04` | 场地状态 |
| `0x0A05` | 机器人增益与哨兵姿态 |

干扰波承载：

| 命令 ID | 含义 |
| --- | --- |
| `0x0A06` | 干扰波密钥 |

信息波发送时，`0x0A01` 到 `0x0A05` 被视为连续字节流填入空口 payload，并周期性重置包顺序和字节偏移，用于覆盖未知官方发射顺序。干扰波发送时，`0x0A06` 在 15 字节 payload 内随机选择 SOF 偏移。

RX 同时兼容两种 `0x0A05`：规则修改前的 36 B payload 和规则修改后的 41 B payload 均标记为正常。36 B 旧包不含 5 个机器人主要状态，解码时统一补 `0`；41 B 新包读取真实状态。`0x0A01` 到 `0x0A06` 如果通过 CRC 但业务 payload 长度异常，会保留实际包长、标记为异常，并用完整零值结构更新缺失字段，避免 RX 线程因字段缺失退出。网页各业务包区域显示实际 payload 长度以及“正常/异常”状态。

## RF 参数

规则 RF 参数集中定义在 `RF_PROFILES`。

| 波形 | 频点 Hz | 带宽 Hz | 默认功率 dBm |
| --- | ---: | ---: | ---: |
| 红方信息波 | 433200000 | 540000 | -60 |
| 蓝方信息波 | 433920000 | 540000 | -60 |
| 红方 1 级干扰波 | 432200000 | 940000 | -10 |
| 红方 2 级干扰波 | 432500000 | 860000 | -10 |
| 红方 3 级干扰波 | 432800000 | 250000 | -10 |
| 蓝方 1 级干扰波 | 434920000 | 940000 | -10 |
| 蓝方 2 级干扰波 | 434620000 | 860000 | -10 |
| 蓝方 3 级干扰波 | 434320000 | 250000 | -10 |

NanoSDR/PlutoSDR Sink 使用 attenuation 控制发射强度，工程中按经验近似：

```text
tx_attenuation = -tx_power_dbm
```

当前主力流图包含两个独立 TX SDR Sink：

| 变量 | 含义 |
| --- | --- |
| `tx_attenuation1` | 主发射源衰减 |
| `tx_attenuation2` | 第二发射源衰减 |

## TX 源策略

网页发送区包含：

- 阵营选择；
- 主发射源选择；
- 是否启用第二发射源；
- 主源功率；
- 第二源功率。

单源模式下，主源可以发送信息波或任意等级干扰波。双源模式下：

- 主源固定承载干扰波；
- 第二源固定承载信息波；
- 两个源使用不同 ZMQ 端口和不同 SDR Sink；
- 第二源默认功率为 `-60 dBm`。

Python 数据链路按物理源分流，而不是按波形分流：

| Python TX 通道 | ZMQ 端口 | GRC 含义 |
| --- | ---: | --- |
| `TxChannel.PRIMARY` | 53101 | 主发射源 |
| `TxChannel.SECONDARY` | 53102 | 第二发射源 |

## RX 选择与中心频点

网页 RX 区只保留两个选择：

- 接收阵营；
- 接收源：1/2/3 级干扰波。

RX 中心频点由 `RX_CENTER_FREQ_MAP` 决定：

| 模式 | RX 中心频点 Hz | 干扰通道 Hz | 信息通道 Hz |
| --- | ---: | ---: | ---: |
| red-1 | 432200000 | 432200000 | 433200000 |
| red-2 | 432500000 | 432500000 | 433200000 |
| red-3 | 433100000 | 432800000 | 433200000 |
| blue-1 | 434920000 | 434920000 | 433920000 |
| blue-2 | 434620000 | 434620000 | 433920000 |
| blue-3 | 434020000 | 434320000 | 433920000 |

当前工程只分三种接收策略：

1. 解调一级干扰波；
2. 解调二级干扰波；
3. 同时保留三级干扰波和信息波解调链路。

## GUI 到 SDR 的同步策略

网页前端维护两份状态：

- 渲染状态：用户操作后立即更新页面显示；
- 同步快照：每 5 秒采集一次页面上的 SDR 控制状态并发送给后端。

同步流程：

1. 用户修改发送源、功率或 RX 选择；
2. 前端立即更新显示状态；
3. 每 5 秒生成完整 SDR 控制快照；
4. `/api/sdr` 一次性提交 TX 控制和 RX 选择；
5. 后端更新 `RuntimeState`；
6. `RuntimeState.build_sdr_params()` 生成完整 SDR 参数快照；
7. `SdrParameterController` 与上一次入队快照比较；
8. 发生变化时，将完整快照放入发送队列；
9. 发送线程每 0.5 秒从队列取一条快照，通过 XMLRPC 调用 GRC setter。

RX gain 不属于普通 5 秒快照。它由功率遥测线程单独计算后，作为 `{"rx_gain": value}` 进入同一个发送队列，从而和其他 SDR 控制量保持顺序下发。

当前 SDR 控制快照字段：

```text
tx_center_freq
tx_attenuation1
tx_attenuation2
tx_mod_info_en
tx_mod_int1_en
tx_mod_int2_en
tx_mod_int3_en
rx_center_freq
rx_interfere_channel_freq
rx_info_channel_freq
rx_int_bw
```

RX gain 独立字段：

```text
rx_gain
```

## 自适应 RX Gain

GRC 通过 ZMQ 发布 3 个 `float32` 功率观测：

- 原始通道平均功率；
- 干扰通道平均功率；
- 信息通道平均功率。

Python 取三者最大值作为 RX gain 调整依据。当前策略：

- gain 范围：`0 ~ 60`；
- 更新周期：至少间隔 `5 s`；
- 死区：由 `sdr_control.py` 中的 `RX_AVG_DEADZONE_LOW_DB` 和 `RX_AVG_DEADZONE_HIGH_DB` 决定；
- 目标：由 `RX_AVG_TARGET_DB` 决定；
- 调整方式：按目标功率差值一步计算下一次 gain，并裁剪到合法范围。

## GNU Radio 主力流图

当前主力流图是：

```text
grc/RMUC2026_NanoSDR_TRX_SIC.grc
```

它包含：

- NanoSDR RX Source；
- 主 TX SDR Sink；
- 第二 TX SDR Sink；
- 主/副 TX ZMQ 输入；
- 干扰波和信息波 RX 解调支路；
- SIC 相关支路；
- RX 功率遥测 ZMQ PUB；
- XMLRPC server；
- 可选原始 IQ 循环录制块。

被禁用的 GRC 块不应随意删除。禁用块通常用于调试对照或后续实验保留。

### 手动打开 GRC 时配置 PYTHONPATH

`block_rotating_file_sink.py` 和 `block_preamble_dc_corrector.py` 是由 Embedded Python Block 导入的外部模块。通过 ROS2 流图守护启动时，程序会自动把流图目录加入 `PYTHONPATH`；手动打开 GNU Radio Companion 时，需要在同一个终端中设置。

推荐先进入当前电脑上的包根目录，再使用 `$PWD` 构造路径。这样不依赖用户名、工作空间名称或包所在的绝对位置：

```bash
cd /path/to/radar_parse_em_wave
source ~/radioconda/bin/activate
export PYTHONPATH="$PWD/grc${PYTHONPATH:+:$PYTHONPATH}"
gnuradio-companion grc/RMUC2026_NanoSDR_TRX_SIC.grc
```

例如包位于默认 ROS2 工作空间时，第一条命令可以写成：

```bash
cd ~/rmuc_ws/src/radar_parse_em_wave
```

也可以基于已构建并 source 的 ROS2 安装前缀启动，不需要知道工作空间的绝对路径：

```bash
package_prefix="$(ros2 pkg prefix radar_parse_em_wave)"
export PYTHONPATH="$package_prefix/share/radar_parse_em_wave/grc${PYTHONPATH:+:$PYTHONPATH}"
~/radioconda/bin/gnuradio-companion \
  "$package_prefix/share/radar_parse_em_wave/grc/RMUC2026_NanoSDR_TRX_SIC.grc"
```

这里需要的是 `PYTHONPATH`，不是 `GRC_BLOCKS_PATH`：当前自定义块已经作为 Embedded Python Block 保存在 `.grc` 中，缺少的是运行 GRC 的 Python 对 `grc/block_*.py` 的模块搜索路径。

## 自定义 GRC Python 块

### `block_rotating_file_sink.py`

按固定时长录制复数 IQ 文件。GRC Python Block 需要写成：

```python
from block_rotating_file_sink import blk
```

关键参数：

| 参数 | 含义 |
| --- | --- |
| `record_prefix` | 录制目录；相对路径以 ROS2 源码包根目录为基准 |
| `sample_rate` | 输入采样率 |
| `segment_seconds` | 单个文件时长 |
| `filename_prefix` | 文件名前缀，需要写成字符串表达式，如 `"rx_wideband"` |
| `dtype` | 保存格式，需要写成字符串表达式，如 `"complex64"` |

文件名格式：

```text
rx_wideband_YYYYMMDD_HHMMSS_0000.cfile
```

当前包含自动切片块的 SIC 流图将 `record_prefix` 配置为 `records`。自定义块会根据自身位于源码树还是安装树，自动定位 `<workspace>/src/<package>` 源码包根目录，因此在默认工作空间中最终写入：

```text
~/rmuc_ws/src/radar_parse_em_wave/records/
```

路径解析规则：

- `records`：相对于 ROS2 源码包根目录，当前默认；
- `records/rx`：同样相对于 ROS2 源码包根目录；
- `~/rmuc_records`：相对于当前用户主目录；
- `/mnt/data/rmuc_records`：绝对路径原样使用。

不要使用依赖进程当前目录的裸路径拼接。ROS2 守护进程会把流图工作目录设为安装后的 `share/<package>/grc`，自定义块的包根目录解析可以避免录制文件误写入 `install` 目录。

以上路径规则只针对自动切片的 `rotating_file_sink`。流图中被禁用的普通定长 File Sink 和历史 File Source 保持原状，不纳入本次路径适配。

### `block_preamble_dc_corrector.py`

基于平衡前导码估计解调 float 波形的 baseline，并输出扣除 baseline 后的 float。当前用于低信噪比下的 DC 校准实验。

GRC Python Block 需要写成：

```python
from block_preamble_dc_corrector import blk
```

## 运行建议

1. 修改 GRC 后，使用 GNU Radio Companion 重新生成对应 `.py` 文件。
2. 非 `debug` 模式运行前，确认 GRC 生成脚本和 Python 节点使用同一组端口。
3. 如果出现 `U`，优先检查 TX ZMQ 是否持续供样、双 TX 端口是否接对、CPU 是否过载。
4. 如果 XMLRPC 参数不生效，先看网页日志中的 `SDR parameter send failed`。
5. 如果 GRC 报 Python Block 参数无法求值，字符串参数需要写成带引号的 Python 字符串。

## 开发约定

- 工程编码统一 UTF-8。
- 代码注释使用中文，GRC 流图注释保持简短英文即可。
- 不提交 GNU Radio 生成的 `grc/*.py`，但提交手写 `grc/block_*.py`。
- 不提交 `.cfile`、`.iq`、`.raw` 等录制数据。
- 禁用的 GRC 块默认视为实验资产，不作为死代码删除。
- Python 代码修改后至少运行 `py_compile` 做语法检查；本机没有 GNU Radio 环境时，跳过真实流图运行测试。
