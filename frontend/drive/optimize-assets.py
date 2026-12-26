"""Regenerate lossless frontend assets (build-only: fonttools and brotli)."""
from pathlib import Path
import gzip
import re

from fontTools import subset

root = Path(__file__).resolve().parents[2]
static = root / 'core/static'
model = static / 'site/drive/gentra.glb'
compressed = gzip.compress(model.read_bytes(), compresslevel=9, mtime=0)
assert gzip.decompress(compressed) == model.read_bytes()
model.with_suffix('.glb.gz').write_bytes(compressed)

sources = [root / 'core/templates/index.html']
sources += sorted((root / 'core/templates/site').rglob('*.html'))
sources += sorted((static / 'site').rglob('*.js'))
used = set()
for source in sources:
    if source.name != 'experience.js':
        used.update(re.findall(r'\bti-[a-z0-9-]+', source.read_text()))
original_css = (static / 'assets_dashboard/css/icons.min.css').read_text()
mapping = dict(re.findall(r'\.(ti-[a-z0-9-]+):before\s*\{\s*content:\s*"\\([0-9a-f]+)"\s*\}', original_css))
icons = sorted(used & mapping.keys())

options = subset.Options()
options.flavor = 'woff2'
options.recalc_timestamp = False
font = subset.load_font(str(static / 'assets_dashboard/fonts/tabler-icons.woff2'), options)
subsetter = subset.Subsetter(options=options)
subsetter.populate(unicodes=[int(mapping[name], 16) for name in icons])
subsetter.subset(font)
subset.save_font(font, str(static / 'site/home-icons.woff2'), options)
base = re.search(r'\.ti\s*\{[^}]+\}', original_css).group()
css = '/*! Tabler Icons subset; MIT https://github.com/tabler/tabler-icons/blob/master/LICENSE */\n'
css += '@font-face{font-family:tabler-icons;font-style:normal;font-weight:400;src:url(home-icons.woff2) format("woff2")}\n'
css += base + '\n'
css += '\n'.join('.' + name + ':before{content:"\\' + mapping[name] + '"}' for name in icons) + '\n'
(static / 'site/home-icons.css').write_text(css)
print(f'Model: {model.stat().st_size:,} -> {len(compressed):,} bytes (identical after decompression)')
print(f'Icon font: {len(icons)} existing glyphs, {(static / "site/home-icons.woff2").stat().st_size:,} bytes')
