export function isClerkEnabled(): boolean {
  const mode = process.env.NEXT_PUBLIC_AUTH_MODE || "dev_bypass";
  const key = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY || "";
  return mode === "clerk" && key.startsWith("pk_");
}
