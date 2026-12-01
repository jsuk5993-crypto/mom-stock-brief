{
  // ─────────────────────────────────────────────────────────────
  // 내 주식(어머니가 직접 등록) + 화면 바꾸기
  // 등록한 내용은 이 기기 브라우저(localStorage)에만 저장된다. 어디로도 보내지 않는다.
  // ─────────────────────────────────────────────────────────────
  const D = JSON.parse(document.getElementById('page-data').textContent);
  const KEY = 'mom-holdings-v1';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } },
  };

  // 보유 정보: 브라우저 저장값 → 없으면 자녀가 넣어둔 값(HOLDINGS_JSON)
  let H = {};
  try { H = JSON.parse(store.get(KEY) || 'null'); } catch (e) { H = null; }
  if (!H) {
    H = {};
    for (const [code, h] of Object.entries(D.serverHoldings || {})) {
      const s = D.stocks.find(x => x.code === code);
      H[code] = {name: s ? s.name : code, market: s ? s.market : 'KR', avg: h.avg_price, qty: h.qty || 0,
                 target: h.target || 0, stop: h.stop || 0};
    }
  }
  const saveH = () => store.set(KEY, JSON.stringify(H));

  const watch = {}; D.stocks.forEach(s => { watch[s.code] = s; });
  const uni = {}; (D.uni || []).forEach(r => { uni[r[0]] = r; });

  // ── ☆ 관심 종목: 이 기기 브라우저에 목록 저장. 설문 우체통이 켜져 있으면 넣기/빼기만 보낸다 (가격·수량은 안 보냄)
  const SKEY = 'mom-stars-v1', SMAX = D.starMax || 10;
  const nameOf = code => (watch[code] && watch[code].name) || (uni[code] && uni[code][1]) || code;
  const marketOf = code => (watch[code] ? watch[code].market : (/^\d{6}$/.test(code) ? 'KR' : 'US'));
  let ST = null;
  try { ST = JSON.parse(store.get(SKEY) || 'null'); } catch (e) { ST = null; }
  if (!Array.isArray(ST)) ST = (D.starCodes || []).slice(0, SMAX).map(code => ({code, name: nameOf(code), market: marketOf(code)}));
  const saveST = () => store.set(SKEY, JSON.stringify(ST));
  const starred = code => ST.some(x => x.code === code);

  const priceOf = code => {
    const w = watch[code];
    if (w && w.last != null) return {last: w.last, pct: w.pct, cur: w.cur, market: w.market, detail: w.detail, date: w.date};
    const u = uni[code];
    if (u && u[3] != null) return {last: u[3], pct: u[4], cur: 'KRW', market: 'KR', detail: false, date: D.uniAsOf};
    return null;
  };
  const money = (v, cur, sign) => {
    if (v == null || isNaN(v)) return '-';
    const s = sign ? (v > 0 ? '+' : v < 0 ? '-' : '') : '';
    const a = sign ? Math.abs(v) : v;
    if (cur === 'KRW' || !cur) return s + Math.round(a).toLocaleString('ko-KR') + '원';
    return s + (cur === 'USD' ? '$' : '') + a.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + (cur === 'USD' ? '' : ' ' + cur);
  };
  const ud = v => (v > 0 ? ['up', '▲'] : v < 0 ? ['down', '▼'] : ['flat', '–']);
  const pct = v => (v == null || isNaN(v) ? '-' : (v > 0 ? '+' : '') + v.toFixed(2) + '%');
  const num = v => { const n = parseFloat(String(v).replace(/[,\s원$]/g, '')); return isFinite(n) && n > 0 ? n : 0; };

  // ── 내 주식 합계와 목록 ─────────────────────────────
  const $total = document.getElementById('mine-total');
  const $list = document.getElementById('mine-list');
  const $form = document.getElementById('mine-form');
  const $add = document.getElementById('btn-add'), $manage = document.getElementById('btn-manage'), $share = document.getElementById('btn-share');

  function holdingCells(code) {
    const h = H[code], p = priceOf(code);
    if (!h) return '';
    const cur = p ? p.cur : (h.market === 'KR' ? 'KRW' : 'USD');
    const rows = [['내 평균 매수가', money(h.avg, cur)]];
    if (p) {
      const r = (p.last / h.avg - 1) * 100, [c, a] = ud(r);
      rows.push(['지금 수익률', `<span class="${c}">${a} ${pct(r)}</span>`]);
      if (h.qty) rows.push(['평가 손익', `<span class="${c}">${money((p.last - h.avg) * h.qty, cur, true)}</span>`]);
      if (h.target) rows.push(['내 목표가까지', pct((h.target / p.last - 1) * 100)]);
      if (h.stop) rows.push(['내 손절가까지', pct((h.stop / p.last - 1) * 100)]);
    }
    if (h.qty) rows.push(['보유 수량', h.qty.toLocaleString('ko-KR') + '주']);
    return rows.map(([k, v]) => `<div><b>${k}</b><span>${v}</span></div>`).join('');
  }

  function renderMine() {
    const codes = Object.keys(H);
    let cost = 0, val = 0, today = 0, n = 0, usd = false;
    const rows = codes.map(code => {
      const h = H[code], p = priceOf(code);
      if (!p) {
        return `<button type="button" class="hrow pick" data-v="mine" data-code="${esc(code)}">
          <span class="n"><b>${esc(h.name)}</b><small>가격은 다음 정리부터 보입니다</small></span><span class="r"></span></button>`;
      }
      const r = (p.last / h.avg - 1) * 100, [c, a] = ud(r), [tc, ta] = ud(p.pct);
      let amt = '';
      if (h.qty) {
        const rate = p.cur === 'KRW' ? 1 : D.fx;
        if (p.cur !== 'KRW') usd = true;
        if (rate) { cost += h.avg * h.qty * rate; val += p.last * h.qty * rate; today += (p.last - p.last / (1 + (p.pct || 0) / 100)) * h.qty * rate; n++; }
        amt = `<span class="${c}">${money((p.last - h.avg) * h.qty, p.cur, true)}</span>`;
      }
      return `<button type="button" class="hrow pick" data-v="mine" data-code="${esc(code)}">
        <span class="n"><b>${esc(h.name)}</b><small>오늘 <i class="${tc}">${ta} ${pct(p.pct)}</i></small></span>
        <span class="r"><b class="${c}">${a} ${pct(r)}</b>${amt}</span></button>`;
    });
    if (!codes.length) {
      $total.innerHTML = '<div class="welcome"><p><b>아직 등록한 주식이 없습니다.</b></p>' +
        '<p>아래 <b>＋ 내 주식 등록하기</b>를 누르고, 가지고 계신 주식 이름과 산 가격을 넣어 주세요. 수익률을 바로 계산해 드립니다.</p></div>';
    } else if (n) {
      const tr = cost ? (val / cost - 1) * 100 : 0, [c, a] = ud(tr), [tc, ta] = ud(today);
      $total.innerHTML = `<div class="total"><p class="lbl">내 주식 전체 평가금액</p><p class="big">${money(val, 'KRW')}</p>
        <p class="${c} tr">${a} ${money(val - cost, 'KRW', true)} (${pct(tr)})</p>
        <p class="today">오늘 하루 <span class="${tc}">${ta} ${money(today, 'KRW', true)}</span></p>
        <p class="src">산 금액 ${money(cost, 'KRW')} 기준${usd && D.fx ? ` · 미국 주식은 환율 ${D.fx.toFixed(1)}원으로 계산` : ''}</p></div>`;
    } else {
      $total.innerHTML = '<p class="hint">수량을 넣으시면 전체 평가금액도 계산해 드립니다.</p>';
    }
    $list.innerHTML = rows.join('');
    $manage.hidden = $share.hidden = !codes.length;
    if (codes.length) $total.insertAdjacentHTML('beforeend', '<p class="hint">종목을 누르면 아래에 자세한 내용이 나옵니다.</p>');
    // 종목 화면의 '내가 가진 주식' 칸
    document.querySelectorAll('.hold').forEach(el => {
      const cells = holdingCells(el.dataset.code);
      el.innerHTML = cells ? `<div class="mine"><h4>내가 가진 주식</h4><div class="grid">${cells}</div></div>` : '';
    });
    drawRefs();
    if (!H[sel.mine]) sel.mine = codes[0];
    if (!document.getElementById('mine').hidden) place('mine');
  }

  // ── 차트에 내 매수가·목표가·손절가 선 ─────────────────
  function drawRefs() {
    document.querySelectorAll('figure.chart').forEach(fig => {
      let s; try { s = JSON.parse(fig.dataset.s); } catch (e) { return; }
      const g = fig.querySelector('g.refs'), labs = fig.querySelector('.reflabs'), leg = fig.querySelector('.lrefs');
      const h = H[s.code];
      g.innerHTML = labs.innerHTML = leg.innerHTML = '';
      if (!h) return;
      const lines = [['내 평균 매수가', h.avg, 'buy'], ['내 목표가', h.target, 'tgt'], ['내 손절가', h.stop, 'stp']].filter(x => x[1]);
      for (const [lbl, v, k] of lines) {
        let y = 300 - (v - s.lo) / (s.hi - s.lo) * 300, out = '';
        if (y < 0) { y = 2; out = ' ↑ 그래프보다 위'; } else if (y > 300) { y = 298; out = ' ↓ 그래프보다 아래'; }
        g.insertAdjacentHTML('beforeend', `<line class="rl ${k}" x1="0" x2="1000" y1="${y}" y2="${y}"/>`);
        labs.insertAdjacentHTML('beforeend', `<span class="rlab ${k}" style="top:${(y / 3).toFixed(1)}%">${lbl} ${money(v, s.m === 'KR' ? 'KRW' : s.u)}${out}</span>`);
        leg.insertAdjacentHTML('beforeend', `<span class="k ${k}">${lbl}</span>`);
      }
    });
  }

  // ── 등록 화면 ──────────────────────────────────────
  let editing = null;   // {code, name, market}
  function search(q) {
    q = q.trim().toLowerCase();
    if (!q) return [];
    const out = [], seen = new Set();
    const push = (code, name, label, last, cur) => {
      if (seen.has(code) || out.length >= 12) return;
      seen.add(code); out.push({code, name, label, last, cur});
    };
    for (const s of D.stocks) {
      if (s.name.toLowerCase().includes(q) || s.code.toLowerCase().startsWith(q))
        push(s.code, s.name, (s.market === 'KR' ? '국내' : '미국') + ' · 관심 종목', s.last, s.cur);
    }
    for (const r of D.uni || []) {
      if (r[1].toLowerCase().includes(q) || r[0].startsWith(q)) push(r[0], r[1], r[2], r[3], 'KRW');
      if (out.length >= 12) break;
    }
    return out;
  }
  function openAdd(prefill) {
    editing = prefill || null;
    $form.hidden = false;
    if (!editing) {
      $form.innerHTML = `<h3>어떤 주식인가요?</h3>
        <label for="f-q">회사 이름이나 종목 번호를 넣으세요</label>
        <input id="f-q" type="search" placeholder="예: 삼성전자, 카카오, 005930" autocomplete="off">
        <div id="f-res" class="res"></div>
        <button type="button" class="act" data-close>닫기</button>`;
      const q = $form.querySelector('#f-q'), res = $form.querySelector('#f-res');
      q.addEventListener('input', () => {
        const r = search(q.value);
        const raw = q.value.trim().toUpperCase();
        let html = r.map(x => `<button type="button" class="opt" data-code="${esc(x.code)}" data-name="${esc(x.name)}" data-m="${x.cur === 'KRW' ? 'KR' : 'US'}">
          <b>${esc(x.name)}</b><small>${esc(x.label)} · ${esc(x.code)}${x.last != null ? ' · 지금 ' + money(x.last, x.cur) : ''}</small></button>`).join('');
        if (/^[A-Z.]{1,6}$/.test(raw) && !watch[raw])
          html += `<button type="button" class="opt" data-code="${esc(raw)}" data-name="${esc(raw)}" data-m="US">
            <b>미국 주식 ${esc(raw)}</b><small>가격은 자녀에게 보낸 뒤 다음 정리부터 보입니다</small></button>`;
        res.innerHTML = q.value.trim() ? (html || '<p class="hint">찾는 회사가 없습니다. 이름을 조금만 넣어 보세요. 예: "삼성"</p>') : '';
      });
      setTimeout(() => q.focus(), 50);
      return;
    }
    const h = H[editing.code] || {};
    const p = priceOf(editing.code);
    const cur = p ? p.cur : (editing.market === 'KR' ? 'KRW' : 'USD');
    $form.innerHTML = `<h3>${esc(editing.name)}</h3>
      ${p ? `<p class="hint">지금 가격 ${money(p.last, cur)}</p>` : ''}
      <label for="f-avg">산 가격 (1주에 얼마) <em>꼭 적어 주세요</em></label>
      <input id="f-avg" inputmode="decimal" placeholder="${cur === 'KRW' ? '예: 61000' : '예: 185.50'}" value="${h.avg || ''}">
      <p class="hint">증권사 앱의 '평균 매입가'(평단가)를 보고 적으시면 됩니다.</p>
      <label for="f-qty">가진 수량 (몇 주) <em>몰라도 괜찮아요</em></label>
      <input id="f-qty" inputmode="numeric" placeholder="예: 120" value="${h.qty || ''}">
      <details${h.target || h.stop ? ' open' : ''}><summary>목표가·손절가도 적기 (선택)</summary>
        <label for="f-tgt">이 가격이 되면 팔 생각 (목표가)</label><input id="f-tgt" inputmode="decimal" value="${h.target || ''}">
        <label for="f-stp">이 가격까지 내리면 정리할 생각 (손절가)</label><input id="f-stp" inputmode="decimal" value="${h.stop || ''}">
      </details>
      <p id="f-msg" class="msg" role="alert"></p>
      <div class="row"><button type="button" class="act main" id="f-save">저장하기</button><button type="button" class="act" data-close>취소</button></div>`;
    $form.querySelector('#f-save').addEventListener('click', () => {
      const avg = num($form.querySelector('#f-avg').value);
      if (!avg) { $form.querySelector('#f-msg').textContent = '산 가격을 숫자로 적어 주세요. 예: 61000'; return; }
      H[editing.code] = {name: editing.name, market: editing.market, avg,
        qty: Math.round(num($form.querySelector('#f-qty').value)),
        target: num($form.querySelector('#f-tgt').value), stop: num($form.querySelector('#f-stp').value)};
      const ok = saveH();
      sel.mine = editing.code;
      $form.hidden = true; $form.innerHTML = '';
      renderMine();
      toast(ok ? `${editing.name}을(를) 저장했습니다.` : '이 브라우저는 저장이 막혀 있어 화면을 닫으면 사라집니다.');
      $total.scrollIntoView({behavior: 'smooth', block: 'start'});
    });
    setTimeout(() => $form.querySelector('#f-avg').focus(), 50);
  }
  function openManage() {
    $form.hidden = false;
    $form.innerHTML = '<h3>등록한 주식 고치기·지우기</h3>' + Object.entries(H).map(([code, h]) =>
      `<div class="mrow"><b>${esc(h.name)}</b><span>${money(h.avg, h.market === 'KR' ? 'KRW' : 'USD')}${h.qty ? ' · ' + h.qty.toLocaleString('ko-KR') + '주' : ''}</span>
       <div class="row"><button type="button" class="act" data-edit="${esc(code)}">고치기</button>
       <button type="button" class="act del" data-del="${esc(code)}">지우기</button></div></div>`).join('') +
      '<button type="button" class="act" data-close>닫기</button>';
  }
  $form.addEventListener('click', ev => {
    const t = ev.target.closest('button');
    if (!t) return;
    if (t.hasAttribute('data-close')) { $form.hidden = true; $form.innerHTML = ''; return; }
    if (t.classList.contains('opt')) { openAdd({code: t.dataset.code, name: t.dataset.name, market: t.dataset.m}); return; }
    if (t.dataset.edit) { const h = H[t.dataset.edit]; openAdd({code: t.dataset.edit, name: h.name, market: h.market}); return; }
    if (t.dataset.del) {
      if (t.dataset.sure !== '1') { t.dataset.sure = '1'; t.textContent = '한 번 더 누르면 지워집니다'; return; }
      const name = H[t.dataset.del].name;
      delete H[t.dataset.del]; saveH(); renderMine();
      Object.keys(H).length ? openManage() : ($form.hidden = true);
      toast(`${name}을(를) 지웠습니다.`);
    }
  });
  $add.addEventListener('click', () => openAdd());
  $manage.addEventListener('click', openManage);

  // ── 자녀에게 보내기 (공유 또는 복사) ──────────────────
  $share.addEventListener('click', async () => {
    const lines = Object.entries(H).map(([code, h]) =>
      `${h.name}(${code}) 평균 ${money(h.avg, h.market === 'KR' ? 'KRW' : 'USD')}${h.qty ? ' ' + h.qty + '주' : ''}` +
      (watch[code] ? '' : ' ← 관심 종목에 추가 필요'));
    shareText(`[${D.owner} 주식 목록]\n` + lines.join('\n'));
  });
  async function shareText(text) {
    try {
      if (navigator.share) { await navigator.share({text}); return; }
    } catch (e) { if (e && e.name === 'AbortError') return; }
    try { await navigator.clipboard.writeText(text); toast('복사했습니다. 카카오톡 대화창에 붙여넣어 보내세요.'); return; } catch (e) {}
    $form.hidden = false;
    $form.innerHTML = `<h3>아래 글을 길게 눌러 복사해서 보내세요</h3><textarea readonly rows="6">${esc(text)}</textarea>
      <button type="button" class="act" data-close>닫기</button>`;
  }

  function toast(msg) {
    let t = document.getElementById('toast');
    if (!t) { t = document.createElement('p'); t.id = 'toast'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
    t.textContent = msg; t.classList.add('on');
    clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('on'), 3200);
  }

  // ── 화면 바꾸기 (아래 버튼 / 종목 고르기 / 종목 안 버튼) ──
  const views = [...document.querySelectorAll('.view')];
  const navs = [...document.querySelectorAll('.nv')];
  const sel = {};
  if (ST.length) sel.watch = ST[0].code;
  function place(view) {
    const slot = document.querySelector(`.slot[data-v="${view}"]`);
    const code = sel[view];
    if (!slot) return;
    // 자리에 있던 자세한 화면은 지우지 말고 보관함으로 되돌린다
    const keep = document.getElementById('store');
    slot.querySelectorAll('article.stock:not(.basic)').forEach(a => keep.appendChild(a));
    if (!code) { slot.replaceChildren(); return; }
    const art = document.querySelector(`article.stock[data-code="${CSS.escape(code)}"]`);
    if (art) {
      if (art.parentElement !== slot) slot.replaceChildren(art);
    } else if ((view === 'mine' && H[code]) || (view === 'watch' && starred(code))) {
      slot.innerHTML = basicCard(code, view);
      paintStars();
    }
    document.querySelectorAll(`.pick[data-v="${view}"]`).forEach(b =>
      b.setAttribute('aria-pressed', b.dataset.code === code ? 'true' : 'false'));
  }
  function basicCard(code, view) {
    const h = H[code], name = h ? h.name : nameOf(code), market = h ? h.market : marketOf(code);
    const p = priceOf(code), cur = p ? p.cur : (market === 'KR' ? 'KRW' : 'USD');
    const src = p && !p.detail ? (D.uniMeta || '한국거래소 전 종목 시세') : '';
    let note;
    if (starred(code)) {
      note = D.form ? '관심 종목에 넣었습니다. <b>다음 정리</b>(아침 6시·낮 12시·저녁 6시 무렵)부터 그래프·소식·AI 정리가 나옵니다.'
                    : '관심 종목에 넣었습니다. 그래프·소식·AI 정리는 자녀가 목록에 추가하면 나옵니다. <b>자녀에게 보내기</b>로 알려 주세요.';
    } else {
      note = '이 주식은 관심 종목이 아니어서 그래프·소식·AI 정리가 없습니다. 위의 <b>☆ 관심 종목에 넣기</b>를 누르시면 함께 보여드립니다.';
    }
    return `<article class="stock basic"><header><h2>${esc(name)}</h2><span class="code">${market === 'KR' ? '국내' : '미국'} · ${esc(code)}</span>
      <button type="button" class="star" data-star="${esc(code)}" data-name="${esc(name)}" data-m="${esc(market)}">☆ 관심 종목에 넣기</button></header>
      ${p ? `<div class="pricebox"><span class="price">${money(p.last, cur)}</span><span class="chg ${ud(p.pct)[0]}">${ud(p.pct)[1]} ${pct(p.pct)}</span>
      <span class="asof">${esc(p.date || '')} 기준${src ? ' · ' + esc(src) : ''}</span></div>` : '<p class="src">가격은 다음 정리부터 보입니다.</p>'}
      ${h ? `<div class="mine"><h4>내가 가진 주식</h4><div class="grid">${holdingCells(code)}</div></div>` : ''}
      <p class="note">${note}</p></article>`;
  }

  // ── ☆ 관심 종목 목록·버튼 ─────────────────────────
  const $wlist = document.getElementById('watch-list'), $wform = document.getElementById('watch-form');
  function renderWatch() {
    if (!$wlist) return;
    if (!ST.length) {
      $wlist.innerHTML = `<div class="welcome" style="grid-column:1/-1"><p><b>아직 관심 종목이 없습니다.</b></p>
        <p>아래 <b>☆ 관심 종목 넣기</b>를 누르고 회사 이름을 찾아 누르세요. 최대 ${SMAX}개까지 넣을 수 있습니다.</p></div>`;
    } else {
      $wlist.innerHTML = ST.map(x => {
        const p = priceOf(x.code), [c] = ud(p ? p.pct : 0);
        return `<button type="button" class="pick" data-v="watch" data-code="${esc(x.code)}" aria-pressed="${x.code === sel.watch}">
          <b><i class="s">★</i> ${esc(x.name)}</b>${p ? `<i class="${c}">${pct(p.pct)}</i>` : '<small>다음 정리부터</small>'}</button>`;
      }).join('');
    }
    if (!starred(sel.watch)) sel.watch = ST.length ? ST[0].code : undefined;
    paintStars();
    if (!document.getElementById('watch').hidden) place('watch');
  }
  function paintStars() {
    document.querySelectorAll('.star[data-star]').forEach(b => {
      const on = starred(b.dataset.star);
      b.classList.toggle('on', on); b.classList.remove('sure'); delete b.dataset.sure;
      b.textContent = on ? '★ 관심 종목' : '☆ 관심 종목에 넣기';
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function sendStar(action, code, name) {
    if (!D.form || !D.form.url) return;
    const f = new FormData();
    f.append(D.form.action, action); f.append(D.form.code, code); f.append(D.form.name, name);
    // 구글 설문지로 넣기/빼기만 보낸다. 응답 내용은 볼 수 없으므로(no-cors) 결과는 다음 정리 때 확인된다
    fetch(D.form.url, {method: 'POST', mode: 'no-cors', body: f}).catch(() => toast('인터넷이 끊겨 보내지 못했습니다. 다시 눌러 주세요.'));
  }
  // 이 기기에는 ☆인데 서버 목록에 없는 종목 → 다시 보낸다.
  // (우체통이 켜지기 전에 누른 ☆, 인터넷이 끊겨 못 보낸 ☆). 같은 종목은 3시간에 한 번만.
  function resendStars() {
    if (!D.form || !D.form.url) return;
    const server = new Set(D.starCodes || []);
    let sent = {};
    try { sent = JSON.parse(store.get('mom-stars-sent-v1') || '{}') || {}; } catch (e) { sent = {}; }
    const now = Date.now();
    for (const x of ST) {
      if (server.has(x.code) || (sent[x.code] && now - sent[x.code] < 3 * 3600e3)) continue;
      sendStar('add', x.code, x.name);
      sent[x.code] = now;
    }
    store.set('mom-stars-sent-v1', JSON.stringify(sent));
  }
  function toggleStar(code, name, market, btn) {
    if (starred(code)) {
      if (btn && btn.dataset.sure !== '1') { btn.dataset.sure = '1'; btn.classList.add('sure'); btn.textContent = '한 번 더 누르면 뺍니다'; return; }
      ST = ST.filter(x => x.code !== code); saveST(); sendStar('remove', code, name);
      toast(`${name}을(를) 관심 종목에서 뺐습니다.`);
    } else {
      if (ST.length >= SMAX) { toast(`관심 종목은 ${SMAX}개까지입니다. 하나를 빼고 넣어 주세요.`); return; }
      ST.push({code, name, market}); saveST(); sendStar('add', code, name);
      toast(watch[code] && watch[code].detail ? `${name}을(를) 관심 종목에 넣었습니다.`
        : `${name}을(를) 관심 종목에 넣었습니다. ${D.form ? '다음 정리부터 자세한 내용이 나옵니다.' : ''}`);
    }
    renderWatch();
    if (!document.getElementById('mine').hidden) place('mine');
  }
  function openStarAdd() {
    $wform.hidden = false;
    $wform.innerHTML = `<h3>어떤 종목을 넣을까요?</h3>
      <label for="w-q">회사 이름이나 종목 번호를 넣으세요</label>
      <input id="w-q" type="search" placeholder="예: 삼성전자, 카카오, 005930" autocomplete="off">
      <div id="w-res" class="res"></div>
      <button type="button" class="act" data-close>닫기</button>`;
    const q = $wform.querySelector('#w-q'), res = $wform.querySelector('#w-res');
    q.addEventListener('input', () => {
      const raw = q.value.trim().toUpperCase();
      let html = search(q.value).map(x => `<button type="button" class="opt" data-code="${esc(x.code)}" data-name="${esc(x.name)}" data-m="${x.cur === 'KRW' ? 'KR' : 'US'}">
        <b>${starred(x.code) ? '★ ' : ''}${esc(x.name)}</b><small>${esc(x.label)} · ${esc(x.code)}${x.last != null ? ' · 지금 ' + money(x.last, x.cur) : ''}${starred(x.code) ? ' · 이미 관심 종목' : ''}</small></button>`).join('');
      if (/^[A-Z][A-Z.]{0,5}$/.test(raw) && !watch[raw] && !uni[raw])
        html += `<button type="button" class="opt" data-code="${esc(raw)}" data-name="${esc(raw)}" data-m="US">
          <b>미국 주식 ${esc(raw)}</b><small>미국 티커(예: AAPL). 가격은 다음 정리부터 보입니다</small></button>`;
      res.innerHTML = q.value.trim() ? (html || '<p class="hint">찾는 회사가 없습니다. 이름을 조금만 넣어 보세요. 예: "삼성"</p>') : '';
    });
    setTimeout(() => q.focus(), 50);
  }
  if ($wform) {
    $wform.addEventListener('click', ev => {
      const t = ev.target.closest('button');
      if (!t) return;
      if (t.hasAttribute('data-close')) { $wform.hidden = true; $wform.innerHTML = ''; return; }
      if (t.classList.contains('opt')) {
        const code = t.dataset.code;
        $wform.hidden = true; $wform.innerHTML = '';
        if (!starred(code)) toggleStar(code, t.dataset.name, t.dataset.m);
        if (starred(code)) { sel.watch = code; renderWatch(); place('watch'); }
      }
    });
    document.getElementById('btn-star-add').addEventListener('click', openStarAdd);
    const $ss = document.getElementById('btn-star-share');
    if ($ss) $ss.addEventListener('click', () => shareText(`[${D.owner} 관심 종목]\n` +
      ST.map(x => `${x.name}(${x.code})` + (watch[x.code] && watch[x.code].detail ? '' : ' ← 목록에 추가 필요')).join('\n')));
  }

  function show(id, scroll = true) {
    if (!document.getElementById(id)) return;
    views.forEach(v => { v.hidden = v.id !== id; });
    navs.forEach(b => b.setAttribute('aria-current', b.dataset.view === id ? 'page' : 'false'));
    place(id);
    store.set('view', id);
    if (location.hash !== '#' + id) history.replaceState(null, '', '#' + id);
    if (scroll) window.scrollTo(0, 0);
  }
  navs.forEach(b => b.addEventListener('click', () => show(b.dataset.view)));
  document.addEventListener('click', ev => {
    const b = ev.target.closest('.pick');
    if (b) {
      sel[b.dataset.v] = b.dataset.code;
      place(b.dataset.v);
      const slot = document.querySelector(`.slot[data-v="${b.dataset.v}"]`);
      if (slot && b.classList.contains('hrow')) slot.scrollIntoView({behavior: 'smooth', block: 'start'});
      return;
    }
    const sb = ev.target.closest('.star[data-star]');
    if (sb) { toggleStar(sb.dataset.star, sb.dataset.name, sb.dataset.m, sb); return; }
    const t = ev.target.closest('.seg');
    if (t) {
      const g = t.dataset.g;
      document.querySelectorAll(`.seg[data-g="${CSS.escape(g)}"]`).forEach(x => x.setAttribute('aria-selected', x === t ? 'true' : 'false'));
      document.querySelectorAll(`.pane[data-g="${CSS.escape(g)}"]`).forEach(p => { p.hidden = p.dataset.p !== t.dataset.p; });
    }
  });

  renderMine();
  renderWatch();
  resendStars();
  const start = (location.hash || '').slice(1) || store.get('view');
  show(document.getElementById(start || '') ? start : 'mine', false);
  window.addEventListener('hashchange', () => show(location.hash.slice(1)));
}
