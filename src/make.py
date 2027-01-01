# Builds ../index.html (the app, one file) and ../tests/test.html (same, with a hook and the tunings of tests/examples.js for the tests). Run it from this folder: python3 make.py
#   core.js     sound: filters, curves, the frames for the DSP, .xml files, Dirac projects
#   link.js     state of the app, the link to the bridge, reading the preset back, saving, what the pages tell each other
#   views.js    the screens
#   online.js   Setup, Online access
#   actions.js  what buttons, fields and drags do
#   tips.js     the description of each control
#   amp.webp    the amplifier of Meters: a McIntosh MC462, from a photo of the maker. Its scales, needles and marks were taken out, because the app draws them
# All but core.js share one scope, in this order.
import base64, re

FF = ''
for family, name, weights in (('Barlow', 'barlow', (400, 500, 600)), ('Barlow Semi Condensed', 'barlow-semi-condensed', (600,))):
    for w in weights:
        font = base64.b64encode(open('fonts/%s-latin-%d-normal.woff2' % (name, w), 'rb').read()).decode()
        FF += '@font-face{font-family:"%s";font-weight:%d;font-display:swap;src:url(data:font/woff2;base64,%s) format("woff2")}\n' % (family, w, font)
# Light and dark: style.css writes both with light-dark(), which old browsers do not know, so they become two sets of variables
css = open('style.css').read().replace('url(amp.webp)', 'url(data:image/webp;base64,%s)' % base64.b64encode(open('amp.webp', 'rb').read()).decode())
a = css.index(':root {')
b = css.index('}', a)
light, dark = [], []
for name, value in re.findall(r'(--[\w-]+):\s*([^;]+);', css[a:b]):
    m = re.fullmatch(r'light-dark\(([^,]+),\s*([^)]+)\)', value)
    dark.append(name + ':' + (m[2] if m else value))
    if m:
        light.append(name + ':' + m[1])
dark, light = ';'.join(dark), ';'.join(light)
css = (FF + ':root{color-scheme:dark;' + dark + '}\n@media(prefers-color-scheme:light){:root:not([data-theme=dark]){color-scheme:light;' + light + '}}\n:root[data-theme=light]{color-scheme:light;'
       + light + '}' + css[b + 1:])
assert 'light-dark' not in css
read = lambda f: open(f).read()
ui = ''.join(read(f) for f in ('link.js', 'views.js', 'online.js', 'actions.js', 'tips.js'))
out = read('head.html') + '<style>\n' + css + '</style></head><body>\n' + read('page.html') + '<script>\n' + read('core.js') + '</script>\n<script>{\n' + ui + '}</script>\n</body></html>\n'
open('../index.html', 'w').write(out)
last = 'let drt = 0;'
assert out.count(last) == 1
core = '</script>\n<script>{\n'
assert out.count(core) == 1
open('../tests/test.html', 'w').write(out.replace(core, read('../tests/examples.js') + core).replace(last, 'window.__t=x=>(used_=Date.now(),eval(x));' + last))
