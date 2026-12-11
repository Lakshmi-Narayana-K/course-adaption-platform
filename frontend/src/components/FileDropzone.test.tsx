import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";

import { FileDropzone } from "./FileDropzone";

function Harness() {
  const [file, setFile] = useState<File | null>(null);
  return <FileDropzone file={file} onChange={setFile} accept=".docx" label="Document file" hint="Word file (.docx)" />;
}

const docx = new File(["x".repeat(2048)], "PY101-v2.docx");

describe("FileDropzone", () => {
  it("shows the chosen file as a removable chip", () => {
    render(<Harness />);
    fireEvent.change(screen.getByLabelText("Document file"), { target: { files: [docx] } });
    expect(screen.getByText("PY101-v2.docx")).toBeInTheDocument();
    expect(screen.getByText("2 KB")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Remove PY101-v2.docx" }));
    expect(screen.getByText(/Drop a file here/)).toBeInTheDocument();
  });

  it("takes a dropped file and rejects the wrong type", () => {
    render(<Harness />);
    const zone = screen.getByRole("button", { name: /Drop a file here/ });
    fireEvent.drop(zone, { dataTransfer: { files: [new File(["x"], "notes.pdf")] } });
    expect(screen.getByText("notes.pdf isn't a Word file (.docx).")).toBeInTheDocument();
    fireEvent.drop(zone, { dataTransfer: { files: [docx] } });
    expect(screen.getByText("PY101-v2.docx")).toBeInTheDocument();
    expect(screen.queryByText(/isn't a Word file/)).not.toBeInTheDocument();
  });
});
