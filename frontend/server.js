import path from "node:path";
import { fileURLToPath } from "node:url";
import { createApiProxy } from "./server/apiProxy.js";
import { createStaticServer, loadDist } from "./server/staticServer.js";

const distDir = path.join(path.dirname(fileURLToPath(import.meta.url)), "dist");
const port = Number.parseInt(process.env.PORT || "4173", 10);
const host = "0.0.0.0";

const apiProxy = process.env.API_PROXY_URL ? createApiProxy(process.env.API_PROXY_URL) : undefined;
const files = await loadDist(distDir);
const appShellOff = process.env.APP_SHELL_OFF === "true";
createStaticServer(files, { apiProxy, appShellOff }).listen(port, host, () => {
  console.log(`frontend server listening on http://${host}:${port} (${files.size} files from dist)`);
});
