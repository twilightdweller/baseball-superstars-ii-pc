"""Build the APK field renderer's resource tables and its cropped Windows sprite atlas."""
import struct
import sys
import zipfile
import zlib
from pathlib import Path

DRAW, SPRITES, TILES = 0x5c0000, 0x690000, 0x6a0000
TILE_DRAW, ALERT_DRAW = 0x6b0000, 0x6b0100
ANIMATIONS, ALERT_ANIMATIONS, ALERT_FRAMES = 0x6c0000, 0x6c6000, 0x6c9000
# Resource handles for the four team sheets used by this matchup.
SHEETS = {0: 'ball', 4: 'ui/game_ui_info', 6: 'effect/player_effect', 7: 'defender',
          15: 'stadium/event_zone', 100: 'ace/defender_celine',
          101: 'ace/defender_ara', 102: 'ace/defender_medica'}

def setup_scene(arm, archive):
    from extract_batted_flight import DEFENSE
    arm.call(0xb0950, DRAW)
    arm.put(DRAW+4, arm.word(DEFENSE+4))
    arm.put(DRAW+0x3c, 0x67a000)  # Orderly draw queue, consumed by the host.
    arm.put(SPRITES+12, 0x68b000)
    ball = archive.read('assets/ball.pzx')
    frames_offset = struct.unpack_from('<I', ball, 8)[0]
    arm.put(0x68b010, struct.unpack_from('<H', ball, frames_offset+1)[0])
    # CGsGraphics clipping rectangle and RGB565 surface for LineDDAFixedPoint.
    arm.put(0x615008, 0x616000)
    arm.put(0x616000, 0x617000)
    arm.cpu.mem_write(0x616048, struct.pack('<4h',0,0,480,320))
    arm.cpu.mem_write(0x617000, struct.pack('<5I',480,320,0,16,0x700000))
    arm.put(DEFENSE+0x28, SPRITES+100*256)
    arm.put(DEFENSE+0x30, SPRITES+101*256)
    # The original home-run initializer looks up effect animation 7 here.
    from extract_batted_flight import GAME
    for game in (GAME,0x610000):
        arm.put(game+0xa24,0x68a000)
    arm.put(0x68a01c,0x68a100)
    arm.put(0x68a110,0x68a200)
    arm.put(0x68a208,0x68a300)
    arm.put(0x68a31c,0x68a400)
    # DrawDefenders asks the selected frame for its top-left screen position
    # when it draws a ball marker over a defender's glove.
    from extract_batting_art import SpriteSheet
    for j,sheet in enumerate((7,100,101,102)):
        sh=SpriteSheet(archive,SHEETS[sheet])
        vec=0x6d0000+j*0x4000
        arm.put(SPRITES+256*sheet+12,vec)
        arm.put(vec+8,vec+0x40)
        arm.put(vec+12,len(sh.offsets)-1)
        for frame in range(len(sh.offsets)-1):
            obj=vec+0x800+frame*32
            arm.put(vec+0x40+4*frame,obj)
            rects=[(x,y,sh.source[k][1],sh.source[k][2]) for k,x,y,attrs in sh.parts(frame)]
            if not rects: continue
            x=min(t[0] for t in rects);y=min(t[1] for t in rects)
            w=max(t[0]+t[2] for t in rects)-x;h=max(t[1]+t[3] for t in rects)-y
            arm.cpu.mem_write(obj+14,struct.pack('<hhHH',x,y,w,h))
    # CGxPZxMgr image vector. DrawDefenseGround calls the tile's draw method.
    arm.put(SPRITES+11*256+8, TILES)
    arm.put(TILES+8, TILES+0x100)
    data = archive.read('assets/stadium/defense.pzx')
    count = struct.unpack_from('<H', data, struct.unpack_from('<I', data, 4)[0]+1)[0]
    arm.put(TILES+12, count)
    for index in range(count):
        obj = TILES+0x1000+32*index
        arm.put(TILES+0x100+4*index, obj)
        arm.put(obj, TILES+0x800)
    arm.put(TILES+0x814, TILE_DRAW+1)
    setup_animations(arm, archive, 0, ANIMATIONS)
    # DrawDefenderExclamationMark uses animation zero and calls Draw on
    # the current frame. Only the final frame blit goes through the host.
    arm.put(ALERT_FRAMES+0x100+16, ALERT_DRAW+1)
    setup_animations(arm, archive, 6, ALERT_ANIMATIONS)

