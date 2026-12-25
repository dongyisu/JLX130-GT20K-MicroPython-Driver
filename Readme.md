# ESP32 + JLX130-026 (1.3" 240×240 ST7789) MicroPython 刷机与接线说明

本项目代码按 MIT 许可证发布，详见 [LICENSE](./LICENSE)。字库 ROM 转储（例如 `fontrom.bin`、`fontrom.rle`）不属于本项目发布内容；ROM 内置字库可能受第三方版权限制。

## 硬件概述
- **屏幕模块**：晶联讯 JLX130-026（1.3 寸 IPS TFT 彩屏，240×240 分辨率，驱动芯片常见为 ST7789，供电与逻辑电平 **3.3V**；背面 `U1` 为外挂字库芯片，底部 4 个孔为机械固定/空焊盘，不参与电路）。
- **当前阶段**：屏幕接口与外挂字库接口均已接线；ASCII 字符及 GB2312 汉字地址规律已有屏幕验证。`screenST7789V.py` 是独立的最小 ST7789V 屏幕驱动；`gt20k.py` 是轻量 ROM 驱动，需要直接传入 Unicode 中文时再配合可选的 `gb2312_map.py` 映射表使用。`main.py` 是字库屏幕测试示例。

## ESP32 接线表（5～12 脚，VSPI）

| 屏幕引脚 | 丝印 | 功能 | 接 ESP32 引脚 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| **5** | `LEDA` | 背光正极 | `D4` | 先接 `3V3` 常亮测试；需 PWM 调光可改接 `D4` |
| **6** | `VSS` | 地（GND） | `GND` | 与 ESP32 共地 |
| **7** | `VDD` | 电源正极 | `3V3` | **严禁接 `VIN` / 5V** |
| **8** | `SCK` | SPI 时钟 | `D18` | VSPI SCLK |
| **9** | `SDA` | SPI 数据（MOSI） | `D23` | VSPI MOSI |
| **10** | `RS` | 数据/命令（DC） | `D16` | 避开 `D2` / `D15` 启动脚 |
| **11** | `RST` | 复位 | `D17` | 低电平复位 |
| **12** | `CS` | 片选 | `D5` | VSPI CS0 |

## 外挂字库接线（ROM 接口）

字库与屏幕共用 SPI 时钟和 MOSI，MISO 与片选单独连接：

| 屏幕引脚 | 丝印 | 功能 | 接 ESP32 引脚 |
| :--- | :--- | :--- | :--- |
| **1** | `ROM-IN` | SPI MOSI | `D23` |
| **2** | `ROM-OUT` | SPI MISO | `D19` |
| **3** | `ROM-SCK` | SPI 时钟 | `D18` |
| **4** | `ROM-CS` | 字库片选 | `D22` |

GT20K 规格表列出 8×16 ASCII 字体的起始地址为 `0x1DD780`，字符范围 `0x20–0x7F`，共 96 个字符；每个字模 16 字节。按该地址表，字符地址为 `0x1DD780 + (code - 0x20) × 16`。字模按行存储，最高位对应最左像素。此前驱动的地址计算偏移了 2 字节，现已按规格修正，并已在屏幕上验证显示正常。

ROM 的 JEDEC ID 为 `5E 40 15`，容量为 2 MiB（`0x000000–0x1FFFFF`）。其它尺寸和字体风格的 ASCII 表使用不同起始地址；读取时必须使用规格中对应的表。

## GT20K ROM 驱动与屏幕测试

