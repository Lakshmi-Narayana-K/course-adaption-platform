import type { CourseVersion } from "../api/types";

const GOOGLE_EDITORS = /^https:\/\/docs\.google\.com\/(document|spreadsheets|presentation)\/d\/([\w-]+)/;
const GOOGLE_DRIVE_FILE = /^https:\/\/drive\.google\.com\/file\/d\/([\w-]+)/;

/** Embeddable preview URL for a Google Docs/Drive link, or null when it can't be embedded. */
export function googlePreviewUrl(link: string): string | null {
  const editor = GOOGLE_EDITORS.exec(link);
  if (editor) return `https://docs.google.com/${editor[1]}/d/${editor[2]}/preview`;
  const drive = GOOGLE_DRIVE_FILE.exec(link);
  if (drive) return `https://drive.google.com/file/d/${drive[1]}/preview`;
  return null;
}

export function documentFilename(version: CourseVersion): string {
  return version.artifact_original_name || `${version.course_code}-${version.label}.docx`;
}

export function documentKind(version: CourseVersion): "word" | "google" | "none" {
  if (version.artifact_file_url) return "word";
  if (version.artifact_url) return "google";
  return "none";
}
