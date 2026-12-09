"""python3 para_artifact.py <painel_final.html> <saida_artifact.html>  -> mesma página sem <!doctype>/<html>/<head>/<body> (formato do Artifact)
Acrescenta o script do botão ⟳ Atualizar: quem abre o link com a conta da Daniela (conector Claude Code Remote liberado)
dispara a tarefa agendada de atualização (coleta pela API do Farmbox + republica o link); os demais só recarregam a página."""
import re, sys

import hashlib

def aliviar(h):
    """Guarda a ficha completa de cada AP uma única vez (<template id="detstore">) e deixa os cartões
    (details.card) e os itens "ver dados" (details.apx) com o <div class="det"> vazio; o conteúdo é copiado
    quando o usuário abre o item (evento toggle). Corta ~60% do arquivo (limite do Artifact: 16 MB).
    Recebe o HTML (documento inteiro ou só o corpo) e devolve o HTML aliviado; se a estrutura for inesperada, devolve igual."""
    MARK, OPEN = '</summary><div class="det">', '<div class="det">'
    out, store, pos = [], {}, 0
    while True:
        i = h.find(MARK, pos)
        if i < 0:
            break
        start = i + len(MARK) - len(OPEN)
        d = h.rfind('<details', 0, i)
        tag = h[d:d + 40]
        if not (tag.startswith('<details class="apx"') or tag.startswith('<details class="card"')):
            out.append(h[pos:start + len(OPEN)]); pos = start + len(OPEN)
            continue
        depth, j = 0, start                       # acha o </div> que fecha este <div class="det"> (divs aninhados)
        while True:
            o, c = h.find('<div', j), h.find('</div>', j)
            if c < 0:
                return h
            if 0 <= o < c:
                depth += 1; j = o + 4
            else:
                depth -= 1; j = c + 6
                if depth == 0:
                    break
        inner = h[start + len(OPEN):j - 6]
        k = hashlib.md5(inner.encode('utf-8')).hexdigest()[:10]
        store.setdefault(k, inner)
        out.append(h[pos:start]); out.append('<div class="det" data-d="%s"></div>' % k)
        pos = j
    if not store:
        return h
    out.append(h[pos:])
    res = ''.join(out)
    blob = '<template id="detstore">' + ''.join('<div data-d="%s">%s</div>' % (k, v) for k, v in store.items()) + '</template>'
    js = ("<script>(function(){"
          "function fill(d){var T=document.getElementById('detstore');if(!T)return;"
          "var x=d.querySelector(':scope>.det[data-d]');if(!x||x.firstChild)return;"
          "var s=T.content.querySelector('[data-d=\"'+x.getAttribute('data-d')+'\"]');if(s)x.innerHTML=s.innerHTML;}"
          "document.addEventListener('toggle',function(e){var d=e.target;"
          "if(d.open&&d.matches&&d.matches('details.apx,details.card'))fill(d);},true);"
          "document.addEventListener('DOMContentLoaded',function(){[].forEach.call(document.querySelectorAll("
          "'details.apx[open],details.card[open]'),fill);});})();</script>")
    # o script vai no INÍCIO do corpo: o 'toggle' dele precisa rodar antes dos outros scripts do painel
    # (um deles monta as abas "Dados da AP / Produtos / Talhões" quando a AP abre e precisa achar a ficha já preenchida)
    m = re.search(r'<body[^>]*>', res)
    res = (res[:m.end()] + js + res[m.end():]) if m else (js + res)
    k = res.rfind('</body>')
    return res + blob if k < 0 else res[:k] + blob + res[k:]

