import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { renderAnswer } from "./AskPanel";

describe("renderAnswer", () => {
  it("links [n] markers to the cited page anchor", () => {
    const citations = [
      {
        n: 1,
        page_id: "p1",
        space_key: "ENG",
        title: "Deploy",
        path: "Eng › Deploy",
        anchor: "rollback",
        url: "/pages/p1#rollback",
      },
    ];
    render(
      <MemoryRouter>{renderAnswer("Run make deploy [1]. Unknown [2].", citations)}</MemoryRouter>,
    );
    const link = screen.getByRole("link", { name: "[1]" });
    expect(link).toHaveAttribute("href", "/pages/p1#rollback");
    expect(screen.queryByRole("link", { name: "[2]" })).toBeNull();
  });
});
