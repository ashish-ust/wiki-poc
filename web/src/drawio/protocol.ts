/** draw.io embed-mode JSON protocol (https://www.drawio.com/doc/faq/embed-mode). */
export type DrawioEvent =
  | { event: "init" }
  | { event: "load" }
  | { event: "save"; xml: string; exit?: boolean }
  | { event: "export"; data: string; xml: string; format: string; message?: { exit?: boolean } }
  | { event: "exit"; modified?: boolean }
  | { event: "autosave"; xml: string };

export function parseDrawioMessage(
  event: MessageEvent<unknown>,
  expectedOrigin: string,
  source: MessageEventSource | null,
): DrawioEvent | null {
  if (event.origin !== expectedOrigin) return null;
  if (source && event.source !== source) return null;
  if (typeof event.data !== "string") return null;
  try {
    const parsed: unknown = JSON.parse(event.data);
    if (parsed && typeof parsed === "object" && "event" in parsed) return parsed as DrawioEvent;
  } catch {
    return null;
  }
  return null;
}

/** draw.io exports SVG as a data URI; decode it to SVG text. */
export function svgFromDataUri(data: string): string {
  const comma = data.indexOf(",");
  if (!data.startsWith("data:image/svg+xml") || comma < 0) return data;
  const meta = data.slice(0, comma);
  const body = data.slice(comma + 1);
  if (meta.includes(";base64")) {
    const bytes = Uint8Array.from(atob(body), (c) => c.charCodeAt(0));
    return new TextDecoder().decode(bytes);
  }
  return decodeURIComponent(body);
}

export const EMBED_URL =
  "/drawio/index.html?embed=1&proto=json&spin=1&offline=1&stealth=1&noExitBtn=0&saveAndExit=1&ui=min&libraries=1&configure=0";
