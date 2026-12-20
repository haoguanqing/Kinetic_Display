# 可编程动态机械显示装置

可扩展二维模拟器 + 8 个实物执行器 · 开发指南 · 2026 年 12 月

## 1. 项目背景与设计目标

这个项目源于互动机械镜（Interactive Mechanical Mirror）：摄像头捕捉经过装置的人，墙面上的机械像素改变状态，从而呈现人的剪影。我们的目标不是复刻翻片式机械镜，而是制作原创的家居动态艺术装置，让表面真正产生高低起伏，呈现传播的波浪、涟漪、流动的光影与立体浮雕。

理想情况下，每个机械像素可以独立伸缩并倾斜，但为每个像素安装多个电机和关节会显著增加机械复杂度。第一版只给每个像素一个直线执行器，利用邻近像素的高度差，通过弹性表面产生视觉上的连续坡度或被动倾斜，不需要主动控制俯仰和横滚。

### 本阶段的范围

- **实物原型：** 8 个独立控制的执行器，排成一条直线（1 × 8）。Kitronik 单元标称行程约 20 mm，实际安全行程需要实测，可能更短。[1–2]
- 先控制单个像素和可重复的波浪，再选择性地测试覆盖在圆滑顶端面板上的弹性蒙皮。
- 优先追求漂亮、有趣的动态视觉效果，而不是低噪声或长时间连续运行。仅做短时间、有人看护的测试。
- **软件模拟器：** 从第一版就支持用户自由配置二维网格行列数；1 × 8 是与实物一致的默认布局，也可模拟 8 × 8、16 × 16、其他任意合理尺寸。不是仅为八个舵机做的工具。
- 暂不做摄像头、人体分割、主动倾斜、正式外壳、自制 PCB 或更大的**实物**阵列；现阶段无需树莓派。

### 跨平台开发与调试（硬性要求）

所有我们自己编写的软件，包括动画引擎、浏览器模拟器、自动化测试、本机服务和 USB 串口硬件驱动，都必须能在 macOS 和 Windows 原生运行。Mac 主要用于开发，Windows 主要用于实物调试，但两台电脑都应能执行相同的日常工作流程。不为不同系统维护两套源码，不依赖 WSL、虚拟机或树莓派。

| 能力 | macOS | Windows |
| --- | --- | --- |
| Python 引擎、服务、自动化测试 | 原生 Python + 相同依赖 | 原生 Python + 相同依赖 |
| Three.js 浏览器模拟器 | 现代浏览器 + Node.js | 现代浏览器 + Node.js |
| USB 控制已配置的 Maestro | pySerial，USB Command Port | pySerial，USB Command Port |
| Maestro 初始配置、固件与厂商图形工具 | 厂商无原生 Control Center | 使用 Pololu Control Center 完成 |

Pololu 官方说明，控制板在 Windows 或 Linux 配置之后，可以在 Mac 上通过 USB 虚拟串口控制。macOS 10.11 及以后需要控制板固件为 1.03 或更高版本。首次配置时使用 Windows，并检查固件版本；配置保存在控制板上。到货后仍须在实际使用的两台电脑上进行 USB 通信验证。[13–15]

**共享代码仓库：** 使用 Git 同步源码、测试、硬件标定数据与依赖清单。明确并统一 Python、Node.js 版本；提交 Python 依赖定义及前端锁文件，每台电脑重新安装本机环境。路径使用 `pathlib`，数据文件使用 UTF-8，以 Python 入口代替依赖特定系统的 shell 脚本。`.venv`、`node_modules`、生成文件和本机串口设置不纳入 Git；不要跨系统复制这些目录。

待工程脚手架及 `requirements.txt` 建立后，在仓库根目录执行：

**macOS（Terminal）：**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest
.venv/bin/python -m serial.tools.list_ports
```

**Windows（PowerShell）：**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m serial.tools.list_ports
```

两台电脑使用选定的相同 Python 3 版本。依赖包括选定的服务框架、pySerial 和 pytest 或同等测试框架。Vite 脚手架和锁文件建立后，两个系统都可在前端目录运行 `npm ci`、`npm run dev`（若 PowerShell 阻止 npm 脚本入口，可使用 `npm.cmd`）。浏览器 URL 与 WebSocket 协议保持一致。这些是拟建立工程的运行命令，并非已有代码仓库。

