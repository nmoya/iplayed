/**
 * Tests for static/js/copy-code-to-clipboard.js.
 *
 * The script runs immediately when evaluated: it prepends a copy button to
 * every `pre code[data-lang]` (when `navigator.clipboard` exists). jsdom does
 * not implement `innerText`, so the tests polyfill it with `textContent`
 * (see helpers.js) to exercise the content extraction paths.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { runScript, setBody, polyfillInnerText, click } from './helpers.js';

function setClipboard(writeText) {
  Object.defineProperty(window.navigator, 'clipboard', {
    configurable: true,
    value: writeText ? { writeText } : undefined,
  });
}

/** Plain code block: content is extracted from innerText, empty lines dropped. */
function plainFixture() {
  return `
  <pre><code data-lang="python">def hello():
    print("hi")

</code></pre>
  <pre><code>no data-lang attribute</code></pre>`;
}

/** Line-numbered (data-linenos) block: content comes from the table rows. */
function linenosFixture() {
  const pre = document.createElement('pre');
  pre.setAttribute('data-linenos', '');
  const code = document.createElement('code');
  code.setAttribute('data-lang', 'rust');
  const table = document.createElement('table');
  const tbody = document.createElement('tbody');
  const rows = [
    ['1', 'fn main() {'],
    ['2', '    println!("hi");'],
    ['3', '}'],
  ];
  for (const [lineno, text] of rows) {
    const tr = document.createElement('tr');
    const tdLnos = document.createElement('td');
    tdLnos.textContent = lineno;
    const tdCode = document.createElement('td');
    tdCode.textContent = text;
    tr.append(tdLnos, tdCode);
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  code.appendChild(table);
  pre.appendChild(code);
  return pre;
}

describe('copy-code-to-clipboard.js', () => {
  let writeText;

  beforeEach(() => {
    polyfillInnerText();
    writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard(writeText);
  });

  afterEach(() => {
    vi.useRealTimers();
    setClipboard(undefined);
    delete window.HTMLElement.prototype.innerText;
  });

  it('prepends a "Copy" button to every pre code[data-lang]', () => {
    setBody(plainFixture());
    runScript('copy-code-to-clipboard.js');
    const code = document.querySelector('pre code[data-lang]');
    const button = code.firstElementChild;
    expect(button.tagName).toBe('BUTTON');
    expect(button.classList.contains('copy-button')).toBe(true);
    expect(button.innerText).toBe('Copy');
    // code without data-lang gets no button
    const plain = document.querySelectorAll('pre code')[1];
    expect(plain.querySelector('.copy-button')).toBe(null);
  });

  it('copies the plain code content (empty lines removed) on click and shows "Copied!"', () => {
    setBody(plainFixture());
    runScript('copy-code-to-clipboard.js');
    const button = document.querySelector('pre code[data-lang] .copy-button');
    click(button);
    expect(button.innerText).toBe('Copied!');
    expect(writeText).toHaveBeenCalledTimes(1);
    expect(writeText).toHaveBeenCalledWith('def hello():\n    print("hi")');
  });

  it('copies the line-numbered table content (last cell of each row) when data-linenos is set', () => {
    setBody('<div></div>');
    document.body.firstElementChild.appendChild(linenosFixture());
    runScript('copy-code-to-clipboard.js');
    const button = document.querySelector('pre[data-linenos] code[data-lang] .copy-button');
    expect(button).not.toBe(null);
    click(button);
    expect(writeText).toHaveBeenCalledWith('fn main() {    println!("hi");}');
  });

  it('resets the button label back to "Copy" after the timeout', () => {
    vi.useFakeTimers();
    setBody(plainFixture());
    runScript('copy-code-to-clipboard.js');
    const button = document.querySelector('pre code[data-lang] .copy-button');
    click(button);
    expect(button.innerText).toBe('Copied!');
    vi.advanceTimersByTime(999);
    expect(button.innerText).toBe('Copied!');
    vi.advanceTimersByTime(1);
    expect(button.innerText).toBe('Copy');
    expect(writeText).toHaveBeenCalledTimes(1);
  });

  it('adds no button when navigator.clipboard is undefined', () => {
    setClipboard(undefined);
    setBody(plainFixture());
    runScript('copy-code-to-clipboard.js');
    expect(document.querySelectorAll('.copy-button').length).toBe(0);
    expect(writeText).not.toHaveBeenCalled();
  });
});
