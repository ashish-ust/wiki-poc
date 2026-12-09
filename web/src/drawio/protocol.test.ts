import { parseDrawioMessage, svgFromDataUri } from "./protocol";

describe("draw.io protocol", () => {
  it("accepts only same-origin JSON messages from the editor frame", () => {
    const source = {} as MessageEventSource;
    const ok = new MessageEvent("message", {
      data: '{"event":"init"}',
      origin: "http://localhost",
      source: source as Window,
    });
    expect(parseDrawioMessage(ok, "http://localhost", source)).toEqual({ event: "init" });
    const evil = new MessageEvent("message", {
      data: '{"event":"init"}',
      origin: "https://evil.example",
    });
    expect(parseDrawioMessage(evil, "http://localhost", null)).toBeNull();
    const junk = new MessageEvent("message", { data: "not json", origin: "http://localhost" });
    expect(parseDrawioMessage(junk, "http://localhost", null)).toBeNull();
  });

  it("decodes exported SVG data URIs", () => {
    const svg = '<svg xmlns="http://www.w3.org/2000/svg"/>';
    expect(svgFromDataUri(`data:image/svg+xml;base64,${btoa(svg)}`)).toBe(svg);
    expect(svgFromDataUri(`data:image/svg+xml,${encodeURIComponent(svg)}`)).toBe(svg);
  });
});
