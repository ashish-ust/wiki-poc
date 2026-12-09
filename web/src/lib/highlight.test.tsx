import { render } from "@testing-library/react";
import { renderHighlights } from "./highlight";

describe("renderHighlights", () => {
  it("marks «terms» and never interprets HTML", () => {
    const { container } = render(
      <p>{renderHighlights("run «deploy» <img src=x onerror=alert(1)> «now»")}</p>,
    );
    expect(container.querySelectorAll("mark")).toHaveLength(2);
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img src=x onerror=alert(1)>");
  });
});
