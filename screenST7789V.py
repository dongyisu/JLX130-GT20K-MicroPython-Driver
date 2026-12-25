"""Minimal ST7789V display driver and bitmap drawing helpers.
最小化的 ST7789V 屏幕驱动和点阵绘制辅助函数。
"""

import time

from machine import Pin, PWM, SPI


def rgb565(r, g, b):
    """Convert 8-bit RGB values to a 16-bit RGB565 pixel.
    将 8 位 RGB 颜色转换为 16 位 RGB565 像素值。
    """
    # Keep the five most significant red/blue bits and six green bits.
    # 保留红、蓝通道最高 5 位和绿通道最高 6 位。
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


class Backlight:
    """Control the panel backlight using PWM.
    使用 PWM 控制屏幕背光。
    """

    def __init__(self, pin_num=4, freq=1000, active_high=True):
        """Create PWM output and initialize the backlight in the off state.
        创建 PWM 输出，并在关闭状态下初始化背光。
        """
        self.active_high = active_high
        self.pwm = PWM(Pin(pin_num), freq=freq)
        self.off()

    def set_percent(self, pct):
        """Set brightness from 0 to 100 percent.
        将背光亮度设置为 0 到 100 百分比。
        """
        # Clamp input before converting the percentage to a 16-bit PWM duty.
        # 先限制输入范围，再将百分比换算为 16 位 PWM 占空比。
        pct = max(0, min(100, pct))
        duty = int(pct * 65535 / 100)
        if not self.active_high:
            duty = 65535 - duty
        self.pwm.duty_u16(duty)

    def off(self):
        """Turn the backlight off.
        关闭背光。
        """
        self.pwm.duty_u16(0 if self.active_high else 65535)

    def deinit(self):
        """Turn off the backlight and release PWM resources.
        关闭背光并释放 PWM 外设资源。
        """
        self.off()
        self.pwm.deinit()


class ST7789:
    """Minimal SPI driver for an ST7789V display.
    面向 ST7789V 屏幕的最小 SPI 驱动。
    """

    def __init__(
        self,
        spi,
        cs,
        dc,
        rst,
        width=240,
        height=240,
        madctl=0x00,
        inversion_on=True,
    ):
        """Configure the display pins and initialize the controller.
        配置屏幕控制引脚并初始化显示控制器。
        """
        self.spi = spi
        self.cs = cs
        self.dc = dc
        self.rst = rst
        self.width = width
        self.height = height
        self.madctl = madctl
        self.inversion_on = inversion_on

        # Keep the display deselected until a command or data transfer begins.
        # 在开始发送命令或数据前，保持屏幕片选为未选中状态。
        self.cs.init(Pin.OUT, value=1)
        self.dc.init(Pin.OUT, value=0)
        self.rst.init(Pin.OUT, value=1)
        self.reset()
        self.init_display()

    def reset(self):
        """Reset the display controller.
        复位显示控制器。
        """
        # The controller requires a low reset pulse followed by a settling delay.
        # 控制器需要先接收低电平复位脉冲，再等待其稳定。
        self.rst.value(0)
        time.sleep_ms(50)
        self.rst.value(1)
        time.sleep_ms(120)

    def write_cmd(self, cmd):
        """Send one command byte.
        发送一个命令字节。
        """
        # D/C low marks this SPI transfer as an ST7789 command.
        # D/C 为低电平时，ST7789 将 SPI 数据解释为命令。
        self.cs.value(0)
        self.dc.value(0)
        self.spi.write(bytearray([cmd]))
        self.cs.value(1)

    def write_data(self, data):
        """Send display data as an integer byte or bytes-like object.
        发送显示数据；参数可为整数单字节或 bytes-like 对象。
        """
        # D/C high marks this SPI transfer as parameter or pixel data.
        # D/C 为高电平时，ST7789 将 SPI 数据解释为参数或像素数据。
        self.cs.value(0)
        self.dc.value(1)
        if isinstance(data, int):
            self.spi.write(bytearray([data]))
        else:
            self.spi.write(data)
        self.cs.value(1)

    def init_display(self):
        """Run the minimal ST7789V initialization sequence.
        执行 ST7789V 所需的最小初始化命令序列。
        """
        # Reset, wake the panel, select RGB565, and turn on normal display output.
        # 复位并唤醒屏幕，选择 RGB565 格式，最后开启正常显示。
        self.write_cmd(0x01)
        time.sleep_ms(150)
        self.write_cmd(0x11)
        time.sleep_ms(120)
        self.write_cmd(0x3A)
        self.write_data(0x55)
        self.write_cmd(0x36)
        self.write_data(self.madctl)
        self.write_cmd(0x21 if self.inversion_on else 0x20)
        time.sleep_ms(10)
        self.write_cmd(0x13)
        time.sleep_ms(10)
        self.write_cmd(0x29)
        time.sleep_ms(120)

    def set_window(self, x0, y0, x1, y1):
        """Set an inclusive address window for subsequent pixel writes.
        设置后续像素写入所用的闭区间地址窗口。
        """
        # CASET and RASET use big-endian start/end coordinates.
        # CASET 和 RASET 使用大端序的起止坐标。
        self.write_cmd(0x2A)
        self.write_data(bytearray([
            (x0 >> 8) & 0xFF, x0 & 0xFF,
            (x1 >> 8) & 0xFF, x1 & 0xFF,
        ]))
        self.write_cmd(0x2B)
        self.write_data(bytearray([
            (y0 >> 8) & 0xFF, y0 & 0xFF,
            (y1 >> 8) & 0xFF, y1 & 0xFF,
        ]))
        self.write_cmd(0x2C)

    def fill_rect(self, x, y, w, h, color):
        """Fill a clipped rectangle with one RGB565 color.
        用单一 RGB565 颜色填充裁剪到屏幕范围内的矩形。
        """
        # Ignore rectangles that start beyond the lower or right panel edge.
        # 若矩形起点已超出屏幕右侧或下侧边界，则无需绘制。
        if x >= self.width or y >= self.height:
            return
        # Clip the far edges so the address window stays inside the panel.
        # 裁剪矩形的远端边缘，确保地址窗口不超出屏幕。
        w = min(w, self.width - x)
        h = min(h, self.height - y)
        self.set_window(x, y, x + w - 1, y + h - 1)

        # RGB565 pixel bytes are sent high byte first, one scan line at a time.
        # RGB565 像素按高字节优先发送，并逐条扫描行写入。
        line = bytes([(color >> 8) & 0xFF, color & 0xFF]) * w
        self.cs.value(0)
        self.dc.value(1)
        for _ in range(h):
            self.spi.write(line)
        self.cs.value(1)

    def fill(self, color):
        """Fill the full display with one RGB565 color.
        使用单一 RGB565 颜色填满整个屏幕。
        """
        self.fill_rect(0, 0, self.width, self.height, color)


