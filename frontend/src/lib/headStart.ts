export interface HeadStart {
  authorization: string;
  startedAt: number;
  replies: Map<string, Promise<Response>>;
}

function readClaims(token: string): { sub: string; exp: number } {
  return JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
}

function pathsFor(pathname: string, golfer: string): string[] {
  const [, page, id] = pathname.split("/");
  switch (page) {
    case "":
      return [`/stats/dashboard/${golfer}`, `/users/${golfer}`];
    case "rounds":
      return [id ? `/rounds/${id}` : `/rounds/user/${golfer}?limit=100&offset=0`];
    case "courses":
      return id
        ? [`/courses/${id}`, `/stats/course-analytics/${golfer}/${id}`]
        : [`/courses?limit=50&offset=0&user_id=${golfer}`];
    case "analytics":
      return [`/stats/analytics/${golfer}?limit=50`, `/stats/${golfer}/played-courses`, `/users/${golfer}`];
    case "career":
      return [`/stats/analytics/${golfer}?limit=500`];
    default:
      return [];
  }
}

export function headStart(apiBase: string, storedToken: string | null, pathname: string): HeadStart | undefined {
  const token = storedToken?.trim();
  if (!token) return undefined;
  const { sub, exp } = readClaims(token);
  if (exp * 1000 <= Date.now()) return undefined;
  const authorization = `Bearer ${token}`;
  const credentials = apiBase ? "omit" : "include";
  const replies = new Map<string, Promise<Response>>();
  for (const path of ["/auth/me", ...pathsFor(pathname, encodeURIComponent(sub))]) {
    const url = `${apiBase}/api${path}`;
    const reply = fetch(url, { credentials, headers: { Authorization: authorization } });
    reply.catch(() => undefined);
    replies.set(url, reply);
  }
  return { authorization, startedAt: Date.now(), replies };
}
