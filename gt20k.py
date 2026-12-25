"""Read verified ASCII and GB2312 glyphs from the JLX130 GT20K font ROM.
读取 JLX130 屏幕板载 GT20K 字库 ROM 中已验证的 ASCII 与 GB2312 字模。
"""

from machine import Pin


# ROM capacity and the expected JEDEC manufacturer/device ID.
# ROM 容量以及预期的 JEDEC 厂商/器件标识。
ROM_SIZE = 2 * 1024 * 1024
JEDEC_ID = b"\x5E\x40\x15"

# ASCII 8x16 table start from the GT20K specification; each slot is 16 bytes.
# GT20K 规格中 8×16 ASCII 字模表起始地址；每个字模槽位占 16 字节。
ASCII_BASE = 0x1DD780
ASCII_GLYPH_WIDTH = 8
ASCII_GLYPH_HEIGHT = 16
ASCII_GLYPH_BYTES = 16
ASCII_MIN_CODE = 0x20
ASCII_MAX_CODE = 0x7F

# GB2312 code and per-size ROM addresses for the verified anchor character "中".
# 已验证锚点汉字“中”的 GB2312 编码及各字号 ROM 地址。
HANZI_ANCHOR_CODE = 0xD6D0
HANZI_ANCHOR_ADDRESSES = {
    12: 0x01A298,
    16: 0x04F7F0,
    24: 0x0B6958,
    32: 0x179780,
}
# Keys are legacy table-height values; visible glyphs may be narrower.
# 键值沿用旧表高；实际可见字模宽度可能更窄。
HANZI_DIMENSIONS = {
    12: (11, 12),
    16: (15, 16),
    24: (24, 24),
    32: (32, 32),
}
# Explicit dimensions use (visible width, height); legacy keys remain supported.
# 显式尺寸使用（可见宽度，高度）；同时继续兼容旧字号键。
HANZI_FONT_SIZES = tuple(HANZI_DIMENSIONS.values())
HANZI_SIZES = (12, 16, 24, 32)