def draw_ascii_glyph_8x16(lcd, bitmap, x, y, scale=2, color=None):
    """Draw an 8x16 row-packed ASCII glyph.
    绘制按行打包的 8×16 ASCII 点阵字模。
    """
    if color is None:
        color = rgb565(255, 255, 255)

    # Merge adjacent set pixels into rectangles to reduce display SPI commands.
    # 将相邻亮点合并为矩形，以减少发送给屏幕的 SPI 命令次数。
    for row, row_bits in enumerate(bitmap):
        col = 0
        while col < 8:
            if not row_bits & (0x80 >> col):
                col += 1
                continue

            run_start = col
            while col < 8 and row_bits & (0x80 >> col):
                col += 1
            lcd.fill_rect(
                x + run_start * scale,
                y + row * scale,
                (col - run_start) * scale,
                scale,
                color,
            )


def draw_packed_glyph(
    lcd, bitmap, size, x, y, scale, color=None, width=None, height=None
):
    """Draw a row-packed glyph, supporting non-square visible dimensions.
    绘制按行打包的字模，并支持非正方形的可见尺寸。
    """
    if color is None:
        color = rgb565(255, 255, 255)
    if width is None:
        width = size
    if height is None:
        height = size
    # Each bitmap row is byte-aligned; the leftmost pixel is stored in bit 7.
    # 点阵每行按整字节对齐；最左侧像素存放在字节的最高位。
    bytes_per_row = (width + 7) // 8
    pixel_on = bytes([(color >> 8) & 0xFF, color & 0xFF])
    pixel_off = bytes([0x00, 0x00])
    lcd.set_window(x, y, x + width * scale - 1, y + height * scale - 1)
    lcd.cs.value(0)
    lcd.dc.value(1)

    # Expand source bits into scaled RGB565 scan lines and stream them to LCD.
    # 将源点阵位展开为缩放后的 RGB565 扫描行，并连续写入屏幕。
    for row in range(height):
        expanded_row = bytearray()
        row_start = row * bytes_per_row
        for col in range(width):
            byte_index = row_start + col // 8
            mask = 0x80 >> (col % 8)
            pixel = pixel_on if bitmap[byte_index] & mask else pixel_off
            for _ in range(scale):
                expanded_row.extend(pixel)
        for _ in range(scale):
            lcd.spi.write(expanded_row)
    lcd.cs.value(1)


def main():
    """Run a standalone color-bar test to verify the display and wiring.
    运行独立的彩条测试，以验证屏幕和接线是否正常。
    """
    # These pins match the JLX130 board wiring documented in the project README.
    # 这些引脚对应项目 README 中记录的 JLX130 接线。
    backlight = Backlight(pin_num=4, freq=1000, active_high=True)
    spi = SPI(
        2,
        baudrate=20_000_000,
        polarity=0,
        phase=0,
        sck=Pin(18),
        mosi=Pin(23),
        miso=Pin(19),
    )
    lcd = ST7789(
        spi=spi,
        cs=Pin(5, Pin.OUT, value=1),
        dc=Pin(16),
        rst=Pin(17),
        width=240,
        height=240,
        madctl=0x00,
        inversion_on=True,
    )
    backlight.set_percent(50)

    # Different full-height bars make color order and panel operation visible.
    # 用不同的全高色条检查颜色顺序和屏幕工作状态。
    colors = (
        rgb565(255, 0, 0),
        rgb565(255, 128, 0),
        rgb565(255, 255, 0),
        rgb565(0, 255, 0),
        rgb565(0, 255, 255),
        rgb565(0, 0, 255),
        rgb565(180, 0, 255),
        rgb565(255, 255, 255),
    )
    bar_width = lcd.width // len(colors)
    for index, color in enumerate(colors):
        x = index * bar_width
        width = lcd.width - x if index == len(colors) - 1 else bar_width
        lcd.fill_rect(x, 0, width, lcd.height, color)
    print("ST7789V color-bar display test complete.")


if __name__ == "__main__":
    # Running this module directly tests only the display, without the font ROM.
    # 直接运行本模块只测试屏幕，不依赖字库 ROM。
    main()
