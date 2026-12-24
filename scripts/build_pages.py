"""Generate the static GitHub Pages preview from the same fictional seed data."""
import json
import shutil
import tempfile
from pathlib import Path

from app.store import Store

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as temp:
        store = Store(Path(temp) / 'seed.sqlite3')
        with store.connect() as db:
            chunks = [dict(row) for row in db.execute(
                """SELECT c.content,c.page,d.id AS document_id,d.filename,d.lead_id
                   FROM chunks c JOIN documents d ON d.id=c.document_id ORDER BY c.id""")]
        data = {'leads': store.leads(), 'chunks': chunks}
    out = ROOT / 'docs'
    out.mkdir(exist_ok=True)
    (out / 'data.js').write_text('const DEMO_DATA = ' + json.dumps(data, ensure_ascii=False) + ';\n', encoding='utf-8')
    shutil.copyfile(ROOT / 'pages' / 'engine.js', out / 'engine.js')
    html = (ROOT / 'app/static/index.html').read_text(encoding='utf-8')
    html = html.replace('</head>', '<style>#upload-panel{display:none}</style></head>')
    html = html.replace('Demo ready', 'Browser demo')
    html = html.replace('<script>', """<script src="data.js"></script>
<script src="engine.js"></script>
<script>
// GitHub Pages serves this static preview. The Python API runs separately.
async function demoFetch(path, options) {
  let body;
  if (path === '/leads') body = DEMO_DATA.leads;
  else if (path === '/chat') body = answerDemo(DEMO_DATA, JSON.parse(options.body));
  else return {ok:false, status:404};
  return {ok:true, json:async()=>body};
}
""")
    html = html.replace("fetch('/leads')", "demoFetch('/leads')").replace("fetch('/chat',", "demoFetch('/chat',")
    (out / 'index.html').write_text(html, encoding='utf-8')
    (out / '.nojekyll').touch()
    print('Generated static preview in docs/')


if __name__ == '__main__':
    main()
