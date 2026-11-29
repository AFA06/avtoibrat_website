/* Homepage sections: reveal on scroll, number count-up, team filter, YouTube player. */
(function(){
  const root = document.documentElement;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const io = 'IntersectionObserver' in window;

  /* Reveal + count-up start when a block enters the screen. */
  const format = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  function countUp(el){
    const target = parseInt(el.dataset.count, 10);
    if (!target || still) return;
    const start = performance.now(), length = Math.min(1800, 700 + target * 2);
    (function tick(now){
      const t = Math.min(1, (now - start) / length), eased = 1 - Math.pow(1 - t, 3);
      el.textContent = format(Math.round(target * eased));
      if (t < 1) requestAnimationFrame(tick);
    })(start);
  }
  if (io && !still) {
    root.classList.add('lx-js');
    document.querySelectorAll('.lx-ring').forEach(r => r.classList.add('is-pending'));
    document.querySelectorAll('[data-count]').forEach(el => { if (parseInt(el.dataset.count, 10)) el.textContent = '0'; });
    const seen = new IntersectionObserver(entries => entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      const el = entry.target;
      seen.unobserve(el);
      if (el.matches('[data-reveal]')) {
        const siblings = el.parentElement ? [...el.parentElement.children].filter(c => c.matches('[data-reveal]')) : [];
        el.style.transitionDelay = Math.min(siblings.indexOf(el), 5) * 80 + 'ms';
        el.classList.add('is-in');
      }
      if (el.matches('[data-count]')) countUp(el);
      if (el.matches('.lx-ring')) el.classList.remove('is-pending');
    }), {rootMargin: '0px 0px -10% 0px', threshold: .12});
    document.querySelectorAll('[data-reveal],[data-count],.lx-ring').forEach(el => seen.observe(el));
  }

  /* Team: show everyone, only teachers or only instructors. */
  document.querySelectorAll('.lx-filter').forEach(group => {
    const people = group.parentElement.querySelectorAll('.lx-person');
    group.addEventListener('click', e => {
      const button = e.target.closest('button[data-filter]');
      if (!button) return;
      group.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
      const role = button.dataset.filter;
      people.forEach(p => { p.hidden = role !== 'all' && p.dataset.role !== role; p.classList.add('is-in'); });
    });
  });

  /* Videos: a light poster until the visitor presses play; the playlist swaps the main video. */
  const embed = id => 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(id) + '?autoplay=1&rel=0&modestbranding=1&playsinline=1';
  document.querySelectorAll('[data-player]').forEach(player => {
    const section = player.closest('.lx-videos');
    const title = player.querySelector('.lx-player__title');
    function play(id, label){
      const frame = document.createElement('iframe');
      frame.src = embed(id);
      frame.title = label || 'YouTube video';
      frame.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share';
      frame.allowFullscreen = true;
      frame.referrerPolicy = 'strict-origin-when-cross-origin';
      const current = player.querySelector('iframe, .lx-player__poster');
      current.replaceWith(frame);
      frame.focus();
    }
    player.addEventListener('click', e => {
      const poster = e.target.closest('.lx-player__poster');
      if (poster) play(poster.dataset.video, title && title.textContent);
    });
    section.querySelectorAll('.lx-playlist button').forEach(button => button.addEventListener('click', () => {
      section.querySelectorAll('.lx-playlist button').forEach(b => b.removeAttribute('aria-current'));
      button.setAttribute('aria-current', 'true');
      if (title) title.textContent = button.dataset.title;
      play(button.dataset.video, button.dataset.title);
      if (innerWidth < 1100) player.scrollIntoView({behavior: still ? 'auto' : 'smooth', block: 'center'});
    }));
  });
})();
