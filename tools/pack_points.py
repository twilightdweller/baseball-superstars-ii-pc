"""Build the offline points panel from the supplied Android shop artwork."""
from io import BytesIO
from pathlib import Path
import sys
import zipfile

from PIL import Image, ImageDraw, ImageFont

AMOUNTS = (3000, 17500, 40000, 135000, 250000)


def label(image, center, text, size, color):
    try:
        font = ImageFont.truetype('arialbd.ttf', size)
    except OSError:
        font = ImageFont.load_default(size=size)
    ImageDraw.Draw(image).text(center, text, fill=color, font=font, anchor='mm')


def panel(apk):
    def art(name):
        raw = apk.read(f'res/drawable/point_{name}.png')
        return Image.open(BytesIO(raw)).convert('RGBA')

    sheet = art('shop_back_global')
    # Replace the Android purchase heading and bonus percentages. Each tile
    # already names the total amount, with no additional multiplier.
    sheet.paste(sheet.crop((126, 3, 127, 14)).resize((102, 11)), (23, 3))
    label(sheet, (77, 8), 'G POINTS', 12, '#24334a')
    label(sheet, (194, 42), 'Add G Points', 19, '#ffda43')
    label(sheet, (194, 65), 'Choose an amount to add to this save for free.', 14, 'white')
    keys = []
    for index, amount in enumerate((*AMOUNTS, 0)):
        button = art(amount or AMOUNTS[0])
        # Preserve the original button frame, coin and digits.
        digits = button.crop((9, 7, 31+11*len(str(amount)), 26))
        button.paste(button.crop((101, 7, 102, 26)).resize((152, 19)), (9, 7))
        if amount:
            button.paste(digits, ((button.width-digits.width)//2, 7))
        else:
            label(button, (85, 17), 'BACK', 14, 'white')
        x, y = 18 + 181*(index%2), 87 + 44*(index//2)
        sheet.alpha_composite(button, (x, y))
        keys.append((x, y, button.width, button.height, amount))
    label(sheet, (194, 228), 'Balance limit of 999,999 G Points', 12, '#afd7ff')
    return sheet, keys


def pack(source, target):
    with zipfile.ZipFile(source) as apk:
        sheet, keys = panel(apk)
    width, height = sheet.size
    with target.open('w', encoding='ascii') as output:
        output.write('static const PointButton point_buttons[] = {\n')
        for key in keys:
            output.write('    {%d,%d,%d,%d,%d},\n' % key)
        output.write('};\n')
        output.write(f'static const uint16_t point_pixels[{height}][{width}] = {{\n')
        for y in range(height):
            row = []
            for x in range(width):
                r, g, b, a = sheet.getpixel((x, y))
                # Reserve zero for transparency and map opaque black to dark blue.
                value = ((r>>3)<<11) | ((g>>2)<<5) | (b>>3)
                row.append(str(max(1, value) if a>=128 else 0))
            output.write('    {' + ','.join(row) + '},\n')
        output.write('};\n')


if __name__=='__main__':
    pack(Path(sys.argv[1]), Path(sys.argv[2]))
