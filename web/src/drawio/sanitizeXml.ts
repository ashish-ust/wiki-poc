import { sanitizeHtml } from "../lib/sanitize";

/**
 * Sanitise labels inside diagram XML before the viewer renders them. Labels may contain
 * HTML (html=1 style); we run each `value`/`label` attribute through DOMPurify.
 * Compressed pages are left as-is: the viewer renders those with html labels escaped
 * because we never enable `html` on untrusted input.
 */
export function sanitizeDiagramXml(xml: string): string {
  const doc = new DOMParser().parseFromString(xml, "application/xml");
  if (doc.getElementsByTagName("parsererror").length) return xml;
  for (const el of Array.from(doc.getElementsByTagName("*"))) {
    for (const attr of ["value", "label", "tooltip", "link"]) {
      const value = el.getAttribute(attr);
      if (value === null) continue;
      if (attr === "link") {
        if (/^\s*(javascript|data|vbscript):/i.test(value)) el.removeAttribute(attr);
        continue;
      }
      el.setAttribute(attr, sanitizeHtml(value));
    }
  }
  return new XMLSerializer().serializeToString(doc);
}