硬件驱动在运行时枚举串口，通过显式 `--port` 参数指定。标定数据属于执行器与控制板，不属于电脑；将其与每台电脑的串口名称分开保存。不要自动选择第一个串口并启动运动。

### 开发顺序

| 阶段 | 交付目标 |
| --- | --- |
| A · 软件先行 | 跨平台浏览器 3D 模拟器：可配置二维阵列、波浪动画和手动控制，支持裸像素和可选蒙皮预览。 |
| B · 单执行器 | 组装、接线，通过控制器图形界面标定通道 0。 |
| C · 八执行器 | 安装 8 个单元；选用 1 × 8 布局，通过同一个 Frame 接口连接硬件。 |
| D · 表面实验 | 比较裸露的顶端面板与轻微张紧的弹性蒙皮。 |

每一步独立验证成功后，再进入下一步。本文是一份拟实施方案，并非已经完成实物验证的设计。

## 2. 软件先行：浏览器模拟器

等待硬件期间即可开发一个轻量级虚拟原型。推荐使用 Three.js 实现浏览器 3D 视图，小型 Python 进程负责动画逻辑和未来的 USB 驱动。模拟器展示的是目标位置，并非真实力学仿真，也不能证明实物运动效果。[11]

### 共用的数据接口

| 软件层 | 职责 |
| --- | --- |
| 动画引擎（Animation Engine） | 按配置的行列数产生一帧 Frame，初始目标 25 Hz（每 40 ms），每个像素为有限的 [0, 1] 高度。 |
| 模拟器输出（Simulator Output） | 通过本机 WebSocket 发布 JSON。浏览器根据行列数构建网格、将高度映射为虚拟位置，按屏幕刷新率绘制。 |
| 硬件输出（Hardware Output） | 只接受 1 × 8 Frame；利用 8 个通道标定数据将高度换算为 µs，再编码成 Maestro 串口命令。 |

使用单调时钟计量动画经过的秒数，而不是帧数或系统墙钟时间。动画引擎不需要知道 Three.js 或舵机控制板。示例 JSON 帧：

```json
{"t": 0.0, "rows": 1, "cols": 8, "heights": [0.5, 0.85, 1, 0.85, 0.5, 0.15, 0, 0.15]}
```

`Frame` 描述归一化的目标伸缩高度阵列，不是舵机命令。`rows` 和 `cols` 是正整数；`heights` 必须恰好包含 `rows * cols` 个有限的 [0, 1] 数值。使用行优先排列，零起始坐标 `(row, col)` 对应下标 `row * cols + col`。`t` 为经过的秒数。发送前验证尺寸、长度和全部高度值。浏览器可以自由选择实际可渲染的阵列尺寸，仅设资源保护限制避免误分配过大的数组。实物输出在发送任何命令前拒绝所有非 1 × 8 布局，而不是截取大型阵列的一部分。

### 第一个动画

默认在列方向覆盖一个正弦周期，四秒完成一个循环；可同时设置行、列方向的空间相位，让波在任意二维网格上呈现纵向、横向或斜向传播。第一次实物测试时应减小振幅或放慢周期。

```python
import math

def wave_frame(t, rows, cols, period=4.0, cycles_x=1.0, cycles_y=0.0):
    if type(rows) is not int or type(cols) is not int or min(rows, cols) < 1:
        raise ValueError("Grid dimensions must be positive integers")
    if not all(map(math.isfinite, (t, period, cycles_x, cycles_y))) or period <= 0:
        raise ValueError("Invalid wave parameters")
    heights = [
        0.5 + 0.5 * math.sin(
            2 * math.pi * (cycles_x * col / cols + cycles_y * row / rows - t / period)
        )
        for row in range(rows)
        for col in range(cols)
    ]
    return {"t": t, "rows": rows, "cols": cols, "heights": heights}
```

### 建议的实现步骤

