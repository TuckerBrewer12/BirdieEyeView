import { type Location, type RouteObject, matchRoutes } from "react-router-dom";

export function routeName(routes: RouteObject[], location: Pick<Location, "pathname">): string {
  const matches = matchRoutes(routes, location);
  if (!matches) return location.pathname;
  const path = matches
    .map((match) => match.route.path ?? "")
    .join("/")
    .replace(/\/{2,}/g, "/");
  return path.startsWith("/") ? path : `/${path}`;
}
