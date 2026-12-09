import { screen, waitFor } from "@testing-library/react";
import { Viewer } from "./Viewer";
import { renderWithProviders, mockFetch } from "../test/utils";

describe("Viewer", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("renders wiki Markdown with heading anchors, panels, status and wiki links", async () => {
    mockFetch(() => undefined);
    renderWithProviders(
      <Viewer
        pageId="p1"
        spaceKey="ENG"
        markdown={
          "# Deploy\n\n## Setup\n\n## Setup\n\n:::warning\nCareful **now**.\n:::\n\nSee [[Runbook]] ::status[DONE]{color=green}\n\n::toc\n"
        }
      />,
    );
    const content = await screen.findByTestId("page-content");
    await waitFor(() => expect(content.querySelector("h2#setup-1")).not.toBeNull());
    expect(content.querySelector("h1#deploy")).not.toBeNull();
    expect(content.querySelector('.panel[data-kind="warning"]')?.textContent).toContain(
      "Careful now.",
    );
    expect(content.querySelector('.status[data-color="green"]')?.textContent).toBe("DONE");
    expect(screen.getByText("Runbook").closest("a")).toHaveAttribute("href", "/resolve/Runbook");
    expect(content.querySelector('[contenteditable="true"]')).toBeNull();
    await waitFor(() => expect(screen.getAllByRole("link", { name: "Setup" })).toHaveLength(2));
  });
});
