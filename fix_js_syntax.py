with open('index.html', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the exact section to replace - use a more flexible approach
import re

# Find the section from "// Male outfit format" to the closing "`;" of that return statement
pattern = r'(          // Male outfit format\n          return `<div class="outfit-card">[\s\S]*?          </div>`;)'

# Find the match
match = re.search(pattern, content, re.DOTALL)
if match:
    old = match.group(1)
    print('Found old text, length:', len(old))
    print('First 200 chars:', repr(old[:200]))
    
    new = '''          // Male outfit format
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
    
    content = content[:match.start()] + new + content[match.end():]
    with open('index.html', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed!')
else:
    print('Pattern not found!')