- `gt20k.py`：轻量专用 SPI ROM 驱动，提供 JEDEC ID 检查、边界检查、规格地址 `0x1DD780` 对应的 96 字符 ASCII 8×16 字模读取，以及 GB2312 符号/汉字区官方可见点阵尺寸 11×12、15×16、24×24、32×32 字模读取。ASCII 编码范围为 `0x20–0x7F`，每个字模 16 字节；地址公式为 `ASCII_BASE + (code - 0x20) × 16`。规格中的 846 个符号码位对应 `A1A1–A9FE` 的 9×94 个 ROM 槽位，6763 个汉字位于 `B0A1–F7FE`。直接 Unicode 输入由可选的 `gb2312_map.py` 提供转换数据：标准 GB2312 为 682 个符号槽位提供 Unicode 映射，6763 个汉字均可直接输入；未分配码位仍可用整数 GB2312 码读取 ROM 槽位。`read_hanzi_glyph(character, (width, height))` 可传入一个 Unicode 字符或整数码位；`read_hanzi_text(text, size)` 可读取一串汉字/符号并返回字模列表。要使用 Unicode 字符接口时，将 `gb2312_map.py` 与 `gt20k.py` 放在同一目录；只使用整数码位接口时不需要映射表。旧的表高 `12`、`16`、`24`、`32` 调用仍兼容。字模地址按 846 个符号槽位后接汉字区计算，以已验证的“中” (`D6D0`) 为锚点；固定步长寻址是已验证模型，不代表逐字确认了整个 ROM 字库。
- 驱动调用示例：字库驱动只负责读取点阵；还要初始化 LCD 并调用绘图函数，字形才会出现在屏幕上。以下完整示例显示一个放大的“中”。它直接以 `chr(0x4E2D)` 构造 Unicode 字符，不依赖终端传输中文；运行时需同时上传 `screenST7789V.py`、`gt20k.py` 和 `gb2312_map.py`。

  **在 MicroPython REPL 中整块运行（已验证）：**
  1. 将下方代码块中的代码完整复制。
  2. 在 REPL 提示符 `>>>` 下按 `Ctrl+E`，进入粘贴模式。
  3. 粘贴代码，确认最后一行也已完整出现。
  4. 按 `Ctrl+D` 执行；屏幕应显示放大的“中”。

  如果代码被截断、停在续行提示符 `...`，或行尾有未闭合的 `(`，表示终端没有完整送入代码。按 `Ctrl+C` 取消当前输入，然后重试粘贴模式。若终端不支持 `Ctrl+E` 粘贴模式，将代码保存为 `.py` 文件，再用 `mpremote connect COMx run 文件名.py` 运行。
  ```python
  from machine import Pin, SPI
  from gt20k import GT20KFontROM
  from screenST7789V import Backlight, ST7789, draw_packed_glyph, rgb565

  spi = SPI(2, baudrate=20_000_000, polarity=0, phase=0,
            sck=Pin(18), mosi=Pin(23), miso=Pin(19))
  lcd = ST7789(
      spi, Pin(5, Pin.OUT, value=1), Pin(16), Pin(17),
      width=240, height=240, madctl=0x00, inversion_on=True
  )
  backlight = Backlight(pin_num=4, freq=1000, active_high=True)
  backlight.set_percent(50)

  # Use a lower SPI clock for the font ROM.
  spi.init(baudrate=1_000_000, polarity=0, phase=0,
           sck=Pin(18), mosi=Pin(23), miso=Pin(19))
  font = GT20KFontROM(spi, Pin(22, Pin.OUT, value=1))
  font.verify_jedec_id()
  zhong = font.read_hanzi_glyph(chr(0x4E2D), (11, 12))

  # Restore the LCD SPI clock, then draw the glyph.
  spi.init(baudrate=20_000_000, polarity=0, phase=0,
           sck=Pin(18), mosi=Pin(23), miso=Pin(19))
  lcd.fill(rgb565(0, 0, 0))
  draw_packed_glyph(
      lcd, zhong, 12, 76, 72, 8,
      color=rgb565(255, 255, 255), width=11, height=12
  )
  ```
  这里 `read_hanzi_glyph()` 只返回字节点阵，不会自动操作屏幕；`draw_packed_glyph()` 才负责绘制。如果屏幕没有显示，请确认以上三个模块都已上传、接线与前文相符，并确认运行了整段代码。可用 `ord(character)` 检查直接输入的字符：“中”应为 `0x4E2D`，问号为 `0x003F`；驱动无法将被终端替换成问号的字符还原。
