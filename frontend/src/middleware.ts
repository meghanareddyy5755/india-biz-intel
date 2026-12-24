import { NextResponse, type NextRequest } from "next/server";
import { clerkMiddleware } from "@clerk/nextjs/server";

const clerkActive =
  process.env.NEXT_PUBLIC_AUTH_MODE === "clerk" &&
  (process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY || "").startsWith("pk_") &&
  Boolean(process.env.CLERK_SECRET_KEY);

const activeMiddleware = clerkActive
  ? clerkMiddleware()
  : (_req: NextRequest) => NextResponse.next();

export default activeMiddleware;

export const config = {
  matcher: [
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    "/(api|trpc)(.*)",
  ],
};
