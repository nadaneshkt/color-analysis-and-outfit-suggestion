import re
from html.parser import HTMLParser

# Read the HTML file
with open('index.html', 'r', encoding='utf-8') as f:
    content = f.read()

# Extract script content
script_match = re.search(r'<script>(.*?)</script>', content, re.DOTALL)
if script_match:
    script = script_match.group(1)
    
    # Check for template literal syntax issues
    lines = script.split('\n')
    errors = []
    
    for i, line in enumerate(lines, 1):
        # Check for ${...} patterns
        pos = 0
        while True:
            start = line.find('${', pos)
            if start == -1:
                break
            # Find matching }
            brace_count = 1
            pos = start + 2
            found = False
            for j in range(start + 2, len(line)):
                if line[j] == '{':
                    brace_count += 1
                elif line[j] == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        found = True
                        break
            if not found:
                errors.append(f'Line {i}: Unclosed template expression starting at col {start}: {line.strip()[:80]}')
            pos = start + 2
    
    if errors:
        print('Template expression errors found:')
        for e in errors:
            print(f'  {e}')
    else:
        print('No template expression syntax errors found!')

    # Also check for balanced backticks
    backtick_count = script.count('`')
    if backtick_count % 2 != 0:
        print(f'WARNING: Unbalanced backticks: {backtick_count}')
    else:
        print(f'Backticks balanced: {backtick_count}')

# Check label for attributes
class LabelChecker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.labels = []
        self.current_label = None
        self.in_label = False
        
    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        if tag == 'label':
            self.in_label = True
            self.current_label = {
                'line': self.getpos()[0],
                'for': attrs_dict.get('for'),
                'text': ''
            }
        elif self.in_label and tag in ['input', 'select', 'textarea']:
            pass
            
    def handle_endtag(self, tag):
        if tag == 'label' and self.in_label:
            self.labels.append(self.current_label)
            self.current_label = None
            self.in_label = False
            
    def handle_data(self, data):
        if self.in_label and self.current_label:
            self.current_label['text'] += data

parser = LabelChecker()
parser.feed(content)

print('\nLabels without for attribute:')
missing_for = []
for label in parser.labels:
    if not label['for']:
        missing_for.append(f'  Line {label["line"]}: Label "{label["text"].strip()[:50]}" missing for attribute')

if missing_for:
    for m in missing_for:
        print(m)
else:
    print('All labels have for attributes!')