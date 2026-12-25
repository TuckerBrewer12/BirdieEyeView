export const DAY_S = 24 * 60 * 60;

export function sessionTokenFor(userId: string, expiresInS: number = DAY_S): string {
  const claims = { sub: userId, exp: Math.floor(Date.now() / 1000) + expiresInS };
  return `header.${btoa(JSON.stringify(claims))}.signature`;
}