工程结构：engine.py 负责波形、时钟和 Frame；outputs.py 定义输出接口及测试记录器；server.py 通过本机 WebSocket 推送帧；web/ 放置浏览器渲染；maestro.py 后续实现串口输出。

可选技术组合：Python 3 + FastAPI/Uvicorn（WebSocket 服务），前端用 Vite + TypeScript + Three.js。浏览器初次连接后读取最新帧；断连时明确显示无数据，重连后恢复。开发时服务只监听 localhost。

先写纯函数 `wave_frame` 和单元测试，再实现本地 WebSocket 和由配置驱动的 3D 网格。切换行列数时重建虚拟实例；最后加入侧光、手动控制、二维蒙皮插值和更多动态效果。

### 浏览器功能

- 显示由行列数决定的伸缩杆和顶端面板；提供行数、列数、像素间距与行程设置（标称 20 mm，待实测后替换）。可旋转视角、添加方向光、切换侧视角。
- 播放/暂停、速度与振幅调节、单像素手动控制、数字目标高度、可选的插值蒙皮预览（单行用曲线，多行用网格）。视觉平滑不得掩盖无效数据。
- 默认仅运行模拟器，不自动连接硬件。行列数可在运行时调整；当实物输出已启用时禁止调整，先安全停止并断开实物输出。
- 大网格优先考虑 Three.js InstancedMesh 等批量渲染方式；在用户设定的资源保护上限内支持可配置尺寸，实际可达帧率与设备性能需要测试。

渲染与动画逻辑分离。测试输出可记录任意尺寸帧；实物驱动仅在选择 1 × 8 布局时消费同样的 Frame，不需要改写动画数学逻辑。

## 3. 硬件与采购清单

Kitronik 套件利用齿轮与齿条将舵机的旋转变为直线伸缩。Pololu Mini Maestro 是现成的 USB 舵机控制板：电脑发送位置命令，控制板产生时序信号，舵机内部完成位置控制。无需自己设计电路板。[1, 3–4]

| 部件 / 数量 | 用途与选购建议 |
| --- | --- |
| 8 × Kitronik 2595 套件 | 包括 FS90 舵机和亚克力传动零件。尽量买同型号。[1–2] |
| 1 × Pololu Mini Maestro 24，#1356（已组装） | USB 舵机控制器，带已安装的插针和舵机电源接线端子。只使用通道 0–7。[3] |
| 1 × USB mini-B 数据线 | 控制板端为 mini-B，电脑端根据接口选 USB-A 或 USB-C。 |
| 1 × 5 V DC / 6 A 稳压电源 | 选择正规、封闭式、安全认证的适配器，配套额定电流足够的 DC 插头/接线。可在正极串联适用的 5 A DC 保险丝。 |
| 底板、螺钉、支架、隔离柱 | 坚固的非导电底板；固定控制板及执行器。另需尺子和螺丝刀。 |
| 万用表、合适的 DC 导线 | 接线前测量电压和极性。导线、端子额定电流须满足实际负载。 |
| 8 个轻质圆滑顶端面板、四向弹力布 | 可选；光滑塑料帽或小面板，可拆卸的布料夹具/框架。第一轮不装蒙皮。 |

### 预算（美元）

估算：8 个套件约 $55–75，已组装控制板约 $55，电源与线材约 $25–45，底板、固定件与可选蒙皮约 $15–30。总计约 $150–205，不含税和运费；下单时重新确认价格及库存。[2–3]

选择 24 通道板是为了方便使用已焊好的插针及电源接线端子，并非这个原型需要 24 个通道。使用现有电脑即可。

## 4. 如何接线和第一次上电

控制板需要逻辑电源，舵机需要电机电源。USB 负责控制板的逻辑供电和数据传输，独立的 5 V 适配器负责舵机供电。舵机的信号线传递目标位置，不是电源线。不要通过电脑 USB 给 8 个舵机供电。[5–6]

