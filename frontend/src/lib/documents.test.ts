import { googlePreviewUrl } from "./documents";

describe("googlePreviewUrl", () => {
  it.each([
    ["https://docs.google.com/document/d/abc_1-X/edit?usp=sharing", "https://docs.google.com/document/d/abc_1-X/preview"],
    ["https://docs.google.com/spreadsheets/d/sheet1/edit#gid=0", "https://docs.google.com/spreadsheets/d/sheet1/preview"],
    ["https://docs.google.com/presentation/d/deck/view", "https://docs.google.com/presentation/d/deck/preview"],
    ["https://drive.google.com/file/d/file9/view", "https://drive.google.com/file/d/file9/preview"],
  ])("embeds %s", (link, preview) => {
    expect(googlePreviewUrl(link)).toBe(preview);
  });

  it.each(["https://drive.google.com/drive/folders/x", "https://example.com/document/d/abc", "http://docs.google.com/document/d/abc"])(
    "refuses %s",
    (link) => {
      expect(googlePreviewUrl(link)).toBeNull();
    },
  );
});
