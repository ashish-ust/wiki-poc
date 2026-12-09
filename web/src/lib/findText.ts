/** Select and scroll to the first occurrence of `text` inside the rendered page. */
export function findAndSelect(text: string, root: ParentNode = document): boolean {
  const container = root.querySelector('[data-testid="page-content"]');
  if (!container || !text) return false;
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const value = node.textContent ?? "";
    const index = value.indexOf(text);
    if (index >= 0) {
      const range = document.createRange();
      range.setStart(node, index);
      range.setEnd(node, index + text.length);
      const selection = window.getSelection();
      selection?.removeAllRanges();
      selection?.addRange(range);
      node.parentElement?.scrollIntoView({ behavior: "smooth", block: "center" });
      return true;
    }
  }
  return false;
}