| 连接对象 | 连接位置 |
| --- | --- |
| 电脑 USB | Maestro 的 mini-B USB（数据 + 逻辑电源）。 |
| 适配器正极（+5 V） | Maestro 舵机电源端子 +（VSRV），使用额定电流足够的线材；如使用保险丝，串联在正极。 |
| 适配器负极（0 V） | Maestro 舵机电源端子 −（GND）。板内舵机与逻辑电源已共地。 |
| 各通道的舵机三线插头 | 信号通常为橙/黄线；+ 为红线；− 为棕/黑线。务必按实物标记及说明核对。 |
| VSRV=VIN 跳线 | 逻辑由 USB 供电、电机独立供电时，不连接该跳线；此方案不接 VIN。 |

### 为什么用这个电源？

Pololu 实测 FS90 在 6 V 堵转时电流约 0.6 A（并非 5 V 下的保证值）。8 个合计约 4.8 A。5 V / 6 A 稳压电源可作为合理的原型起点，但不是实测总负载。Pololu 技术支持给出的舵机供电轨承载能力约为 6 A；不得超出，并应避免堵转。[4, 10]

### 安全接线顺序

- USB 与适配器均断开，先固定控制板；用万用表的直流电压档测量空载适配器电压、确认极性。不能用电流档直接跨接电源两端。
- 将额定电流合适的电源线接到正负端子，确保无裸露散线、短路。只插入第一个舵机到通道 0，核对方向。
- 插入 USB 并设置控制板，然后确保机械运动路径无障碍，再给舵机上电。不要打开或改造市电适配器；每次改线前均断开两路电源。
- 保留随手可切断的 DC 电源。若卡死、持续嗡鸣、异常升温或有焦味，立即断电。手指、宠物与松散物品远离运动机构。

## 5. 从一个执行器到八个

### A. 标定通道 0 的安全行程

在 Windows 安装 Pololu Maestro Control Center，完成第一次配置并确认实际固件版本不低于 1.03；Mac 不依赖该 GUI。[13]选择 USB Dual Port，通道设为 Servo，启动/Home 行为设为 Off；为了使用示例的 Compact Protocol，关闭 CRC。初始脉宽范围保守地设在 1500 µs 附近，设置适度的速度和加速度限制，并确认设置已保存。[7–9]

- 先不装齿条、不带负载测试裸舵机，将其指令设到约 1500 µs 的中间位置。断电；按照 Kitronik 官方组装说明装配机构，使齿条在中间位置并能自由移动。[1]
- 上电后在 Status 页面小幅调整位置，例如在确保机械安全的前提下测试 1450–1550 µs，观察方向和位移。逐渐扩大范围，但不能碰撞机械限位或卡死；在危险区域之前留出余量。 如需扩大范围，先在控制板设置中小幅调整脉宽限制，保持安全余量。
- 用尺子测量缩回、伸出的位置（mm），记录对应的安全脉宽（µs）。不能从标称舵机角度直接推算安全行程，也不要假设各执行器完全相同。

图形界面显示的是控制板输出/命令的脉宽，并非对齿条实际高度的独立测量。FS90 内部具有位置反馈，但标准三线舵机不会向电脑报告实际齿条高度。

### B. 安装并逐个标定八个执行器

- 在坚固底板上将八个执行器按等间距排成一行，伸缩方向一致。预留运动、走线和顶端面板空间；先实测间距，不急着将尺寸写死在代码里。
- 逐个连接（每次修改接线先断电），从左至右对应通道 0–7，并对每个单元重复安全标定。

| 通道 | 缩回脉宽 | 伸出脉宽 | 安全行程 |
| --- | --- | --- | --- |
| 0 | 实测 µs | 实测 µs | 实测 mm |
| 1–7 | 逐个实测 | 逐个实测 | 逐个实测 |

脉宽端点的大小顺序反映了方向：伸出脉宽可能小于缩回脉宽。在波浪动画前，逐个验证归一化高度 0、0.5、1。若卡阻或电源电压明显下降，应停止。

## 6. 硬件驱动与软件验证

Maestro 可通过 USB Command Port（不是 TTL Port）接收 Compact Protocol 串口命令。使用跨平台 Python + pySerial，通过 `python -m serial.tools.list_ports` 枚举接口。Windows 为 `COMx`，在设备管理器中确认标注 Command Port 的接口；macOS 为 `/dev/cu.usbmodem<number>`，按 Pololu 说明两个接口中编号较小的是 Command Port。USB Dual Port 模式下，串口波特率参数不决定舵机信号周期。[8–9, 13–15]

