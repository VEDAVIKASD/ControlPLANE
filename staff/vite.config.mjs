// Build locally from source. The browser never needs server environment values.
if (
  Object.keys(process.env).some((key) =>
    /^(VITE_|NEXT_PUBLIC_|CONTROLPLANE_|GEMINI_|AI_GATEWAY_|OPS_|POSTGRES_|DATABASE_URL$)/.test(
      key,
    ),
  )
) {
  throw new Error("Staff UI builds require a clean environment.");
}

export default {
  envDir: false,
  publicDir: false,
  appType: "mpa",
  build: { sourcemap: false },
};
