// The frontend's own build, stamped into the bundle (R24-009: no build or version was visible anywhere). From what Vercel
// (VERCEL_GIT_COMMIT_SHA, VERCEL_GIT_COMMIT_REF, VERCEL_ENV) or Railway (RAILWAY_GIT_COMMIT_SHA, RAILWAY_GIT_BRANCH, RAILWAY_ENVIRONMENT_NAME: the
// Dockerfile's ARG) sets while it builds, only those names: never a key or token.

const SHA = /^[0-9a-f]{7,40}$/;
const SAFE = /^[\w./@+-]{1,80}$/;

/** {sha, ref, env, built_at}: the commit, its branch, the Vercel environment and when this bundle was built. */
export function buildStamp(env = process.env, now = new Date()) {
  const sha = String(env.VERCEL_GIT_COMMIT_SHA ?? env.RAILWAY_GIT_COMMIT_SHA ?? env.GIT_COMMIT_SHA ?? "").trim().toLowerCase();
  const ref = String(env.VERCEL_GIT_COMMIT_REF ?? env.RAILWAY_GIT_BRANCH ?? "").trim();
  const where = String(env.VERCEL_ENV ?? env.RAILWAY_ENVIRONMENT_NAME ?? "").trim();
  return { sha: SHA.test(sha) ? sha : null, ref: SAFE.test(ref) ? ref : null, env: SAFE.test(where) ? where : null, built_at: now.toISOString() };
}
