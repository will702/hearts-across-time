-- Menyembunyikan lapis (juga di dalam grup) menurut nama, lalu menyimpan salinan sementara.
-- Dipanggil oleh scripts/build_pixel_art.py: `aseprite -b SUMBER --script hide_layers.lua`.
-- Parameter: hide (nama dipisah ';'), out (jalur .aseprite salinan). Sumber asli tidak diubah.

local p = app.params
local hide = {}
for name in p.hide:gmatch("[^;]+") do hide[name] = true end

local function walk(layers)
  for _, layer in ipairs(layers) do
    if hide[layer.name] then layer.isVisible = false end
    if layer.isGroup then walk(layer.layers) end
  end
end

local spr = app.sprite
assert(spr, "tidak ada sprite aktif")
walk(spr.layers)
spr:saveCopyAs(p.out)
