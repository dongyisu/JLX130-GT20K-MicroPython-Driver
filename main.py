"""Display a compact, single-page native-size ROM font test.
显示紧凑的单页原生字号字库测试画面。
"""
from machine import Pin, SPI

from gt20k import (
    ASCII_GLYPH_HEIGHT,
    ASCII_GLYPH_WIDTH,
    GT20KFontROM,
    HANZI_SIZES,
    hanzi_glyph_dimensions,
)
from screenST7789V import (
    Backlight,
    ST7789,
    draw_ascii_glyph_8x16,
    rgb565,
)


# These strings are sent directly to the Unicode-aware GT20K driver.
# 这些字符串会直接交给支持 Unicode 的 GT20K 驱动读取。
HANZI_CODES = (
    "中文字体显示芯片读取汉字点阵屏幕测试欢迎"
    "使用晶联讯字库驱动程序正常工作科技创新电"
    "子电路单片机编码地址数据传输速度效果连接"
    "颜色红绿蓝青紫黄白黑春夏秋冬风花雪月山川"
    "河流天地人间中国人民生活学习工作文化艺术"
)
FINAL_SLOGAN = "永不止步开发"
# Each 30-character line occupies the full 240-pixel width at 8 pixels per glyph.
# 每行 30 个字符；每字宽 8 像素，正好铺满 240 像素屏幕。
ASCII_LINES = (
    "ASCII 8x16 ABCDEFGHIJKLMNOPQRS",
    "ESP32 WXYZABCDEFGHIJKLMNOPQRST",
    "abcdefghijklmnopqrstuvwxyzABCD",
)

# The colors below are reused for the background, labels, and test bars.
# 以下颜色用于背景、字号标签和测试色条。
BLACK = rgb565(0, 0, 0)
WHITE = rgb565(255, 255, 255)
RED = rgb565(255, 0, 0)
COLOR_BARS = (
    rgb565(255, 0, 0),
    rgb565(0, 255, 0),
    rgb565(0, 0, 255),
    rgb565(0, 255, 255),
    rgb565(255, 0, 255),
    rgb565(255, 255, 0),
)
HANZI_COLORS = {
    12: rgb565(0, 255, 255),
    16: WHITE,
    24: rgb565(0, 255, 0),
    32: rgb565(255, 255, 0),
}
def load_ascii_glyphs(font_rom, codes):
    """Read each unique requested printable ASCII glyph.
    读取请求中每个不同的可打印 ASCII 字模。
    """
    return {
        code: font_rom.read_ascii_glyph(code)
        for code in set(codes)
    }


def load_hanzi_rows(font_rom):
    """Read compact two-row samples for each supported Hanzi size.
    为每种支持的汉字字号读取两行紧凑样本。
    """
    bitmaps = {}
    for size in HANZI_SIZES:
        dimensions = hanzi_glyph_dimensions(size)
        if size == 32:
            rows = (HANZI_CODES[:6], FINAL_SLOGAN)
        elif size == 24:
            rows = (HANZI_CODES[:8], HANZI_CODES[8:18])
        elif size == 16:
            rows = (HANZI_CODES[:12], HANZI_CODES[12:27])
        else:
            rows = (HANZI_CODES[:16], HANZI_CODES[16:36])
        bitmaps[size] = [
            font_rom.read_hanzi_text(row, dimensions)
            for row in rows
        ]
    return bitmaps


def draw_color_bars(lcd, y=0, height=8):
    """Draw RGB primary and secondary bars at the requested vertical position.
    在指定的垂直位置绘制 RGB 原色和补色色条。
    """
    bar_width = lcd.width // len(COLOR_BARS)
    for index, color in enumerate(COLOR_BARS):
        x = index * bar_width
        width = lcd.width - x if index == len(COLOR_BARS) - 1 else bar_width
        lcd.fill_rect(x, y, width, height, color)


def draw_ascii_line(lcd, bitmaps, text, x, y, color=WHITE):
    """Draw a native-size ASCII line and reject strings wider than the panel.
    按原生字号绘制 ASCII 行；若字符串超出屏幕范围则报错。
    """
    if x < 0 or x + len(text) * ASCII_GLYPH_WIDTH > lcd.width:
        raise ValueError("ASCII line does not fit the display: %s" % text)
    if y < 0 or y + ASCII_GLYPH_HEIGHT > lcd.height:
        raise ValueError("ASCII line is outside the display.")
    for index, character in enumerate(text):
        bitmap = bitmaps.get(ord(character))
        if bitmap is None:
            raise ValueError(
                "ASCII glyph was not loaded: 0x%02X" % ord(character)
            )
        draw_ascii_glyph_8x16(
            lcd,
            bitmap,
            x + index * ASCII_GLYPH_WIDTH,
            y,
            scale=1,
            color=color,
        )


