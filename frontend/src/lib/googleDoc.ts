/** Extract a Google Docs document id from common share URLs. */
export function googleDocumentId(url: string): string | null {
  const trimmed = url.trim();
  if (!trimmed) return null;
  const match = /\/document\/d\/([a-zA-Z0-9_-]+)/.exec(trimmed);
  return match?.[1] ?? null;
}

/** Best-effort title via noembed (public docs only). */
export async function fetchGoogleDocumentTitle(url: string): Promise<string | null> {
  const id = googleDocumentId(url);
  if (!id) return null;
  try {
    const response = await fetch(`https://noembed.com/embed?url=${encodeURIComponent(url.trim())}`);
    if (!response.ok) return null;
    const data = (await response.json()) as { title?: string; error?: string };
    return data.title?.trim() || null;
  } catch {
    return null;
  }
}