def gb2312_char_code(character):
    """Translate one supported Unicode symbol or Hanzi to its GB2312 code.
    将一个受支持的 Unicode 符号或汉字转换为 GB2312 编码。
    """
    if len(character) != 1:
        raise ValueError("Expected one GB2312 Hanzi or symbol character.")
    # Import the optional mapping only when callers request Unicode conversion.
    # 仅在调用者需要 Unicode 转码时才导入可选映射表。
    from gb2312_map import GB2312_HANZI_CHARS, GB2312_SYMBOL_CHARS

    # Symbol slots precede the Hanzi slots in this font ROM's table model.
    # 按当前字库表模型，符号槽位排在汉字槽位之前。
    position = GB2312_SYMBOL_CHARS.find(character)
    if position >= 0 and character != "\x00":
        return ((0xA1 + position // 94) << 8) | (0xA1 + position % 94)
    position = GB2312_HANZI_CHARS.find(character)
    if position < 0 or character == "\x00":
        raise ValueError("Character has no supported GB2312 symbol/Hanzi code.")
    return ((0xB0 + position // 94) << 8) | (0xA1 + position % 94)


def gb2312_hanzi_code(character):
    """Backward-compatible alias for Unicode-to-GB2312 conversion.
    保留的兼容接口，功能与 Unicode 到 GB2312 转换相同。
    """
    return gb2312_char_code(character)


def gb2312_glyph_index(code):
    """Return the ROM glyph slot for a GB2312 symbol or Hanzi code.
    根据 GB2312 符号或汉字编码返回其 ROM 字模槽位。
    """
    high = (code >> 8) & 0xFF
    low = code & 0xFF
    if 0xA1 <= high <= 0xA9 and 0xA1 <= low <= 0xFE:
        return (high - 0xA1) * 94 + (low - 0xA1)
    if 0xB0 <= high <= 0xF7 and 0xA1 <= low <= 0xFE:
        # The ROM model places 846 symbol slots before the 94-column Hanzi grid.
        # ROM 模型在 94 列汉字区之前放置 846 个符号槽位。
        return 846 + gb2312_hanzi_index(code)
    raise ValueError("Unsupported GB2312 symbol/Hanzi code: 0x%04X" % code)


def hanzi_glyph_dimensions(size):
    """Return visible dimensions for a spec pair or legacy table-height key.
    将规格尺寸对或旧版表高键转换为实际可见宽高。
    """
    if isinstance(size, tuple):
        if size in HANZI_FONT_SIZES:
            return size
        raise ValueError("Unsupported Hanzi glyph dimensions: %r" % (size,))
    dimensions = HANZI_DIMENSIONS.get(size)
    if dimensions is None:
        raise ValueError("Unsupported Hanzi glyph size: %r" % (size,))
    return dimensions


def gb2312_hanzi_index(code):
    """Return the row-major index in the GB2312 Hanzi area.
    返回 GB2312 汉字区中的行优先索引。
    """
    high = (code >> 8) & 0xFF
    low = code & 0xFF
    if not (0xB0 <= high <= 0xF7 and 0xA1 <= low <= 0xFE):
        raise ValueError("Unsupported GB2312 Hanzi code: 0x%04X" % code)
    return (high - 0xB0) * 94 + (low - 0xA1)


class GT20KFontROM:
    """Read glyph bitmaps from the board's 2 MiB SPI font ROM.
    从开发板上的 2 MiB SPI 字库 ROM 读取点阵字模。
    """

    def __init__(self, spi, cs, size=ROM_SIZE):
        """Bind an SPI bus and chip-select pin to the font ROM.
        将 SPI 总线和片选引脚绑定到字库 ROM。
        """
        if size <= 0 or size > ROM_SIZE:
            raise ValueError("Unsupported font ROM size: %d" % size)
        self.spi = spi
        self.cs = cs
        self.size = size
        self.cs.init(Pin.OUT, value=1)

    def read_bytes(self, address, count):
        """Read a bounded byte range using the SPI NOR 0x03 read command.
        使用 SPI NOR 的 0x03 读取命令读取边界范围内的数据。
        """
        if address < 0 or count < 0 or address + count > self.size:
            raise ValueError(
                "Font ROM read out of range: 0x%06X + %d bytes"
                % (address, count)
            )
        if count == 0:
            return b""

        # A standard read transaction is opcode + 24-bit address + dummy bytes.
        # 标准读取事务由操作码、24 位地址和用于接收数据的空字节组成。
        tx = bytearray([
            0x03,
            (address >> 16) & 0xFF,
            (address >> 8) & 0xFF,
            address & 0xFF,
        ]) + bytearray(count)
        rx = bytearray(len(tx))
        self.cs.value(0)
        try:
            self.spi.write_readinto(tx, rx)
        finally:
            self.cs.value(1)
        return rx[4:]

    def read_jedec_id(self):
        """Return the three-byte JEDEC manufacturer/device identifier.
        读取并返回三字节 JEDEC 厂商/器件标识。
        """
        tx = bytearray((0x9F, 0, 0, 0))
        rx = bytearray(len(tx))
        self.cs.value(0)
        try:
            self.spi.write_readinto(tx, rx)
        finally:
            self.cs.value(1)
        return rx[1:4]

    def verify_jedec_id(self):
        """Raise OSError unless the connected ROM matches the verified chip.
        若连接的 ROM 与已验证芯片不符，则抛出 OSError。
        """
        jedec_id = self.read_jedec_id()
        if jedec_id != JEDEC_ID:
            raise OSError(
                "Unexpected font ROM JEDEC ID: %s"
                % " ".join("%02X" % value for value in jedec_id)
            )
        return jedec_id

    def ascii_glyph_address(self, code):
        """Return the ROM address of one character in the 96-slot ASCII table.
        返回 96 字符 ASCII 表中一个字符的 ROM 地址。
        """
        if not (ASCII_MIN_CODE <= code <= ASCII_MAX_CODE):
            raise ValueError(
                "ASCII table code must be 0x20-0x7F: 0x%02X" % code
            )
        return ASCII_BASE + (code - ASCII_MIN_CODE) * ASCII_GLYPH_BYTES

    def hanzi_glyph_address(self, code, size):
        """Return a GB2312 symbol/Hanzi address using the Zhong anchor.
        使用“中”字锚点计算 GB2312 符号或汉字的 ROM 地址。
        """
        if isinstance(code, str):
            code = gb2312_char_code(code)
        width, height = hanzi_glyph_dimensions(size)
        if height not in HANZI_ANCHOR_ADDRESSES:
            raise ValueError("Unsupported Hanzi glyph height: %d" % height)
        index = gb2312_glyph_index(code)
        # Calculate one glyph's packed row length, including final-byte padding.
        # 计算单字点阵的行打包长度，其中包含末字节的填充位。
        anchor_index = 846 + gb2312_hanzi_index(HANZI_ANCHOR_CODE)
        glyph_bytes = height * ((width + 7) // 8)
        return (
            HANZI_ANCHOR_ADDRESSES[height]
            + (index - anchor_index) * glyph_bytes
        )

    def read_ascii_glyph(self, code):
        """Read one 8x16 row-packed glyph from the 96-slot ASCII table.
        从 96 字符 ASCII 表中读取一个 8×16 行打包字模。
        """
        address = self.ascii_glyph_address(code)
        return self.read_bytes(address, ASCII_GLYPH_BYTES)

    def read_hanzi_glyph(self, code, size):
        """Read a Hanzi by Unicode character or GB2312 code.
        通过 Unicode 字符或 GB2312 编码读取单个汉字字模。
        """
        address = self.hanzi_glyph_address(code, size)
        width, height = hanzi_glyph_dimensions(size)
        glyph_bytes = height * ((width + 7) // 8)
        return self.read_bytes(address, glyph_bytes)

    def read_hanzi_text(self, text, size):
        """Read each Unicode character in a string as a glyph bitmap.
        将字符串中的每个 Unicode 字符分别读取为点阵字模。
        """
        return [
            self.read_hanzi_glyph(character, size)
            for character in text
        ]
