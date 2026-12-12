import { redirect } from "next/navigation";
export default async function Legacy({
  searchParams,
}: {
  searchParams: Promise<{ workspace?: string; request?: string }>;
}) {
  const { workspace, request } = await searchParams;
  redirect(
    "/console" +
      (request ? "/events" : "") +
      "?" +
      new URLSearchParams({
        ...(workspace && { workspace }),
        ...(request && { request }),
      }),
  );
}
