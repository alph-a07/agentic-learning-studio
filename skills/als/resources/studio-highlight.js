/* Agentic Learning Studio — Bundled highlight.js bootstrap (offline, zero-CDN)
 * Highlights code-workbench blocks (with auto-detection for already-rendered lessons
 * lacking language attributes) and wraps lines with balanced tags for CSS line numbers.
 */
(function () {
  function splitBalancedHtmlLines(htmlStr) {
    var lines = htmlStr.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n');
    if (lines.length > 1 && lines[lines.length - 1] === '') lines.pop();
    var openTags = [];
    return lines.map(function (line) {
      var prefix = openTags.join('');
      var tagRe = /<(\/?)span(\b[^>]*)>/g;
      var m;
      while ((m = tagRe.exec(line)) !== null) {
        if (m[1] === '/') openTags.pop();
        else openTags.push(m[0]);
      }
      var suffix = '';
      for (var i = openTags.length - 1; i >= 0; i--) suffix += '</span>';
      return prefix + line + suffix;
    });
  }

  function detectExplicitLanguage(pre, codeEl) {
    var cls = (codeEl.className || '').match(/\blanguage-([a-zA-Z0-9_+#-]+)\b/);
    if (cls && cls[1]) return cls[1].toLowerCase();
    var dl = pre ? pre.getAttribute('data-lang') : '';
    return dl ? dl.trim().toLowerCase() : '';
  }

  function highlightWorkbenchBlocks() {
    if (!window.hljs || typeof window.hljs.highlight !== 'function') return;
    var nodes = document.querySelectorAll('pre.code-workbench-code > code, .narrative-prose pre > code');
    for (var i = 0; i < nodes.length; i++) {
      var codeEl = nodes[i];
      if (codeEl.getAttribute('data-als-hl') === '1') continue;
      var pre = codeEl.parentElement;
      var isWorkbench = !!(pre && pre.classList.contains('code-workbench-code'));
      var raw = codeEl.textContent || '';
      if (!raw.trim()) continue;
      var lang = detectExplicitLanguage(pre, codeEl);
      var result;
      try {
        if (lang && window.hljs.getLanguage && window.hljs.getLanguage(lang)) {
          result = window.hljs.highlight(raw, { language: lang, ignoreIllegals: true });
        } else {
          result = window.hljs.highlightAuto(raw);
          if (!lang && result && result.language && pre && !pre.getAttribute('data-lang')) {
            pre.setAttribute('data-lang', result.language);
          }
        }
      } catch (e) {
        continue;
      }
      if (!result || typeof result.value !== 'string') continue;
      codeEl.classList.add('hljs');
      if (isWorkbench) {
        var lineHtmls = splitBalancedHtmlLines(result.value);
        if (pre) pre.classList.add('has-line-numbers');
        codeEl.innerHTML = lineHtmls
          .map(function (lh) {
            return '<span class="cwb-line"><span class="cwb-line-text">' + lh + '</span></span>';
          })
          .join('\n');
      } else {
        codeEl.innerHTML = result.value;
      }
      codeEl.setAttribute('data-als-hl', '1');
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', highlightWorkbenchBlocks);
  } else {
    highlightWorkbenchBlocks();
  }
  window.alsHighlightCodeBlocks = highlightWorkbenchBlocks;
})();
