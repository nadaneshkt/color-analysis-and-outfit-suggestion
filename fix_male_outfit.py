import re

with open('index.html', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the male outfit format section
pattern = r'(          // Male outfit format\n          return `<div class="outfit-card">\n              <div class="outfit-header">\n                  <div class="outfit-num">\$\{i \+ 1\}</div>\n                  <div class="outfit-name">\$\{o\.shirt\} \+ \$\{o\.pant\}</div>\n              </div>\n              <div class="outfit-row">\n                  <div class="color-dot" style="background:\$\{o\.shirt_hex\}"></div>\n                  <div class="outfit-detail">\n                      <strong>Shirt:</strong> \$\{o\.shirt\}<br>\n                      <span class="hex-code">\$\{o\.shirt_hex\}</span>\n                  </div>\n              </div>\n              <div class="outfit-row">\n                  <div class="color-dot" style="background:\$\{o\.pant_hex\}"></div>\n                  <div class="outfit-detail">\n                      <strong>Pant:</strong> \$\{o\.pant\}<br>\n                      <span class="hex-code">\$\{o\.pant_hex\}</span>\n                  </div>\n              </div>\n              <div class="outfit-row">\n                  <div class="color-dot"\n                       style="background:#E0D5C8;border-style:dashed"></div>\n                  <div class="outfit-detail">\n                      <strong>Accessory:</strong> \$\{o\.accessory\}<br>\n                  </div>\n              </div>\n              <div class="tags">\n                  <span class="tag">\$\{o\.fabric\}</span>\n                  <span class="tag">\$\{o\.stitch\}</span>\n              </div>\n              <div class="why-box">\$\{o\.why\}</div>\n              \$\{o\.stylist_note \? `<div class="why-box" style="background:#E8F5E9;border-left-color:#4CAF50;">\$\{o\.stylist_note\}</div>` : \'\'\}\n          </div>`;)'

new_text = '''          // Male outfit format
          const stylistHtml = o.stylist_note ? `<div class="why-box" style="background:#E8F5E9;border-left-color:#4CAF50;">${o.stylist_note}</div>` : '';
          return `<div class="outfit-card">
              <div class="outfit-header">
                  <div class="outfit-num">${i + 1}</div>
                  <div class="outfit-name">${o.shirt} + ${o.pant}</div>
              </div>
              <div class="outfit-row">
                  <div class="color-dot" style="background:${o.shirt_hex}"></div>
                  <div class="outfit-detail">
                      <strong>Shirt:</strong> ${o.shirt}
                      <span class="hex-code">${o.shirt_hex}</span>
                  </div>
              </div>
              <div class="outfit-row">
                  <div class="color-dot" style="background:${o.pant_hex}"></div>
                  <div class="outfit-detail">
                      <strong>Pant:</strong> ${o.pant}
                      <span class="hex-code">${o.pant_hex}</span>
                  </div>
              </div>
              <div class="outfit-row">
                  <div class="color-dot"
                       style="background:#E0D5C8;border-style:dashed"></div>
                  <div class="outfit-detail">
                      <strong>Accessory:</strong> ${o.accessory}
                  </div>
              </div>
              <div class="tags">
                  <span class="tag">${o.fabric}</span>
                  <span class="tag">${o.stitch}</span>
              </div>
              <div class="why-box">${o.why}</div>
              ${stylistHtml}
          </div>`;'''

# Use a more flexible approach - find the section and replace it
pattern = re.compile(r'(          // Male outfit format\n          return `<div class="outfit-card">\n              <div class="outfit-header">\n                  <div class="outfit-num">\$\{i \+ 1\}</div>\n                  <div class="outfit-name">\$\{o\.shirt\} \+ \$\{o\.pant\}</div>\n              </div>\n              <div class="outfit-row">\n                  <div class="color-dot" style="background:\$\{o\.shirt_hex\}"></div>\n                  <div class="outfit-detail">\n                      <strong>Shirt:</strong> \$\{o\.shirt\}<br>\n                      <span class="hex-code">\$\{o\.shirt_hex\}</span>\n                  </div>\n              </div>\n              <div class="outfit-row">\n                  <div class="color-dot" style="background:\$\{o\.pant_hex\}"></div>\n                  <div class="outfit-detail">\n                      <strong>Pant:</strong> \$\{o\.pant\}<br>\n                      <span class="hex-code">\$\{o\.pant_hex\}</span>\n                  </div>\n              </div>\n              <div class="outfit-row">\n                  <div class="color-dot"\n                       style="background:#E0D5C8;border-style:dashed"></div>\n                  <div class="outfit-detail">\n                      <strong>Accessory:</strong> \$\{o\.accessory\}<br>\n                  </div>\n              </div>\n              <div class="tags">\n                  <span class="tag">\$\{o\.fabric\}</span>\n                  <span class="tag">\$\{o\.stitch\}</span>\n              </div>\n              <div class="why-box">\$\{o\.why\}</div>\n              \$\{o\.stylist_note \? `<div class="why-box" style="background:#E8F5E9;border-left-color:#4CAF50;">\$\{o\.stylist_note\}</div>` : \'\'\}\n          </div>`;)', re.DOTALL)

match = pattern.search(content)
if match:
    content = content[:match.start()] + new_text + content[match.end():]
    with open('index.html', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed!')
else:
    print('Pattern not found')