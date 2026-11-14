-- Membuat .aseprite terindeks dari PNG yang sudah dipetakan ke palet induk.
-- Dipanggil oleh scripts/pixelize.py lewat `aseprite -b --script`.
-- Parameter (--script-param): frames (dipisah ';'), palette (.gpl), out, tags ("nama:dari:ke;..."
-- dengan indeks 1-based), duration (milidetik), width, height.

local p = app.params
local W, H = tonumber(p.width), tonumber(p.height)
local duration = tonumber(p.duration) / 1000

-- Palet: warna dari .gpl, lalu satu slot transparan di akhir agar indeks 0..47 tetap warna induk.
local colors, lookup = {}, {}
for line in io.lines(p.palette) do
  local r, g, b = line:match("^%s*(%d+)%s+(%d+)%s+(%d+)")
  if r then
    r, g, b = tonumber(r), tonumber(g), tonumber(b)
    colors[#colors + 1] = Color{ r = r, g = g, b = b, a = 255 }
    lookup[r * 65536 + g * 256 + b] = #colors - 1
  end
end
local transparentIndex = #colors

local spr = Sprite(W, H, ColorMode.INDEXED)
spr:setPalette(Palette(#colors + 1))
local pal = spr.palettes[1]
for i, c in ipairs(colors) do pal:setColor(i - 1, c) end
pal:setColor(transparentIndex, Color{ r = 0, g = 0, b = 0, a = 0 })
spr.transparentColor = transparentIndex
spr.layers[1].name = "Layer"

local files = {}
for f in p.frames:gmatch("[^;]+") do files[#files + 1] = f end

for i, path in ipairs(files) do
  if i > 1 then spr:newEmptyFrame() end
  local src = Image{ fromFile = path }
  assert(src.width == W and src.height == H, "ukuran frame tidak sesuai: " .. path)
  local img = Image(W, H, ColorMode.INDEXED)
  for y = 0, H - 1 do
    for x = 0, W - 1 do
      local v = src:getPixel(x, y)
      local a = app.pixelColor.rgbaA(v)
      local idx = transparentIndex
      if a > 0 then
        assert(a == 255, "piksel semi-transparan di " .. path)
        local key = app.pixelColor.rgbaR(v) * 65536 + app.pixelColor.rgbaG(v) * 256 + app.pixelColor.rgbaB(v)
        idx = lookup[key]
        assert(idx ~= nil, "warna di luar palet di " .. path)
      end
      img:putPixel(x, y, idx)
    end
  end
  spr:newCel(spr.layers[1], i, img, Point(0, 0))
  spr.frames[i].duration = duration
end

for spec in p.tags:gmatch("[^;]+") do
  local name, from, to = spec:match("^(.-):(%d+):(%d+)$")
  local tag = spr:newTag(tonumber(from), tonumber(to))
  tag.name = name
  tag.aniDir = AniDir.FORWARD
end

spr:saveAs(p.out)
