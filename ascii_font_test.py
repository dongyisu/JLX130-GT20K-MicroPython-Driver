"""Display and inspect the GT20K 8x16 ASCII glyph table.
显示并检查 GT20K 的 8×16 ASCII 字模表。
"""

from machine import Pin, SPI

from gt20k import (
    ASCII_BASE,
    ASCII_GLYPH_BYTES,
    ASCII_GLYPH_HEIGHT,
    GT20KFontROM,
)
from screenST7789V import Backlight, ST7789, rgb565


FIRST_CODE = 0x20
GLYPH_COUNT = 96
LAST_CODE = FIRST_CODE + GLYPH_COUNT - 1
GRID_COLUMNS = 12
GRID_ROWS = 8
CELL_WIDTH = 20
CELL_HEIGHT = 27
GRID_TOP = 4

BLACK = rgb565(0, 0, 0)
WHITE = rgb565(255, 255, 255)
CYAN = rgb565(0, 255, 255)
MAGENTA = rgb565(255, 0, 255)

# A tiny fixed-width hex font keeps code labels independent of the ROM under test.
# 使用固定的小型十六进制点阵显示编号，避免标签依赖正在测试的字库。
HEX_DIGITS = {
    0x0: (0b111, 0b101, 0b101, 0b101, 0b111),
    0x1: (0b010, 0b110, 0b010, 0b010, 0b111),
    0x2: (0b111, 0b001, 0b111, 0b100, 0b111),
    0x3: (0b111, 0b001, 0b111, 0b001, 0b111),
    0x4: (0b101, 0b101, 0b111, 0b001, 0b001),
    0x5: (0b111, 0b100, 0b111, 0b001, 0b111),
    0x6: (0b111, 0b100, 0b111, 0b101, 0b111),
    0x7: (0b111, 0b001, 0b010, 0b010, 0b010),
    0x8: (0b111, 0b101, 0b111, 0b101, 0b111),
    0x9: (0b111, 0b101, 0b111, 0b001, 0b111),
    0xA: (0b010, 0b101, 0b111, 0b101, 0b101),
    0xB: (0b110, 0b101, 0b110, 0b101, 0b110),
    0xC: (0b111, 0b100, 0b100, 0b100, 0b111),
    0xD: (0b110, 0b101, 0b101, 0b101, 0b110),
    0xE: (0b111, 0b100, 0b110, 0b100, 0b111),
    0xF: (0b111, 0b100, 0b110, 0b100, 0b100),
}


def color_pixel(row, x, color):
    """Set one RGB565 pixel in a scanline buffer.
    在扫描行缓冲区中设置一个 RGB565 像素。
    """
    offset = x * 2
    row[offset] = (color >> 8) & 0xFF
    row[offset + 1] = color & 0xFF


def draw_hex_digit(row, x, y, scan_y, value, color):
    """Draw one 3x5 hexadecimal digit into the current scanline.
    将一个 3×5 十六进制数字绘制到当前扫描行。
    """
    digit_row = scan_y - y
    if not 0 <= digit_row < 5:
        return
    bits = HEX_DIGITS[value][digit_row]
    for column in range(3):
        if bits & (0x04 >> column):
            color_pixel(row, x + column, color)


def load_ascii_table(font_rom):
    """Read all 96 slots listed for ASCII fonts in the supplied specification.
    读取规格截图中 ASCII 字体列出的全部 96 个字模槽位。
    """
    bitmaps = []
    for code in range(FIRST_CODE, LAST_CODE + 1):
        bitmap = font_rom.read_ascii_glyph(code)
        if len(bitmap) != ASCII_GLYPH_BYTES:
            raise ValueError("Bad glyph length for code 0x%02X" % code)
        bitmaps.append(bitmap)
    return bitmaps


def draw_ascii_chart(lcd, bitmaps):
    """Draw all glyphs in code order with independent hexadecimal labels.
    按编码顺序绘制全部字模，并用独立的十六进制编号标注。
    """
    if len(bitmaps) != GLYPH_COUNT:
        raise ValueError("Expected 96 glyph slots, got %d" % len(bitmaps))

    lcd.set_window(0, 0, lcd.width - 1, lcd.height - 1)
    lcd.cs.value(0)
    lcd.dc.value(1)
    for scan_y in range(lcd.height):
        row = bytearray(lcd.width * 2)
        cell_row = (scan_y - GRID_TOP) // CELL_HEIGHT
        if 0 <= cell_row < GRID_ROWS:
            cell_top = GRID_TOP + cell_row * CELL_HEIGHT
            glyph_row = scan_y - cell_top
            label_y = cell_top + 18
            for column in range(GRID_COLUMNS):
                code = FIRST_CODE + cell_row * GRID_COLUMNS + column
                bitmap = bitmaps[code - FIRST_CODE]
                cell_x = column * CELL_WIDTH

                if 0 <= glyph_row < ASCII_GLYPH_HEIGHT:
                    row_bits = bitmap[glyph_row]
                    glyph_color = MAGENTA if code == ord("%") else WHITE
                    for glyph_x in range(8):
                        if row_bits & (0x80 >> glyph_x):
                            color_pixel(row, cell_x + 6 + glyph_x, glyph_color)

                if label_y <= scan_y < label_y + 5:
                    draw_hex_digit(
                        row, cell_x + 6, label_y, scan_y, code >> 4, CYAN
                    )
                    draw_hex_digit(
                        row, cell_x + 10, label_y, scan_y, code & 0x0F, CYAN
                    )
        lcd.spi.write(row)
    lcd.cs.value(1)


def print_glyph_bytes(font_rom, code):
    """Print the address and raw bytes for a diagnostic character.
    打印指定诊断字符的 ROM 地址和原始字节。
    """
    address = font_rom.ascii_glyph_address(code)
    bitmap = font_rom.read_ascii_glyph(code)
    byte_text = " ".join("%02X" % value for value in bitmap)
    print("ASCII 0x%02X @ 0x%06X: %s" % (code, address, byte_text))


def main():
    """Initialize the hardware, verify the ROM, and display the ASCII chart.
    初始化硬件、检查 ROM，并显示 ASCII 字模表。
    """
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
    print(
        "Testing 96 slots: 0x%02X-0x%02X; spec base 0x%06X; "
        "stride %d bytes."
        % (FIRST_CODE, LAST_CODE, ASCII_BASE, ASCII_GLYPH_BYTES)
    )

    bitmaps = load_ascii_table(font_rom)
    for code in (0x20, 0x21, 0x25, 0x30, 0x41, 0x5A, 0x61, 0x7E, 0x7F):
        print_glyph_bytes(font_rom, code)

    spi.init(
        baudrate=20_000_000,
        polarity=0,
        phase=0,
        sck=Pin(18),
        mosi=Pin(23),
        miso=Pin(19),
    )
    lcd.fill(BLACK)
    draw_ascii_chart(lcd, bitmaps)
    print("ASCII chart shown: 12 columns x 8 rows; labels are hexadecimal codes.")
    print("The percent sign (0x25) is highlighted in magenta.")


if __name__ == "__main__":
    main()
