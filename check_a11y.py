import sys, os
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
    css = open('lodout/public_site/static/style.css', encoding='utf-8').read()
    checks = {
        'lang attribute': 'lang="pt-BR"' in html,
        'skip link': 'link-pular-conteudo' in html,
        'main landmark': '<main' in html,
        'h1': '<h1' in html,
        'form labels': 'for=' in html,
        'aria-label': 'aria-label' in html,
        'aria-labelledby': 'aria-labelledby' in html,
        'aria-describedby': 'aria-describedby' in html,
        'role=button': 'role="button"' in html,
        'role=dialog': 'role="dialog"' in html,
        'focus-visible in CSS': 'focus-visible' in css,
        'prefers-reduced-motion': 'prefers-reduced-motion' in css,
        'visually-hidden class': 'visualmente-oculto' in html,
        'alt on images': 'alt=""' in html or 'alt=' in html,
    }
    for k, v in checks.items():
        print(k + ':', v)