def draw_hanzi_row(lcd, bitmaps, size, y, x_start=None):
    """Render one row of native-size glyphs, optionally at a fixed x position.
    绘制一行原生字号汉字，可指定起始横坐标。
    """
    width, height = hanzi_glyph_dimensions(size)
    bytes_per_row = (width + 7) // 8
    row_width = len(bitmaps) * width
    if x_start is None:
        x_start = (lcd.width - row_width) // 2
    if x_start < 0 or x_start + row_width > lcd.width:
        raise ValueError("Hanzi row does not fit the display.")
    if y < 0 or y + height > lcd.height:
        raise ValueError("Hanzi row is outside the display.")
    color = HANZI_COLORS[size]
    pixel_on = bytes([(color >> 8) & 0xFF, color & 0xFF])
    pixel_off = bytes([(BLACK >> 8) & 0xFF, BLACK & 0xFF])
    lcd.set_window(
        x_start, y, x_start + row_width - 1, y + height - 1
    )
    lcd.cs.value(0)
    lcd.dc.value(1)

    # Expand each packed glyph row into RGB565 pixels for one SPI scan line.
    # 将压缩字模的每一行展开为 RGB565 像素，并按屏幕扫描行写入 SPI。
    for glyph_y in range(height):
        pixels = bytearray(row_width * 2)
        for glyph_index, bitmap in enumerate(bitmaps):
            source_row = glyph_y * bytes_per_row
            glyph_x_start = glyph_index * width * 2
            for glyph_x in range(width):
                value = bitmap[source_row + glyph_x // 8]
                pixel = pixel_on if value & (0x80 >> (glyph_x % 8)) else pixel_off
                pixel_offset = glyph_x_start + glyph_x * 2
                pixels[pixel_offset:pixel_offset + 2] = pixel
        lcd.spi.write(pixels)
    lcd.cs.value(1)


def draw_hanzi_page(lcd, ascii_bitmaps, hanzi_bitmaps, y):
    """Draw size labels inline with two native-size rows per Hanzi size.
    每种汉字字号绘制两行原生字形，并在旁边标注尺寸。
    """
    for size in HANZI_SIZES:
        width, height = hanzi_glyph_dimensions(size)
        label = "%dx%d" % (width, height)
        draw_ascii_line(lcd, ascii_bitmaps, label, 4, y, color=RED)
        row_bitmaps = hanzi_bitmaps[size]
        draw_hanzi_row(lcd, row_bitmaps[0], size, y, x_start=48)
        y += max(height, ASCII_GLYPH_HEIGHT)
        draw_hanzi_row(lcd, row_bitmaps[1], size, y)
        y += height

    if y > lcd.height:
        raise ValueError("Font test layout exceeds display height: y=%d." % y)
    return y


def main():
    """Initialize both SPI devices and render the complete font test page.
    初始化屏幕和字库 ROM，并绘制完整的字库测试页面。
    """
    # Start the LCD at display speed; the font ROM is read more slowly below.
    # 先以屏幕所需的高速初始化 LCD；随后会降低频率读取字库 ROM。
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

    # Lower the shared SPI clock for reliable communication with the font ROM.
    # 降低共用 SPI 时钟，以便可靠地与字库 ROM 通信。
    spi.init(
        baudrate=1_000_000,
        polarity=0,
        phase=0,
        sck=Pin(18),
        mosi=Pin(23),
        miso=Pin(19),
    )
    font_rom = GT20KFontROM(spi, Pin(22, Pin.OUT, value=1))
    jedec_id = font_rom.verify_jedec_id()
    print("GT20K JEDEC ID:", " ".join("%02X" % value for value in jedec_id))

    # Load only ASCII glyphs used by the three lines and size labels.
    # 只读取三行 ASCII 内容及尺寸标签实际用到的字模。
    ascii_codes = set(
        ord(character) for line in ASCII_LINES for character in line
    )
    for size in HANZI_SIZES:
        width, height = hanzi_glyph_dimensions(size)
        label = "%dx%d" % (width, height)
        ascii_codes.update(ord(character) for character in label)
    ascii_bitmaps = load_ascii_glyphs(font_rom, ascii_codes)
    hanzi_bitmaps = load_hanzi_rows(font_rom)

    # Restore the faster LCD clock before sending pixels to the display.
    # 向屏幕发送像素前，恢复较高的 LCD SPI 时钟。
    spi.init(
        baudrate=20_000_000,
        polarity=0,
        phase=0,
        sck=Pin(18),
        mosi=Pin(23),
        miso=Pin(19),
    )
    lcd.fill(BLACK)
    draw_color_bars(lcd)
    draw_ascii_line(lcd, ascii_bitmaps, ASCII_LINES[0], 0, 8)
    draw_ascii_line(
        lcd, ascii_bitmaps, ASCII_LINES[1], 0, 24, color=rgb565(0, 255, 255)
    )
    draw_ascii_line(
        lcd, ascii_bitmaps, ASCII_LINES[2], 0, 40, color=rgb565(255, 255, 0)
    )
    bars_y = draw_hanzi_page(
        lcd, ascii_bitmaps, hanzi_bitmaps, 40 + ASCII_GLYPH_HEIGHT
    )
    draw_color_bars(lcd, bars_y, lcd.height - bars_y)
    print(
        "Single-page test: three native 8x16 ASCII lines and two native rows "
        "for each Chinese size."
    )


if __name__ == "__main__":
    # Run the screen demonstration when this file is launched as main.py.
    # 直接运行 main.py 时启动屏幕演示。
    main()
