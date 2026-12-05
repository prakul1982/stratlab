// grow130: Vercel Edge Function behind /ingest/* (vercel.json rewrite); the work is in _forward.js (files starting with _ are not routes)
import { forward } from "./_forward.js";

export const config = { runtime: "edge" };

export default function handler(request) {
  return forward(request);
}
