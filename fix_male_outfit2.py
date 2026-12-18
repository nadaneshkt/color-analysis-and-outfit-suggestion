import re

with open('index.html', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the line with the problematic template literal
# It's the line with: ${o.stylist_note ? `<div class="why-box" style="background:#E8F5E9;border-left-color:#4CAF50;">${o.stylist_note}</div>` : ''}
old_line = '              ${o.stylist_note ? `<div class="why-box" style="background:#E8F5E9;border-left-color:#4CAF50;">${o.stylist_note}</div>` : \'\'}'
new_lines = '''              const stylistHtml = o.stylist_note ? `<div class="why-box" style="background:#E8F5E9;border-left-color:#4CAF50;">${o.stylist_note}</div>` : '';
              ${stylistHtml}'''

# Replace the line
content = content.replace(old_line, new_lines)

with open('index.html', 'w', encoding='utf-8') as f:
    f.write(content)

print('Fixed!')