切换电脑时，先停止程序并关闭串口，在确保机构处于安全状态后关掉舵机供电，再切换 USB；确认端口名称和同一套标定数据后才重新启用。GUI 与控制脚本不要同时控制装置。

Set Target 命令包含 0x84、通道号，以及目标脉宽（单位为四分之一微秒）的低、高各七位。目标值 0 表示关闭舵机脉冲。实物只能使用标定范围内的命令。

```python
import math

def packet(channel, pulse_us):
    if type(channel) is not int or not 0 <= channel < 8:
        raise ValueError("Prototype uses channels 0–7")
    if not math.isfinite(pulse_us):
        raise ValueError("Invalid pulse")
    q = round(pulse_us * 4)
    if not 0 <= q <= 0x3fff:
        raise ValueError("Pulse exceeds protocol range")
    return bytes([0x84, channel, q & 0x7f, (q >> 7) & 0x7f])

assert packet(0, 1500) == bytes.fromhex("84 00 70 2e")

def target_us(height, retracted_us, extended_us):
    if not math.isfinite(height) or not 0 <= height <= 1:
        raise ValueError("Invalid height")
    return retracted_us + height * (extended_us - retracted_us)
```

仅在完成单通道 GUI 标定之后执行下列代码；通道 0 必须无负载、无障碍。脚本要求显式传入 Command Port 与实测的安全低、中、高脉宽，不能依赖默认值。下面的编码函数与脚本需要放进同一个 `bench.py`；两台电脑使用完全相同的 Python 源码。

```python
# bench.py: include packet() above, including its math import.
# Run ONLY after GUI bring-up / calibration, unloaded and mechanically clear.
import argparse
import serial
import time

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True)
    parser.add_argument("--low-us", required=True, type=float)
    parser.add_argument("--center-us", required=True, type=float)
    parser.add_argument("--high-us", required=True, type=float)
    args = parser.parse_args()
    low, mid, high = args.low_us, args.center_us, args.high_us
    if not (0 < low < mid < high):
        parser.error("Use verified, ordered bench pulse limits")
    commands = [packet(0, us) for us in (mid, low, high, mid)]

    with serial.Serial(args.port, 115200, timeout=1, write_timeout=1) as s:
        try:
            for command in commands:
                s.write(command)
                time.sleep(1)
        finally:
            # Best effort only; disabling pulses removes holding torque.
            s.write(packet(0, 0))

if __name__ == "__main__":
    main()
```

在相应系统的虚拟环境中运行 `bench.py --port <实测端口> --low-us <低端点> --center-us <中间值> --high-us <高端点>`（尖括号内容必须替换为实际标定值；Mac 和 Windows 仅端口名称与 Python 路径不同）。示例代码未在实物上运行。异常退出时最后的置零命令只是尽力执行，不保证成功；脉宽置零不是紧急停止，关闭驱动后机构可能因负载而移动。

### 离线及实物验证

- 单元测试：覆盖 1 × 1、1 × 8、8 × 8、16 × 16 和非方形网格；验证尺寸、数量、行优先顺序、周期、相位、无效输入（NaN/越界/长度不匹配）、反向标定、串口字节。用 FakeSerial 记录命令，并验证硬件对非 1 × 8 帧拒绝发送任何指令。
- 先在两台电脑的浏览器中分别用多种网格播放几个周期，检查网格切换、帧传输和蒙皮预览；每帧验证全部目标值。接入实物时选 1 × 8，先低振幅、低速，仅发送标定范围内的位置；出错或断开连接时采取安全停止措施。

首次启用一个已关闭的舵机时，不应依赖速度限制来防止突然运动；务必留出机械间隙。

软件暂停应维持安全目标位置；停止行为必须依据实际负载设计。物理断电是兜底手段，不应假定断开 USB 即可停止运动。

## 7. 蒙皮实验与原型验收

当裸露面板能可靠运动后，比较两种表面设计。两种方式都不需要额外马达或独立的主动倾斜轴。

