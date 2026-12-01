{
  // 차트를 누르거나 손가락으로 밀면 그날 날짜와 가격을 보여준다
  const fmt = (v, m, u) => m === 'KR' ? Math.round(v).toLocaleString('ko-KR') + '원'
    : (u === 'USD' ? '$' : '') + v.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + (u === 'USD' ? '' : ' ' + u);
  for (const fig of document.querySelectorAll('.chart')) {
    let s;
    try { s = JSON.parse(fig.dataset.s); } catch (err) { continue; }
    const plot = fig.querySelector('.plot'), tip = fig.querySelector('.tip'), cross = fig.querySelector('.cross');
    const n = s.c.length;
    const show = (clientX) => {
      const r = plot.getBoundingClientRect();
      const t = Math.min(1, Math.max(0, (clientX - r.left) / r.width));
      const i = Math.round(t * (n - 1));
      const x = i / (n - 1);
      cross.setAttribute('x1', x * 1000); cross.setAttribute('x2', x * 1000);
      tip.textContent = s.d[i].slice(2).replaceAll('-', '.') + '  ' + fmt(s.c[i], s.m, s.u);
      tip.hidden = false;
      const half = tip.offsetWidth / 2;
      tip.style.left = Math.min(r.width - half, Math.max(half, x * r.width)) + 'px';
      plot.classList.add('on');
    };
    const hide = () => { tip.hidden = true; plot.classList.remove('on'); };
    plot.addEventListener('pointermove', ev => show(ev.clientX));
    plot.addEventListener('pointerdown', ev => show(ev.clientX));
    // 휴대폰에서는 손을 떼도 가격이 남아 있도록, 마우스일 때만 숨긴다
    plot.addEventListener('pointerleave', ev => { if (ev.pointerType === 'mouse') hide(); });
  }
}
{
  // 전체 찾기: 입력한 말이 들어간 기사만 남긴다
  const q = document.getElementById('q'), qn = document.getElementById('qn');
  if (q) {
    const arts = [...document.querySelectorAll('#allnews li.art')];
    let t;
    q.addEventListener('input', () => {
      clearTimeout(t);
      t = setTimeout(() => {
        const words = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
        let n = 0;
        arts.forEach(li => {
          const ok = !words.length || words.every(w => li.dataset.t.includes(w));
          li.classList.toggle('hide', !ok);
          if (ok) n++;
        });
        qn.textContent = !words.length ? '' : n ? `'${q.value.trim()}' 들어간 기사 ${n}개` : '찾는 기사가 없습니다. 다른 말로 찾아보세요.';
      }, 200);
    });
  }
}
