import { sanitizeHtml, sanitizeSvg } from "./sanitize";
import { sanitizeDiagramXml } from "../drawio/sanitizeXml";

describe("sanitizers", () => {
  it("strips scripts and handlers", () => {
    expect(sanitizeHtml('<b onclick="x()">ok</b><script>alert(1)</script>')).toBe("<b>ok</b>");
    expect(sanitizeSvg('<svg><script>alert(1)</script><rect width="1"/></svg>')).not.toContain(
      "script",
    );
  });

  it("cleans diagram labels and javascript links", () => {
    const xml =
      '<mxGraphModel><root><mxCell id="a" value="&lt;img src=x onerror=alert(1)&gt;API" link="javascript:alert(1)"/></root></mxGraphModel>';
    const out = sanitizeDiagramXml(xml);
    expect(out).not.toContain("onerror");
    expect(out).not.toContain("javascript:");
    expect(out).toContain("API");
  });
});
