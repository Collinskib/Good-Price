/* Site-wide animation layer: scroll reveals, hero entrance, parallax,
   fly-to-cart, toast feedback. All decorative — guarded by
   prefers-reduced-motion and degrades gracefully without JS. */
(function () {
  'use strict';

  var reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  function reduced() { return reducedMotion.matches; }

  // GSAP + ScrollTrigger upgrade path. When the CDN scripts are absent or
  // blocked, every feature below falls back to the CSS/WAAPI implementation.
  var hasGsap = !!(window.gsap && window.ScrollTrigger);
  if (hasGsap) {
    gsap.registerPlugin(window.ScrollTrigger);
  }

  /* ---------- Scroll reveals ---------- */

  var revealObserver = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add('is-revealed');
        revealObserver.unobserve(entry.target);
      }
    });
  }, { threshold: 0.12, rootMargin: '0px 0px -8% 0px' });

  function staggerGroup(container) {
    var index = 0;
    Array.prototype.forEach.call(container.children, function (child) {
      if (!child.hasAttribute('data-reveal-item')) {
        child.setAttribute('data-reveal-item', '');
      }
      if (!child.style.getPropertyValue('--reveal-delay')) {
        child.style.setProperty('--reveal-delay', Math.min(index * 60, 480) + 'ms');
      }
      index += 1;
    });
  }

  function scan(root) {
    if (root.querySelectorAll) {
      root.querySelectorAll('[data-reveal-group]').forEach(staggerGroup);
      root.querySelectorAll(
        '[data-reveal]:not(.is-revealed), [data-reveal-item]:not(.is-revealed)'
      ).forEach(function (el) { revealObserver.observe(el); });
    }
    if (root.nodeType === 1) {
      if (root.hasAttribute && root.hasAttribute('data-reveal-group')) staggerGroup(root);
      if (root.hasAttribute &&
          (root.hasAttribute('data-reveal') || root.hasAttribute('data-reveal-item')) &&
          !root.classList.contains('is-revealed')) {
        revealObserver.observe(root);
      }
    }
  }

  // Catch nodes injected later (infinite scroll, dynamic fragments).
  var mo = new MutationObserver(function (mutations) {
    mutations.forEach(function (m) {
      m.addedNodes.forEach(function (node) { scan(node); });
    });
  });
  mo.observe(document.body, { childList: true, subtree: true });

  /* ---------- Hero entrance ---------- */

  function splitWords(node, counter) {
    // Recursively wrap each word's text nodes in .hero-word spans so they can
    // be staggered without breaking nested markup like <br> or colored spans.
    Array.prototype.slice.call(node.childNodes).forEach(function (child) {
      if (child.nodeType === Node.TEXT_NODE) {
        var frag = document.createDocumentFragment();
        child.textContent.split(/(\s+)/).forEach(function (piece) {
          if (!piece) return;
          if (/^\s+$/.test(piece)) {
            frag.appendChild(document.createTextNode(piece));
          } else {
            var span = document.createElement('span');
            span.className = 'hero-word';
            span.style.setProperty('--word-delay', counter.n * 70 + 'ms');
            counter.n += 1;
            span.textContent = piece;
            frag.appendChild(span);
          }
        });
        node.replaceChild(frag, child);
      } else if (child.nodeType === Node.ELEMENT_NODE && child.tagName !== 'BR') {
        splitWords(child, counter);
      }
    });
  }

  function runHeroEntrance() {
    var headline = document.querySelector('.hero-headline');
    if (!headline) {
      document.querySelectorAll('.hero-fade').forEach(function (el) {
        el.classList.add('is-in');
      });
      return;
    }

    if (reduced()) return; // everything stays visible by default

    if (hasGsap) {
      splitWords(headline, { n: 0 });
      var words = headline.querySelectorAll('.hero-word');
      var fades = document.querySelectorAll('.hero-fade');
      var tl = gsap.timeline();
      gsap.set(words, { y: '0.55em', rotation: 2.5 });
      tl.to(words, {
        opacity: 1, y: 0, rotation: 0,
        duration: 0.6,
        ease: 'power3.out',
        stagger: 0.07
      });
      fades.forEach(function (el) {
        var delay = (parseFloat(el.style.getPropertyValue('--hero-delay')) || 0) / 1000;
        tl.fromTo(el,
          { opacity: 0, y: 14 },
          { opacity: 1, y: 0, duration: 0.6, ease: 'power3.out',
            onComplete: function () { el.classList.add('is-in'); } },
          delay);
      });
      return;
    }

    splitWords(headline, { n: 0 });
    requestAnimationFrame(function () {
      headline.querySelectorAll('.hero-word').forEach(function (w) {
        w.classList.add('is-in');
      });
    });
    document.querySelectorAll('.hero-fade').forEach(function (el) {
      requestAnimationFrame(function () { el.classList.add('is-in'); });
    });
  }

  /* ---------- Subtle parallax ---------- */

  var parallaxEls = [];
  var parallaxQueued = false;

  function updateParallax() {
    parallaxQueued = false;
    var vh = window.innerHeight;
    parallaxEls.forEach(function (el) {
      var rect = el.getBoundingClientRect();
      if (rect.bottom < 0 || rect.top > vh) return;
      // Element's offset from viewport center drives a small translate.
      var progress = (rect.top + rect.height / 2 - vh / 2) / vh;
      var y = Math.max(-20, Math.min(20, progress * -20));
      el.style.setProperty('--parallax-y', y.toFixed(1) + 'px');
    });
  }

  function queueParallax() {
    if (!parallaxQueued) {
      parallaxQueued = true;
      requestAnimationFrame(updateParallax);
    }
  }

  function initParallax() {
    parallaxEls = Array.prototype.slice.call(document.querySelectorAll('[data-parallax]'));
    if (!parallaxEls.length || reduced()) return;

    if (hasGsap) {
      parallaxEls.forEach(function (el) {
        gsap.fromTo(el, { y: 20 }, {
          y: -20,
          ease: 'none',
          scrollTrigger: {
            trigger: el,
            start: 'top bottom',
            end: 'bottom top',
            scrub: 0.6
          }
        });
      });
      return;
    }

    window.addEventListener('scroll', queueParallax, { passive: true });
    updateParallax();
  }

  /* ---------- Fly to cart + toast ---------- */

  function cartTarget() {
    var links = document.querySelectorAll('a[href$="/cart/"]');
    for (var i = 0; i < links.length; i++) {
      if (links[i].offsetParent !== null) return links[i];
    }
    return links[0] || null;
  }

  function showToast(message) {
    var toast = document.createElement('div');
    toast.className = 'cart-toast';
    toast.setAttribute('role', 'status');
    toast.innerHTML =
      '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>' +
      '<span></span>';
    toast.lastElementChild.textContent = message;
    document.body.appendChild(toast);
    setTimeout(function () {
      toast.classList.add('is-leaving');
      setTimeout(function () { toast.remove(); }, 350);
    }, 2200);
  }

  function flyToCart(sourceImg) {
    var target = cartTarget();
    if (!sourceImg || !target || reduced()) {
      if (target) bumpCart(target);
      return;
    }
    var from = sourceImg.getBoundingClientRect();
    var to = target.getBoundingClientRect();
    if (!from.width || !from.height) { bumpCart(target); return; }

    var clone = sourceImg.cloneNode();
    clone.className = 'fly-to-cart-img';
    clone.style.left = from.left + 'px';
    clone.style.top = from.top + 'px';
    clone.style.width = from.width + 'px';
    clone.style.height = from.height + 'px';
    document.body.appendChild(clone);

    var dx = to.left + to.width / 2 - (from.left + from.width / 2);
    var dy = to.top + to.height / 2 - (from.top + from.height / 2);
    var anim = clone.animate([
      { transform: 'translate(0, 0) scale(1)', opacity: 1 },
      { transform: 'translate(' + dx * 0.5 + 'px, ' + (dy - 60) + 'px) scale(0.55)', opacity: 0.9, offset: 0.6 },
      { transform: 'translate(' + dx + 'px, ' + dy + 'px) scale(0.08)', opacity: 0.35 }
    ], { duration: 650, easing: 'cubic-bezier(0.3, 0.7, 0.4, 1)', fill: 'forwards' });

    anim.onfinish = function () {
      clone.remove();
      bumpCart(target);
    };
  }

  function bumpCart(target) {
    if (reduced()) return;
    target.classList.remove('cart-bump');
    void target.offsetWidth;
    target.classList.add('cart-bump');
  }

  document.addEventListener('cart:added', function (e) {
    var el = e.detail && e.detail.el;
    var card = el && el.closest ? el.closest('.product-card') : null;
    var img = card ? card.querySelector('img.product-card-image') : null;
    flyToCart(img);
    showToast('Added to cart');
  });

  /* ---------- Sticky header shrink ---------- */

  var headerEl = document.querySelector('header');
  var headerQueued = false;
  function updateHeader() {
    headerQueued = false;
    if (headerEl) headerEl.classList.toggle('header-scrolled', window.scrollY > 24);
  }
  if (headerEl) {
    window.addEventListener('scroll', function () {
      if (!headerQueued) {
        headerQueued = true;
        requestAnimationFrame(updateHeader);
      }
    }, { passive: true });
  }

  /* ---------- Count-up numbers ---------- */

  var countObserver = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) return;
      countObserver.unobserve(entry.target);
      var el = entry.target;
      var m = el.textContent.trim().match(/^(\d+)(.*)$/);
      if (!m) return;
      var target = parseInt(m[1], 10);
      var suffix = m[2] || '';
      if (reduced()) { el.textContent = target + suffix; return; }
      var state = { val: 0 };
      var render = function () { el.textContent = Math.round(state.val) + suffix; };
      if (hasGsap) {
        gsap.to(state, { val: target, duration: 1.1, ease: 'power2.out', onUpdate: render });
      } else {
        var start = null;
        var dur = 900;
        var step = function (ts) {
          if (!start) start = ts;
          var p = Math.min((ts - start) / dur, 1);
          state.val = target * (1 - Math.pow(1 - p, 3));
          render();
          if (p < 1) requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
      }
    });
  }, { threshold: 0.5 });

  document.querySelectorAll('[data-count-up]').forEach(function (el) {
    countObserver.observe(el);
  });

  /* ---------- Init ---------- */

  function init() {
    scan(document);
    runHeroEntrance();
    initParallax();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