- `main.py` 直接用 `"中"` 和 `"永不止步开发"` 调用 Unicode 接口并把读取的字模绘制到屏幕；使用此测试程序时需同时上传 `gb2312_map.py`，调用者无需知道汉字对应的 GB2312 码位。
- `main.py`：显示一张紧凑的单页测试图。顶部为窄 RGB 原色/补色条；ASCII 以原生 8×16 字体显示三行满宽内容，保留 `240x240` 分辨率和 `ESP32` 型号信息，并展示完整的大写、小写字母表；每行 30 个字符，覆盖 240 像素宽度。中文的 11×12、15×16、24×24、32×32 字号标记分别放在各组第一行左侧，字形以原生尺寸排为两行；末组的第二行直接从字符串 `"永不止步开发"` 读取并以 32×32 显示。屏幕底部剩余区域用顶部相同的彩色栅条填满。不同尺寸使用不同颜色。
- `ascii_font_test.py`：按规格中的 8×16 ASCII 字库地址读取 `0x20–0x7F` 共 96 个字模，并以十六进制码位独立标注成 12×8 表格；`%` 使用洋红色突出。串口输出空格、`%`、数字、字母及边界字符的读取地址和原始字节，方便排查 ROM 字模地址。上传此文件及 `screenST7789V.py`、`gt20k.py` 后运行 `mpremote connect COMx run ascii_font_test.py`。
- 将 `main.py`、`screenST7789V.py`、`gt20k.py`、`gb2312_map.py` 一并复制到 ESP32 文件系统，然后运行 `mpremote connect COMx run main.py`（将 `COMx` 替换为实际端口）。测试会先检查 ROM ID `5E 40 15`，通过后显示静态单页测试图。
- `screenST7789V.py` 本身也可独立运行：上传该单文件后执行 `mpremote connect COMx run screenST7789V.py`，驱动会初始化屏幕并显示彩色栅条，用于单独确认 ST7789 接线与点亮。
- 接线沿用本页上方的接线表：LCD CS `D5`、ROM CS `D22`、共享 SPI SCK/MOSI/MISO `D18/D23/D19`，LCD DC/RST `D16/D17`，背光 `D4`。

官方规格列出的汉字可见点阵尺寸为 11×12、15×16、24×24、32×32。点阵按行存储，每行从最高位开始由左向右读取；11×12 每行占 2 字节，低 5 位为行填充；15×16 每行 2 字节，最低 1 位为行填充；24×24 每行 3 字节；32×32 每行 4 字节。对应每字节数仍为 24、32、72、128。四种尺寸各自使用独立字模表地址；变更可见宽度不会改变 ROM 地址或字模步长。之前的 12×12、16×16 观察实际多显示了一列空白填充像素。

“中”（GB2312 `D6 D0`）和“文”（`CE C4`）在 11×12 表中的已验证地址差为 `0x47A0 = 764 × 24`，在 15×16 表中的地址差为 `0x5F80 = 764 × 32`。两字符行列序索引差为 764；“国”（`B9 FA`）按同一公式推算的四种尺寸地址也均在屏幕显示正确。当前支持的工作假设为：在 GB2312 汉字区 `B0A1–F7FE` 中，`地址(字符) = 地址(中) + (汉字区行列索引(字符) - 汉字区行列索引(中)) × 每字节数`，其中汉字区行列索引为 `(高字节 - 0xB0) × 94 + (低字节 - 0xA1)`。这只说明已测字符和地址间隔符合该规律；跨行、字库表边界及所有字符仍需固定码位测试，不应视为整个 ROM 的完整格式说明。

按“中”地址反推，GB2312 符号及汉字连续表的候选范围（符号区 `A1A1–A9FE` 的 846 个槽位在前，汉字区 `B0A1–F7FE` 在后）分别为：11×12 `0x000000–0x02C9CF`，15×16 `0x02C9D0–0x06818F`，24×24 `0x068190–0x0EDEFF`，32×32 `0x0EDF00–0x1DBDFF`。其中汉字部分先前单独推算的范围起点分别是 `0x004F50`、`0x033390`、`0x076F80`、`0x108600`。这些范围是根据已验证锚点和连续行列索引外推的工作模型；起点/终点及连续排列尚未对整个 ROM 逐字确认，目前也不能断言 ROM 里只有这些表或 ASCII 与汉字之间没有其他数据区。

用户已明确辨认并确认 8 个码位（`B0A1`、`B0FE`、`B1A1`、`B9FA`、`CEC4`、`D6D0`、`D7F9`、`D8A1`）在四种尺寸都正确，共 32 个字形实例；另有 144 个每行首尾码位的四尺寸图案均已在屏幕显示。144 个边界样本支持 GB2312 汉字区按固定字节数连续寻址的模型，但未逐一辨认这些边界图案，也未验证各行中间的 6,624 个码位，因此不能说 6,768 个汉字都已逐字确认；其他 ROM 区域和字库仍未完整识别。

## 参考资料
http://www.jlxlcd.cn/upload/file/20200824151706863.pdf
<img width="760" height="667" alt="image" src="https://github.com/user-attachments/assets/3113d854-9dda-42d9-8343-2fa74db3843b" />
