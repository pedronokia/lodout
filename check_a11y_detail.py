import sys, os, re
sys.path.insert(0, '.')
os.environ.setdefault('LODOUT_DATA_DIR', os.path.abspath('data'))
from lodout.public_site.server import create_app
app = create_app()
app.testing = True
with app.test_client() as c:
    with c.session_transaction() as sess:
        sess['steamid'] = '76561198000000000'
    r = c.get('/conta')
    html = r.get_data(as_text=True)

# 1. Input labels - check for explicit label association
print("=== INPUT LABELS ===")
for m in re.finditer(r'<input[^>]*>', html):
    tag = m.group(0)
    has_id = 'id=' in tag
    # check if there's a label with for= matching this id
    if has_id:
        id_match = re.search(r'id="([^"]+)"', tag)
        if id_match:
            inp_id = id_match.group(1)
            # look for label for=this id
            label_for = f'for="{inp_id}"' in html
            aria_label = 'aria-label=' in tag
            aria_labelledby = 'aria-labelledby=' in tag
            if not (label_for or aria_label or aria_labelledby):
                print(f"  INPUT SEM LABEL EXPLÍCITA: {tag[:120]}")
    else:
        # no id - check for wrapping label or aria-label
        if not ('aria-label=' in tag or 'aria-labelledby=' in tag):
            # check if wrapped in label
            # simplified: just flag inputs without id and without aria-label
            if 'type="hidden"' not in tag:
                print(f"  INPUT SEM ID/ARIA-LABEL: {tag[:120]}")

# 2. Dialogs
print("\n=== DIALOGOS ===")
for m in re.finditer(r'<dialog[^>]*>', html):
    tag = m.group(0)
    print(f"  Dialog: {tag}")
    has_modal = 'aria-modal=' in tag
    has_labelledby = 'aria-labelledby=' in tag
    print(f"    aria-modal: {has_modal}, aria-labelledby: {has_labelledby}")

# 3. Table structure
print("\n=== TABELA ===")
if '<table' in html:
    # check thead/th scope
    thead_scope = 'scope=' in html
    print(f"  thead/th com scope: {thead_scope}")
    # check role=grid/row
    role_grid = 'role="grid"' in html
    role_row = 'role="row"' in html
    role_cell = 'role="cell"' in html
    print(f"  role=grid: {role_grid}, role=row: {role_row}, role=cell: {role_cell}")

# 4. Live regions
print("\n=== LIVE REGIONS ===")
aria_live = len(re.findall(r'aria-live=', html))
aria_atomic = len(re.findall(r'aria-atomic=', html))
role_status = len(re.findall(r'role="status"', html))
role_alert = len(re.findall(r'role="alert"', html))
print(f"  aria-live: {aria_live}, aria-atomic: {aria_atomic}, role=status: {role_status}, role=alert: {role_alert}")

# 5. Focus order - check tabindex
print("\n=== TABINDEX ===")
tabindex_neg = len(re.findall(r'tabindex="-?\d+"', html))
tabindex_pos = len(re.findall(r'tabindex="[1-9]\d*"', html))
print(f"  tabindex (qualquer): {tabindex_neg}, tabindex positivo (ruim): {tabindex_pos}")

# 6. Target size - check min-height/min-width on interactive
print("\n=== INTERACTIVE TARGETS ===")
buttons = re.findall(r'<button[^>]*>', html)
links = re.findall(r'<a [^>]*href=[^>]*>', html)
print(f"  <button>: {len(buttons)}, <a href>: {len(links)}")

# 7. Heading structure
print("\n=== HEADINGS ===")
headings = re.findall(r'<h([1-6])[^>]*>', html)
h_counts = {}
for h in headings:
    h_counts[h] = h_counts.get(h, 0) + 1
print(f"  Headings: {h_counts}")

# 8. Landmarks
print("\n=== LANDMARKS ===")
landmarks = ['main', 'nav', 'header', 'footer', 'aside', 'section', 'article']
for lm in landmarks:
    count = len(re.findall(f'<{lm}[^>]*>', html))
    print(f"  <{lm}>: {count}")

# 9. Skip link
print("\n=== SKIP LINK ===")
skip = re.search(r'<a[^>]*class="link-pular-conteudo"[^>]*>', html)
print(f"  {skip.group(0) if skip else 'NÃO ENCONTRADO'}")

# 10. Form errors - check aria-invalid, aria-describedby on error
print("\n=== FORM ERRORS ===")
aria_invalid = len(re.findall(r'aria-invalid=', html))
print(f"  aria-invalid: {aria_invalid}")

# 11. Images - check alt
print("\n=== IMAGES ===")
imgs = re.findall(r'<img[^>]*>', html)
no_alt = 0
empty_alt = 0
has_alt = 0
for img in imgs:
    if 'alt=' not in img:
        no_alt += 1
    elif 'alt=""' in img:
        empty_alt += 1
    else:
        has_alt += 1
print(f"  Total: {len(imgs)}, com alt: {has_alt}, alt vazia: {empty_alt}, sem alt: {no_alt}")

# 12. Reduced motion in CSS
print("\n=== CSS MOTION ===")
css = open('lodout/public_site/static/style.css', encoding='utf-8').read()
prefers_reduced = 'prefers-reduced-motion' in css
print(f"  prefers-reduced-motion: {prefers_reduced}")

# 13. Focus visible
focus_visible = len(re.findall(r':focus-visible', css))
print(f"  :focus-visible ocorrências: {focus_visible}")

# 14. Visually hidden class
vis_hidden = 'visualmente-oculto' in html
print(f"  .visualmente-oculto no HTML: {vis_hidden}")

# 15. Check for duplicate IDs
print("\n=== DUPLICATE IDs ===")
ids = re.findall(r'id="([^"]+)"', html)
from collections import Counter
dup_ids = {k: v for k, v in Counter(ids).items() if v > 1}
if dup_ids:
    for k, v in dup_ids.items():
        print(f"  ID duplicado ({v}x): {k}")
else:
    print("  Nenhum ID duplicado")