### 方案 A：弹性蒙皮（优先实验）

在齿条顶端安装光滑、圆角、轻质的小面板或帽状结构。用可拆卸框架将薄的四向弹力布（如 Spandex/Lycra）轻轻张紧在一排面板上。当相邻面板高度不同时，布面会随轮廓起伏，产生连续的斜坡与光影。先从极低预张力、小振幅开始，比较自然光与侧光；只有机构始终运动自如时再增加张力。

### 方案 B：弹性连接的被动倾斜面板

让轻质面板通过柔性转轴或小球铰与执行器连接，并用弹性连接件连接相邻边缘。相邻高度差可能使面板自然倾斜。这个做法需要实测，无法预先保证角度和运动方向；拉力也可能引发侧向负载、旋转、卡死或舵机过载，必要时需对顶端结构增加导向。若运动变差就停止。蒙皮更容易作为第一轮实验。

### 验收标准

- 模拟器：能自由配置二维行列数并手动调节任意像素；在 1 × 8、8 × 8、16 × 16 和非方形布局稳定播放行进波与查看近似蒙皮；两种输出共用 Frame 接口，硬件只接受 1 × 8。上述尺寸是验收样例，不是固定档位。
- 跨平台：两台实际电脑分别通过自动化测试、启动服务和浏览器模拟器；到货后在 Windows 完成一次设置，再分别验证 Mac 与 Windows 的串口枚举、单通道试动和 1 × 8 动画。切换机器无需修改源码。
- 实物：八个单元可在实测安全范围内独立运动；连续演示几个短周期，没有卡死、掉电重启、持续嗡鸣或异常升温。保留可立即切断的电源。
- 视觉：在侧光下分别记录裸露面板和可选蒙皮的效果，比较起伏、光影、流畅度和机械响应；施加张力前验证真实负载下的安全停止及休止状态。

原型完成的标准是可配置尺寸的模拟器能在 Mac 与 Windows 运行、八个实物像素能可靠地进行动画，并且两端共享同一套动画引擎。蒙皮为可选实验；更大的实物阵列、摄像头互动与主动倾斜留待未来。

## 参考资料与实用链接

厂商规格和价格于 2026 年 12 月查询。购买和组装时请以实际套件版本、控制板标记及最新厂商说明为准。下列资料支持部件选型与接口方案，但不代表本原型经过实物测试。

- 1. [Kitronik 2595 Linear Actuator Kit](https://kitronik.co.uk/products/2595-linear-actuator)
- 2. [RobotShop: Kitronik Linear Actuator Micro Servo Kit](https://www.robotshop.com/products/kitronik-linear-actuator-micro-servo-kit)
- 3. [Pololu Mini Maestro 24, model 1356](https://www.pololu.com/product/1356)
- 4. [Pololu: FS90 micro servo specifications](https://www.pololu.com/product/2818/specs)
- 5. [Maestro user guide: wiring and power](https://www.pololu.com/docs/0J40/7.a)
- 6. [Maestro user guide: pinout](https://www.pololu.com/docs/0J40/1.b)
- 7. [Maestro user guide: software and configuration](https://www.pololu.com/docs/0J40/3)
- 8. [Maestro user guide: serial interface](https://www.pololu.com/docs/0J40/5.a)
- 9. [Maestro user guide: serial servo commands](https://www.pololu.com/docs/0J40/5.e)
- 10. [Pololu support: servo power rail current](https://forum.pololu.com/t/mini-maestro-servo-controller-max-current/20233)
- 11. [Three.js documentation: Mesh](https://threejs.org/docs/pages/Mesh.html)
- 12. [MIT Tangible Media Group: inFORM](https://tangible.media.mit.edu/project/inform/)
- 13. [Pololu Maestro: Supported Operating Systems](https://www.pololu.com/docs/0J40/1.d)
- 14. [pySerial: supported platforms](https://pyserial.readthedocs.io/en/latest/pyserial.html)
- 15. [pySerial: serial port discovery](https://pyserial.readthedocs.io/en/stable/tools.html)
- 16. [Python: virtual environments](https://docs.python.org/3/library/venv.html)
