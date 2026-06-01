/* Arui's Atelier — 共享脚本 */
(function () {
  // 主题切换
  const root = document.documentElement;
  const saved = localStorage.getItem('atelier-theme');
  if (saved) root.setAttribute('data-theme', saved);
  else if (matchMedia('(prefers-color-scheme: dark)').matches)
    root.setAttribute('data-theme', 'dark');

  document.addEventListener('click', e => {
    const t = e.target.closest('[data-toggle-theme]');
    if (!t) return;
    const cur = root.getAttribute('data-theme') === 'dark' ? '' : 'dark';
    if (cur) root.setAttribute('data-theme', cur);
    else root.removeAttribute('data-theme');
    localStorage.setItem('atelier-theme', cur);
  });

  // 阅读进度
  const bar = document.querySelector('.progress');
  if (bar) {
    const onScroll = () => {
      const h = document.documentElement;
      const total = h.scrollHeight - h.clientHeight;
      const pct = total > 0 ? (h.scrollTop / total) * 100 : 0;
      bar.style.width = pct + '%';
    };
    document.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }

  // TOC 高亮
  const tocLinks = document.querySelectorAll('.toc a[href^="#"]');
  if (tocLinks.length) {
    const ids = [...tocLinks].map(a => a.getAttribute('href').slice(1));
    const targets = ids.map(id => document.getElementById(id)).filter(Boolean);
    const io = new IntersectionObserver(entries => {
      entries.forEach(en => {
        if (en.isIntersecting) {
          tocLinks.forEach(a => a.classList.toggle(
            'active', a.getAttribute('href') === '#' + en.target.id));
        }
      });
    }, { rootMargin: '-25% 0px -65% 0px' });
    targets.forEach(t => io.observe(t));
  }

  // 时间戳
  const ts = document.querySelector('[data-stamp]');
  if (ts) {
    const d = new Date();
    ts.textContent = `${d.getFullYear()}.${String(d.getMonth()+1).padStart(2,'0')}.${String(d.getDate()).padStart(2,'0')}`;
  }

  // 入场交错
  const stagger = document.querySelectorAll('[data-stagger] > *');
  stagger.forEach((el, i) => {
    el.style.animation = 'rise 0.9s cubic-bezier(0.2,0.8,0.2,1) both';
    el.style.animationDelay = (i * 0.06) + 's';
  });
})();
