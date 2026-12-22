export function readCookie(request: Request, name: string): string | null {
  for (const part of (request.headers.get("Cookie") ?? "").split(";")) {
    const [key, ...value] = part.trim().split("=");
    if (key === name) return value.join("=") || null;
  }
  return null;
}

export const setCookie = (name: string, value: string, maxAge: number) =>
  `${name}=${value}; Path=/app/contain; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAge}`;