def setup_animations(arm, archive, sheet, vector):
    data = archive.read(f'assets/{SHEETS[sheet]}.pzx')
    pos = struct.unpack_from('<I', data, 12)[0]
    kind, count = struct.unpack_from('<BH', data, pos)
    if kind != 1 or not 0 < count <= 64:
        raise ValueError(f'Unexpected animation table for sheet {sheet}')
    offsets = struct.unpack_from(f'<{count}I', data, pos+3)
    pos += 3+4*count
    size, packed = struct.unpack_from('<II', data, pos)
    table = zlib.decompress(data[pos+8:pos+8+packed])
    assert len(table) == size
    selected = offsets[:1] if sheet == 6 else offsets
    arm.put(SPRITES+256*sheet+16, vector)
    arm.put(vector+8, vector+256)
    arm.put(vector+12, len(selected))
    for i, off in enumerate(selected):
        obj = vector+0x1000+i*256
        entry = table[off:offsets[i+1] if i+1<count else size]
        n = entry[0]
        if len(entry)!=1+n*8 or not 0<n<=16:
            raise ValueError(f'Unsupported animation {sheet}:{i}')
        arm.put(vector+256+i*4,obj)
        arm.put(obj+8,obj+32)
        arm.put(obj+16,obj+48)
        arm.cpu.mem_write(obj+20,bytes([n]))
        # LoadPzx calls Play(true) at 0xd449a. Start at key zero and loop.
        arm.cpu.mem_write(obj+34,bytes([0x12]))
        for j in range(n):
            # DecodeAnimationData at 0x1ae424 stores the delay before x and y.
            frame, delay, x, y, opts = struct.unpack_from('<HBhhB',entry,1+8*j)
            if opts or (sheet == 0 and (x or y)) or (sheet == 6 and frame > 1):
                raise ValueError(f'Unsupported keyframe {sheet}:{i}:{j}')
            if sheet == 6:
                frame = ALERT_FRAMES+32*frame
                arm.put(frame, ALERT_FRAMES+0x100)
            arm.cpu.mem_write(obj+48+12*j,struct.pack('<IhhB',frame,x,y,delay))

def blend_table(archive):
    """Measure both RGB565 contributions from DrawOP_BLEND16_Compress_16."""
    from extract_simulation import machine
    arm = machine(archive)
    dst, src, palette = 0x6e0000, 0x6e1000, 0x6e2000
    ramp = [((i & 31) << 11) | (i << 5) | (i & 31) for i in range(64)]
    arm.cpu.mem_write(src, struct.pack('<H', 0x8040)+bytes(range(64))+b'\xff\xff')
    table = bytearray()
    for weight in range(16):
        for colors, background in ((ramp, [0]*64), ([0]*64, ramp)):
            arm.cpu.mem_write(dst, struct.pack('<64H', *background))
            arm.cpu.mem_write(palette, struct.pack('<64H', *colors))
            arm.call(0x1a3ce4, dst, src, palette, 0, weight)
            for value in struct.unpack('<64H',arm.cpu.mem_read(dst,128)):
                assert value >> 11 == value & 31
                table.extend((value & 31, (value >> 5) & 63))
    return table

def defender_palette(archive):
    # DrawDefenders requests palette zero for the current fixed matchup.
    data = archive.read('assets/defender.mpl')
    offset = struct.unpack_from('<I',data,2)[0]
    return data[offset+1:offset+1+2*data[offset]]


def extract(archive, directory):
    from PIL import Image
    from extract_batting_art import SpriteSheet
    from extract_title import frames
    transparent = (0,0,0,0)
    entries = []
    # CGxPZxEffectExFrame::msc_EffectExTable, indexed by PZX attribute minus 101.
    operations = {102:1,103:2,110:11,112:13}
    def add(sheet, frame, x, y, img, effect=0, parameter=0):
        entries.append((sheet,frame,x,y,effect,parameter,img))
    for sheet,name in SHEETS.items():
        sprites = SpriteSheet(archive,name)
        if sheet==7:
            palette = defender_palette(archive)
            sprites.source = [(i,w,h,palette,payload) for i,w,h,_,payload in sprites.source]
        for frame in range(len(sprites.offsets)-1):
            if sheet == 6 and frame > 1: continue
            for index,x,y,attrs in sprites.parts(frame):
                img = sprites.image(index)
                if 3 in attrs: img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if 4 in attrs: img = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                effects = [tag for tag in attrs if tag>=101]
                if len(effects)>1:
                    raise ValueError(f'Combined effects on {name} frame {frame}')
                tag = effects[0] if effects else None
                effect = operations[tag] if tag else 0
                parameter = attrs[tag] if tag else 0
                add(sheet,frame,x,y,img,effect,parameter)
    tiles=SpriteSheet.__new__(SpriteSheet)
    tiles.images={}
    tiles.source=list(frames(archive.read('assets/stadium/defense.pzx')))
    for i in range(len(tiles.source)):
        img=tiles.image(i)
        add(11,i,0,0,img)
    records=[];x=y=row=0
    for sheet,frame,dx,dy,effect,parameter,img in entries:
        if x+img.width>1024: x=0;y+=row;row=0
        records.append((sheet,frame,dx,dy,x,y,img.width,img.height,effect,parameter))
        x+=img.width;row=max(row,img.height)
    atlas=Image.new('RGBA',(1024,y+row),transparent)
    for rec,entry in zip(records,entries): atlas.paste(entry[-1],(rec[4],rec[5]))
    header=struct.pack('<4sIII',b'ART3',atlas.width,atlas.height,len(records))
    index=b''.join(struct.pack('<HHhh6H',*r) for r in sorted(records,key=lambda r:r[:2]))
    (directory/'field-atlas.bin').write_bytes(header+blend_table(archive)+index+atlas.tobytes('raw','BGRA'))
    print(f'{len(records)} sprite parts and tiles in {atlas.width}x{atlas.height} atlas')

if __name__=='__main__':
    with zipfile.ZipFile(sys.argv[1]) as archive:
        extract(archive, Path(sys.argv[2]))
