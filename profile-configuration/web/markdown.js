(function (global) {
  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderMath(tex, display) {
    if (global.katex && typeof global.katex.renderToString === "function") {
      try {
        return global.katex.renderToString(tex, { throwOnError: false, displayMode: display });
      } catch (err) {
        return "<code>" + escapeHtml(tex) + "</code>";
      }
    }
    return "<code>" + escapeHtml(tex) + "</code>";
  }

  function inline(text) {
    let html = escapeHtml(text);
    html = html.replace(/\$\$([\s\S]+?)\$\$/g, function (_, tex) {
      return renderMath(tex, true);
    });
    html = html.replace(/\\\[([\s\S]+?)\\\]/g, function (_, tex) {
      return renderMath(tex, true);
    });
    html = html.replace(/\\\(([\s\S]+?)\\\)/g, function (_, tex) {
      return renderMath(tex, false);
    });
    html = html.replace(/\$([^$\n]+?)\$/g, function (_, tex) {
      return renderMath(tex, false);
    });
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    html = html.replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>');
    return html;
  }

  function splitRow(line) {
    let text = String(line || "").trim();
    if (text.startsWith("|")) text = text.slice(1);
    if (text.endsWith("|")) text = text.slice(0, -1);
    return text.split("|").map((cell) => cell.trim());
  }

  function isTableSep(line) {
    return /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
  }

  function isTableRow(line) {
    const text = String(line || "").trim();
    return text.includes("|") && !text.startsWith("```");
  }

  function alignOf(cell) {
    const text = String(cell || "").trim();
    const left = text.startsWith(":");
    const right = text.endsWith(":");
    if (left && right) return "center";
    if (right) return "right";
    if (left) return "left";
    return "";
  }

  function tableHtml(header, sep, rows) {
    const aligns = splitRow(sep).map(alignOf);
    const head = splitRow(header)
      .map((cell, index) => {
        const align = aligns[index] ? ` style="text-align:${aligns[index]}"` : "";
        return `<th${align}>${inline(cell)}</th>`;
      })
      .join("");
    const body = rows
      .map((line) => {
        const cells = splitRow(line)
          .map((cell, index) => {
            const align = aligns[index] ? ` style="text-align:${aligns[index]}"` : "";
            return `<td${align}>${inline(cell)}</td>`;
          })
          .join("");
        return `<tr>${cells}</tr>`;
      })
      .join("");
    return `<div class="md-table"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function render(src) {
    const lines = String(src || "").replace(/\r\n/g, "\n").split("\n");
    const out = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (line.startsWith("```")) {
        const lang = line.slice(3).trim();
        const buf = [];
        i += 1;
        while (i < lines.length && !lines[i].startsWith("```")) {
          buf.push(lines[i]);
          i += 1;
        }
        const body = escapeHtml(buf.join("\n"));
        if (lang === "mermaid") {
          out.push('<pre class="mermaid-src"><code>' + body + "</code></pre>");
        } else {
          out.push('<pre><code class="lang-' + escapeHtml(lang) + '">' + body + "</code></pre>");
        }
        i += 1;
        continue;
      }
      if (line.trim() === "$$" || line.trim() === "\\[") {
        const close = line.trim() === "$$" ? "$$" : "\\]";
        const buf = [];
        i += 1;
        while (i < lines.length && lines[i].trim() !== close) {
          buf.push(lines[i]);
          i += 1;
        }
        out.push('<div class="md-math">' + renderMath(buf.join("\n"), true) + "</div>");
        i += 1;
        continue;
      }
      if (/^#{1,3} /.test(line)) {
        const level = line.match(/^#+/)[0].length;
        out.push("<h" + level + ">" + inline(line.slice(level + 1)) + "</h" + level + ">");
        i += 1;
        continue;
      }
      if (isTableRow(line) && i + 1 < lines.length && isTableSep(lines[i + 1])) {
        const header = line;
        const sep = lines[i + 1];
        const rows = [];
        i += 2;
        while (i < lines.length && isTableRow(lines[i]) && !isTableSep(lines[i])) {
          rows.push(lines[i]);
          i += 1;
        }
        out.push(tableHtml(header, sep, rows));
        continue;
      }
      if (/^\s*[-*] /.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*] /.test(lines[i])) {
          items.push("<li>" + inline(lines[i].replace(/^\s*[-*] /, "")) + "</li>");
          i += 1;
        }
        out.push("<ul>" + items.join("") + "</ul>");
        continue;
      }
      if (!line.trim()) {
        i += 1;
        continue;
      }
      const para = [line];
      i += 1;
      while (
        i < lines.length &&
        lines[i].trim() &&
        !/^```/.test(lines[i]) &&
        !/^#{1,3} /.test(lines[i]) &&
        !(isTableRow(lines[i]) && i + 1 < lines.length && isTableSep(lines[i + 1]))
      ) {
        para.push(lines[i]);
        i += 1;
      }
      out.push("<p>" + inline(para.join("\n")).replace(/\n/g, "<br>") + "</p>");
    }
    return out.join("");
  }

  global.renderMarkdown = render;
})(window);