def faixa_alertas(h, caminho):
    """Faixa vermelha (APs bloqueadas por estoque) e amarela (possível conclusão) no topo do <main>, a partir do estoque.json
    gerado por estoque.py. Sem o arquivo, ou sem nada a mostrar, devolve o HTML igual."""
    import json, os, html as _html
    if not os.path.exists(caminho):
        return h
    D = json.load(open(caminho, encoding='utf-8'))
    esc = lambda s: _html.escape(str(s))
    virg = lambda v: esc(v).replace('.', ',')
    aps = D.get('aps', [])
    blocos = []
    bloq = [a for a in aps if a['situacao'] in ('BLOQUEADA (estoque)', 'ABERTA (estoque com problema)')]
    if bloq:
        itens = ''.join('<li><b>%s</b>%s: %s</li>' % (esc(a['ap']), (' · ' + esc(a['atividade'])) if a.get('atividade') else '',
                                                      esc(' | '.join(a['bloqueios']))) for a in bloq)
        blocos.append('<div class="alertaest" style="background:#fdecea;border:2px solid #c62828;color:#8e1b1b;border-radius:12px;padding:10px 12px;margin:0 0 10px;font-size:13.5px">'
                      '<b>⚠ ESTOQUE: AP bloqueada, não pode ser finalizada</b>'
                      '<ul style="margin:6px 0 0 18px;padding:0">' + itens + '</ul>'
                      '<div style="margin-top:6px;font-size:12px">A rotina nunca finaliza AP com saldo negativo ou não verificável e não ajusta estoque.</div></div>')
    falta = [x for x in D.get('previsao', []) if x.get('situacao') == 'FALTARÁ']
    if falta:
        def br(v):
            return ('{:,.1f}'.format(v)).replace(',', 'X').replace('.', ',').replace('X', '.')
        itens = ''.join('<li><b>%s</b>%s: faltam %s %s para o que ainda vai ser aplicado</li>' % (
            esc(x['insumo']), (' (' + esc(', '.join(x['aps'])) + ')') if x.get('aps') else '', br(-x['diferenca']), esc(x['unidade'])) for x in falta)
        blocos.append('<div class="alertaest" style="background:#fff0e0;border:2px solid #d9701a;color:#7a3a05;border-radius:12px;padding:10px 12px;margin:0 0 10px;font-size:13.5px">'
                      '<b>Atenção: o estoque não cobre as APs abertas</b>'
                      '<ul style="margin:6px 0 0 18px;padding:0">' + itens + '</ul>'
                      '<div style="margin-top:6px;font-size:12px">Previsão pelo estoque do Farmbox. Confira se há entradas ainda não registradas.</div></div>')
    poss = [a for a in aps if a['situacao'] == 'POSSÍVEL CONCLUSÃO']
    if poss:
        def ult(a):
            u = a.get('ultimo_lancamento')
            return (u[8:10] + '/' + u[5:7]) if u else '-'
        itens = ''.join('<li><b>%s</b>: %s de %s ha (%s%%), último lançamento %s</li>' % (
            esc(a['ap']), virg(a['aplicada_ha']), virg(a['solicitada_ha']), virg(a['pct']), ult(a)) for a in poss)
        blocos.append('<div class="alertaest" style="background:#fff6e0;border:2px solid #b7791f;color:#6b4a10;border-radius:12px;padding:10px 12px;margin:0 0 10px;font-size:13.5px">'
                      '<b>Possível conclusão: aplicada menor que a recomendada</b>'
                      '<ul style="margin:6px 0 0 18px;padding:0">' + itens + '</ul>'
                      '<div style="margin-top:6px;font-size:12px">Para finalizar, escreva <b>FINAL</b> no comentário do último lançamento no Farmbox.</div></div>')
    if not blocos:
        return h
    m = re.search(r'<main[^>]*>', h)
    if not m:
        return h
    h = h[:m.end()] + ''.join(blocos) + h[m.end():]
    # o app move a tela inicial para o topo do <main> ao carregar; este script leva as faixas para antes dela
    js = ('<script>(function(){function sobe(){var m=document.querySelector("main");if(!m)return;'
          '[].slice.call(m.querySelectorAll(":scope>.alertaest")).reverse().forEach(function(x){m.insertBefore(x,m.firstChild)})}'
          'sobe();setTimeout(sobe,1800)})();</script>')
    k = h.rfind('</body>')
    return h + js if k < 0 else h[:k] + js + h[k:]


