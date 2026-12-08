import express from "express";
import { randomUUID } from "node:crypto";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { createStore } from "./store.js";

const app = express();
const engine = process.env.ENGINE_URL ?? "http://127.0.0.1:8000";
const store = await createStore(process.env.DATABASE_URL, process.env.SQLITE_PATH);
const staticPath = resolve(process.env.WEB_DIST ?? "../web/dist");
const validProfile = /^(nouveau|profil-[1-9][0-9]?)$/;
app.disable("x-powered-by");
app.use(express.json({ limit: "24kb" }));
app.use("/api", (req, res, next) => {
  const cookie = req.headers.cookie?.split(";").map(x => x.trim()).find(x => x.startsWith("sid="))?.slice(4);
  req.sid = /^[a-f0-9-]{36}$/.test(cookie ?? "") ? cookie : randomUUID();
  if (req.sid !== cookie) {
    res.cookie("sid", req.sid, { httpOnly: true, sameSite: "lax",
      secure: process.env.SECURE_COOKIE === "1", maxAge: 30 * 86400_000 });
  }
  res.set("Cache-Control", "no-store");
  next();
});

async function request(res, path, body) {
  const response = await fetch(engine + path, { signal: AbortSignal.timeout(25_000),
    ...(body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}) });
  const data = await response.json();
  res.status(response.status).json(data);
}

app.get("/api/health", (_req, res) => request(res, "/health"));
app.get("/api/meta", (_req, res) => request(res, "/meta"));
app.get("/api/report", (_req, res) => request(res, "/report"));
app.get("/api/catalogue", (req, res) => {
  const params = new URLSearchParams();
  for (const key of ["q", "group", "colour", "offset", "limit"])
    if (typeof req.query[key] === "string") params.set(key, req.query[key]);
  return request(res, "/catalogue?" + params);
});
app.get("/api/articles/:item", (req, res) => request(res, "/articles/" + encodeURIComponent(req.params.item)));
app.use("/api/profiles/:profile", (req, res, next) => {
  if (!validProfile.test(req.params.profile)) return res.status(400).json({ error: "Profil invalide" });
  req.profile = req.params.profile;
  next();
});
app.get("/api/profiles/:profile", async (req, res) => res.json(await store.get(req.sid, req.profile)));
app.put("/api/profiles/:profile/preferences", async (req, res) => {
  const preferences = {};
  for (const key of ["type", "colour", "group"]) {
    const values = req.body?.[key] ?? [];
    if (!Array.isArray(values) || values.length > 4 || values.some(value => typeof value !== "string" || value.length > 120))
      return res.status(400).json({ error: "Quatre choix au maximum par critère." });
    preferences[key] = [...new Set(values)];
  }
  await store.preferences(req.sid, req.profile, preferences);
  res.json({ preferences });
});
app.put("/api/profiles/:profile/feedback/:item", async (req, res) => {
  const value = req.body?.value;
  if (![-1, 0, 1].includes(value) || !/^\d{3,15}$/.test(req.params.item))
    return res.status(400).json({ error: "Retour invalide." });
  await store.feedback(req.sid, req.profile, req.params.item, value);
  res.json({ value });
});
app.get("/api/profiles/:profile/recommendations", async (req, res) => {
  const state = await store.get(req.sid, req.profile);
  return request(res, "/recommend", { ...state, profile: req.profile,
    mode: req.query.mode || "hybride", top: 12 });
});
app.use("/api", (_req, res) => res.status(404).json({ error: "Route inconnue" }));
if (existsSync(staticPath)) {
  app.use(express.static(staticPath));
  app.get("/{*path}", (_req, res) => res.sendFile(resolve(staticPath, "index.html")));
}
app.use((err, _req, res, _next) => {
  console.error(err.message);
  const status = err.status && err.status < 500 ? err.status : 503;
  res.status(status).json({ error: status === 503 ? "Service temporairement indisponible." : "Requête invalide." });
});
app.listen(process.env.PORT ?? 3000, "0.0.0.0", () => console.log("Vestiaire prêt"));
