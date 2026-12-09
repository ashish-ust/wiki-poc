import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MergeDialog, conflictFrom } from "./MergeDialog";

describe("MergeDialog", () => {
  it("reads 409 details and publishes the merged text on the new base", async () => {
    const conflict = conflictFrom(
      {
        base_version: 1,
        current_version: 2,
        current_markdown: "theirs\n",
        your_markdown: "mine\n",
      },
      "fallback",
    );
    expect(conflict).not.toBeNull();
    const onResolve = vi.fn();
    render(<MergeDialog conflict={conflict!} onResolve={onResolve} onCancel={() => undefined} />);
    expect(screen.getByTestId("diff")).toHaveTextContent("theirs");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Start from published" }));
    await user.type(screen.getByLabelText("Merged Markdown"), "plus mine");
    await user.click(screen.getByRole("button", { name: "Publish merged" }));
    expect(onResolve).toHaveBeenCalledWith("theirs\nplus mine", 2);
  });

  it("ignores errors without conflict details", () => {
    expect(conflictFrom({}, "x")).toBeNull();
  });
});
