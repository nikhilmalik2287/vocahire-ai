import { render, screen } from "@testing-library/react";
import { ScoreRing } from "@/components/ScoreRing";
import { StatePill } from "@/components/VoiceOrb";
import { Alert } from "@/components/ui/misc";

describe("components", () => {
  it("ScoreRing exposes an accessible label", () => {
    render(<ScoreRing value={7.5} label="Overall" />);
    expect(screen.getByRole("img", { name: "Overall: 7.5 out of 10" })).toBeInTheDocument();
  });
  it("StatePill shows the voice state", () => {
    render(<StatePill state="LISTENING" />);
    expect(screen.getByText("Listening")).toBeInTheDocument();
  });
  it("error alerts use role=alert", () => {
    render(<Alert kind="error" title="Boom" />);
    expect(screen.getByRole("alert")).toHaveTextContent("Boom");
  });
});