EXTRA_B64 = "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"
RODAPE_B64 = "eNp9UkFuwjAQvOcVVnoBqUlISEJxQlRUaN+xdUxwlXiRbQEl4jU99dwn8LEaIlUEoV5Wmt2dGe/ITr5CNFwRVoPWM1dhGbtFXortXyd0iwVIwWsgL6CU+MA8sPP+UuQWc6251qgEkKU2CszpuxIMCG/IG9fm9IWkRDKvFEpenX6YuKcztuZA1oqvZu7amI2mQbADv+FBkqTxdDp9iiZpOnWLQRoPyQV750YeQHFHLr6Sa0DUBmnZ3cK6U3yw73muzjOfYeMW/46vXIIut8LJtfmsedFB/5xfa/jeeFCLSlLGpW1nGyhLISsapps9CSNbIluyWkjurbmo1oaGfnK8EiHWpW1AVULSUW/gq7BdoTTeriNORqPsgrU4cBomVpdhjYo+hK/jRbS8IUft1XJ0u5x1lt47GoMNjTf7G/r4sY/jnpyf3BCg7eS3oAaex4Q8wDC75FNyhvaTCJRU2h9xzIMuSMdxnF8FJeVB"
JS = r"""
<style>.btatu.rodando{background:#e9dcb8;pointer-events:none}.hatu.rodando{opacity:.6;pointer-events:none}.atumsg{display:block;width:100%;font-size:12.5px;margin-top:6px;color:#F3E6C4}.atumsg b{color:#fff}.hact{flex-wrap:wrap}.hact .atumsg{color:var(--verde);font-size:12px}.hact .atumsg b{color:var(--verde)}</style>
<script>
(() => {
  const TRIG = 'trig_01PgWGXdKJdMrdEoagmEWHV3', SRV = 'Claude Code Remote';   // tarefa única = rotina completa (WhatsApp → Farmbox → painel e app)
  const bt = document.querySelector('.btatu'); if (!bt) return;
  let mcp = null, rodou = false;
  const bts = () => [...document.querySelectorAll('.btatu,.hatu')];
  const rot = t => bts().forEach(b => b.textContent = t);
  const msg = t => { const v = bts().find(e => e.offsetParent) || bt; let m = document.querySelector('.atumsg'); if (!m) { m = document.createElement('span'); m.className = 'atumsg'; v.parentNode.appendChild(m); } m.innerHTML = t; };
  const hh = d => d.toLocaleTimeString('pt-BR', {hour: '2-digit', minute: '2-digit'});
  (async () => { try { mcp = await window.claude?.use?.('mcp'); } catch (e) { mcp = null; }
    if (mcp) { setTimeout(() => rot('⟳ Rodar rotina completa'), 2500); rot('⟳ Rodar rotina completa'); bt.title = 'Lê as fichas do WhatsApp, lança as áreas no Farmbox, finaliza as APs e atualiza o painel e o app (leva uns 10 a 15 minutos)'; } })();
  bt.addEventListener('click', async ev => {
    if (!mcp || rodou) return;            // sem conector: o link só recarrega a página (comportamento normal)
    ev.preventDefault();
    bts().forEach(b => b.classList.add('rodando')); rot('⟳ Atualizando…');
    try {
      await mcp.callTool(SRV, 'fire_trigger', {trigger_id: TRIG, text: 'Disparado pelo botão Atualizar do painel em ' + new Date().toLocaleString('pt-BR')});
      rodou = true; const fim = new Date(Date.now() + 12 * 60000);
      msg(`Rotina completa iniciada às <b>${hh(new Date())}</b>: lendo as fichas do WhatsApp, lançando no Farmbox e atualizando o painel e o app. Por volta das <b>${hh(fim)}</b> toque em <b>⟳ Recarregar</b> para ver o painel novo.`);
      bts().forEach(b => b.classList.remove('rodando')); rot('⟳ Recarregar');
    } catch (e) {
      bts().forEach(b => b.classList.remove('rodando')); rot('⟳ Rodar rotina completa');
      const c = e && e.code;
      msg(c === 'approval_required' || c === 'not_granted' ? 'Para atualizar pelo botão, permita o acesso ao "Claude Code Remote" quando o Claude pedir (menu Permissões do painel).'
        : c === 'needs_reauth' || c === 'server_not_connected' ? 'O conector "Claude Code Remote" não está conectado nesta conta. A página foi só recarregada.'
        : c === 'tool_error' ? 'Não foi possível iniciar a rotina (só a conta da Daniela pode disparar). A rotina roda sozinha às 8h10, 11h52, 14h52 e 17h52.'
        : 'Não foi possível iniciar a atualização agora. Tente de novo em instantes.');
    }
  });
})();
</script>
<script>
document.addEventListener('click', e => { const l = e.target.closest && e.target.closest('.vmenu label.chip'); if (!l) return; const d = l.closest('.vmenu');
  const sm = d.querySelector('summary small'); if (sm) sm.textContent = l.textContent.replace(/\s*\d+\s*$/, '').trim() === 'Todos' ? 'toque para filtrar' : '· ' + l.textContent.replace(/\s*\d+\s*$/, '').trim();
  d.parentNode.querySelectorAll('.vmenu').forEach(m => { if (m !== d) { var q = m.querySelector('summary small'); if (q) q.textContent = 'toque para filtrar'; m.open = false; } });
  setTimeout(() => { d.open = false; }, 0); });
</script>
<script>
document.addEventListener('click', function(e){
  var f = e.target.closest && e.target.closest('#apsheet [data-x]'); if (f) { var o = document.getElementById('apsheet'); if (o) o.remove(); return; }
  var l = e.target.closest && e.target.closest('.aplink'); if (!l) return;
  var src = document.querySelector('#apdata [data-ap="' + l.getAttribute('data-ap') + '"]'); if (!src) return;
  var old = document.getElementById('apsheet'); if (old) old.remove();
  var o = document.createElement('div'); o.id = 'apsheet'; o.setAttribute('data-x', '1');
  o.style.cssText = 'position:fixed;inset:0;z-index:99999;background:rgba(0,0,0,.45);display:flex;align-items:flex-end;justify-content:center';
  o.innerHTML = '<div style="background:#fff;width:100%;max-width:640px;max-height:88vh;overflow:auto;border-radius:18px 18px 0 0;padding:14px 16px 24px;box-shadow:0 -6px 24px rgba(0,0,0,.25)"><div style="text-align:right"><button data-x="1" style="border:0;background:#3D6421;color:#fff;border-radius:16px;padding:6px 14px;font:600 13px system-ui">Fechar ✕</button></div>' + src.innerHTML + '</div>';
  o.addEventListener('click', function(ev){ if (ev.target === o) o.remove(); });
  document.body.appendChild(o);
});
</script>
<script>
document.addEventListener('toggle', function(e){ var d = e.target; if (!d.matches || !d.matches('#talhoes details.tal, #variedades details.tal, #variedades details.tlv')) return;
  var cls = d.classList.contains('tlv') ? 'tlv' : 'tal'; var sib = Array.prototype.filter.call(d.parentNode.children, function(x){ return x !== d && x.tagName === 'DETAILS' && x.classList.contains(cls); });
  sib.forEach(function(x){ x.style.display = d.open ? 'none' : ''; });
  if (d.open) { var r = d.getBoundingClientRect(); if (r.top < 0 || r.top > 300) d.scrollIntoView({block: 'start'}); } }, true);
</script>"""
def main():
    h = open(sys.argv[1], encoding='utf-8').read()
    head = re.search(r'<head[^>]*>(.*?)</head>', h, re.S).group(1)
    body = re.search(r'<body[^>]*>(.*)</body>', h, re.S).group(1)
    head = re.sub(r'<meta[^>]*(charset|viewport)[^>]*>', '', head)
    import os, base64, zlib
    EXTRA = zlib.decompress(base64.b64decode(EXTRA_B64)).decode('utf-8')   # tela inicial nova, menu, acordeões etc. (06/11/2026)
    RODAPE = zlib.decompress(base64.b64decode(RODAPE_B64)).decode('utf-8')
    i = body.rfind('</main>')
    if i >= 0:
        j = body.find('<footer', i); k = body.find('</footer>', j)
        body = body[:i] + EXTRA + '\n</main>' + (body[i+7:j] + RODAPE + body[k+9:] if j >= 0 and k >= 0 else body[i+7:] + RODAPE)
    body = aliviar(body)
    try:
        body = faixa_alertas(body, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'estoque.json'))
    except Exception as e:
        print('aviso: faixa de alertas não aplicada:', e)
    open(sys.argv[2], 'w', encoding='utf-8').write(head + '\n' + body + JS)
    print('ok', len(head) + len(body))

if __name__ == '__main__':
    main()
